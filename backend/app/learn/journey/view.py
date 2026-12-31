"""What a reader is sent: a journey's contents page and its lessons, ready to show.

Everything a client would otherwise have to work out is worked out here, so a page cannot
disagree with the checks: calculated numbers come with the text to show for them, a formula comes
as a small tree of MathML elements (never markup to inject), and a research block names its paper.
Texts are plain text; a client shows them as text.

Dependency rule: `app.learn.*`, the standard library and Pydantic.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Annotated, Literal
from xml.etree import ElementTree

from pydantic import BaseModel, ConfigDict, Field

from app.learn.format3.expressions import (
    Expression,
    Statement,
    Symbol,
    parse_general,
    parse_symbol,
)
from app.learn.format3.mathml import to_mathml
from app.learn.journey.calc import compute
from app.learn.journey.models import (
    NAMED_FUNCTIONS,
    Block,
    Calculation,
    Comparison,
    Diagram,
    Exercise,
    ExerciseType,
    Formula,
    Function,
    JourneyLesson,
    JourneyPlan,
    Layer,
    Misconception,
    Paper,
    Part,
    Phase,
    Prose,
    Role,
    Steps,
    View,
)

NOTICE = (
    "Written by an AI. Quotes are checked word for word against the papers, and calculations are "
    "done by a program. The explanations have not been checked by an independent expert."
)
# For a course a model wrote on request: no one has read it before the learner does.
UNREAD_NOTICE = (
    "Written by an AI and not checked by a person, so an explanation can be wrong. Quotes are "
    "checked word for word against the papers, and calculations are done by a program."
)
HAND_WRITER = "development session"  # `writer` of the courses in `data/curriculum/journeys/`
_NAMESPACE = "{http://www.w3.org/1998/Math/MathML}"

MathTag = Literal[
    "math",
    "mrow",
    "mi",
    "mn",
    "mo",
    "mspace",
    "mfrac",
    "msqrt",
    "msup",
    "msub",
    "munder",
    "munderover",
]


@dataclass(frozen=True)
class SourcePaper:
    """The paper a passage belongs to."""

    paper_id: str
    title: str
    year: int | None


class _View(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ------------------------------------------------------------------------------- blocks
class MathNode(_View):
    """One MathML element: its text (`mi`, `mn`, `mo`) or its children (none: an empty list)."""

    tag: MathTag
    text: str | None = None
    children: list[MathNode]


class MathDTO(_View):
    source: str = Field(description="The expression as text, for a screen reader.")
    tree: MathNode


class _BlockView(_View):
    id: str
    layer: Layer


class JourneyProse(_BlockView):
    kind: Literal["prose"] = "prose"
    role: Role
    heading: str | None
    sentences: list[str]


class JourneySteps(_BlockView):
    kind: Literal["steps"] = "steps"
    sentences: list[str]


class JourneyNode(_View):
    id: str
    text: str


class JourneyEdge(_View):
    source: str
    target: str
    text: str | None


class JourneyDiagram(_BlockView):
    kind: Literal["diagram"] = "diagram"
    caption: str
    nodes: list[JourneyNode]
    edges: list[JourneyEdge]


class JourneyComparison(_BlockView):
    kind: Literal["comparison"] = "comparison"
    header: list[str]
    rows: list[list[str]]


class CalculatedItem(_View):
    """A row of a calculation. Every `shown_…` text is the number as the lesson writes it."""

    label: str
    values: list[float]
    shown_values: list[str]
    result: float | None = Field(description="Null for `blend`, whose result is `total`.")
    shown_result: str | None
    weight: float | None = Field(description="`blend` only.")
    shown_weight: str | None
    shown_products: list[str] = Field(description="`blend` only: each value times the weight.")


class JourneyCalculation(_BlockView):
    kind: Literal["calculation"] = "calculation"
    function: Function
    question: str
    columns: list[str]
    view: View
    items: list[CalculatedItem]
    query: CalculatedItem | None = Field(description="What the items are compared with.")
    total: CalculatedItem | None = Field(description="`blend` only: the products added up.")
    shares: bool = Field(description="`blend` only: whether the weights add up to 1.")
    sentences: list[str]


class JourneySymbol(_View):
    symbol: MathDTO
    meaning: str


class JourneyFormula(_BlockView):
    kind: Literal["formula"] = "formula"
    question: str
    formula: MathDTO
    symbols: list[JourneySymbol]
    sentences: list[str]


class JourneyPart(_BlockView):
    kind: Literal["part"] = "part"
    label: str
    phase: Phase
    receives: str
    does: str
    passes_on: str
    purpose: str
    without: str


class JourneyPaper(_BlockView):
    """An exact quote, and NOVARA's own explanation of it."""

    kind: Literal["paper"] = "paper"
    paper_id: str
    title: str
    year: int | None
    quote: str = Field(description="Exactly as in the stored paper.")
    shown_quote: str = Field(description="The same words without the typesetting codes.")
    says: list[str]
    plain: list[str]
    matters: str
    connects: str
    limits: str | None


