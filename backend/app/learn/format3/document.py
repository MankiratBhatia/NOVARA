"""What a format 3 build stores and shows: lesson and course documents (`contract_v2` section 2).

Every block holds one flat list of sentences; its structural fields hold **indices** into that
list, never a second copy of a text (2.4). A field that does not apply is null.

Dependency rule: `app.learn.*`, the standard library and Pydantic.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import ConfigDict, Field

from app.learn.blocks import (
    ComputedRule,
    Coverage,
    DiagramType,
    MetadataRecord,
    NeedsReviewReason,
    OutlinePart,
    SupportRecord,
    SupportState,
    WidgetId,
)
from app.learn.format3.models import (
    ClaimClass,
    Constant,
    Duty,
    Element,
    FinalForm,
    FindingRole,
    Implements,
    Label,
    Level,
    Part,
    QuestionKind,
    Relation,
    Section,
    Strict,
    SymbolEntry,
    Variable,
)

Index = Annotated[int, Field(ge=0)]


# ---------------------------------------------------------------------------- sentences
class ShownCredit(Strict):
    name: str
    source: str
    relation: Literal["names", "follows"]
    shown: bool
    line: str | None  # only where `shown`
    name_checked: bool


class ShownSentence(Strict):
    text: str
    claim_class: ClaimClass | None = None
    defines: str | None = None
    support: Literal["referenced", "standard"] | None = None
    support_checked: bool | None = None
    support_records: list[SupportRecord] | None = None
    synthesis: bool | None = None
    links: list[str] | None = None  # the findings a synthesis sentence rests on
    credits: list[ShownCredit] | None = None


class ShownLink(Strict):
    block: str
    sentence: Index | None
    relation: Relation


class ShownCount(Strict):
    step: str
    unit: str
    shape: str | None
    value: int


class ShownRecord(Strict):
    function: str
    inputs: dict[str, Any]
    precision: int
    outputs: Any
    counters: list[ShownCount]


class ShownQuote(Strict):
    quote: str
    abstract: bool
    passage_id: int | None
    source_id: int | None
    abstract_sha256: str | None
    char_start: int
    char_end: int


# ------------------------------------------------------------------------------- blocks
class ShownBase(Strict):
    id: str
    section: Section
    label: Label
    level: Level | None = None
    part: Part | None = None
    recap: bool = False
    closing: bool = False
    mechanisms: list[str] = Field(default_factory=list)
    objectives: list[str] = Field(default_factory=list)
    duty: list[Duty] | None = None
    element: list[Element] | None = None
    credits: list[ShownCredit] = Field(default_factory=list)  # of the strings (8.2)
    sentences: list[ShownSentence] = Field(default_factory=list)


class ShownText(ShownBase):
    kind: Literal["prose", "steps"]


class ShownRow(Strict):
    label: Index | None
    cells: list[Index]


class ShownSource(Strict):
    block: str | None = None
    quote: Index | None = None
    record: Index | None = None


class ShownCell(Strict):
    text: str
    source: ShownSource


class ShownComparison(ShownBase):
    """The lesson's own comparison. Part R6's is `ShownPaperComparison`."""

    kind: Literal["comparison"] = "comparison"
    header: list[Index]
    rows: list[ShownRow]


class ShownPaperComparison(ShownBase):
    kind: Literal["comparison"] = "comparison"
    header: list[str]
    row_labels: list[str]
    rows: list[list[ShownCell]]
    records: list[ShownRecord]
    links: list[ShownLink]


class ShownNode(Strict):
    id: str
    text: Index


class ShownEdge(Strict):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, validate_by_name=True, serialize_by_alias=True
    )

    source: str = Field(alias="from")
    to: str
    text: Index | None


class ShownDiagram(ShownBase):
    kind: Literal["diagram"] = "diagram"
    diagram_type: DiagramType
    nodes: list[ShownNode]
    edges: list[ShownEdge]


class ShownMisconception(ShownBase):
    kind: Literal["misconception"] = "misconception"
    belief: Index
    correction: Index


class ShownCode(ShownBase):
    kind: Literal["code"] = "code"
    lines: list[str]
    implements: dict[str, Implements]


class ShownFormula(ShownBase):
    kind: Literal["formula"] = "formula"
    expression: str
    symbols: list[SymbolEntry]
    constants: list[Constant]


class ShownDerivationStep(Strict):
    expression: str
    justification: Index


class ShownDerivation(ShownBase):
    kind: Literal["derivation"] = "derivation"
    steps: list[ShownDerivationStep]
    final: FinalForm
    symbols: list[SymbolEntry]
    constants: list[Constant]


class ShownInstance(Strict):
    values: dict[str, int]
    result: int | str  # an integer, or a reduced fraction "p/q"
    show_as: dict[str, Any] | None
    shown: str | None


class ShownComplexityRow(Strict):
    id: str
    step: str
    component: str
    unit: str | None = None
    shape: str | None = None
    form: Literal["exact", "asymptotic"] | None = None
    expression: str | None = None
    case: str | None = None
    growing: list[str] | None = None
    distribution: str | None = None
    distribution_text: str | None = None
    sequence: str | None = None
    length_variable: str | None = None
    operation_sequence: str | None = None
    initial_state: str | None = None
    growth_policy: str | None = None
    converted_from: str | None = None
    factor: str | None = None
    total_of: list[str] | None = None
    justification: Index | None = None
    instance: ShownInstance | None = None
    not_applicable: Index | None = None


class ShownCodeRef(Strict):
    block: str
    function: str


class ShownComplexity(ShownBase):
    kind: Literal["complexity"] = "complexity"
    algorithm: str
    variant: str | None
    code_block: ShownCodeRef | None
    variables: list[Variable]
    assumptions: list[Index]
    constants: list[Constant]
    rows: list[ShownComplexityRow]


class ShownExample(ShownBase):
    kind: Literal["example"] = "example"
    records: list[ShownRecord]


class ShownTrace(ShownBase):
    kind: Literal["trace"] = "trace"
    record: ShownRecord
    states: list[dict[str, Any]]


class ShownRef(Strict):
    record: Index
    path: str
    value: Any  # resolved by code


class ShownPoint(Strict):
    x: ShownRef
    y: ShownRef
    label: str | None


class ShownSeries(Strict):
    name: str
    points: list[ShownPoint]


class ShownPlot(ShownBase):
    kind: Literal["plot"] = "plot"
    records: list[ShownRecord]
    plot_type: Literal["scatter", "line", "bar", "vectors"]
    x_label: str
    y_label: str
    series: list[ShownSeries]


class ShownMatrix(ShownBase):
    kind: Literal["matrix"] = "matrix"
    records: list[ShownRecord]
    values: ShownRef
    row_labels: list[str]
    column_labels: list[str]


class ShownGraph(ShownBase):
    kind: Literal["graph"] = "graph"
    records: list[ShownRecord]
    record: Index
    layer: Index
    nodes: list[dict[str, Any]]  # {id, x, y, visited}: the visit's place, or null
    edges: list[Annotated[tuple[int, int], Field(strict=False)]]


class ShownWidget(ShownBase):
    kind: Literal["widget"] = "widget"
    widget: WidgetId
    inputs: dict[str, Any]


class ShownComputed(ShownBase):
    kind: Literal["computed"] = "computed"
    rule: ComputedRule
    query: str
    paper_ids: list[str]


class ShownResearch(ShownBase, ShownQuote):
    """One quote, its fields on the block as in format 2."""

    kind: Literal["research"] = "research"
    paper_id: str
    short_name: str | None
    links: list[ShownLink]


class ShownSetup(Strict):
    datasets: list[str]
    metric: str | None
    compared: list[str]


class ShownFinding(ShownBase):
    kind: Literal["finding"] = "finding"
    paper_id: str
    short_name: str | None
    role: FindingRole
    investigated: Index
    setup: ShownSetup
    result: Index
    quotes: list[ShownQuote]
    links: list[ShownLink]


class ShownDisagreement(ShownBase):
    kind: Literal["disagreement"] = "disagreement"
    findings: list[str]
    sentence: Index
    links: list[ShownLink]


class ShownMetadata(ShownBase):
    kind: Literal["metadata", "evolution"]
    records: list[MetadataRecord]


class ShownGiven(Strict):
    value: int | float
    role: Literal["given", "distractor"]


class ShownPractice(ShownBase):
    objective: str
    records: list[ShownRecord]
    givens: list[ShownGiven]


class ShownCheck(ShownPractice):
    kind: Literal["check"] = "check"
    question: Index
    answer: Index
    check_kind: QuestionKind


class ShownOption(Strict):
    text: Index
    correct: bool
    why: Index


class ShownQuiz(ShownPractice):
    kind: Literal["quiz"] = "quiz"
    question: Index
    options: list[ShownOption]
    multi_select: bool
    item_type: QuestionKind


class ShownSolutionStep(Strict):
    sentence: Index
    expression: str | None


class ShownExercise(ShownPractice):
    kind: Literal["exercise"] = "exercise"
    exercise_type: Literal["problem", "application", "derivation"]
    prompt: list[Index]
    hints: list[Index]
    solution: list[ShownSolutionStep]
    symbols: list[SymbolEntry]
    final: str | None


class ShownLabFile(Strict):
    path: str  # relative to `data_dir`
    sha256: str


class ShownLab(ShownPractice):
    kind: Literal["lab"] = "lab"
    lab_id: str
    prompt: list[Index]
    starter: ShownLabFile
    solution: ShownLabFile
    tests: ShownLabFile
    command: str


class ShownGap(ShownBase):
    kind: Literal["gap"] = "gap"
    evidence: bool = False
    missing: str | None = None


ShownBlock = (
    ShownText
    | ShownComparison
    | ShownPaperComparison
    | ShownDiagram
    | ShownMisconception
    | ShownCode
    | ShownFormula
    | ShownDerivation
    | ShownComplexity
    | ShownExample
    | ShownTrace
    | ShownPlot
    | ShownMatrix
    | ShownGraph
    | ShownWidget
    | ShownComputed
    | ShownResearch
    | ShownFinding
    | ShownDisagreement
    | ShownMetadata
    | ShownCheck
    | ShownQuiz
    | ShownExercise
    | ShownLab
    | ShownGap
)


# ------------------------------------------------------------------------------- lesson
class Waiver(Strict):
    target: str
    reason: str


class ShownObjective(Strict):
    id: str
    level: Level
    verb: str
    text: str
    mechanisms: list[str]
    taught_by: list[str]
    assessed_by: list[str]


class ShownMechanism(Strict):
    id: str
    name: str
    credit: str | None
    not_applicable: list[Waiver]


class TimeEstimate(Strict):
    reading_minutes: int
    practice_minutes: int


class LessonHeader(Strict):
    objectives: list[ShownObjective]
    mechanisms: list[ShownMechanism]
    credits: list[ShownCredit]
    time_estimate: TimeEstimate


class Footer(Strict):
    papers: int
    quotes: int
    computed_examples: int
    teaching_referenced: int
    teaching_standard: int
    about_unverified: int
    referenced_share: float | None
    review_state: Literal["reviewed", "not_reviewed"]
    rule_of_thumb: int
    findings: int
    credits: int
    record_credits: int
    practice_items: int
    gaps: int


class Missing(Strict):
    """One item of `completeness` (5.8)."""

    rule: Literal[
        "objective_untaught",
        "objective_unassessed",
        "objective_recall_only",
        "closing_missing",
        "duty_missing",
        "element_missing",
        "floor_missing",
        "recall_share",
        "part_missing",
        "recap_missing",
        "deeper_evidence_missing",
        "term_undefined",
    ]
    id: str


class LessonSummary(Strict):
    key: str
    version: int
    title: str
    concept_ids: list[str]
    prerequisites: list[str]
    shared: bool
    writer: str
    written: bool
    needs_review: bool
    needs_review_reasons: list[NeedsReviewReason | Literal["incomplete"]]
    support_state: SupportState
    review: int | None
    split_from: str | None


class LessonDocument(LessonSummary):
    outline_entry_sha256: str
    header: LessonHeader
    blocks: list[ShownBlock]
    footer: Footer
    completeness: list[Missing]


# ------------------------------------------------------------------------------- course
class ShownTerm(Strict):
    term: str
    variants: list[str]
    home: str
    block: str | None
    sentence: Index | None


class ShownBibliographicRecord(Strict):
    """Everything of 8.4 but the abstract, which is never shown."""

    record_id: str
    source: str
    work_id: str
    title: str
    authors: list[str]
    year: int
    venue: str | None
    fetched_on: Annotated[date, Field(strict=False)]
    record_sha256: str


class OutlineHashes(Strict):
    library: str
    course: str


class CourseDocument(Strict):
    topic: str
    format: Literal[3] = 3
    contract_version: str
    verifier_version: str
    compute_version: str
    lexicons_sha256: str
    outline: list[OutlinePart]
    outline_sha256: OutlineHashes
    lessons: dict[str, LessonSummary]
    glossary: list[ShownTerm]
    notation: list[SymbolEntry]
    records: list[ShownBibliographicRecord]
    coverage: Coverage
    version_hash: str | None = None
