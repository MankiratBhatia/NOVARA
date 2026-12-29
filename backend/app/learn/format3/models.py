"""Lesson files of course format 3: closed sets and models (`contract_v2` sections 2, 3.4 to 3.6,
4.1, 6.4 to 7.5 and 12).

These models hold what a writer hands in. A model refuses what no reading of the file could use:
an unknown key, a missing or empty field, a value outside its closed set, a wrong type. What the
contract **drops and logs** (a quiz with two options, a row with a field its form does not allow, a
finding with an empty setup) loads here and is the verifier's. Rules between blocks, and with the
outline, are in `files.py`; what the build stores is in `document.py`.

Types are strict: text is never read as a number, nor a number as text. A sentence is a plain
string or a mapping (2.4). Every block gives its `written()` sentences in the order of 2.4, and its
other shown `strings()`.

Dependency rule: `app.learn.*`, the standard library and Pydantic.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Annotated, Any, ClassVar, Final, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from app.learn.blocks import BLOCK_ID, ComputedRule, DiagramType, WidgetId, sentence_problem
from app.learn.format3.compute import FUNCTIONS
from app.learn.format3.expressions import Kind as SymbolKind

CONTRACT_VERSION: Final = "contract_v2"
COURSE_FORMAT: Final = 3

Section = Literal["header", "core", "deeper", "under_the_hood", "research_exploration", "summary"]
Level = Literal["core", "deeper", "under_the_hood"]
Part = Literal["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9"]
Label = Literal[
    "teaching",
    "rule_of_thumb",
    "research",
    "example",
    "computed",
    "metadata",
    "practice",
    "gap",
    "about",
]
ClaimClass = Literal["definition", "explanation", "empirical"]
Relation = Literal["supports", "qualifies", "contradicts", "illustrates", "result_discussed"]
Duty = Literal["D1", "D2", "D3", "D4", "D5", "D6"]
Element = Literal[
    "purpose",
    "plain_steps",
    "worked_example",
    "visual",
    "failure",
    "check",
    "internals",
    "second_example",
    "trade_offs",
    "comparison",
    "diagnosis",
    "formulation",
    "derivation",
    "complexity",
    "full_code",
    "walkthrough",
    "quantitative_results",
]
FindingRole = Literal["result", "ablation", "comparison", "limitation", "question", "method"]
QuestionKind = Literal["recall", "apply", "predict", "diagnose", "derive"]
MetadataField = Literal["published", "cited_by", "licence", "title"]

SECTIONS: Final[tuple[str, ...]] = (
    "header",
    "core",
    "deeper",
    "under_the_hood",
    "research_exploration",
    "summary",
)
LEVELS: Final[tuple[str, ...]] = ("core", "deeper", "under_the_hood")
ELEMENTS: Final[dict[str, tuple[str, ...]]] = {
    "core": ("purpose", "plain_steps", "worked_example", "visual", "failure", "check"),
    "deeper": ("internals", "second_example", "trade_offs", "comparison", "diagnosis"),
    "under_the_hood": (
        "formulation",
        "derivation",
        "complexity",
        "full_code",
        "walkthrough",
        "quantitative_results",
    ),
}
# 2.7: the duty and the elements a file may declare not applicable.
WAIVABLE: Final = frozenset(
    {"D4", "visual", "internals", "trade_offs", "comparison", "diagnosis", *ELEMENTS[LEVELS[2]]}
)
RESEARCH_KINDS: Final = frozenset({"research", "finding", "disagreement"})

ARXIV_ID: Final = re.compile(r"^(?:[0-9]{4}\.[0-9]{4,5}|[a-z][a-zA-Z.-]*/[0-9]{7})$")
RECORD_ID: Final = re.compile(r"^openalex:W[0-9]{1,20}$")

Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
BlockId = Annotated[str, StringConstraints(pattern=BLOCK_ID.pattern)]
PaperId = Annotated[str, StringConstraints(pattern=ARXIV_ID.pattern)]
RecordId = Annotated[str, StringConstraints(pattern=RECORD_ID.pattern)]
# An id or offset a block cites: a wrong one drops the block (v1 `unknown_paper`, `span`), so its
# form is the verifier's.
Cited = Text
PlainText = Annotated[Text, AfterValidator(lambda v: _plain(v))]
Sid = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,20}$")]
ConceptId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]*$")]
LabId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,40}$")]
RowId = Annotated[str, StringConstraints(pattern=r"^r[0-9]{1,6}$")]


def _plain(value: str) -> str:
    if problem := sentence_problem(value):
        raise ValueError(problem)
    return value


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


# ---------------------------------------------------------------------------- sentences
class FileSentence(Strict):
    """A sentence as written. The fields its label does not allow are refused in `files.py`."""

    text: Text
    sid: Sid | None = None
    claim_class: ClaimClass | None = None
    defines: Text | None = None
    synthesis: bool = False
    links: list[BlockId] = Field(default_factory=list)


Sentence = Annotated[
    FileSentence, BeforeValidator(lambda v: {"text": v} if isinstance(v, str) else v)
]
Sentences = Annotated[list[Sentence], Field(min_length=1)]


# ------------------------------------------------------------------- shared small shapes
class SymbolEntry(Strict):
    """A symbol of a block (3.4) or of a notation table (10.2)."""

    symbol: Text
    meaning: Text
    kind: SymbolKind = "scalar"
    units: Text | None = None
    result: SymbolKind = "scalar"
    elements: SymbolKind = "scalar"


class Constant(Strict):
    value: int | float
    meaning: Text


class RecordInput(Strict):
    """A compute record as written. `outputs` and `counters` are the writer's own, never shown."""

    function: Text
    inputs: dict[str, Any]
    precision: int = Field(ge=0, le=12)
    outputs: Any = None
    counters: Any = None

    @model_validator(mode="after")
    def _known(self) -> RecordInput:
        if self.function not in FUNCTIONS:
            raise ValueError(f"unknown compute function {self.function!r}")
        return self


