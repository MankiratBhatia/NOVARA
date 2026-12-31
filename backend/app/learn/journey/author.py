"""Plan a journey, then write, review and correct each lesson: the model's part of the method.

Only the program's checks decide whether a lesson is shown: `ready` when they find no serious
fault, else `held_back`. A reviewer reads every lesson as a beginner, and what it says is a
suggestion: the writer corrects the lesson, with the program's faults (to be corrected) and the
suggestions (to be judged), and the program checks the result again. If it still finds a serious
fault, the writer corrects once more, with the program's faults only. A correction that breaks a
sound draft is not used, and a review that never arrives stops nothing.

Until 2026-12-31 the review could hold a lesson back. It rejected a lesson the owner had approved
in three readings of three, once for a right answer it called wrong (`docs/TEACHING_METHOD_V2.md`,
section 11), so the owner took that power away.

| Reply | What happens |
|---|---|
| cannot be read | one repair, naming the places at fault |
| cut off at the length limit | `too_long` at once; the journey splits the lesson (`split_lesson`) |
| refused, not delivered, no budget | `failed`, with the reason |

The review's scores are a model's opinion of a model's text. They decide nothing and are never
reported as evidence of quality.

Dependency rule: `app.learn.*` and `app.llm.*`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Literal, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.learn.journey.brief import (
    SheetInputs,
    ref,
    review_message,
    revision_message,
    writer_message,
)
from app.learn.journey.checks import Fault, plan_faults, sheet_faults
from app.learn.journey.models import (
    Component,
    Concept,
    JourneyLesson,
    JourneyPlan,
    PlannedLesson,
    RunningExample,
    Term,
    Text,
)
from app.learn.journey.wire import WireBlock, typed
from app.llm.client import Completion
from app.llm.prompts.registry import (
    JOURNEY_LESSON_V3,
    JOURNEY_PLAN_V3,
    JOURNEY_REVIEW_V1,
    JOURNEY_REVISE_V4,
    load_prompt,
)
from app.llm.schema import provider_schema
from app.llm.types import BudgetExhausted, Effort, LLMRequest, TransportExhausted, UnusableReply

MAX_TOKENS = 32_000
CORRECTIONS = 2  # the second only while the program still finds a serious fault
GOOD_SCORE = 3  # a lower score is passed on to the writer
_FENCE = re.compile(r"^\s*```(?:json)?\s*(?P<body>.*?)\s*```\s*$", re.DOTALL)
T = TypeVar("T")
R = TypeVar("R", bound=BaseModel)

Criterion = Literal[
    "accessibility",
    "intuition",
    "progression",
    "accuracy",
    "examples",
    "mathematics",
    "grounding",
    "visuals",
    "practice",
    "economy",
]
CRITERIA: tuple[Criterion, ...] = Criterion.__args__  # type: ignore[attr-defined]


# ------------------------------------------------------------------------------ replies
class _Reply(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PlanReply(_Reply):
    title: Text
    running_example: RunningExample
    concepts: list[Concept] = Field(min_length=1)
    components: list[Component]
    lessons: list[PlannedLesson] = Field(min_length=1)


class LessonReply(_Reply):
    title: Text
    blocks: list[WireBlock] = Field(min_length=3)
    terms: list[Term] = Field(min_length=1)


class ExerciseReview(_Reply):
    block: str
    answerable: bool
    answer_right: bool
    needs_use: bool
    note: str


class Score(_Reply):
    criterion: Criterion
    score: Literal[1, 2, 3, 4] | None
    reason: str


class ReviewFault(_Reply):
    block: str | None
    criterion: Criterion
    severity: Literal["serious", "minor"]
    wrong: str
    achieve: str


class Review(_Reply):
    exercises: list[ExerciseReview]
    scores: list[Score]
    faults: list[ReviewFault]


class Revision(_Reply):
    title: Text
    blocks: list[WireBlock]  # changed or added only
    removed: list[str]
    terms: list[Term] = Field(min_length=1)


def reply_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The provider's schema; id patterns are told in words, and Pydantic enforces them."""

    def plain(node: Any) -> Any:
        if isinstance(node, list):
            return [plain(n) for n in node]
        if not isinstance(node, dict):
            return node
        out = {k: plain(v) for k, v in node.items() if not (k == "pattern" and isinstance(v, str))}
        if isinstance(node.get("pattern"), str):
            out["description"] = "A short id: lower-case letters, digits, hyphens"
        return out

    schema = plain(provider_schema(model))
    assert isinstance(schema, dict)
    return schema


