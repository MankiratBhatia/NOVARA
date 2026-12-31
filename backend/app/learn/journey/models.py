"""A journey plan and its lessons, as a person or a model writes them.

The models refuse what no reader could use (an unknown field, an empty text, a wrong shape).
Whether a lesson *teaches* is `checks.py`'s and the reviewer's question.

There is no `gap` block on purpose: a point without support is left out and logged, and the
learner never sees a message about it.

Dependency rule: `app.learn.*`, the standard library and Pydantic.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

JOURNEY_VERSION = "journey_v1"
ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Id = Annotated[str, StringConstraints(pattern=ID.pattern)]
Layer = Literal["core", "deeper"]
Role = Literal["explanation", "analogy", "example", "assumption"]
# `preparation`: once, before the first question (filing documents, for example)
Phase = Literal["preparation", "training", "use", "both"]
Math = Literal["none", "arithmetic", "formula"]
ExerciseType = Literal[
    "explain", "apply", "scenario", "calculate", "spot_the_error", "read_the_paper"
]
Function = Literal["distance", "dot", "cosine", "shares", "blend"]
View = Literal["table", "bars", "heat", "plane"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------------------------- plan
class Concept(_Strict):
    """An idea the learner needs. `names` are the words a text uses for it, first the label."""

    id: Id
    label: Text
    also: list[Text] = Field(default_factory=list)
    meaning: Text  # one everyday sentence: how later lessons may rely on it
    needs: list[Id] = Field(default_factory=list)
    basics: str | None = None  # the shared lesson that teaches it (`library/<slug>`)

    @property
    def names(self) -> tuple[str, ...]:
        return (self.label, *self.also)


class Component(_Strict):
    """A working part of the method; exactly one Level 2 lesson explains it."""

    id: Id
    label: Text
    concept: Id  # the idea taught with it
    phase: Phase


class RunningExample(_Strict):
    situation: Text
    input: Text
    result: Text
    why_unambiguous: Text


class PlannedLesson(_Strict):
    id: Id
    level: Literal[1, 2, 3]
    title: Text
    outcome: Text
    teaches: list[Id] = Field(min_length=1)
    uses: list[Id] = Field(default_factory=list)
    components: list[Id] = Field(default_factory=list)
    visual: Text | None = None
    numbers: Text | None = None
    math: Math = "none"
    # `p<passage id>`
    passages: list[Annotated[str, StringConstraints(pattern=r"^p[0-9]+$")]] = Field(
        default_factory=list
    )


class JourneyPlan(_Strict):
    topic: Id
    title: Text
    writer: Text
    founding_papers: list[str] = Field(default_factory=list)
    running_example: RunningExample
    concepts: list[Concept] = Field(min_length=1)
    components: list[Component] = Field(default_factory=list)
    lessons: list[PlannedLesson] = Field(min_length=1)

    def lesson(self, lesson_id: str) -> PlannedLesson:
        for lesson in self.lessons:
            if lesson.id == lesson_id:
                return lesson
        raise KeyError(lesson_id)

    def concept(self, concept_id: str) -> Concept:
        return next(c for c in self.concepts if c.id == concept_id)

    def taught_before(self, lesson_id: str) -> list[Concept]:
        """What the learner has met when the lesson begins: the basics, then earlier lessons."""
        out = [c for c in self.concepts if c.basics is not None]
        for lesson in self.lessons:
            if lesson.id == lesson_id:
                break
            out.extend(self.concept(c) for c in lesson.teaches)
        return out

    def not_yet(self, lesson_id: str) -> list[Concept]:
        known = {c.id for c in self.taught_before(lesson_id)} | set(self.lesson(lesson_id).teaches)
        return [c for c in self.concepts if c.id not in known]


# -------------------------------------------------------------------------------- blocks
class _Block(_Strict):
    id: Id
    layer: Layer = "core"


class Prose(_Block):
    kind: Literal["prose"]
    role: Role = "explanation"
    heading: Text | None = None  # where a new step of the lesson begins
    sentences: list[Text] = Field(min_length=1)


class Steps(_Block):
    kind: Literal["steps"]
    sentences: list[Text] = Field(min_length=2)


class Node(_Strict):
    id: Id
    text: Text


class Edge(_Strict):
    source: Id
    target: Id
    text: Text | None = None


class Diagram(_Block):
    kind: Literal["diagram"]
    caption: Text
    nodes: list[Node] = Field(min_length=2, max_length=10)
    edges: list[Edge] = Field(min_length=1)

    @model_validator(mode="after")
    def _joined(self) -> Diagram:
        ids = [n.id for n in self.nodes]
        if len(set(ids)) != len(ids):
            raise ValueError("node ids must be distinct")
        if any(e.source not in ids or e.target not in ids for e in self.edges):
            raise ValueError("an edge must join two nodes of the diagram")
        return self


class Comparison(_Block):
    kind: Literal["comparison"]
    header: list[Text] = Field(min_length=2)
    rows: list[list[Text]] = Field(min_length=1)

    @model_validator(mode="after")
    def _shape(self) -> Comparison:
        if any(len(row) != len(self.header) for row in self.rows):
            raise ValueError("every row has as many cells as the header")
        return self


class Item(_Strict):
    label: Text
    values: list[float] = Field(min_length=1)


class Calculation(_Block):
    """Made-up numbers and a function; `calc.py` computes the result and the view draws it."""

    kind: Literal["calculation"]
    function: Function
    question: Text  # what the numbers answer
    columns: list[Text] = Field(default_factory=list)  # the name of each value
    items: list[Item] = Field(min_length=2, max_length=8)
    query: Item | None = None  # what the items are compared with
    weights: list[float] = Field(default_factory=list)  # `blend` only, one per item
    decimals: int = Field(default=2, ge=0, le=3)
    view: View
    sentences: list[Text] = Field(min_length=1)


# Functions a formula shows by their own name, so a lesson may explain them beside its symbols.
NAMED_FUNCTIONS = frozenset({"exp", "ln", "log"})


class SymbolMeaning(_Strict):
    symbol: Text
    meaning: Text


class Formula(_Block):
    kind: Literal["formula"]
    question: Text
    expression: Text  # the grammar of `app.learn.format3.expressions`
    symbols: list[SymbolMeaning] = Field(min_length=1)
    sentences: list[Text] = Field(min_length=1)


class Part(_Block):
    """One component, said completely: none of the six may be missing."""

    kind: Literal["part"]
    component: Id
    phase: Phase
    receives: Text
    does: Text
    passes_on: Text
    purpose: Text
    without: Text


class Paper(_Block):
    """An exact quote (Research) and NOVARA's own explanation of it (never the authors')."""

    kind: Literal["paper"]
    source: str  # `p<passage id>`
    quote: Text
    says: list[Text] = Field(min_length=1)  # checked against the quote
    plain: list[Text] = Field(min_length=1)
    matters: Text
    connects: Text
    limits: Text | None = None  # only what the passage itself states; checked against it


class Misconception(_Block):
    kind: Literal["misconception"]
    belief: Text
    tempting: Text
    truth: Text


class Exercise(_Block):
    kind: Literal["exercise"]
    type: ExerciseType
    question: Text
    hint: Text
    answer: Text
    why: Text


Block = Annotated[
    Prose
    | Steps
    | Diagram
    | Comparison
    | Calculation
    | Formula
    | Part
    | Paper
    | Misconception
    | Exercise,
    Field(discriminator="kind"),
]


class Term(_Strict):
    concept: Id
    meaning: Text
    block: Id  # the block that teaches it


class JourneyLesson(_Strict):
    id: Id
    title: Text
    writer: Text
    blocks: list[Block] = Field(min_length=3)
    terms: list[Term] = Field(min_length=1)

    @model_validator(mode="after")
    def _ids(self) -> JourneyLesson:
        ids = [b.id for b in self.blocks]
        if len(set(ids)) != len(ids):
            raise ValueError("block ids must be distinct within a lesson")
        if any(t.block not in ids for t in self.terms):
            raise ValueError("a term names a block the lesson does not have")
        return self


def teaching_texts(block: BaseModel) -> Iterator[str]:
    """Every text of a block that NOVARA says in its own voice, in reading order."""
    if isinstance(block, Prose) and block.heading:
        yield block.heading
    if isinstance(block, Prose | Steps):
        yield from block.sentences
    elif isinstance(block, Diagram):
        yield block.caption
        yield from (n.text for n in block.nodes)
        yield from (e.text for e in block.edges if e.text)
    elif isinstance(block, Comparison):
        yield from block.header
        yield from (cell for row in block.rows for cell in row)
    elif isinstance(block, Calculation):
        yield block.question
        yield from block.columns
        yield from (i.label for i in block.items)
        if block.query is not None:
            yield block.query.label
        yield from block.sentences
    elif isinstance(block, Formula):
        yield block.question
        yield from (s.meaning for s in block.symbols)
        yield from block.sentences
    elif isinstance(block, Part):
        yield from (block.receives, block.does, block.passes_on, block.purpose, block.without)
    elif isinstance(block, Paper):
        yield from block.plain
        yield from (block.matters, block.connects)
    elif isinstance(block, Misconception):
        yield from (block.belief, block.tempting, block.truth)
    elif isinstance(block, Exercise):
        yield from (block.question, block.hint, block.answer, block.why)