Records = Annotated[list[RecordInput], Field(min_length=1)]


class Link(Strict):
    """`sentence` is a `sid` of the target block, or null for the whole block."""

    block: BlockId
    sentence: Sid | None = None
    relation: Relation


class Quote(Strict):
    passage_id: int | None = None
    abstract: bool = False
    char_start: int
    char_end: int
    quote: Text

    @model_validator(mode="after")
    def _one_source(self) -> Quote:
        if (self.passage_id is None) == (not self.abstract):
            raise ValueError("a quote is from either a passage or the abstract")
        return self


class Source(Strict):
    """What a `metadata` line or an `evolution` entry is about."""

    paper_id: Cited | None = None
    record_id: Cited | None = None

    @model_validator(mode="after")
    def _one(self) -> Source:
        if (self.paper_id is None) == (self.record_id is None):
            raise ValueError("exactly one of `paper_id` and `record_id`")
        return self


# ------------------------------------------------------------------------------- blocks
class FileBlock(Strict):
    """Fields of every block. `PLACES` maps each label a kind allows to its sections (2.3)."""

    PLACES: ClassVar[dict[str, str]] = {}

    id: BlockId
    section: Section
    label: Label
    level: Level | None = None
    part: Part | None = None
    recap: bool = False
    closing: bool = False
    claim_class: ClaimClass | None = None  # the default of a Teaching block's sentences
    mechanisms: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)
    duty: list[Duty] | None = None
    element: list[Element] | None = None

    def written(self) -> list[FileSentence]:
        return list(getattr(self, "sentences", []))

    def strings(self) -> list[str]:
        """The shown strings that are not sentences (2.4), code lines and quotes apart."""
        return []


def _symbol_strings(symbols: list[SymbolEntry], constants: list[Constant]) -> list[str]:
    texts = [t for s in symbols for t in (s.meaning, s.units) if t is not None]
    return texts + [c.meaning for c in constants]


class Prose(FileBlock):
    PLACES = {"teaching": "HLXS", "rule_of_thumb": "HLXS", "about": "HLXS"}
    kind: Literal["prose"]
    sentences: Sentences


class Steps(FileBlock):
    PLACES = {"teaching": "L", "rule_of_thumb": "L"}
    kind: Literal["steps"]
    sentences: Sentences


class CellSource(Strict):
    """Where a cell of an R6 comparison comes from: a block's quote, or a record."""

    block: BlockId | None = None
    quote: int = Field(default=0, ge=0)
    record: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _one(self) -> CellSource:
        if (self.block is None) == (self.record is None):
            raise ValueError("a cell comes from either a block's quote or a record")
        if self.record is not None and "quote" in self.model_fields_set:
            raise ValueError("a record cell has no quote")
        return self


class Cell(Strict):
    text: Text
    source: CellSource