# ------------------------------------------------------------------------ pure decisions
def _serious(faults: Sequence[Fault]) -> bool:
    return any(f.severity == "serious" for f in faults)


def suggestions(lesson: JourneyLesson, review: Review) -> list[Fault]:
    """The review as the writer is told it. A serious one is worth a correction."""
    out = [
        Fault(f.block or lesson.id, f.criterion, f"{f.wrong} {f.achieve}", f.severity)
        for f in review.faults
    ]
    out += [
        Fault(lesson.id, s.criterion, f"scored {s.score} of 4: {s.reason}")
        for s in review.scores
        if s.score is not None and s.score < GOOD_SCORE
    ]
    exercises = {b.id for b in lesson.blocks if b.kind == "exercise"}
    out += [
        Fault(e.block, "practice", f"the exercise fails: {e.note}")
        for e in review.exercises
        if e.block in exercises and not (e.answerable and e.answer_right)
    ]
    return out


def _lesson(
    lesson_id: str, writer: str, title: str, blocks: list[dict[str, Any]], terms: list[Term]
) -> JourneyLesson:
    """`ValueError` (Pydantic's) naming the places at fault."""
    return JourneyLesson.model_validate(
        {"id": lesson_id, "title": title, "writer": writer, "blocks": blocks, "terms": terms}
    )


def apply_revision(lesson: JourneyLesson, revision: Revision) -> JourneyLesson:
    """`ValueError` when the correction names a block that does not exist or breaks the lesson."""
    blocks = [b.model_dump() for b in lesson.blocks]
    ids = [b.id for b in lesson.blocks]
    for gone in revision.removed:
        if gone not in ids:
            raise ValueError(f"removed: no block {gone}")
    for change in revision.blocks:
        block = typed(change)
        after = block.pop("after", None)
        if change.id in ids:
            blocks[ids.index(change.id)] = block
            continue
        if after != "start" and after not in ids:
            raise ValueError(f"new block {change.id}: after must name a block, or be start")
        at = 0 if after == "start" else ids.index(after) + 1
        blocks.insert(at, block)
        ids.insert(at, change.id)
    return _lesson(
        lesson.id,
        lesson.writer,
        revision.title,
        [b for b in blocks if b["id"] not in revision.removed],
        revision.terms,
    )


def split_lesson(plan: JourneyPlan, lesson_id: str) -> JourneyPlan | None:
    """The plan with one lesson made into two, its ideas shared out in their order; None when it
    teaches a single idea. The later half keeps the picture, the calculation and the formula,
    which build on the ideas before them."""
    lesson = plan.lesson(lesson_id)
    if len(lesson.teaches) < 2:
        return None
    cut = (len(lesson.teaches) + 1) // 2
    first, second = lesson.teaches[:cut], lesson.teaches[cut:]
    of = {c.id: c.concept for c in plan.components}

    def parts(ideas: list[str]) -> list[str]:
        return [c for c in lesson.components if of[c] in ideas]

    def outcome(ideas: list[str]) -> str:
        return "Explain and use: " + ", ".join(plan.concept(c).label for c in ideas)

    halves = [
        lesson.model_copy(
            update={
                "id": f"{lesson.id[:46]}-a",
                "title": f"{lesson.title}, part 1",
                "outcome": outcome(first),
                "teaches": first,
                "components": parts(first),
                "visual": None,
                "numbers": None,
                "math": "none" if lesson.level == 1 else "arithmetic",
            }
        ),
        lesson.model_copy(
            update={
                "id": f"{lesson.id[:46]}-b",
                "title": f"{lesson.title}, part 2",
                "teaches": second,
                "uses": [*lesson.uses, *first],
                "components": parts(second),
            }
        ),
    ]
    at = plan.lessons.index(lesson)
    lessons = [*plan.lessons[:at], *halves, *plan.lessons[at + 1 :]]
    return plan.model_copy(update={"lessons": lessons})