class JourneyMisconception(_BlockView):
    kind: Literal["misconception"] = "misconception"
    belief: str
    tempting: str
    truth: str


class JourneyExercise(_BlockView):
    kind: Literal["exercise"] = "exercise"
    type: ExerciseType
    question: str
    hint: str
    answer: str
    why: str


JourneyBlock = Annotated[
    JourneyProse
    | JourneySteps
    | JourneyDiagram
    | JourneyComparison
    | JourneyCalculation
    | JourneyFormula
    | JourneyPart
    | JourneyPaper
    | JourneyMisconception
    | JourneyExercise,
    Field(discriminator="kind"),
]


# ----------------------------------------------------------------------------- documents
class JourneyTerm(_View):
    label: str
    meaning: str


class JourneyLessonRef(_View):
    id: str
    number: int = Field(description="Its place in the journey, from 1.")
    level: Literal[1, 2, 3]
    title: str
    outcome: str


class JourneyExample(_View):
    situation: str
    input: str
    result: str


class JourneySummaryDTO(_View):
    slug: str
    title: str
    lessons: int


class JourneyDTO(_View):
    slug: str
    title: str
    notice: str
    running_example: JourneyExample
    basics: list[JourneyTerm] = Field(description="What a learner should know before lesson 1.")
    lessons: list[JourneyLessonRef]


class JourneyLessonDTO(_View):
    slug: str
    lesson: JourneyLessonRef
    blocks: list[JourneyBlock]
    terms: list[JourneyTerm] = Field(description="The new words of this lesson.")


# ------------------------------------------------------------------------------ builders
def shown_number(value: float, decimals: int) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.{decimals}f}"


def readable(quote: str) -> str:
    """The quote without the paper's typesetting codes for symbols; its words stay as they are."""
    plain = re.sub(r"\$([^$]*)\$", lambda m: re.sub(r"[{}\\]", "", m[1]), quote)
    return re.sub(r" \.$", ".", plain)


def _node(element: ElementTree.Element) -> MathNode:
    # Validation refuses a tag outside `MathTag`, so a client only ever meets those.
    return MathNode.model_validate(
        {
            "tag": element.tag.removeprefix(_NAMESPACE),
            "text": element.text or None,
            "children": [_node(child).model_dump() for child in element],
        }
    )


def math(shown: Statement | Expression, source: str) -> MathDTO:
    # The markup is `to_mathml`'s own output, never text from outside.
    return MathDTO(source=source, tree=_node(ElementTree.fromstring(to_mathml(shown, source))))


def _declared(name: str) -> Symbol:
    return Symbol(name) if name in NAMED_FUNCTIONS else parse_symbol(name)