class ComparisonRow(Strict):
    label: Sentence | None = None
    cells: Sentences


class Comparison(FileBlock):
    """The lesson's own comparison (Teaching, Rule of thumb), or part R6's from papers (7.4),
    whose texts are not sentences of 2.4. The header has a cell for the row labels too."""

    PLACES = {"teaching": "L", "rule_of_thumb": "L", "research": "X"}
    kind: Literal["comparison"]
    header: Sentences
    rows: Annotated[list[ComparisonRow] | list[list[Cell]], Field(min_length=1)]
    row_labels: list[Text] | None = None
    records: list[RecordInput] = Field(default_factory=list)
    links: list[Link] = Field(default_factory=list)

    @model_validator(mode="after")
    def _shape(self) -> Comparison:
        from_papers = self.label == "research"
        if from_papers != all(isinstance(row, list) for row in self.rows):
            raise ValueError("only a comparison of part R6 has rows of cells with a source")
        if from_papers != (self.row_labels is not None):
            raise ValueError("`row_labels` belongs to a comparison of part R6, which needs it")
        if not from_papers and (self.records or self.links):
            raise ValueError("`records` and `links` belong to a comparison of part R6")
        if self.row_labels is not None and len(self.row_labels) != len(self.rows):
            raise ValueError("one row label per row")
        labelled = {isinstance(r, list) or r.label is not None for r in self.rows}
        if len(labelled) > 1:
            raise ValueError("every row has a label, or none has")
        for row in self.rows:
            width = len(row) if isinstance(row, list) else len(row.cells)
            if width + (True in labelled) != len(self.header):
                raise ValueError("the header has one cell per column, the row labels' included")
        return self

    def written(self) -> list[FileSentence]:
        if self.label == "research":
            return []
        out = list(self.header)
        for row in self.rows:
            if isinstance(row, ComparisonRow):
                out += [*([row.label] if row.label else []), *row.cells]
        return out

    def strings(self) -> list[str]:
        if self.label != "research":
            return []
        cells = [c.text for row in self.rows if isinstance(row, list) for c in row]
        return [*(h.text for h in self.header), *(self.row_labels or []), *cells]


class Node(Strict):
    id: Text
    text: Sentence


class Edge(Strict):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, validate_by_name=False)

    source: str = Field(alias="from")
    to: str
    text: Sentence | None = None