# ------------------------------------------------------------------------------- author
@dataclass(frozen=True)
class Event:
    call: str
    kind: str
    detail: str


@dataclass(frozen=True)
class Outcome:
    state: Literal["ready", "held_back", "too_long", "failed", "not_written"]
    lesson: JourneyLesson | None = None
    faults: list[Fault] = field(default_factory=list)  # the program's, left at the end
    review: Review | None = None
    corrected: bool = False
    events: list[Event] = field(default_factory=list)

    @property
    def shown(self) -> bool:
        return self.state == "ready"


class Completer(Protocol):
    def ledger_model(self, model: str) -> str: ...

    async def complete_json(
        self, request: LLMRequest, parse: Callable[[str], T]
    ) -> Completion[T]: ...


class _Stopped(Exception):
    def __init__(self, state: Literal["too_long", "failed"]) -> None:
        self.state: Literal["too_long", "failed"] = state


def _places(exc: ValidationError) -> str:
    places = [
        f"{'.'.join(str(p) for p in e['loc']) or '(top level)'}: {e['msg']}"
        for e in exc.errors(include_input=False, include_url=False)[:12]
    ]
    return "; ".join(places)


def _parser(model: type[R], build: Callable[[R], T]) -> Callable[[str], T]:
    def parse(text: str) -> T:
        fenced = _FENCE.match(text)
        try:
            return build(model.model_validate_json(fenced.group("body") if fenced else text))
        except ValidationError as exc:
            raise ValueError(_places(exc)) from None

    return parse