def _calculation(block: Calculation) -> JourneyCalculation:
    done = compute(block)
    d = block.decimals

    def item(
        label: str,
        values: Iterable[float],
        *,
        result: float | None = None,
        weight: float | None = None,
        products: Iterable[float] = (),
    ) -> CalculatedItem:
        row = list(values)
        return CalculatedItem(
            label=label,
            values=row,
            shown_values=[shown_number(v, d) for v in row],
            result=result,
            shown_result=None if result is None else shown_number(result, d),
            weight=weight,
            shown_weight=None if weight is None else shown_number(weight, d),
            shown_products=[shown_number(p, d) for p in products],
        )

    if block.function == "blend":
        items = [
            item(i.label, i.values, weight=weight, products=parts)
            for i, weight, parts in zip(block.items, block.weights, done.parts, strict=True)
        ]
    else:
        items = [
            item(i.label, i.values, result=result)
            for i, result in zip(block.items, done.results, strict=True)
        ]
    return JourneyCalculation(
        id=block.id,
        layer=block.layer,
        function=block.function,
        question=block.question,
        columns=block.columns,
        view=block.view,
        items=items,
        query=None if block.query is None else item(block.query.label, block.query.values),
        total=item("added up", done.total) if done.total else None,
        shares=bool(block.weights) and abs(sum(block.weights) - 1) < 0.02,
        sentences=block.sentences,
    )


def block_view(block: Block, plan: JourneyPlan, sources: Mapping[str, SourcePaper]) -> JourneyBlock:
    """One block as it is sent; `KeyError` when its paper or its component is unknown."""
    if isinstance(block, Calculation):
        return _calculation(block)
    if isinstance(block, Formula):
        return JourneyFormula(
            id=block.id,
            layer=block.layer,
            question=block.question,
            formula=math(parse_general(block.expression), block.expression),
            symbols=[
                JourneySymbol(symbol=math(_declared(s.symbol), s.symbol), meaning=s.meaning)
                for s in block.symbols
            ],
            sentences=block.sentences,
        )
    if isinstance(block, Paper):
        paper = sources[block.source]
        return JourneyPaper(
            **block.model_dump(exclude={"source"}),
            paper_id=paper.paper_id,
            title=paper.title,
            year=paper.year,
            shown_quote=readable(block.quote),
        )
    if isinstance(block, Part):
        labels = {c.id: c.label for c in plan.components}
        return JourneyPart(**block.model_dump(exclude={"component"}), label=labels[block.component])
    plain: dict[type[BaseModel], type[JourneyBlock]] = {
        Prose: JourneyProse,
        Steps: JourneySteps,
        Diagram: JourneyDiagram,
        Comparison: JourneyComparison,
        Misconception: JourneyMisconception,
        Exercise: JourneyExercise,
    }
    return plain[type(block)].model_validate(block.model_dump())


def notice_of(plan: JourneyPlan) -> str:
    return NOTICE if plan.writer == HAND_WRITER else UNREAD_NOTICE


def journey_view(plan: JourneyPlan, ready: Iterable[str]) -> JourneyDTO:
    """The contents page: the lessons in `ready`, numbered by their place in the plan."""
    shown = set(ready)
    example = plan.running_example
    return JourneyDTO(
        slug=plan.topic,
        title=plan.title,
        notice=notice_of(plan),
        running_example=JourneyExample(
            situation=example.situation, input=example.input, result=example.result
        ),
        basics=[
            JourneyTerm(label=c.label, meaning=c.meaning)
            for c in plan.concepts
            if c.basics is not None
        ],
        lessons=[
            JourneyLessonRef(
                id=x.id, number=number, level=x.level, title=x.title, outcome=x.outcome
            )
            for number, x in enumerate(plan.lessons, 1)
            if x.id in shown
        ],
    )


def lesson_view(
    plan: JourneyPlan,
    lesson: JourneyLesson,
    ref: JourneyLessonRef,
    sources: Mapping[str, SourcePaper],
) -> JourneyLessonDTO:
    return JourneyLessonDTO(
        slug=plan.topic,
        lesson=ref.model_copy(update={"title": lesson.title}),
        blocks=[block_view(b, plan, sources) for b in lesson.blocks],
        terms=[
            JourneyTerm(label=plan.concept(t.concept).label, meaning=t.meaning)
            for t in lesson.terms
        ],
    )