class Diagram(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["diagram"]
    diagram_type: DiagramType
    nodes: list[Node] = Field(min_length=1)
    edges: list[Edge] = Field(default_factory=list)

    @model_validator(mode="after")
    def _shape(self) -> Diagram:
        ids = [n.id for n in self.nodes]
        if len(set(ids)) != len(ids):
            raise ValueError("diagram node ids must be distinct")
        if any(e.source not in ids or e.to not in ids for e in self.edges):
            raise ValueError("a diagram edge must join two of its nodes")
        return self

    def written(self) -> list[FileSentence]:
        return [n.text for n in self.nodes] + [e.text for e in self.edges if e.text is not None]


class Misconception(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["misconception"]
    belief: Sentence
    correction: Sentence

    def written(self) -> list[FileSentence]:
        return [self.belief, self.correction]


class Implements(Strict):
    """What a function is (4.1): an algorithm of the public index, or `none` with a reason."""

    algorithm: Text | None = None
    variant: Text | None = None
    none: Text | None = None

    @model_validator(mode="after")
    def _one(self) -> Implements:
        if self.none is None:
            if self.algorithm is None or self.variant is None:
                raise ValueError("`algorithm` and `variant`, or `none` with a reason")
        elif self.algorithm is not None or self.variant is not None:
            raise ValueError("`none` stands alone")
        elif len(self.none.split()) < 3:
            raise ValueError("the reason for `none` has at least three words")
        return self


class Code(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["code"]
    lines: list[str] = Field(min_length=1)
    implements: dict[str, Implements] = Field(default_factory=dict)


class Formula(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["formula"]
    expression: Text
    symbols: list[SymbolEntry] = Field(default_factory=list)
    constants: list[Constant] = Field(default_factory=list)
    sentences: Sentences

    def strings(self) -> list[str]:
        return _symbol_strings(self.symbols, self.constants)


class DerivationStep(Strict):
    expression: Text
    justification: Sentence


class FinalForm(Strict):
    block: BlockId | None = None
    expression: Text | None = None

    @model_validator(mode="after")
    def _one(self) -> FinalForm:
        if (self.block is None) == (self.expression is None):
            raise ValueError("exactly one of `block` and `expression`")
        return self


class Derivation(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["derivation"]
    steps: list[DerivationStep] = Field(min_length=2)
    final: FinalForm
    symbols: list[SymbolEntry] = Field(default_factory=list)
    constants: list[Constant] = Field(default_factory=list)
    sentences: list[Sentence] = Field(default_factory=list)

    def written(self) -> list[FileSentence]:
        return [s.justification for s in self.steps] + self.sentences

    def strings(self) -> list[str]:
        return _symbol_strings(self.symbols, self.constants)


class CodeRef(Strict):
    block: Text  # a block id of the lesson, or `<lesson key>#<block id>` of a prerequisite
    function: Text


class Variable(Strict):
    symbol: Text
    meaning: Text
    lower: int = Field(ge=1)
    upper: Text | None = None


class ShowAs(Strict):
    unit: Literal["KB", "MB", "GB", "TB"]
    decimals: int = Field(ge=0, le=12)


class Instance(Strict):
    """`result` and `shown` are the writer's own, never shown (3.6)."""

    values: dict[str, int]
    show_as: ShowAs | None = None
    result: Any = None
    shown: Any = None


class Row(Strict):
    """A complexity row. Which fields its form and case allow is the verifier's rule."""

    id: RowId
    step: Text
    component: Literal["work", "auxiliary_work", "payload", "overhead"]
    unit: (
        Literal[
            "multiply_adds",
            "scalar_comparisons",
            "distance_evaluations",
            "node_visits",
            "scalar_writes",
            "bytes",
            "entries",
        ]
        | None
    ) = None
    shape: Text | None = None
    form: Literal["exact", "asymptotic"] | None = None
    expression: Text | None = None
    case: Literal["all_inputs", "worst", "expected", "amortised"] | None = None
    growing: list[Text] | None = None
    distribution: Text | None = None
    distribution_text: Text | None = None
    sequence: Text | None = None
    length_variable: Text | None = None
    operation_sequence: Text | None = None
    initial_state: Text | None = None
    growth_policy: Text | None = None
    converted_from: RowId | None = None
    factor: Text | None = None
    total_of: list[RowId] | None = None
    justification: Sentence | None = None
    instance: Instance | None = None
    not_applicable: Sentence | None = None

    def strings(self) -> list[str]:
        texts = (
            self.distribution_text,
            self.operation_sequence,
            self.initial_state,
            self.growth_policy,
        )
        return [t for t in texts if t is not None]


class Complexity(FileBlock):
    PLACES = {"teaching": "L"}
    kind: Literal["complexity"]
    algorithm: Text
    variant: Text | None
    code_block: CodeRef | None
    variables: list[Variable] = Field(min_length=1)
    assumptions: list[Sentence]
    constants: list[Constant] = Field(default_factory=list)
    rows: list[Row] = Field(min_length=1)
    sentences: list[Sentence] = Field(default_factory=list)

    @model_validator(mode="after")
    def _rows(self) -> Complexity:
        if len({r.id for r in self.rows}) != len(self.rows):
            raise ValueError("row ids must be distinct")
        return self

    def written(self) -> list[FileSentence]:
        texts = [t for r in self.rows for t in (r.justification, r.not_applicable) if t is not None]
        return [*self.sentences, *self.assumptions, *texts]

    def strings(self) -> list[str]:
        return [
            *(v.meaning for v in self.variables),
            *(c.meaning for c in self.constants),
            *(t for r in self.rows for t in r.strings()),
        ]


class Example(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["example"]
    sentences: Sentences
    records: Records


class Trace(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["trace"]
    sentences: Sentences
    record: RecordInput


class Ref(Strict):
    """A data point: a place in a record of the block (6.5)."""

    record: int = Field(ge=0)
    path: str  # a JSON pointer into {"inputs", "outputs", "states"}


class Point(Strict):
    x: Ref
    y: Ref
    label: Text | None = None


class Series(Strict):
    name: Text
    points: list[Point] = Field(min_length=1)


class Plot(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["plot"]
    sentences: Sentences
    records: Records
    plot_type: Literal["scatter", "line", "bar", "vectors"]
    x_label: Text
    y_label: Text
    series: list[Series] = Field(min_length=1)

    def strings(self) -> list[str]:
        points = [p.label for s in self.series for p in s.points if p.label is not None]
        return [self.x_label, self.y_label, *(s.name for s in self.series), *points]


class Matrix(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["matrix"]
    sentences: Sentences
    records: Records
    values: Ref
    row_labels: list[Text]
    column_labels: list[Text]

    def strings(self) -> list[str]:
        return [*self.row_labels, *self.column_labels]


class Graph(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["graph"]
    sentences: Sentences
    records: Records
    record: int = Field(ge=0)
    layer: int = Field(ge=0)


class Widget(FileBlock):
    PLACES = {"example": "L"}
    kind: Literal["widget"]
    widget: WidgetId
    inputs: dict[str, Any]
    sentences: list[Sentence] = Field(default_factory=list)

    def strings(self) -> list[str]:
        return list(texts_in(self.inputs))


def texts_in(value: Any) -> Iterator[str]:
    """Every text in a value of plain data, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield str(key)
            yield from texts_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from texts_in(item)


class Computed(FileBlock):
    PLACES = {"computed": "L"}
    kind: Literal["computed"]
    rule: ComputedRule
    query: Text
    paper_ids: list[str] | None = None  # the writer's own, never shown
    sentences: list[Sentence] = Field(default_factory=list)

    def strings(self) -> list[str]:
        return [self.query]


class Research(FileBlock):
    PLACES = {"research": "LX"}
    kind: Literal["research"]
    paper_id: Cited
    passage_id: int | None = None
    abstract: bool = False
    char_start: int
    char_end: int
    quote: Text
    short_name: Text | None = None
    sentences: Sentences
    links: list[Link] = Field(default_factory=list)

    @model_validator(mode="after")
    def _one_source(self) -> Research:
        if (self.passage_id is None) == (not self.abstract):
            raise ValueError("a research block quotes either a passage or the abstract")
        return self


class Setup(Strict):
    datasets: list[Text] = Field(default_factory=list)
    metric: Text | None = None
    compared: list[Text] = Field(default_factory=list)


class Finding(FileBlock):
    PLACES = {"research": "LX"}
    kind: Literal["finding"]
    paper_id: Cited
    short_name: Text | None = None
    role: FindingRole
    investigated: Sentence
    setup: Setup
    result: Sentence
    sentences: list[Sentence] = Field(default_factory=list)
    quotes: list[Quote] = Field(min_length=1, max_length=3)
    links: list[Link] = Field(default_factory=list)

    def written(self) -> list[FileSentence]:
        return [self.investigated, self.result, *self.sentences]

    def strings(self) -> list[str]:
        metric = [self.setup.metric] if self.setup.metric else []
        return [*self.setup.datasets, *metric, *self.setup.compared]


class Disagreement(FileBlock):
    PLACES = {"research": "X"}
    kind: Literal["disagreement"]
    findings: list[BlockId]
    sentence: Sentence
    links: list[Link] = Field(default_factory=list)

    def written(self) -> list[FileSentence]:
        return [self.sentence]


class Metadata(FileBlock):
    PLACES = {"metadata": "HX"}
    kind: Literal["metadata"]
    paper_id: Cited | None = None
    record_id: Cited | None = None
    fields: list[MetadataField] = Field(min_length=1)

    @model_validator(mode="after")
    def _source(self) -> Metadata:
        if (self.paper_id is None) == (self.record_id is None):
            raise ValueError("exactly one of `paper_id` and `record_id`")
        if self.record_id is not None and set(self.fields) != {"title"}:
            raise ValueError("a bibliographic record has only its `title` line")
        return self


class Evolution(FileBlock):
    PLACES = {"metadata": "X"}
    kind: Literal["evolution"]
    entries: list[Source] = Field(min_length=2)


class Given(Strict):
    value: int | float
    role: Literal["given", "distractor"]


class Practice(FileBlock):
    """`objective` is the item's one objective; `objectives` may repeat it (2.7)."""

    objective: str | None = None
    records: list[RecordInput] = Field(default_factory=list)
    givens: list[Given] = Field(default_factory=list)


class Check(Practice):
    PLACES = {"practice": "L"}
    kind: Literal["check"]
    question: Sentence
    answer: Sentence
    check_kind: QuestionKind

    def written(self) -> list[FileSentence]:
        return [self.question, self.answer]


class Option(Strict):
    text: Sentence
    correct: bool
    why: Sentence


class Quiz(Practice):
    PLACES = {"practice": "LS"}
    kind: Literal["quiz"]
    question: Sentence
    options: list[Option] = Field(min_length=1)
    multi_select: bool = False
    item_type: QuestionKind

    def written(self) -> list[FileSentence]:
        return [self.question, *(s for o in self.options for s in (o.text, o.why))]


class SolutionStep(Strict):
    sentence: Sentence
    expression: Text | None = None


class Exercise(Practice):
    PLACES = {"practice": "L"}
    kind: Literal["exercise"]
    exercise_type: Literal["problem", "application", "derivation"]
    prompt: Sentences
    hints: list[Sentence] = Field(default_factory=list)
    solution: list[SolutionStep] = Field(min_length=1)
    symbols: list[SymbolEntry] = Field(default_factory=list)
    final: Text | None = None

    def written(self) -> list[FileSentence]:
        return [*self.prompt, *self.hints, *(s.sentence for s in self.solution)]

    def strings(self) -> list[str]:
        return _symbol_strings(self.symbols, [])


class Lab(Practice):
    PLACES = {"practice": "L"}
    kind: Literal["lab"]
    lab_id: LabId
    prompt: Sentences

    def written(self) -> list[FileSentence]:
        return list(self.prompt)


class Gap(FileBlock):
    PLACES = {"gap": "LX"}
    kind: Literal["gap"]
    evidence: bool = False
    missing: Text | None = None

    def strings(self) -> list[str]:
        return [self.missing] if self.missing else []


Block = Annotated[
    Prose
    | Steps
    | Comparison
    | Diagram
    | Misconception
    | Code
    | Formula
    | Derivation
    | Complexity
    | Example
    | Trace
    | Plot
    | Matrix
    | Graph
    | Widget
    | Computed
    | Research
    | Finding
    | Disagreement
    | Metadata
    | Evolution
    | Check
    | Quiz
    | Exercise
    | Lab
    | Gap,
    Field(discriminator="kind"),
]


# ------------------------------------------------------------------------------- lesson
class CreditEntry(Strict):
    """A credit as declared (8.1). One with a written `line` loads, credits nothing
    (`LessonFile.held_credits`) and is removed and logged `writer_credit` by the verifier."""

    name: PlainText
    source: Text
    relation: Literal["names", "follows"] = "names"
    block: BlockId | None = None
    line: Any = None

    @model_validator(mode="after")
    def _shape(self) -> CreditEntry:
        if not (ARXIV_ID.fullmatch(self.source) or RECORD_ID.fullmatch(self.source)):
            raise ValueError("`source` is an arXiv id or `openalex:W<digits>`")
        if (self.relation == "follows") != (self.block is not None):
            raise ValueError("`block` belongs to a `follows` credit, which needs it")
        return self


class NotApplicable(Strict):
    target: Text
    reason: Text

    @model_validator(mode="after")
    def _shape(self) -> NotApplicable:
        if self.target not in WAIVABLE:
            raise ValueError(f"{self.target!r} may not be declared not applicable")
        if len(self.reason.split()) < 3:
            raise ValueError("a not-applicable reason has at least three words")
        return self


class MechanismEntry(Strict):
    credit: Text | None = None
    not_applicable: list[NotApplicable] = Field(default_factory=list)

    @model_validator(mode="after")
    def _once(self) -> MechanismEntry:
        targets = [n.target for n in self.not_applicable]
        if len(set(targets)) != len(targets):
            raise ValueError("a target is declared not applicable twice")
        return self


class LessonFile(Strict):
    key: Text
    title: Text
    writer: Literal["development session"]
    concept_ids: list[ConceptId] = Field(default_factory=list)
    prerequisites: list[Text] = Field(default_factory=list)
    credits: list[CreditEntry] = Field(default_factory=list)
    mechanisms: dict[str, MechanismEntry] = Field(default_factory=dict)
    blocks: list[Block] = Field(min_length=1)

    @property
    def held_credits(self) -> list[CreditEntry]:
        """The credits without a written line, `line: null` included among the written."""
        return [c for c in self.credits if "line" not in c.model_fields_set]

    @model_validator(mode="after")
    def _distinct(self) -> LessonFile:
        for what, values in (
            ("a block id", [b.id for b in self.blocks]),
            ("a prerequisite", self.prerequisites),
            ("a concept id", self.concept_ids),
        ):
            if len(set(values)) != len(values):
                raise ValueError(f"{what} is used twice")
        return self
