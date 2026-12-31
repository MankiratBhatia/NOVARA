"""Plan a journey, then write, review and correct each lesson: the model's part of the method.

A lesson is shown only when it is `ready`: the program finds no serious fault, every score of the
review is at least 3 and the review finds no serious fault. One correction is allowed, and the
corrected lesson is checked and reviewed again from the start. Otherwise it is `held_back`.

| Reply | What happens |
|---|---|
| cannot be read | one repair, naming the places at fault |
| cut off at the length limit | `too_long` at once; the journey splits the lesson (`split_lesson`) |
| refused, not delivered, no budget | `failed`, with the reason |

The review's scores decide only whether a lesson is held back. They are a model's opinion of a
model's text and are never reported as evidence of quality.

Dependency rule: `app.learn.*` and `app.llm.*`.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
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
    JOURNEY_REVISE_V3,
    load_prompt,
)
from app.llm.schema import provider_schema
from app.llm.types import BudgetExhausted, Effort, LLMRequest, TransportExhausted, UnusableReply

MAX_TOKENS = 32_000
PASS_SCORE = 3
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
def review_faults(plan: JourneyPlan, lesson: JourneyLesson, review: Review) -> list[Fault]:
    """The review as faults: whatever keeps a lesson from being shown is serious."""
    planned = plan.lesson(lesson.id)
    out = [
        Fault(f.block or lesson.id, f.criterion, f"{f.wrong} {f.achieve}", f.severity)
        for f in review.faults
    ]
    skippable = set()
    if planned.math == "none":
        skippable.add("mathematics")
    if planned.visual is None:
        skippable.add("visuals")
    given = {s.criterion: s for s in review.scores}
    for criterion in CRITERIA:
        score = given.get(criterion)
        if score is None or score.score is None:
            if criterion not in skippable:
                out.append(Fault(lesson.id, criterion, "the review gave no score"))
        elif score.score < PASS_SCORE:
            out.append(Fault(lesson.id, criterion, f"scored {score.score}: {score.reason}"))
    exercises = {b.id for b in lesson.blocks if b.kind == "exercise"}
    for block in sorted(exercises - {e.block for e in review.exercises}):
        out.append(Fault(block, "practice", "the review did not try this exercise"))
    for e in review.exercises:
        if e.block in exercises and not (e.answerable and e.answer_right):
            out.append(Fault(e.block, "practice", f"the exercise fails: {e.note}"))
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
    faults: list[Fault] = field(default_factory=list)  # what is left at the end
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
        if version == JOURNEY_REVISE_V3:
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
    ) -> Review:
        return await self._ask(
            "journey_review",
            JOURNEY_REVIEW_V1,
            review_message(brief, lesson),
            key,
            Review,
            lambda r: r,
            events,
        )

    async def review(self, brief: str, lesson: JourneyLesson, key: str) -> Review | None:
        """The review a new lesson gets, of one that exists already (`scripts/reviewer_check.py`).
        None when no usable reply came."""
        try:
            return await self._review(brief, lesson, key, [])
        except _Stopped:
            return None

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
        lesson: JourneyLesson | None = None

        def first(reply: LessonReply) -> JourneyLesson:
            blocks = [typed(b) for b in reply.blocks]
            return _lesson(lesson_id, self.identity, reply.title, blocks, reply.terms)

        async def examine(of: JourneyLesson, turn: int) -> tuple[Review, list[Fault]]:
            review = await self._review(brief, of, f"review{turn}:{key}", events)
            return review, [*check(of), *review_faults(plan, of, review)]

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
            review, faults = await examine(lesson, 1)
            if not any(f.severity == "serious" for f in faults):
                return Outcome("ready", lesson, faults, review, False, events)
            written = lesson
            lesson = await self._ask(
                "journey_revise",
                JOURNEY_REVISE_V3,
                revision_message(brief, written, faults),
                f"revise:{key}",
                Revision,
                lambda r: apply_revision(written, r),
                events,
            )
            review, faults = await examine(lesson, 2)
        except _Stopped as stop:
            # A lesson that was written but not examined to the end is never shown. Only a first
            # draft cut off at the limit is too long; a later cut-off holds the lesson back.
            if lesson is None:
                return Outcome(stop.state, events=events)
            return Outcome("held_back", lesson, events=events)
        serious = any(f.severity == "serious" for f in faults)
        return Outcome("held_back" if serious else "ready", lesson, faults, review, True, events)