class Author:
    def __init__(
        self,
        client: Completer,
        *,
        model: str,
        reviewer: str | None = None,
        effort: Effort = "medium",
    ) -> None:
        self._client = client
        self._model = model
        self._reviewer = reviewer or model
        self._effort: Effort = effort

    @property
    def identity(self) -> str:
        return self._client.ledger_model(self._model)

    @property
    def reviewer_identity(self) -> str:
        return self._client.ledger_model(self._reviewer)

    async def _ask(
        self,
        purpose: str,
        version: str,
        user: str,
        key: str,
        model: type[R],
        build: Callable[[R], T],
        events: list[Event],
    ) -> T:
        system = load_prompt(version).text
        if version == JOURNEY_REVISE_V4:
            system = f"{system}\n\n{load_prompt(JOURNEY_LESSON_V3).text}"
        message = user
        for call in (1, 2):
            request = LLMRequest(
                purpose=purpose if call == 1 else f"{purpose}_repair",
                prompt_version=version,
                model=self._reviewer if version == JOURNEY_REVIEW_V1 else self._model,
                system=system,
                user=message,
                schema=reply_schema(model),
                max_tokens=MAX_TOKENS,
                effort=self._effort,
                fixture_key=key,
            )
            try:
                return (await self._client.complete_json(request, _parser(model, build))).value
            except UnusableReply as bad:
                events.append(Event(request.purpose, "unusable", bad.status))
                if bad.status == "truncated":
                    raise _Stopped("too_long") from None
                if bad.status == "refused" or call == 2:
                    raise _Stopped("failed") from None
                message = (
                    f"{user}\n\nYour previous reply was rejected by the program that reads it: "
                    f"{bad.detail[:2000]}\nReturn the whole corrected JSON object only."
                )
            except (TransportExhausted, BudgetExhausted) as exc:
                events.append(Event(request.purpose, "not_sent", str(exc)))
                raise _Stopped("failed") from None
        raise AssertionError("unreachable: the second call returns or raises")

    async def plan(
        self,
        topic: str,
        sheet: str,
        founding: Sequence[str],
        events: list[Event],
        *,
        given: SheetInputs | None = None,
    ) -> JourneyPlan | None:
        """A plan without faults, or None. A plan at fault is asked for once more. `given` is what
        the sheet was made from: the plan may name only its passages and its basics lessons."""

        def build(reply: PlanReply) -> JourneyPlan:
            made = JourneyPlan(
                topic=topic,
                title=reply.title,
                writer=self.identity,
                founding_papers=list(founding),
                running_example=reply.running_example,
                concepts=reply.concepts,
                components=reply.components,
                lessons=reply.lessons,
            )
            faults = plan_faults(made)
            if given is not None:
                faults += sheet_faults(made, given.basics, {ref(p) for p in given.passages})
            if faults:
                raise ValueError("; ".join(f"{f.where}: {f.message}" for f in faults[:30]))
            return made

        try:
            return await self._ask(
                "journey_plan",
                JOURNEY_PLAN_V3,
                sheet,
                f"journey:{topic}",
                PlanReply,
                build,
                events,
            )
        except _Stopped:
            return None

    async def _review(
        self, brief: str, lesson: JourneyLesson, key: str, events: list[Event]
    ) -> Review | None:
        """None when no usable reply came; `events` says why."""
        try:
            return await self._ask(
                "journey_review",
                JOURNEY_REVIEW_V1,
                review_message(brief, lesson),
                key,
                Review,
                lambda r: r,
                events,
            )
        except _Stopped:
            return None

    async def review(self, brief: str, lesson: JourneyLesson, key: str) -> Review | None:
        """The review a new lesson gets, of one that exists already (`scripts/reviewer_check.py`).
        None when no usable reply came."""
        return await self._review(brief, lesson, key, [])

    async def write(
        self,
        plan: JourneyPlan,
        lesson_id: str,
        brief: str,
        check: Callable[[JourneyLesson], list[Fault]],
    ) -> Outcome:
        """`check` is `checks.lesson_faults` with the lesson's passages and names bound."""
        events: list[Event] = []
        key = f"{plan.topic}/{lesson_id}"

        def first(reply: LessonReply) -> JourneyLesson:
            blocks = [typed(b) for b in reply.blocks]
            return _lesson(lesson_id, self.identity, reply.title, blocks, reply.terms)

        try:
            lesson = await self._ask(
                "journey_lesson",
                JOURNEY_LESSON_V3,
                writer_message(brief),
                f"lesson:{key}",
                LessonReply,
                first,
                events,
            )
        except _Stopped as stop:
            return Outcome(stop.state, events=events)
        faults = check(lesson)
        review = await self._review(brief, lesson, f"review:{key}", events)
        advice = suggestions(lesson, review) if review is not None else []
        if not _serious(faults) and not _serious(advice):
            return Outcome("ready", lesson, faults, review, False, events)

        corrected = False
        for _ in range(CORRECTIONS):
            draft = lesson
            message = revision_message(brief, draft, faults, advice)
            try:
                revised = await self._ask(
                    "journey_revise",
                    JOURNEY_REVISE_V4,
                    message,
                    f"revise:{key}",
                    Revision,
                    partial(apply_revision, draft),
                    events,
                )
            except _Stopped:
                break  # recorded in `events`; the draft stands or falls by its own checks
            left = check(revised)
            if _serious(left) and not _serious(faults):
                rules = ", ".join(sorted({f.rule for f in left if f.severity == "serious"}))
                events.append(Event("journey_revise", "not_used", f"it broke a check: {rules}"))
                break
            lesson, faults, corrected = revised, left, True
            if not _serious(faults):
                break
            advice = []  # it was about the first draft, and the writer has judged it
        state: Literal["ready", "held_back"] = "held_back" if _serious(faults) else "ready"
        return Outcome(state, lesson, faults, review, corrected, events)
