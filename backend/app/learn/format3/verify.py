"""Every code check on one lesson, in the fixed order of `contract_v2` section 5.11 (`verify_v5`).

A lesson completes every step before the next begins; the caller goes through library lessons
first, then topic lessons in outline order, and hands each one what the earlier ones ended with
(`Scope.functions`, the course's quote counts).

1. `check_text`: form, credits, research, then the text rules (steps 1 to 4);
2. `apply_checks`: the support check's verdicts, or None for no checker (step 5);
3. `settle`: the quote caps, then what rests on something else, in rounds until nothing drops
   (steps 6 and 7).

Each step only drops, removes a link, relabels, or replaces a writer's own figure by the computed
one, and logs it. Nothing is ever moved: format 2's move to a Research block is retired. Which
blocks fall whole when a part is lost is 5.10 (`WHOLE`). Assembly (addresses, the credits shown,
footer, completeness) is step 8, in its own module.

Readings the contract leaves open are in section 5.3 of `docs/PHASE_8_LEARNING_V2_4A_PLAN.md`.

Dependency rule: `app.learn.*`, the standard library and Pydantic.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any, Final, cast

from app.learn import spans
from app.learn.blocks import (
    MetadataRecord,
    SupportRecord,
    TeachingSupport,
    code_line_problem,
    passage_text_problem,
    sentence_problem,
)
from app.learn.format3 import complexity, lexicon, practice, records, symbolic
from app.learn.format3.code import CodeError, CodeNames, open_names, read_code
from app.learn.format3.complexity import Checked
from app.learn.format3.compute import Run, round_outputs
from app.learn.format3.credits import (
    CreditSource,
    Resolved,
    find_names,
    metadata_line,
    paper_reference,
    record_reference,
    resolve,
    uncredited,
)
from app.learn.format3.log import LogEntry, Outcome, Rule
from app.learn.format3.models import (
    Block,
    Cell,
    Code,
    Comparison,
    Complexity,
    Computed,
    Derivation,
    Diagram,
    Disagreement,
    Evolution,
    Example,
    FileBlock,
    FileSentence,
    Finding,
    Formula,
    Gap,
    Graph,
    LessonFile,
    Link,
    Matrix,
    Metadata,
    Misconception,
    Plot,
    Practice,
    Quote,
    RecordInput,
    Research,
    Row,
    Source,
    Steps,
    SymbolEntry,
    Trace,
    Widget,
)
from app.learn.format3.records import Pool
from app.learn.retrieve import Candidate
from app.learn.verify import (
    COURSE_QUOTE_CAP,
    LESSON_QUOTE_CAP,
    MIN_TITLE_WORDS,
    Address,
    CheckOutcome,
    Detector,
    NameLists,
    PaperRanking,
    PassageFacts,
    Retrieval,
    SentenceCheck,
    VerifyScope,
    _fix_caption,
    _fmt,
    _metadata_sentence,
    _pair,
    _quote_problem,
    _whole_word_in,
    build_name_lists,
    claim_problem,
    copies_wording,
)

VERIFY_VERSION: Final = "verify_v5"
TOP: Final = 5
GAP_PART: Final = "No stored source supports this part, so the lesson does not state it."
GAP_POINT: Final = "No stored source supports this point, so the lesson does not state it."

# 5.10: false or unusable with a part missing. A finding falls with some of its parts only.
WHOLE: Final = frozenset(
    {
        "steps",
        "comparison",
        "diagram",
        "misconception",
        "code",
        "formula",
        "derivation",
        "disagreement",
        "check",
        "quiz",
        "exercise",
        "lab",
    }
)
SYMBOLIC: Final = frozenset({"formula", "derivation", "complexity"})
LINK_TARGETS: Final = frozenset({"teaching", "rule_of_thumb", "example", "computed"})  # 7.1
_CAPTIONED = (Example, Trace, Plot, Matrix, Graph)
_NO_NAMES = Detector(NameLists((), (), (), (), ()))
_STANDARD = TeachingSupport(support="standard", support_checked=False)


# ------------------------------------------------------------------------------- inputs
@dataclass(frozen=True)
class RecordFacts:
    """A stored bibliographic record on the reviewed list, with that entry's names."""

    record_id: str
    work_id: str
    title: str
    authors: tuple[str, ...]
    year: int
    venue: str | None = None
    abstract: str | None = None  # checks a name only; never shown
    names: frozenset[str] = frozenset()
    fetched_on: date | None = None


@dataclass(frozen=True)
class Scope:
    """What a lesson is verified against. A library lesson sees only the library (5.11)."""

    base: VerifyScope
    records: Mapping[str, RecordFacts] = field(default_factory=dict)
    notation: tuple[SymbolEntry, ...] = ()  # the library's; for a topic lesson the course's too
    # Of each lesson in the prerequisite closure: its shown code blocks' top-level functions.
    functions: Mapping[str, Mapping[str, frozenset[str]]] = field(default_factory=dict)


def credit_sources(scope: Scope) -> dict[str, CreditSource]:
    """Every stored paper and reviewed record, as a credit reads them. A paper with no date is
    left out, since no line could state its year."""
    texts: dict[str, list[str]] = {}
    for passage in scope.base.passages.values():
        texts.setdefault(passage.paper_id, []).append(passage.text)
    found: dict[str, CreditSource] = {}
    for paper_id, paper in scope.base.papers.items():
        dates = scope.base.metadata.get(paper_id)
        if dates is None or dates.published_on is None:
            continue
        abstract = [paper.abstract] if paper.abstract else []
        found[paper_id] = CreditSource(
            title=paper.title,
            authors=paper.authors,
            texts=(*abstract, *texts.get(paper_id, ())),
            reference=paper_reference(paper_id, paper.authors, dates.published_on.year),
        )
    for record_id, record in scope.records.items():
        found[record_id] = CreditSource(
            title=record.title,
            authors=record.authors,
            texts=(record.abstract,) if record.abstract else (),
            names=record.names,
            reference=record_reference(record.work_id, record.authors, record.year, record.venue),
        )
    return found


def lesson_detector(lesson: LessonFile, scope: Scope) -> tuple[Detector, frozenset[str]]:
    """The names 5.1 looks for, and the lesson's course papers, read from the file as written."""
    research = [b for b in lesson.blocks if isinstance(b, Research | Finding)]
    credited = {c.source for c in lesson.held_credits}
    papers = {b.paper_id for b in research} | credited
    shorts = {b.short_name for b in research if b.short_name}
    if scope.base.scope == "topic":
        papers |= scope.base.course_paper_ids
        shorts |= scope.base.short_names
    known = frozenset(p for p in papers if p in scope.base.papers)
    lists = build_name_lists(scope.base, known, shorts)
    own = [scope.records[r] for r in sorted(credited) if r in scope.records]
    titles = {r.title for r in own if len(r.title.split()) >= MIN_TITLE_WORDS}
    lists = replace(
        lists,
        authors=tuple(sorted({*lists.authors, *(a for r in own for a in r.authors)})),
        titles=tuple(sorted({*lists.titles, *titles})),
    )
    return Detector(lists), known


