"""What a shown lesson still lacks (`contract_v2` sections 2.7, 5.8 and 7.6).

`missing` reads the shown blocks only, never the file or the log, so an item that verification
dropped counts for nothing. Its list is in the order of 5.8's table, then of the lesson. Ids:

- an objective, a level, a part or a glossary term: itself;
- a duty or an element of a mechanism: `m1:D3`, `m1:failure`;
- a floor: `core:predict`, `core:quiz`, `deeper:problem`, `deeper:application`, and for a
  mechanism's example `m1:core:example`;
- `recall_share`: `quiz`. `deeper_evidence_missing`: `deeper`.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Final

from app.learn.format3.document import (
    LessonHeader,
    Missing,
    ShownBlock,
    ShownCheck,
    ShownDisagreement,
    ShownExercise,
    ShownFinding,
    ShownGap,
    ShownPractice,
    ShownQuiz,
    ShownResearch,
)
from app.learn.format3.models import ELEMENTS, LEVELS

TEACHES: Final = frozenset({"teaching", "example", "computed", "rule_of_thumb"})
QUIZ_FLOORS: Final = {"core": 3, "deeper": 3, "under_the_hood": 2}
_PARTS: Final = tuple(f"R{n}" for n in range(1, 10))

Form = Callable[[ShownBlock], bool]


def question_kind(block: ShownBlock) -> str | None:
    if isinstance(block, ShownCheck):
        return block.check_kind
    return block.item_type if isinstance(block, ShownQuiz) else None


def _of(*kinds: str, labels: Iterable[str] | None = None) -> Form:
    allowed = None if labels is None else frozenset(labels)
    return lambda b: b.kind in kinds and (allowed is None or b.label in allowed)


def _any(*forms: Form) -> Form:
    return lambda b: any(form(b) for form in forms)


_TAUGHT: Final = ("teaching",)
_JUDGED: Final = ("teaching", "rule_of_thumb")


def _asks(block: ShownBlock) -> bool:
    return question_kind(block) not in (None, "recall")


DUTIES: Final[Mapping[str, Form]] = {
    "D1": _of("prose", labels=_TAUGHT),
    "D2": _any(_of("steps", labels=_TAUGHT), _of("code", "derivation")),
    "D3": _of("example", "trace"),
    "D4": _of("diagram", "plot", "graph", "matrix"),
    "D5": _any(
        _of("prose", "steps", "misconception", "comparison", labels=_TAUGHT),
        _of("example", "trace", "research", "finding"),
    ),
    "D6": _asks,
}
_ELEMENT_FORMS: Final[Mapping[str, Form]] = {
    "purpose": DUTIES["D1"],
    "plain_steps": _of("steps", labels=_TAUGHT),
    "worked_example": DUTIES["D3"],
    "visual": DUTIES["D4"],
    "failure": DUTIES["D5"],
    "check": _asks,
    "internals": _of("prose", "steps", "code", "formula", labels=_TAUGHT),
    "second_example": DUTIES["D3"],
    "trade_offs": _of("prose", "comparison", labels=_JUDGED),
    "comparison": _of("comparison", labels=_TAUGHT),
    "diagnosis": lambda b: question_kind(b) == "diagnose" or isinstance(b, ShownExercise),
    "formulation": _of("formula"),
    "derivation": _of("derivation"),
    "complexity": _of("complexity"),
    "full_code": _of("code"),
    "walkthrough": _of("trace", "steps", "example"),
    "quantitative_results": lambda b: (
        isinstance(b, ShownFinding)
        and b.role in ("result", "ablation", "comparison")
        and b.section == "under_the_hood"
    ),
}


def _credited(block: ShownBlock) -> bool:
    return bool(block.credits) or any(s.credits for s in block.sentences)


def _found(*roles: str) -> Form:
    return lambda b: isinstance(b, ShownFinding) and b.role in roles


PARTS: Final[Mapping[str, Form]] = {
    "R1": lambda b: b.kind == "metadata" or (DUTIES["D1"](b) and _credited(b)),
    "R2": _any(_of("research"), _found("question")),
    "R3": _any(_of("research"), _found("method")),
    "R4": _found("result"),
    "R5": _found("ablation"),
    "R6": _of("comparison"),
    "R7": lambda b: isinstance(b, ShownDisagreement),
    "R8": _any(_of("research"), _found("limitation", "question")),
    "R9": _of("evolution"),
}


def missing(
    blocks: Sequence[ShownBlock], header: LessonHeader, terms: Sequence[str]
) -> list[Missing]:
    """`terms`: the glossary terms whose home is this lesson."""
    items = [b for b in blocks if isinstance(b, ShownPractice)]
    return [
        *_objectives(blocks, items, header),
        *_mechanisms(blocks, header),
        *_floors(blocks, header),
        *_recall_share(blocks),
        *_parts(blocks),
        *(Missing(rule="recap_missing", id=x) for x in LEVELS if not _has_recap(blocks, x)),
        *_deeper_evidence(blocks),
        *(Missing(rule="term_undefined", id=t) for t in terms if not _is_defined(blocks, t)),
    ]


def _objectives(
    blocks: Sequence[ShownBlock], items: Sequence[ShownPractice], header: LessonHeader
) -> Iterable[Missing]:
    untaught, unassessed, recall, unclosed = [], [], [], []
    for objective in header.objectives:
        key = objective.id
        taught = (b for b in blocks if b.label in TEACHES and b.section == objective.level)
        if not any(key in b.objectives for b in taught):
            untaught.append(Missing(rule="objective_untaught", id=key))
        own = [i for i in items if i.objective == key and i.level == objective.level]
        if not own:
            unassessed.append(Missing(rule="objective_unassessed", id=key))
        elif all(question_kind(i) == "recall" for i in own):  # type: ignore[arg-type]
            recall.append(Missing(rule="objective_recall_only", id=key))
        if not any(i.closing for i in own):
            unclosed.append(Missing(rule="closing_missing", id=key))
    return [*untaught, *unassessed, *recall, *unclosed]


def _mechanisms(blocks: Sequence[ShownBlock], header: LessonHeader) -> Iterable[Missing]:
    duties, elements = [], []
    for mechanism in header.mechanisms:
        own = [b for b in blocks if mechanism.id in b.mechanisms]
        waived = {w.target for w in mechanism.not_applicable}
        if "D4" in waived:
            waived.add("visual")
        for duty, form in DUTIES.items():
            if duty not in waived and not any(duty in (b.duty or ()) and form(b) for b in own):
                duties.append(Missing(rule="duty_missing", id=f"{mechanism.id}:{duty}"))
        for level, names in ELEMENTS.items():
            here = [b for b in own if b.level == level]
            for name in names:
                shown = any(name in (b.element or ()) and _ELEMENT_FORMS[name](b) for b in here)
                if name not in waived and not shown:
                    elements.append(Missing(rule="element_missing", id=f"{mechanism.id}:{name}"))
    return [*duties, *elements]


def _floors(blocks: Sequence[ShownBlock], header: LessonHeader) -> Iterable[Missing]:
    def has(level: str, wanted: Form) -> bool:
        return any(b.level == level and wanted(b) for b in blocks)

    def exercise(kind: str) -> Form:
        return lambda b: isinstance(b, ShownExercise) and b.exercise_type == kind

    def predicts(block: ShownBlock) -> bool:
        return isinstance(block, ShownCheck) and block.check_kind == "predict"

    failed: list[str] = []
    for level in LEVELS:
        if level != "under_the_hood" and not has(level, predicts):
            failed.append(f"{level}:predict")
        quizzes = sum(isinstance(b, ShownQuiz) and b.level == level for b in blocks)
        if quizzes < QUIZ_FLOORS[level]:
            failed.append(f"{level}:quiz")
        if level != "core" and not has(level, exercise("problem")):
            failed.append(f"{level}:problem")
        if level == "deeper" and not has(level, exercise("application")):
            failed.append(f"{level}:application")
    for mechanism in header.mechanisms:
        for level in ("core", "deeper"):
            if not has(level, lambda b, m=mechanism.id: DUTIES["D3"](b) and m in b.mechanisms):  # type: ignore[misc]
                failed.append(f"{mechanism.id}:{level}:example")
    return [Missing(rule="floor_missing", id=name) for name in failed]


def _recall_share(blocks: Sequence[ShownBlock]) -> Iterable[Missing]:
    kinds = [b.item_type for b in blocks if isinstance(b, ShownQuiz)]
    return (
        [Missing(rule="recall_share", id="quiz")] if 3 * kinds.count("recall") > len(kinds) else []
    )


def _parts(blocks: Sequence[ShownBlock]) -> Iterable[Missing]:
    for part in _PARTS:
        own = [b for b in blocks if b.part == part]
        if not any(isinstance(b, ShownGap) or PARTS[part](b) for b in own):
            yield Missing(rule="part_missing", id=part)


def _has_recap(blocks: Sequence[ShownBlock], level: str) -> bool:
    return any(b.recap and b.level == level for b in blocks)


def _deeper_evidence(blocks: Sequence[ShownBlock]) -> Iterable[Missing]:
    """Standard 2.4: research that bears on Deeper, or a Gap there that says what is missing."""
    deeper = {b.id for b in blocks if b.section == "deeper"}
    for block in blocks:
        if isinstance(block, ShownGap) and block.id in deeper and block.evidence and block.missing:
            return []
        research = isinstance(block, ShownResearch | ShownFinding) and block.part != "R2"
        if research and any(link.block in deeper for link in getattr(block, "links", [])):
            return []
    return [Missing(rule="deeper_evidence_missing", id="deeper")]


def _is_defined(blocks: Sequence[ShownBlock], term: str) -> bool:
    return any(s.defines == term for b in blocks for s in b.sentences)