# ------------------------------------------------------------------------ working state
@dataclass
class Unit:
    """One sentence of a block. `position` is its place in the file."""

    sentence: FileSentence
    position: int
    text: str  # as shown: a writer's own figure may be replaced
    row: str | None = None  # the complexity row it belongs to
    alive: bool = True
    support: TeachingSupport | None = None
    reference: list[Candidate] = field(default_factory=list)


@dataclass
class Work:
    """A block being verified, and what code computed for it."""

    block: Any  # one of `models.Block`
    units: list[Unit]
    alive: bool = True
    links: list[Link] = field(default_factory=list)
    runs: list[Run] = field(default_factory=list)
    rows: dict[str, Row] = field(default_factory=dict)  # a complexity block's rows still shown
    checked: Checked = field(default_factory=Checked)
    names: CodeNames | None = None  # of a code block
    paper_ids: list[str] = field(default_factory=list)  # a computed block's ranking
    metadata: list[MetadataRecord] = field(default_factory=list)
    short_name: str | None = None  # where the paper has it

    @property
    def kind(self) -> str:
        return str(self.block.kind)

    def kept(self) -> list[Unit]:
        return [u for u in self.units if u.alive] if self.alive else []


@dataclass
class VerifiedLesson:
    lesson: LessonFile
    scope: Scope
    work: list[Work]
    credits: list[Resolved]  # every credit with no written line; `rule` is why one failed
    sources: dict[str, CreditSource]
    detector: Detector
    course_paper_ids: frozenset[str]
    log: list[LogEntry] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.by_id: dict[str, Work] = {w.block.id: w for w in self.work}

    # --- for the support check (`app.learn.checker.CheckableLesson`) ---
    @property
    def draft(self) -> LessonFile:
        return self.lesson

    def teaching_items(self) -> list[tuple[Address, str, list[Candidate]]]:
        """Each Teaching sentence the checker may judge: (block id, position), text, passages."""
        return [
            ((w.block.id, u.position), u.text, list(u.reference))
            for w in self.work
            for u in w.kept()
            if _is_checked(w, u)
        ]

    def research_items(self) -> list[tuple[Address, str, str]]:
        """Each Research claim, with the quotes of its block."""
        return [
            ((w.block.id, u.position), u.text, "\n".join(q.quote for q in quotes_of(w.block)))
            for w in self.work
            if isinstance(w.block, Research | Finding)
            for u in w.kept()
        ]

    # --- what later lessons need ---
    def functions(self) -> dict[str, frozenset[str]]:
        """The top-level functions of each shown code block."""
        return {
            w.block.id: frozenset(w.names.top_level)
            for w in self.work
            if w.alive and w.names is not None
        }

    def quote_counts(self) -> Counter[str]:
        """Shown full-text quotes per paper (7.7)."""
        counts: Counter[str] = Counter()
        for w in self.work:
            counts.update(_full_text_papers(w))
            for u in w.kept():
                counts.update(paper for _, paper in self.reference_quotes(u))
        return counts

    def reference_quotes(self, unit: Unit) -> list[tuple[SupportRecord, str]]:
        passages = self.scope.base.passages
        return [
            (r, passages[r.passage_id].paper_id)
            for r in (unit.support.support_records if unit.support else ())
            if r.reference_quote is not None and r.passage_id in passages
        ]

    # --- dropping ---
    def entry(
        self, block_id: str, original: str, rule: Rule, outcome: Outcome = "dropped", **more: Any
    ) -> None:
        self.log.append(
            LogEntry(
                lesson_key=self.lesson.key,
                block_id=block_id,
                original=original,
                rule=rule,
                outcome=outcome,
                **more,
            )
        )

    def drop(self, work: Work, unit: Unit, rule: Rule, **more: Any) -> None:
        """Drop a sentence, and with it what 5.10 says cannot stand without it."""
        if not work.alive or not unit.alive:
            return
        unit.alive = False
        self.entry(work.block.id, unit.text, rule, position=unit.position, **more)
        core = isinstance(work.block, Finding) and unit.position < 2  # investigated, result
        if work.kind in WHOLE or core:
            self._drop_rest(work, "block_incomplete")
        elif unit.row in work.rows and work.rows[unit.row].not_applicable is not None:
            self._drop_row_only(work, unit.row)
        if not any(u.alive for u in work.units):
            work.alive = False

    def drop_block(self, work: Work, rule: Rule, original: str | None = None) -> None:
        """Drop a whole block. `original` is the part that failed, when it is no sentence; the
        sentences are then `block_incomplete` in a kind of 5.10, else carry the rule (v1 C9)."""
        if not work.alive:
            return
        before = len(self.log)
        if original is not None:
            self.entry(work.block.id, original, rule)
        falls = original is not None and (work.kind in WHOLE or isinstance(work.block, Finding))
        self._drop_rest(work, "block_incomplete" if falls else rule)
        if len(self.log) == before:  # a block with no sentence still leaves a trace
            self.entry(work.block.id, work.block.id, rule)

    def drop_item(self, work: Work, rule: Rule, text: str) -> None:
        """Drop a practice item for `text`: one of its sentences, another text, or, when empty,
        the item as a whole."""
        unit = next((u for u in work.kept() if u.text == text), None)
        if unit is not None:
            self.drop(work, unit, rule)
        else:
            self.drop_block(work, rule, text or None)

    def drop_string(self, work: Work, string: _String, rule: Rule) -> None:
        if string.row is not None:
            self.drop_row(work, string.row, rule, string.text)
        else:
            self.drop_block(work, rule, string.text)

    def drop_row(self, work: Work, row_id: str, rule: Rule, original: str | None = None) -> None:
        if not work.alive or row_id not in work.rows:
            return
        written = work.rows[row_id].model_dump(mode="json", exclude_unset=True)
        text = json.dumps(written, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        self.entry(work.block.id, text if original is None else original, rule)
        self._drop_row_only(work, row_id)

    def _drop_row_only(self, work: Work, row_id: str) -> None:
        del work.rows[row_id]
        for unit in work.units:
            if unit.row == row_id and unit.alive:
                unit.alive = False
                self.entry(work.block.id, unit.text, "block_incomplete", position=unit.position)
        if not work.rows:
            self._drop_rest(work, "block_incomplete")
        elif work.units and not any(u.alive for u in work.units):
            work.alive = False

    def _drop_rest(self, work: Work, rule: Rule) -> None:
        for unit in work.units:
            if unit.alive:
                unit.alive = False
                self.entry(work.block.id, unit.text, rule, position=unit.position)
        work.alive = False


def _is_checked(work: Work, unit: Unit) -> bool:
    """Teaching sentences the support check judges (5.9)."""
    belief = isinstance(work.block, Misconception) and unit.position == 0
    return work.block.label == "teaching" and not belief and not unit.sentence.synthesis


def quotes_of(block: FileBlock) -> list[Quote]:
    if isinstance(block, Finding):
        return list(block.quotes)
    if isinstance(block, Research):
        return [
            Quote(
                passage_id=block.passage_id,
                abstract=block.abstract,
                char_start=block.char_start,
                char_end=block.char_end,
                quote=block.quote,
            )
        ]
    return []


def _full_text_papers(work: Work) -> list[str]:
    if not work.alive:
        return []
    return [work.block.paper_id for q in quotes_of(work.block) if not q.abstract]


def is_synthesis(work: Work, unit: Unit) -> bool:
    return unit.sentence.synthesis or isinstance(work.block, Disagreement)


# -------------------------------------------------------------------------- steps 1 to 4
def check_text(
    lesson: LessonFile, scope: Scope, retrieval: Retrieval, *, ranker: PaperRanking | None = None
) -> VerifiedLesson:
    """Steps 1 to 4. `ranker` ranks the papers of `computed` blocks; without one they drop."""
    detector, papers = lesson_detector(lesson, scope)
    sources = credit_sources(scope)
    verified = VerifiedLesson(
        lesson=lesson,
        scope=scope,
        work=[_start(block) for block in lesson.blocks],
        credits=[resolve(entry, sources) for entry in lesson.held_credits],
        sources=sources,
        detector=detector,
        course_paper_ids=papers,
    )
    text = _Text(verified, retrieval, ranker)
    for entry in lesson.credits:
        if "line" in entry.model_fields_set:
            verified.entry("", entry.name, "writer_credit")
    for credit in verified.credits:
        if credit.rule is not None:
            verified.entry("", credit.entry.name, credit.rule)
    for step in (text.form, text.failed_credits, text.research, text.rules):
        for work in verified.work:
            if work.alive:
                step(work)
    return verified


def _start(block: Block) -> Work:
    units = [Unit(sentence=s, position=i, text=s.text) for i, s in enumerate(block.written())]
    work = Work(block=block, units=units, links=list(getattr(block, "links", [])))
    if isinstance(block, Complexity):
        work.rows = {row.id: row for row in block.rows}
        at = len(block.sentences) + len(block.assumptions)
        for row in block.rows:
            for written in (row.justification, row.not_applicable):
                if written is not None:
                    units[at].row = row.id
                    at += 1
    return work


@dataclass(frozen=True)
class _String:
    """A shown text that is no sentence. `row`: a complexity row's own, which falls alone.
    `code`: a code line, held to items 1, 2 and 6 to 9 of 5.1 only."""

    text: str
    row: str | None = None
    code: bool = False


def strings_of(work: Work) -> list[_String]:
    """The strings of 2.4 held to the text rules: not `setup` values (7.2), nor a Gap's
    `missing`, which was checked when the file loaded."""
    block = work.block
    if isinstance(block, Finding | Gap):
        return []
    if isinstance(block, Code):
        reasons = [i.none for i in block.implements.values() if i.none is not None]
        return [*(_String(t, code=True) for t in block.lines), *(_String(t) for t in reasons)]
    if isinstance(block, Complexity):
        own = [v.meaning for v in block.variables] + [c.meaning for c in block.constants]
        rows = [_String(t, r.id) for r in work.rows.values() for t in r.strings()]
        return [*(_String(t) for t in own), *rows]
    if isinstance(block, Comparison) and block.label == "research":
        cells = [c.text for c in cells_of(block) if c.source.record is not None]
        return [_String(t) for t in (*_header(block), *cells)]
    return [_String(t) for t in block.strings()]


def cells_of(block: Comparison) -> list[Cell]:
    return [c for row in block.rows if isinstance(row, list) for c in row]


def _header(block: Comparison) -> list[str]:
    return [*(h.text for h in block.header), *(block.row_labels or [])]


class _Text:
    def __init__(
        self, lesson: VerifiedLesson, retrieval: Retrieval, ranker: PaperRanking | None
    ) -> None:
        self.lesson = lesson
        self.retrieval = retrieval
        self.ranker = ranker
        self.valid = {c.entry.name for c in lesson.credits if c.rule is None}
        self.failed = {
            c.entry.name: c.rule
            for c in lesson.credits
            if c.rule is not None and c.entry.name not in self.valid
        }

    # --- step 1: form ------------------------------------------------------------------
    def form(self, work: Work) -> None:
        block = work.block
        if isinstance(block, Metadata | Evolution):
            self._generated(work)
            return
        if isinstance(block, Gap):
            first = GAP_POINT if block.part is None else GAP_PART
            texts = [first, *([f"Missing: {block.missing}"] if block.missing else [])]
            work.units = [_made(text, i) for i, text in enumerate(texts)]
            return
        if isinstance(block, Code):
            self._code(work)
            return
        for string in [*strings_of(work), *(_String(t) for t in _other_texts(work))]:
            if work.alive and sentence_problem(string.text):
                self.lesson.drop_string(work, string, "plain_text")
        for unit in list(work.units):
            if work.alive and unit.alive and sentence_problem(unit.text):
                self.lesson.drop(work, unit, "plain_text")
        if not work.alive:
            return
        if isinstance(block, Steps | Derivation):
            count = len(block.steps) if isinstance(block, Derivation) else len(work.units)
            for unit in work.units[:count]:
                if work.alive and not practice.one_sentence(unit.text):
                    self.lesson.drop(work, unit, "plain_text")
        if isinstance(block, Formula):
            self._expressions(work, [block.expression], block.symbols)
        elif isinstance(block, Derivation):
            self._derivation(work, block)
        elif isinstance(block, Complexity):
            self._complexity(work, block)
        elif isinstance(block, _CAPTIONED):
            self._captioned(work)
        elif isinstance(block, Practice):
            self._practice(work, block)
        elif isinstance(block, Comparison) and self._records(work, block.records):
            self._written_figures(work, block.records)
        elif isinstance(block, Widget):
            pool = Pool(records.input_numbers(block.inputs), ())
            self._caption_numbers(work, pool.has)
        elif isinstance(block, Computed):
            self._computed(work, block)

    def _expressions(
        self,
        work: Work,
        expressions: Sequence[str],
        own: Sequence[SymbolEntry],
        final: tuple[str, Sequence[SymbolEntry]] | None = None,
    ) -> None:
        if not work.alive:
            return
        notation = self.lesson.scope.notation
        problem = symbolic.expressions_problem(expressions, own, notation, final=final)
        if problem is not None:
            self.lesson.drop_block(work, *problem)

    def _derivation(self, work: Work, block: Derivation) -> None:
        if block.final.expression is not None:
            final = (block.final.expression, block.symbols)
        else:
            target = self.lesson.by_id[block.final.block or ""].block
            if not isinstance(target, Formula):
                self.lesson.drop_block(work, "final_form", target.id)
                return
            final = (target.expression, target.symbols)
        self._expressions(work, [s.expression for s in block.steps], block.symbols, final)

    def _code(self, work: Work) -> None:
        block = work.block
        for line in block.lines:
            if work.alive and code_line_problem(line):
                self.lesson.drop_block(work, "plain_text", line)
        for name, declared in block.implements.items():
            for text in (name, declared.none):
                if work.alive and text is not None and sentence_problem(text):
                    self.lesson.drop_block(work, "plain_text", text)
        if not work.alive:
            return
        try:
            work.names = read_code(block.lines)
        except CodeError:
            self.lesson.drop_block(work, "code_invalid", "\n".join(block.lines))
            return
        for name, declared in block.implements.items():
            ids = (declared.algorithm, declared.variant)
            well_formed = declared.none is not None or all(
                complexity.ALGORITHM.match(i or "") or complexity.LOCAL.match(i or "") for i in ids
            )
            if name not in work.names.top_level or not well_formed:
                self.lesson.drop_block(work, "code_invalid", name)
                return

    def _complexity(self, work: Work, block: Complexity) -> None:
        if complexity.block_problem(block) is not None:
            self.lesson.drop_block(work, "complexity_invalid")
            return
        work.checked = complexity.check(block)
        for row in block.rows:
            if row.id in work.checked.invalid:
                self.lesson.drop_row(work, row.id, "complexity_invalid")
            elif row.instance is not None and row.id in work.rows:
                made = work.checked.instances[row.id]
                for written, computed in (
                    (row.instance.result, made.result),
                    (row.instance.shown, made.shown),
                ):
                    if written is not None and written != computed:
                        self.lesson.entry(block.id, str(written), "computed_value", "replaced")

    def _records(self, work: Work, written: Sequence[RecordInput]) -> bool:
        """Compute a block's records; False when the block was dropped."""
        for record in written:
            for text in records.texts_of(record.inputs, keys=True):
                if sentence_problem(text):
                    self.lesson.drop_block(work, "plain_text", text)
                    return False
        runs = records.compute(written)
        if runs is None:
            self.lesson.drop_block(work, "record_invalid")
            return False
        work.runs = runs
        return True

    def _captioned(self, work: Work) -> None:
        block = work.block
        traced = isinstance(block, Trace)
        written = records_of(block)
        if not self._records(work, written):
            return
        if traced and work.runs[0].states is None:
            self.lesson.drop_block(work, "record_invalid")
            return
        if records.visual_problem(block, work.runs) is not None:
            self.lesson.drop_block(work, "record_invalid")
            return
        wrong = self._written_figures(work, written)
        pools = pools_of(work)
        inputs = {n for p in pools for n in p.inputs}
        computed = [n for p in pools for n in p.computed]
        for unit in work.units:
            if any(symbolic.number(t) is None for t in spans.number_tokens(unit.text)):
                self.lesson.drop(work, unit, "uncomputed_number")
                continue
            fixed, known = _fix_caption(unit.text, inputs, computed, wrong)
            if not known:
                self.lesson.drop(work, unit, "uncomputed_number")
            elif sentence_problem(fixed):  # the computed figure put a sign at its start
                self.lesson.drop(work, unit, "plain_text")
            elif fixed != unit.text:
                at = unit.position
                self.lesson.entry(block.id, unit.text, "computed_value", "replaced", position=at)
                unit.text = fixed

    def _written_figures(self, work: Work, written: Sequence[RecordInput]) -> dict[float, str]:
        """Log each figure of the writer's that differs from the computed one: the writer's
        value -> the computed text."""
        wrong: dict[float, str] = {}
        block_id = work.block.id
        for record, result in zip(written, work.runs, strict=True):
            if record.counters is not None and record.counters != counters_of(result):
                self.lesson.entry(block_id, _compact(record.counters), "computed_value", "replaced")
            if record.outputs is None:
                continue
            rounded = round_outputs(result.outputs, record.precision)
            pairs, unmatched = _pair(record.outputs, result.outputs, rounded)
            near = 0.5 * 10.0**-record.precision + 1e-12
            for value, exact, shown in pairs:
                if not math.isclose(value, shown, rel_tol=0.0, abs_tol=near):
                    self.lesson.entry(block_id, _fmt(value), "computed_value", "replaced")
                    whole = float(exact).is_integer() and shown == exact
                    wrong[value] = _fmt(shown, record.precision, integral=whole)
            for part in unmatched:
                self.lesson.entry(block_id, _compact(part), "computed_value", "replaced")
        return wrong

    def _caption_numbers(self, work: Work, known: Callable[[str], bool]) -> None:
        for unit in work.units:
            if unit.alive and not all(known(t) for t in spans.number_tokens(unit.text)):
                self.lesson.drop(work, unit, "uncomputed_number")

    def _practice(self, work: Work, block: Practice) -> None:
        if not self._records(work, block.records):
            return
        self._written_figures(work, block.records)
        problem = practice.form_problem(block, self.lesson.scope.notation)
        problem = problem or practice.number_problem(block, pools_of(work))
        if problem is not None:
            self.lesson.drop_item(work, *problem)

    def _computed(self, work: Work, block: Computed) -> None:
        if spans.number_tokens(block.query):
            self.lesson.drop_block(work, "uncomputed_number", block.query)
            return
        papers = self.lesson.course_paper_ids
        ranked = self.ranker(block.rule, block.query, papers) if self.ranker else []
        if not ranked:
            self.lesson.drop_block(work, "uncomputed_number", block.query)
            return
        if block.paper_ids is not None and block.paper_ids != ranked:
            self.lesson.entry(block.id, _compact(block.paper_ids), "computed_value", "replaced")
        work.paper_ids = ranked
        self._caption_numbers(work, lambda token: False)

    def _generated(self, work: Work) -> None:
        """Metadata lines and dated lines (7.5), from stored records only."""
        block = work.block
        lines: list[tuple[str, MetadataRecord]] = []
        if isinstance(block, Metadata):
            if not self._is_stored(block.paper_id, block.record_id):
                self.lesson.drop_block(work, "unknown_paper", block.paper_id or block.record_id)
                return
            meta = self.lesson.scope.base.metadata.get(block.paper_id or "")
            for name in block.fields:
                if name == "title":
                    dated = self._dated(block.paper_id, block.record_id)
                    made = (dated[1], dated[2]) if dated else None
                else:
                    made = _metadata_sentence(name, meta) if meta else None
                if made is not None and sentence_problem(made[0]):
                    self.lesson.entry(block.id, made[0], "plain_text")
                elif made is not None:
                    lines.append(made)
        else:
            entries: list[tuple[str, str, MetadataRecord]] = []
            for entry in block.entries:
                made_of = {e[2].record_key for e in entries}
                named = entry.paper_id or entry.record_id or ""
                if named in made_of:  # one line per work
                    self.lesson.entry(block.id, named, "block_incomplete")
                else:
                    entries += self._evolution_entry(work, entry)
            entries.sort(key=lambda e: (e[0], e[2].record_key))
            lines = [(f"{day[:4]}: {line}", record) for day, line, record in entries]
        work.units = [_made(text, i) for i, (text, _) in enumerate(lines)]
        work.metadata = [record for _, record in lines]
        needed = 2 if isinstance(block, Evolution) else 1  # one line shows no evolution
        if len(lines) < needed:
            self.lesson.drop_block(work, "block_incomplete")

    def _evolution_entry(self, work: Work, entry: Source) -> list[tuple[str, str, MetadataRecord]]:
        dated = self._dated(entry.paper_id, entry.record_id)
        if dated is not None and not sentence_problem(dated[1]):
            return [dated]
        rule: Rule = "unknown_paper" if dated is None else "plain_text"
        self.lesson.entry(work.block.id, entry.paper_id or entry.record_id or "", rule)
        return []

    def _is_stored(self, paper_id: str | None, record_id: str | None) -> bool:
        """Whether the id is stored as what the file calls it: a paper, or a record."""
        scope = self.lesson.scope
        return paper_id in scope.base.papers if paper_id is not None else record_id in scope.records

    def _dated(
        self, paper_id: str | None, record_id: str | None
    ) -> tuple[str, str, MetadataRecord] | None:
        """(date, title line, stored record) of a paper or a bibliographic record."""
        if not self._is_stored(paper_id, record_id):
            return None
        source = self.lesson.sources.get(paper_id or record_id or "")
        if source is None:
            return None
        if paper_id is not None:
            meta = self.lesson.scope.base.metadata[paper_id]
            assert meta.published_on is not None  # `credit_sources` leaves the others out
            day = meta.published_on.isoformat()
            kept = MetadataRecord(
                source="arxiv",
                record_key=paper_id,
                field="published_at",
                value=day[:4],
                fetched_on=meta.arxiv_fetched_on,
            )
        else:
            facts = self.lesson.scope.records[record_id or ""]
            day = f"{facts.year:04d}-01-01"
            kept = MetadataRecord(
                source="openalex",
                record_key=facts.record_id,
                field="year",
                value=str(facts.year),
                fetched_on=facts.fetched_on,
            )
        return day, metadata_line(source), kept

    # --- step 2: credits ---------------------------------------------------------------
    def failed_credits(self, work: Work) -> None:
        """8.3: no credit, no name. A sentence with a failed credit's name goes with its rule."""
        if not self.failed or not _is_scanned(work):
            return
        names = {*self.valid, *self.failed}
        for string in strings_of(work):
            for _, _, name in find_names(string.text, names):
                if work.alive and name in self.failed:
                    self.lesson.drop_string(work, string, self._why(name))
        for unit in work.units:
            for _, _, name in find_names(unit.text, names):
                if name in self.failed:
                    self.lesson.drop(work, unit, self._why(name))

    def _why(self, name: str) -> Rule:
        return self.failed[name] or "credit_unresolved"

    # --- step 3: research --------------------------------------------------------------
    def research(self, work: Work) -> None:
        block = work.block
        if isinstance(block, Research | Finding):
            self._quoted(work, block)
        elif isinstance(block, Comparison) and block.label == "research":
            self._from_papers(work, block)

    def _quoted(self, work: Work, block: Research | Finding) -> None:
        paper = self.lesson.scope.base.papers.get(block.paper_id)
        for quote in quotes_of(block):
            rule = "unknown_paper" if paper is None else self._quote_rule(block.paper_id, quote)
            if rule is not None:
                written = quote.quote if isinstance(block, Finding) else None
                self.lesson.drop_block(work, rule, written)
                return
        assert paper is not None
        work.short_name = self._short_name(block)
        # Kept apart, so that no phrase is found across two quotes.
        quoted = " | ".join(spans.normalise_ws(q.quote) for q in quotes_of(block))
        if isinstance(block, Finding):
            missing = _setup_problem(block, quoted, work.short_name)
            if missing is not None:
                self.lesson.drop_block(work, "finding_fields", missing or None)
                return
        for unit in work.units:
            if unit.alive:
                rule = _claim_rule(unit.text, quoted, work.short_name, self.lesson.detector)
                if rule is not None:
                    self.lesson.drop(work, unit, rule)

    def _short_name(self, block: Research | Finding) -> str | None:
        """The block's short name, where the paper's title or abstract has it (v1 C6)."""
        paper, short = self.lesson.scope.base.papers.get(block.paper_id), block.short_name
        if paper is None or short is None:
            return None
        texts = (paper.title, paper.abstract or "")
        if passage_text_problem(short):
            return None
        return short if any(_whole_word_in(short, text) for text in texts) else None

    def _quote_rule(self, paper_id: str, quote: Quote) -> Rule | None:
        """v1 5.2 for one quote of a stored paper: the rule it breaks, or None."""
        if quote.abstract:
            container = self.lesson.scope.base.papers[paper_id].abstract
            if container is None:
                return "unknown_passage"
        else:
            passage = self.lesson.scope.base.passages.get(quote.passage_id or 0)
            if passage is None:
                return "unknown_passage"
            if passage.paper_id != paper_id:
                return "span"
            container = passage.text
        if not 0 <= quote.char_start < quote.char_end <= len(container):
            return "span"
        return cast(
            Rule | None,
            _quote_problem(quote.quote, container, quote.char_start, quote.char_end),
        )

    def _from_papers(self, work: Work, block: Comparison) -> None:
        """7.4: each cell adds nothing to its quote or its record, each label nothing to the
        quotes of its column or row."""
        pools = pools_of(work)
        rows = [row for row in block.rows if isinstance(row, list)]
        grid: list[list[str]] = []
        for row in rows:
            grid.append([])
            for cell in row:
                quote = ""
                if cell.source.record is not None:
                    if cell.source.record >= len(pools):
                        self.lesson.drop_block(work, "record_invalid", cell.text)
                        return
                    known = pools[cell.source.record]
                    if not all(known.has(t) for t in spans.number_tokens(cell.text)):
                        self.lesson.drop_block(work, "uncomputed_number", cell.text)
                        return
                else:
                    target = self.lesson.by_id[cell.source.block or ""].block
                    quotes = quotes_of(target)
                    if cell.source.quote >= len(quotes):  # also a block that has none
                        self.lesson.drop_block(work, "block_incomplete", cell.text)
                        return
                    quote = quotes[cell.source.quote].quote
                    short = self._short_name(target)
                    rule = _claim_rule(cell.text, quote, short, self.lesson.detector)
                    if rule is not None:
                        self.lesson.drop_block(work, rule, cell.text)
                        return
                grid[-1].append(quote)
        everything = " | ".join(q for row in grid for q in row)
        columns = [" | ".join(row[i] for row in grid) for i in range(len(rows[0]))]
        header = [h.text for h in block.header]
        labels = zip(block.row_labels or [], (" | ".join(row) for row in grid), strict=True)
        for text, quoted in (*zip(header, [everything, *columns], strict=True), *labels):
            bare = text
            for start, end, _ in reversed(find_names(text, self.valid)):
                bare = f"{bare[:start]}it{bare[end:]}"  # a credited name needs no quote
            rule = _claim_rule(bare, quoted, None, self.lesson.detector)
            if rule is not None and rule != "comparative":
                self.lesson.drop_block(work, rule, text)
                return

    # --- step 4: the text rules --------------------------------------------------------
    def rules(self, work: Work) -> None:
        block = work.block
        if isinstance(block, Practice):
            texts = [*(u.text for u in work.kept()), *block.strings()]
            names = {*self.valid, *self.failed}
            found = practice.looks_like_a_result(texts, self.lesson.detector, names)
            if found is not None:
                self.lesson.drop_item(work, "research_in_teaching", found)
                return
        strings = strings_of(work)
        known = _numbers_beside(work)
        for string in strings:
            if not work.alive:
                return
            rule = self._string_rule(work, string, strings, known)
            if rule is not None:
                self.lesson.drop_string(work, string, rule)
        if not _is_scanned(work) and block.label != "about":
            return
        known = _numbers_beside(work)
        for unit in work.units:
            if work.alive and unit.alive:
                self._sentence(work, unit, known)

    def _string_rule(
        self,
        work: Work,
        string: _String,
        strings: Sequence[_String],
        known: Callable[[str], bool] | None,
    ) -> Rule | None:
        text = string.text
        item = _NO_NAMES.research_item(text, code=string.code) or 0
        if item in (1, 2) or (item and known is None):
            return "research_in_teaching"
        if known is not None and not all(known(t) for t in spans.number_tokens(text)):
            return "uncomputed_number"
        near = [s.text for s in strings]
        lesson = self.lesson
        if uncredited(text, lesson.detector, lesson.credits, lesson.sources, near):
            return "research_in_teaching"
        reports = not string.code and lexicon.research_reporting(text)
        return "unattributed_research" if reports else None

    def _sentence(self, work: Work, unit: Unit, known: Callable[[str], bool] | None) -> None:
        label, text = work.block.label, unit.text
        lesson = self.lesson
        teaches = label in ("teaching", "rule_of_thumb") or isinstance(work.block, Disagreement)
        item = _NO_NAMES.research_item(text) or 0
        credits = [] if label == "about" else lesson.credits
        synthesis = is_synthesis(work, unit)
        if item in (1, 2) or (item and teaches and work.kind not in SYMBOLIC):
            lesson.drop(work, unit, "research_in_teaching")
        elif work.kind in SYMBOLIC and known and not all(map(known, spans.number_tokens(text))):
            lesson.drop(work, unit, "uncomputed_number")
        elif uncredited(text, lesson.detector, credits, lesson.sources):
            lesson.drop(work, unit, "research_in_teaching")
        elif teaches or label == "practice":
            course = self.retrieval.course(text, lesson.course_paper_ids)[:TOP]
            reference = self.retrieval.reference(text)[:TOP]
            if copies_wording(text, [c.text for c in (*reference, *course)]):
                lesson.drop(
                    work,
                    unit,
                    "copied_wording",
                    candidates=[c.ref for c in course],
                    reference_candidates=[c.ref for c in reference],
                )
            elif _is_checked(work, unit):
                unit.reference = reference
        if not unit.alive:
            return
        if lexicon.research_reporting(text) and not synthesis:
            lesson.drop(work, unit, "unattributed_research")
        elif synthesis and spans.number_tokens(text):
            lesson.drop(work, unit, "number")
        elif label == "teaching" or synthesis:
            unit.support = _STANDARD


def _claim_rule(text: str, quote: str, short: str | None, detector: Detector) -> Rule | None:
    """v1 5.3, whose rule ids are all format 3's too."""
    return cast(Rule | None, claim_problem(text, quote, short, detector))


def _made(text: str, position: int) -> Unit:
    return Unit(sentence=FileSentence(text=text), position=position, text=text)


def _compact(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _is_scanned(work: Work) -> bool:
    """8.2: the blocks whose sentences and strings are searched for credited names."""
    return work.block.label in (
        "teaching",
        "rule_of_thumb",
        "example",
        "computed",
        "practice",
    ) or isinstance(work.block, Disagreement | Comparison)


def _other_texts(work: Work) -> list[str]:
    """Shown texts held to the plain-text rule alone: a diagram's node ids, and the quote cells of
    a table from papers, which 7.4 holds to their quotes instead."""
    block = work.block
    if isinstance(block, Diagram):
        return [n.id for n in block.nodes]
    if isinstance(block, Comparison) and block.label == "research":
        return [c.text for c in cells_of(block) if c.source.record is None]
    return []


def records_of(block: Any) -> list[RecordInput]:
    if isinstance(block, Trace):
        return [block.record]
    return list(getattr(block, "records", []))


def pools_of(work: Work, *, states: bool = False) -> list[Pool]:
    """What the block's texts may say of each record: a trace's states and counters too, and with
    `states` a visual's labels."""
    traced = isinstance(work.block, Trace)
    states = states or traced
    return [
        records.pool(record, result, states=states, counters=traced)
        for record, result in zip(records_of(work.block), work.runs, strict=True)
    ]


def counters_of(result: Run) -> list[dict[str, Any]]:
    return [
        {"step": c.step, "unit": c.unit, "shape": c.shape, "value": c.value}
        for c in result.counters
    ]


def _numbers_beside(work: Work) -> Callable[[str], bool] | None:
    """The number rule that stands in for items 3 to 5 of 5.1 in this block's texts, or None
    where they apply as they are (2.4, 3.7)."""
    block = work.block
    if isinstance(block, Formula | Derivation | Complexity):
        if isinstance(block, Complexity):
            allowed = complexity.numbers(block, list(work.rows.values()), work.checked.instances)
        else:
            allowed = symbolic.constants(block.constants)
            steps = [s.expression for s in getattr(block, "steps", [])]
            final = [block.final.expression] if isinstance(block, Derivation) else []
            whole = [block.expression] if isinstance(block, Formula) else []
            for expression in (*steps, *final, *whole):
                allowed |= symbolic.literals(expression) if expression else set()
        return lambda token: symbolic.number(token) in allowed
    if isinstance(block, Plot | Matrix | Graph):
        pools = pools_of(work, states=True)
        return lambda token: any(pool.has(token) for pool in pools)
    if isinstance(block, Practice | Computed) or (
        isinstance(block, Comparison) and block.label == "research"
    ):
        return lambda token: True  # checked with the item, the query or the cells
    return None


def _setup_problem(block: Finding, quoted: str, short: str | None) -> str | None:
    """7.2: the `setup` value no quote holds, or "" when a needed one is missing."""
    setup = block.setup
    if block.role in ("result", "ablation", "comparison") and not (setup.metric and setup.compared):
        return ""
    quote_only = [*setup.datasets, *([setup.metric] if setup.metric is not None else [])]
    quote_only += [text for text in setup.compared if text != short]
    for text in quote_only:
        if passage_text_problem(text) or not find_names(quoted, [text]):
            return text
    return None


# ------------------------------------------------------------------------------- step 5
def apply_checks(
    lesson: VerifiedLesson,
    outcome: CheckOutcome | None,
    *,
    allow_listed_sources: Collection[int] = (),
) -> None:
    """v1 5.8 (contract 5.9). `None`: no checker, so every Teaching sentence stays "standard, not
    checked". Every sentence left standard after its passages were retrieved is logged."""
    allowed = frozenset(allow_listed_sources)
    if outcome is not None:
        for work in lesson.work:
            for unit in work.kept():
                if _is_checked(work, unit) and work.alive:
                    verdict = outcome.teaching.get((work.block.id, unit.position))
                    _judge(lesson, work, unit, verdict, allowed)
        for work in lesson.work:
            if isinstance(work.block, Research | Finding):
                for unit in work.kept():
                    if (work.block.id, unit.position) in outcome.not_stated:
                        lesson.drop(work, unit, "checker_not_stated", verdict="not_stated")
    for work in lesson.work:
        for unit in work.kept():
            if _is_checked(work, unit) and unit.support and unit.support.support == "standard":
                lesson.entry(
                    work.block.id,
                    unit.text,
                    "support_consulted",
                    "kept",
                    position=unit.position,
                    reference_candidates=[c.ref for c in unit.reference],
                )


def _judge(
    lesson: VerifiedLesson,
    work: Work,
    unit: Unit,
    check: SentenceCheck | None,
    allowed: frozenset[int],
) -> None:
    checked = TeachingSupport(support="standard", support_checked=True)
    if not unit.reference:  # nothing was retrieved for it: standard, checked
        unit.support = checked
        return
    if check is None:
        return
    refs = [c.ref for c in unit.reference]
    if check.verdict in ("does_not_support", "contradicts"):
        contradicted = check.verdict == "contradicts"
        rule: Rule = "checker_contradicted" if contradicted else "checker_not_supported"
        lesson.drop(work, unit, rule, verdict=check.verdict, reference_candidates=refs)
        return
    unit.support = checked
    if check.verdict != "supports":
        return
    passage = lesson.scope.base.passages.get(check.passage_id or 0)
    if passage is None or passage.source_id not in allowed:
        discard: Rule | None = "not_allow_listed"
    elif passage.passage_id not in {c.passage_id for c in unit.reference}:
        discard = "not_retrieved"
    else:
        discard = None
    if discard is not None or passage is None:
        lesson.entry(
            work.block.id,
            unit.text,
            discard or "not_allow_listed",
            "relabelled",
            position=unit.position,
            verdict=check.verdict,
            reference_candidates=refs,
            discarded_passage_id=check.passage_id,
        )
        return
    unit.support = TeachingSupport(
        support="referenced", support_checked=True, support_records=[_support(check, passage)]
    )


def _support(check: SentenceCheck, passage: PassageFacts) -> SupportRecord:
    quote, start, end = check.reference_quote, check.char_start, check.char_end
    if quote is None or start is None or end is None:
        return SupportRecord(passage_id=passage.passage_id)
    if _quote_problem(quote, passage.text, start, end) is not None:
        return SupportRecord(passage_id=passage.passage_id)
    return SupportRecord(
        passage_id=passage.passage_id, reference_quote=quote, char_start=start, char_end=end
    )


# ------------------------------------------------------------------------ steps 6 and 7
def settle(lesson: VerifiedLesson, *, course_quotes: Mapping[str, int] | None = None) -> None:
    """The quote caps, then the links and what depends on them, until nothing drops.
    `course_quotes` counts the quotes already shown in the course, for a topic lesson only."""
    if course_quotes is not None and lesson.scope.base.scope != "topic":
        raise ValueError("the course cap drops quotes from topic lessons only")
    _caps(lesson, course_quotes)
    while True:
        before = len(lesson.log)
        for step in (_links, _incomplete, _syntheses, _general, _closure):
            step(lesson)
        if len(lesson.log) == before:
            return


def _caps(lesson: VerifiedLesson, course_quotes: Mapping[str, int] | None) -> None:
    counts: Counter[str] = Counter()

    def fits(paper_id: str, more: int) -> bool:
        total = counts[paper_id] + more
        course = None if course_quotes is None else course_quotes.get(paper_id, 0) + total
        return total <= LESSON_QUOTE_CAP and (course is None or course <= COURSE_QUOTE_CAP)

    for work in lesson.work:
        papers = _full_text_papers(work)
        if papers and not fits(papers[0], len(papers)):  # a block quotes one paper
            lesson.drop_block(work, "quote_cap")
            continue
        counts.update(papers)
        for unit in work.kept():
            for _, paper_id in lesson.reference_quotes(unit):
                if fits(paper_id, 1):
                    counts[paper_id] += 1
                elif unit.support is not None:  # the quote goes, the sentence stays (v1 5.8)
                    bare = [
                        SupportRecord(passage_id=r.passage_id) for r in unit.support.support_records
                    ]
                    unit.support = unit.support.model_copy(update={"support_records": bare})


def _target(lesson: VerifiedLesson, link: Link) -> tuple[Work, Unit | None] | None:
    """The shown block, and sentence if one is named, that a link points to."""
    work = lesson.by_id[link.block]
    if not work.alive or work.block.label not in LINK_TARGETS:
        return None
    if link.sentence is None:
        return work, None
    unit = next((u for u in work.units if u.sentence.sid == link.sentence), None)
    return (work, unit) if unit is not None and unit.alive else None


def _may_link(work: Work, link: Link, target: Work) -> bool:
    block = work.block
    if block.part == "R2":
        return (
            link.relation == "illustrates"
            and target.kind == "prose"
            and target.block.label == "teaching"
        )
    return link.relation != "supports" or _may_support(block)


def _may_support(block: FileBlock) -> bool:
    return isinstance(block, Research) or (isinstance(block, Finding) and block.role != "question")


def _links(lesson: VerifiedLesson) -> None:
    for work in lesson.work:
        if not work.alive or work.block.label != "research":
            continue
        kept: list[Link] = []
        for link in work.links:
            found = _target(lesson, link)
            if found is not None and _may_link(work, link, found[0]):
                kept.append(link)
                continue
            at = link.block if link.sentence is None else f"{link.block}.{link.sentence}"
            lesson.entry(work.block.id, f"{at} {link.relation}", "unlinked_research")
        work.links = kept
        if not kept:
            lesson.drop_block(work, "unlinked_research")


def _incomplete(lesson: VerifiedLesson) -> None:
    lesson.credits = [
        c for c in lesson.credits if c.entry.block is None or lesson.by_id[c.entry.block].alive
    ]
    for work in lesson.work:
        block = work.block
        if not work.alive:
            continue
        if isinstance(block, Comparison) and block.label == "research":
            for cell in cells_of(block):
                if cell.source.block is not None and not lesson.by_id[cell.source.block].alive:
                    lesson.drop_block(work, "block_incomplete", cell.text)
        elif isinstance(block, Derivation) and block.final.block is not None:
            if not lesson.by_id[block.final.block].alive:
                lesson.drop_block(work, "block_incomplete", block.final.block)
        elif isinstance(block, Complexity):
            gone = {r.id for r in block.rows} - set(work.rows)
            for row_id in complexity.broken_references(block, gone):
                lesson.drop_row(work, row_id, "complexity_invalid")
            _orphaned_numbers(lesson, work)


def _orphaned_numbers(lesson: VerifiedLesson, work: Work) -> None:
    """3.7 again, once rows are gone: a number may have stood in one of them only."""
    known = _numbers_beside(work)
    assert known is not None
    for string in strings_of(work):
        if not all(map(known, spans.number_tokens(string.text))):
            lesson.drop_string(work, string, "uncomputed_number")
    for unit in work.kept():
        if not all(map(known, spans.number_tokens(unit.text))):
            lesson.drop(work, unit, "uncomputed_number")


def _shown_findings(lesson: VerifiedLesson, ids: Iterable[str]) -> set[str] | None:
    """The papers of these findings, or None when one is no shown finding."""
    works = [lesson.by_id[i] for i in ids]
    if not all(w.alive and isinstance(w.block, Finding) for w in works):
        return None
    return {w.block.paper_id for w in works}


def _syntheses(lesson: VerifiedLesson) -> None:
    for work in lesson.work:
        block = work.block
        for unit in work.kept():
            if not is_synthesis(work, unit):
                continue
            links = set(unit.sentence.links)
            papers = _shown_findings(lesson, links)
            if isinstance(block, Disagreement):
                all_papers = _shown_findings(lesson, block.findings)
                sound = (
                    unit.sentence.synthesis
                    and links <= set(block.findings)
                    and all_papers is not None
                    and len(papers or ()) >= 2
                )
            else:
                sound = work.kind == "prose" and papers is not None and len(links) >= 2
            if not sound:
                lesson.drop(work, unit, "synthesis_links")


def _general(lesson: VerifiedLesson) -> None:
    """5.3, for every sentence but those of Research, Metadata and Gap."""
    supported: set[tuple[str, str]] = {
        (link.block, link.sentence)
        for work in lesson.work
        if work.alive and _may_support(work.block)
        for link in work.links
        if link.relation == "supports" and link.sentence is not None
    }
    for work in lesson.work:
        block = work.block
        if work.alive and block.label != "rule_of_thumb":
            for string in strings_of(work):
                if not string.code and lexicon.hedges(string.text):
                    lesson.drop_string(work, string, "unsupported_general")
        if block.label in ("rule_of_thumb", "research", "metadata", "gap"):
            continue
        for unit in work.kept():
            if not work.alive or not unit.alive or unit.sentence.synthesis:
                continue
            empirical = block.label == "teaching" and (
                (unit.sentence.claim_class or block.claim_class) == "empirical"
            )
            if not empirical and not lexicon.hedges(unit.text):
                continue
            referenced = unit.support is not None and unit.support.support == "referenced"
            linked = (block.id, unit.sentence.sid or "") in supported
            if not (block.label == "teaching" and (referenced or linked)):
                lesson.drop(work, unit, "unsupported_general")


def _closure(lesson: VerifiedLesson) -> None:
    """4.3, then the complexity blocks whose code is no longer shown."""
    before = {
        name for blocks in lesson.scope.functions.values() for f in blocks.values() for name in f
    }
    for work in lesson.work:
        if work.alive and work.names is not None:
            missing = open_names(work.names, before)
            if missing:
                lesson.drop_block(work, "pseudocode_open", ", ".join(missing))
            else:
                before |= set(work.names.top_level)
    own = lesson.functions()
    for work in lesson.work:
        block = work.block
        if not work.alive or not isinstance(block, Complexity) or block.code_block is None:
            continue
        other, mark, block_id = block.code_block.block.rpartition("#")
        blocks = lesson.scope.functions.get(other, {}) if mark else own
        if block_id not in blocks:
            lesson.drop_block(work, "block_incomplete", block.code_block.block)
        elif block.code_block.function not in blocks[block_id]:
            lesson.drop_block(work, "complexity_invalid", block.code_block.function)


def verify_lesson(
    lesson: LessonFile,
    scope: Scope,
    retrieval: Retrieval,
    *,
    ranker: PaperRanking | None = None,
    course_quotes: Mapping[str, int] | None = None,
) -> VerifiedLesson:
    """All steps with no support check, as a zero-spend build runs them."""
    verified = check_text(lesson, scope, retrieval, ranker=ranker)
    apply_checks(verified, None)
    settle(verified, course_quotes=course_quotes)
    return verified
