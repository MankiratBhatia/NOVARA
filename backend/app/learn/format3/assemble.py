"""What a verified lesson becomes: step 8 of 5.11, the documents and their canonical form
(`contract_v2` sections 1.5, 2.4 to 2.7, 5.7, 5.8, 8.2 and 10).

- **Addresses:** a block's sentences are the ones still shown, in file order, numbered from 0;
  every structural field and link holds that number.
- **Credits shown:** the header first (its strings, then the names its mechanisms credit), then
  block by block, a block's sentences before its other strings. A name's first occurrence has the
  line. A `follows` credit stands, with its line, on its block's first sentence, or on the block
  when it has none.
- **A Teaching sentence** always states `synthesis` and `links`; other sentences have null.
- **`many_dropped`** counts written units still shown, from the lesson, never from its log: a
  block can fall without each of its parts being logged.
- **An unwritten lesson** has the outline's header, one Gap, and nothing listed as missing.
- **Canonical form:** the volatile fields of v1 5.9 are left out only at their own places (the
  course's `version_hash`, `review` of a lesson and of its summary, `review_state` of a footer),
  never by name: a function or variable called `review` is content (DR-22).

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from app.learn import spans
from app.learn.assemble import MANY_DROPPED, STANDARD_CAP
from app.learn.blocks import DEVELOPMENT_SESSION, Coverage, SupportState
from app.learn.format3 import records
from app.learn.format3.completeness import missing
from app.learn.format3.compute import COMPUTE_VERSION, Run, round_outputs
from app.learn.format3.credits import Resolved, credit_line, find_names
from app.learn.format3.document import (
    CourseDocument,
    Footer,
    LessonDocument,
    LessonHeader,
    LessonSummary,
    OutlineHashes,
    ShownBase,
    ShownBibliographicRecord,
    ShownBlock,
    ShownCell,
    ShownCheck,
    ShownCode,
    ShownCodeRef,
    ShownComparison,
    ShownComplexity,
    ShownComplexityRow,
    ShownComputed,
    ShownCount,
    ShownCredit,
    ShownDerivation,
    ShownDerivationStep,
    ShownDiagram,
    ShownDisagreement,
    ShownEdge,
    ShownExample,
    ShownExercise,
    ShownFinding,
    ShownFormula,
    ShownGap,
    ShownGiven,
    ShownGraph,
    ShownInstance,
    ShownLab,
    ShownLabFile,
    ShownLink,
    ShownMatrix,
    ShownMechanism,
    ShownMetadata,
    ShownMisconception,
    ShownNode,
    ShownObjective,
    ShownOption,
    ShownPaperComparison,
    ShownPlot,
    ShownPoint,
    ShownPractice,
    ShownQuiz,
    ShownQuote,
    ShownRecord,
    ShownRef,
    ShownResearch,
    ShownRow,
    ShownSentence,
    ShownSeries,
    ShownSetup,
    ShownSolutionStep,
    ShownSource,
    ShownTerm,
    ShownText,
    ShownTrace,
    ShownWidget,
    TimeEstimate,
    Waiver,
)
from app.learn.format3.files import (
    LAB_COMMAND,
    CourseFiles,
    LabFile,
    OutlineEntry,
    Term,
    header_strings,
    is_library,
)
from app.learn.format3.lexicon import LEXICONS_SHA256
from app.learn.format3.models import (
    CONTRACT_VERSION,
    LEVELS,
    Check,
    Code,
    Comparison,
    ComparisonRow,
    Complexity,
    Computed,
    Derivation,
    Diagram,
    Disagreement,
    Example,
    Exercise,
    Finding,
    Formula,
    Gap,
    Graph,
    Lab,
    LessonFile,
    Link,
    Matrix,
    Misconception,
    Plot,
    Practice,
    Quiz,
    Quote,
    Ref,
    Research,
    Row,
    Trace,
    Widget,
)
from app.learn.format3.verify import (
    VERIFY_VERSION,
    VerifiedLesson,
    Work,
    _is_scanned,
    cells_of,
    counters_of,
    is_synthesis,
    quotes_of,
    records_of,
    strings_of,
)
from app.learn.outline import cover_spine

ASSEMBLE_VERSION: Final = "assemble3_v2"
UNWRITTEN: Final = "This lesson has not been written yet."
WORDS_PER_MINUTE: Final = 180
PRACTICE_MINUTES: Final = {"check": 1, "quiz": 1, "exercise": 10, "lab": 30}
_VISUAL_OR_EXAMPLE: Final = frozenset({"example", "trace", "plot", "graph", "matrix"})


# ----------------------------------------------------------------------------- credits
class _Credits:
    """The credits of a lesson as its text is read, in order (8.2)."""

    def __init__(self, lesson: VerifiedLesson) -> None:
        good = [c for c in lesson.credits if c.rule is None]
        self._sources = lesson.sources
        self._names = {c.entry.name: c for c in good if c.entry.relation == "names"}
        self._follows: dict[str, list[Resolved]] = {}
        for credit in good:
            if credit.entry.block is not None:
                self._follows.setdefault(credit.entry.block, []).append(credit)
        self._seen: set[str] = set()

    def in_texts(self, texts: Iterable[str]) -> list[ShownCredit]:
        """One credit per name in these texts, by first occurrence."""
        found = [name for text in texts for _, _, name in find_names(text, self._names)]
        return [self._shown(self._names[name]) for name in dict.fromkeys(found)]

    def following(self, block_id: str) -> list[ShownCredit]:
        return [self._made(c, first=True) for c in self._follows.get(block_id, [])]

    def _shown(self, credit: Resolved) -> ShownCredit:
        first = credit.entry.name not in self._seen
        self._seen.add(credit.entry.name)
        return self._made(credit, first=first)

    def _made(self, credit: Resolved, *, first: bool) -> ShownCredit:
        entry = credit.entry
        return ShownCredit(
            name=entry.name,
            source=entry.source,
            relation=entry.relation,
            shown=first,
            line=credit_line(credit, self._sources[entry.source]) if first else None,
            name_checked=credit.name_checked,
        )


# ------------------------------------------------------------------------------- blocks
@dataclass
class _Assembler:
    lesson: VerifiedLesson
    labs: Mapping[str, Mapping[str, LabFile]]  # by block id, then role
    credits: _Credits
    at: dict[str, dict[int, int]] = field(init=False)  # block id -> file position -> index

    def __post_init__(self) -> None:
        self.at = {
            w.block.id: {u.position: i for i, u in enumerate(w.kept())} for w in self.lesson.work
        }

    def blocks(self) -> list[ShownBlock]:
        return [self._block(work) for work in self.lesson.work if work.alive]

    # --- what every block has ---
    def _sentences(self, work: Work) -> list[ShownSentence]:
        block = work.block
        scanned = _is_scanned(work)
        out: list[ShownSentence] = []
        for unit in work.kept():
            written = unit.sentence
            fields: dict[str, Any] = {"text": unit.text}
            if block.label == "teaching" or isinstance(block, Disagreement):
                support = unit.support
                fields |= {
                    "claim_class": written.claim_class or block.claim_class,
                    "defines": written.defines,
                    "support": support.support if support else "standard",
                    "support_checked": bool(support and support.support_checked),
                    "support_records": list(support.support_records) if support else [],
                    "synthesis": is_synthesis(work, unit),
                    "links": list(written.links),
                }
            if scanned:
                fields["credits"] = self.credits.in_texts([unit.text])
            out.append(ShownSentence(**fields))
        return out

    def _common(self, work: Work) -> dict[str, Any]:
        block = work.block
        sentences = self._sentences(work)
        texts = [s.text for s in strings_of(work)] if _is_scanned(work) else []
        own = self.credits.in_texts(texts)
        if followed := self.credits.following(block.id):
            if sentences:
                first = sentences[0]
                credits = [*(first.credits or []), *followed]
                sentences[0] = first.model_copy(update={"credits": credits})
            else:
                own += followed
        objectives = list(block.objectives)
        if isinstance(block, Practice) and block.objective is not None:
            objectives = [block.objective]
        return {
            "id": block.id,
            "section": block.section,
            "label": block.label,
            "level": block.section if block.section in LEVELS else block.level,
            "part": block.part,
            "recap": block.recap,
            "closing": block.closing,
            "mechanisms": list(block.mechanisms),
            "objectives": objectives,
            "duty": block.duty,
            "element": block.element,
            "credits": own,
            "sentences": sentences,
        }

    def _links(self, work: Work) -> list[ShownLink]:
        return [
            ShownLink(
                block=link.block,
                sentence=None if link.sentence is None else self._index_of(link),
                relation=link.relation,
            )
            for link in work.links
        ]

    def _index_of(self, link: Link) -> int:
        target = self.lesson.by_id[link.block]
        unit = next(u for u in target.kept() if u.sentence.sid == link.sentence)
        return self.at[link.block][unit.position]

    def _quote(self, paper_id: str, quote: Quote) -> dict[str, Any]:
        """The fields of a shown quote: its text as stored, not as typed."""
        base = self.lesson.scope.base
        if quote.passage_id is not None:
            passage = base.passages[quote.passage_id]
            text, source_id, digest = passage.text, passage.source_id, None
        else:
            text, source_id = base.papers[paper_id].abstract or "", None
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return {
            "quote": text[quote.char_start : quote.char_end],
            "abstract": quote.abstract,
            "passage_id": quote.passage_id,
            "source_id": source_id,
            "abstract_sha256": digest,
            "char_start": quote.char_start,
            "char_end": quote.char_end,
        }

    # --- one kind at a time ---
    def _block(self, work: Work) -> ShownBlock:
        block, common, at = work.block, self._common(work), self.at[work.block.id]
        computed = _records(work)
        if isinstance(block, Practice):
            return self._practice(work, common, computed)
        if isinstance(block, Research | Finding):
            return self._research(work, common)
        if isinstance(block, Comparison):
            return self._comparison(work, common, computed)
        if isinstance(block, Diagram):
            edges, free = [], len(block.nodes)
            for edge in block.edges:
                text = None if edge.text is None else at[free]
                free += edge.text is not None
                edges.append(
                    ShownEdge.model_validate({"from": edge.source, "to": edge.to, "text": text})
                )
            nodes = [ShownNode(id=n.id, text=at[i]) for i, n in enumerate(block.nodes)]
            return ShownDiagram(**common, diagram_type=block.diagram_type, nodes=nodes, edges=edges)
        if isinstance(block, Misconception):
            return ShownMisconception(**common, belief=at[0], correction=at[1])
        if isinstance(block, Code):
            return ShownCode(**common, lines=list(block.lines), implements=dict(block.implements))
        if isinstance(block, Formula):
            return ShownFormula(
                **common,
                expression=block.expression,
                symbols=list(block.symbols),
                constants=list(block.constants),
            )
        if isinstance(block, Derivation):
            steps = [
                ShownDerivationStep(expression=s.expression, justification=at[i])
                for i, s in enumerate(block.steps)
            ]
            return ShownDerivation(
                **common,
                steps=steps,
                final=block.final,
                symbols=list(block.symbols),
                constants=list(block.constants),
            )
        if isinstance(block, Complexity):
            return _complexity(work, block, common, at)
        if isinstance(block, Example):
            return ShownExample(**common, records=[r for r, _ in computed])
        if isinstance(block, Trace):
            record, run = computed[0]
            return ShownTrace(**common, record=record, states=list(run.states or ()))
        if isinstance(block, Plot):
            return _plot(block, common, computed)
        if isinstance(block, Matrix):
            return ShownMatrix(
                **common,
                records=[r for r, _ in computed],
                values=_ref(block.values, block, computed),
                row_labels=list(block.row_labels),
                column_labels=list(block.column_labels),
            )
        if isinstance(block, Graph):
            return _graph(work, block, common, computed)
        if isinstance(block, Widget):
            return ShownWidget(**common, widget=block.widget, inputs=dict(block.inputs))
        if isinstance(block, Computed):
            return ShownComputed(
                **common, rule=block.rule, query=block.query, paper_ids=list(work.paper_ids)
            )
        if isinstance(block, Disagreement):
            return ShownDisagreement(
                **common, findings=list(block.findings), sentence=at[0], links=self._links(work)
            )
        if isinstance(block, Gap):
            return ShownGap(**common, evidence=block.evidence, missing=block.missing)
        if work.metadata:  # `metadata` and `evolution`: one stored record per line
            kept = [work.metadata[u.position] for u in work.kept()]
            return ShownMetadata(**common, kind=work.kind, records=kept)  # type: ignore[arg-type]
        return ShownText(**common, kind=work.kind)  # type: ignore[arg-type]

    def _research(self, work: Work, common: dict[str, Any]) -> ShownBlock:
        block, at = work.block, self.at[work.block.id]
        quotes = [self._quote(block.paper_id, q) for q in quotes_of(block)]
        common |= {
            "paper_id": block.paper_id,
            "short_name": work.short_name,
            "links": self._links(work),
        }
        if isinstance(block, Research):
            return ShownResearch(**common, **quotes[0])
        return ShownFinding(
            **common,
            role=block.role,
            investigated=at[0],
            result=at[1],
            setup=ShownSetup(
                datasets=list(block.setup.datasets),
                metric=block.setup.metric,
                compared=list(block.setup.compared),
            ),
            quotes=[ShownQuote(**q) for q in quotes],
        )

    def _comparison(
        self, work: Work, common: dict[str, Any], computed: Sequence[_Computed]
    ) -> ShownBlock:
        block: Comparison = work.block
        if block.label == "research":
            cells = iter(
                ShownCell(
                    text=c.text,
                    source=ShownSource(
                        block=c.source.block,
                        quote=c.source.quote if c.source.block is not None else None,
                        record=c.source.record,
                    ),
                )
                for c in cells_of(block)
            )
            return ShownPaperComparison(
                **common,
                header=[h.text for h in block.header],
                row_labels=list(block.row_labels or []),
                rows=[[next(cells) for _ in row] for row in block.rows if isinstance(row, list)],
                records=[r for r, _ in computed],
                links=self._links(work),
            )
        index = iter(range(len(common["sentences"])))  # nothing of it was dropped (5.10)
        header = [next(index) for _ in block.header]
        rows = [
            ShownRow(
                label=None if row.label is None else next(index),
                cells=[next(index) for _ in row.cells],
            )
            for row in block.rows
            if isinstance(row, ComparisonRow)
        ]
        return ShownComparison(**common, header=header, rows=rows)

    def _practice(
        self, work: Work, common: dict[str, Any], computed: Sequence[_Computed]
    ) -> ShownBlock:
        block: Practice = work.block
        common |= {
            "objective": common["objectives"][0],
            "records": [r for r, _ in computed],
            "givens": [ShownGiven(value=g.value, role=g.role) for g in block.givens],
        }
        if isinstance(block, Check):
            return ShownCheck(**common, question=0, answer=1, check_kind=block.check_kind)
        if isinstance(block, Quiz):
            options = [
                ShownOption(text=1 + 2 * i, correct=o.correct, why=2 + 2 * i)
                for i, o in enumerate(block.options)
            ]
            return ShownQuiz(
                **common,
                question=0,
                options=options,
                multi_select=block.multi_select,
                item_type=block.item_type,
            )
        if isinstance(block, Exercise):
            prompt, hints = len(block.prompt), len(block.prompt) + len(block.hints)
            return ShownExercise(
                **common,
                exercise_type=block.exercise_type,
                prompt=list(range(prompt)),
                hints=list(range(prompt, hints)),
                solution=[
                    ShownSolutionStep(sentence=hints + i, expression=s.expression)
                    for i, s in enumerate(block.solution)
                ],
                symbols=list(block.symbols),
                final=block.final,
            )
        assert isinstance(block, Lab)
        files = {
            role: ShownLabFile(path=f.path, sha256=f.sha256)
            for role, f in self.labs[block.id].items()
        }
        starter, solution, tests = (files[role] for role in ("starter", "solution", "tests"))
        return ShownLab(
            **common,
            lab_id=block.lab_id,
            prompt=list(range(len(block.prompt))),
            starter=starter,
            solution=solution,
            tests=tests,
            command=LAB_COMMAND,
        )


# ------------------------------------------------------------------- records and visuals
_Computed = tuple[ShownRecord, Run]  # a record as shown, and its run rounded to its precision


def _records(work: Work) -> list[_Computed]:
    out: list[_Computed] = []
    for record, run in zip(records_of(work.block), work.runs, strict=True):
        outputs = round_outputs(run.outputs, record.precision)
        states = None if run.states is None else round_outputs(list(run.states), record.precision)
        counters = [ShownCount(**c) for c in counters_of(run)]
        shown = ShownRecord(
            function=record.function,
            inputs=dict(record.inputs),
            precision=record.precision,
            outputs=outputs,
            counters=counters,
        )
        out.append((shown, Run(outputs, run.counters, None if states is None else tuple(states))))
    return out


def _ref(ref: Ref, block: Plot | Matrix, computed: Sequence[_Computed]) -> ShownRef:
    value = records.resolve(ref, block.records, [run for _, run in computed])
    return ShownRef(record=ref.record, path=ref.path, value=value)


def _plot(block: Plot, common: dict[str, Any], computed: Sequence[_Computed]) -> ShownPlot:
    series = [
        ShownSeries(
            name=s.name,
            points=[
                ShownPoint(
                    x=_ref(p.x, block, computed), y=_ref(p.y, block, computed), label=p.label
                )
                for p in s.points
            ],
        )
        for s in block.series
    ]
    return ShownPlot(
        **common,
        records=[r for r, _ in computed],
        plot_type=block.plot_type,
        x_label=block.x_label,
        y_label=block.y_label,
        series=series,
    )


def _graph(
    work: Work, block: Graph, common: dict[str, Any], computed: Sequence[_Computed]
) -> ShownGraph:
    """One layer of an index: its nodes at their vectors' first two coordinates, its links as
    stored (from, to), and for a search each visit's place in this layer, from 1 (6.5)."""
    record = block.records[block.record]
    layer = records.built(record).outputs["layers"][block.layer]
    places: dict[int, int] = {}
    if record.function == records.SEARCH:
        for state in work.runs[block.record].states or ():
            if state.get("layer") == block.layer and state["node"] not in places:
                places[state["node"]] = len(places) + 1
    nodes, edges = [], []
    for node in sorted(map(int, layer)):
        vector = record.inputs["vectors"][node]
        nodes.append(
            {
                "id": node,
                "x": vector[0],
                "y": vector[1] if len(vector) > 1 else 0,
                "visited": places.get(node),
            }
        )
        edges += [(node, other) for other in layer[str(node)]]
    return ShownGraph(
        **common,
        records=[r for r, _ in computed],
        record=block.record,
        layer=block.layer,
        nodes=nodes,
        edges=edges,
    )


def _complexity(
    work: Work, block: Complexity, common: dict[str, Any], at: Mapping[int, int]
) -> ShownComplexity:
    first = len(block.sentences)
    assumed = range(first, first + len(block.assumptions))
    texts = {u.row: at[u.position] for u in work.kept() if u.row is not None}
    code = block.code_block
    return ShownComplexity(
        **common,
        algorithm=block.algorithm,
        variant=block.variant,
        code_block=None if code is None else ShownCodeRef(block=code.block, function=code.function),
        variables=list(block.variables),
        assumptions=[at[i] for i in assumed if i in at],
        constants=list(block.constants),
        rows=[_row(work, row, texts.get(row.id)) for row in work.rows.values()],
    )


def _row(work: Work, row: Row, text: int | None) -> ShownComplexityRow:
    fields = row.model_dump(exclude={"justification", "not_applicable", "instance"})
    if text is not None:
        fields["justification" if row.not_applicable is None else "not_applicable"] = text
    if row.instance is not None:
        found = work.checked.instances[row.id]
        show_as = row.instance.show_as
        fields["instance"] = ShownInstance(
            values=dict(row.instance.values),
            result=found.result,
            show_as=None if show_as is None else show_as.model_dump(),
            shown=found.shown,
        )
    return ShownComplexityRow(**fields)


# ------------------------------------------------------------------------------- lesson
def _header(
    entry: OutlineEntry,
    lesson: LessonFile | None,
    blocks: Sequence[ShownBlock],
    credits: list[ShownCredit],
) -> LessonHeader:
    """`taught_by` and `assessed_by` are the blocks' own tags, read the other way round."""
    declared = lesson.mechanisms if lesson else {}

    def tagged(objective: str, *, practice: bool) -> list[str]:
        return [
            b.id
            for b in blocks
            if objective in b.objectives and isinstance(b, ShownPractice) == practice
        ]

    mechanisms = []
    for mechanism in entry.mechanisms:
        own = declared.get(mechanism.id)
        waived = own.not_applicable if own else []
        mechanisms.append(
            ShownMechanism(
                id=mechanism.id,
                name=mechanism.name,
                credit=own.credit if own else None,
                not_applicable=[Waiver(target=w.target, reason=w.reason) for w in waived],
            )
        )
    return LessonHeader(
        objectives=[
            ShownObjective(
                id=o.id,
                level=o.level,
                verb=o.verb,
                text=o.text,
                mechanisms=list(o.mechanisms),
                taught_by=tagged(o.id, practice=False),
                assessed_by=tagged(o.id, practice=True),
            )
            for o in entry.objectives
        ],
        mechanisms=mechanisms,
        credits=credits,
        time_estimate=_time(blocks),
    )


def _time(blocks: Sequence[ShownBlock]) -> TimeEstimate:
    read = [b for b in blocks if not isinstance(b, ShownPractice)]
    texts = [s.text for b in read for s in b.sentences]
    texts += [q.quote for b in read for q in shown_quotes(b)]
    words = sum(len(spans.words(text)) for text in texts)
    return TimeEstimate(
        reading_minutes=math.ceil(words / WORDS_PER_MINUTE),
        practice_minutes=sum(PRACTICE_MINUTES.get(b.kind, 0) for b in blocks),
    )


def shown_quotes(block: ShownBase) -> list[ShownQuote]:
    if isinstance(block, ShownFinding):
        return list(block.quotes)
    return [block] if isinstance(block, ShownResearch) else []


def shown_credits(header: LessonHeader, blocks: Sequence[ShownBlock]) -> list[ShownCredit]:
    """Every credit of the lesson, in reading order."""
    out = list(header.credits)
    for block in blocks:
        out += [c for s in block.sentences for c in s.credits or ()]
        out += block.credits
    return out


def _judged(blocks: Sequence[ShownBlock]) -> list[ShownSentence]:
    """The Teaching sentences the support check judges (5.9, v1 C1)."""
    return [
        s
        for b in blocks
        if b.label == "teaching"
        for i, s in enumerate(b.sentences)
        if not s.synthesis and not (isinstance(b, ShownMisconception) and i == b.belief)
    ]


def _support(blocks: Sequence[ShownBlock]) -> tuple[SupportState, float | None, bool]:
    """(state, referenced share, whether too many of the checked are standard)."""
    judged = _judged(blocks)
    checked = [s for s in judged if s.support_checked]
    if not judged:
        return "none", None, False
    if not checked:
        return "not_checked", None, False
    referenced = sum(s.support == "referenced" for s in checked)
    state: SupportState = "checked" if len(checked) == len(judged) else "partly_checked"
    many = (len(checked) - referenced) / len(checked) > STANDARD_CAP
    return state, round(referenced / len(checked), 4), many


def _footer(
    header: LessonHeader, blocks: Sequence[ShownBlock], share: float | None, reviewed: bool
) -> Footer:
    credits = shown_credits(header, blocks)
    support = [s.support for b in blocks for s in b.sentences if s.support is not None]
    quoted = [b for b in blocks if shown_quotes(b)]
    return Footer(
        papers=len({getattr(b, "paper_id", "") for b in quoted}),
        quotes=sum(len(shown_quotes(b)) for b in quoted),
        computed_examples=sum(b.kind in _VISUAL_OR_EXAMPLE for b in blocks),
        teaching_referenced=support.count("referenced"),
        teaching_standard=support.count("standard"),
        about_unverified=sum(len(b.sentences) for b in blocks if b.label == "about"),
        referenced_share=share,
        review_state="reviewed" if reviewed else "not_reviewed",
        rule_of_thumb=sum(len(b.sentences) for b in blocks if b.label == "rule_of_thumb"),
        findings=sum(isinstance(b, ShownFinding) for b in blocks),
        credits=len({c.name for c in credits}),
        record_credits=len({c.name for c in credits if c.source.startswith("openalex:")}),
        practice_items=sum(isinstance(b, ShownPractice) for b in blocks),
        gaps=sum(isinstance(b, ShownGap) for b in blocks),
    )


def dropped_units(lesson: VerifiedLesson) -> tuple[int, int]:
    """(units lost, units written): the written sentences, code lines and complexity rows. A line
    that code makes, of a `metadata` block or a Gap, was never written."""
    lost = written = 0
    for work in lesson.work:
        block = work.block
        kept = len(work.kept())
        parts = [(len(block.written()), kept)]
        if isinstance(block, Code):
            parts.append((len(block.lines), len(block.lines) if work.alive else 0))
        if isinstance(block, Complexity):
            parts.append((len(block.rows), len(work.rows) if work.alive else 0))
        for total, left in parts:
            written += total
            lost += max(0, total - left)
    return lost, written


def assemble_lesson(
    lesson: VerifiedLesson,
    *,
    entry: OutlineEntry,
    entry_sha256: str,
    terms: Sequence[str],
    labs: Mapping[str, Mapping[str, LabFile]],
    version: int,
) -> LessonDocument:
    """`terms`: the glossary terms whose home is this lesson. `labs`: its labs' files, by block."""
    file = lesson.lesson
    credits = _Credits(lesson)
    named = [m.credit for m in file.mechanisms.values() if m.credit is not None]
    of_header = credits.in_texts([*header_strings(file, entry), *named])
    blocks = _Assembler(lesson, labs, credits).blocks()
    header = _header(entry, file, blocks, of_header)
    absent = missing(blocks, header, terms)
    state, share, many_standard = _support(blocks)
    lost, written = dropped_units(lesson)
    core = any(b.label == "teaching" and b.section == "core" and b.sentences for b in blocks)
    reasons = [
        reason
        for reason, holds in (
            ("standard_share", many_standard),
            ("no_core_teaching", not core),
            ("many_dropped", written > 0 and lost / written > MANY_DROPPED),
            ("incomplete", bool(absent)),
        )
        if holds
    ]
    return LessonDocument(
        key=file.key,
        version=version,
        title=entry.title,
        concept_ids=list(file.concept_ids),
        prerequisites=list(file.prerequisites),
        shared=is_library(file.key),
        writer=file.writer,
        written=True,
        needs_review=bool(reasons),
        needs_review_reasons=reasons,  # type: ignore[arg-type]
        support_state=state,
        review=None,
        split_from=entry.split_from,
        outline_entry_sha256=entry_sha256,
        header=header,
        blocks=blocks,
        footer=_footer(header, blocks, share, reviewed=False),
        completeness=absent,
    )


def unwritten_lesson(
    key: str,
    *,
    entry: OutlineEntry,
    entry_sha256: str,
    version: int,
    concept_ids: Sequence[str] = (),
    prerequisites: Sequence[str] = (),
) -> LessonDocument:
    """5.7: an outline entry with no lesson file."""
    gap = ShownGap(
        id="unwritten", section="core", label="gap", level="core", sentences=[_plain(UNWRITTEN)]
    )
    blocks: list[ShownBlock] = [gap]
    header = _header(entry, None, blocks, [])
    return LessonDocument(
        key=key,
        version=version,
        title=entry.title,
        concept_ids=list(concept_ids),
        prerequisites=list(prerequisites),
        shared=is_library(key),
        writer=DEVELOPMENT_SESSION,
        written=False,
        needs_review=False,
        needs_review_reasons=[],
        support_state="none",
        review=None,
        split_from=entry.split_from,
        outline_entry_sha256=entry_sha256,
        header=header,
        blocks=blocks,
        footer=_footer(header, blocks, None, reviewed=False),
        completeness=[],
    )


def _plain(text: str) -> ShownSentence:
    return ShownSentence(text=text)


def with_review(document: LessonDocument, review: int | None) -> LessonDocument:
    """The document with the id of an approved review of exactly this version (volatile)."""
    state = "reviewed" if review is not None else "not_reviewed"
    footer = document.footer.model_copy(update={"review_state": state})
    return document.model_copy(update={"review": review, "footer": footer})


def summary(document: LessonDocument) -> LessonSummary:
    return LessonSummary(**{name: getattr(document, name) for name in LessonSummary.model_fields})


# ------------------------------------------------------------------------------- course
def _glossary(terms: Iterable[Term], lessons: Mapping[str, LessonDocument]) -> list[ShownTerm]:
    """The terms whose home is a lesson of the course, with their defining sentence (10.1)."""
    out: list[ShownTerm] = []
    for term in terms:
        if term.home not in lessons:
            continue
        places = [
            (b.id, i)
            for b in lessons[term.home].blocks
            for i, s in enumerate(b.sentences)
            if s.defines == term.term
        ]
        block, sentence = places[0] if places else (None, None)
        out.append(
            ShownTerm(
                term=term.term,
                variants=list(term.variants),
                home=term.home,
                block=block,
                sentence=sentence,
            )
        )
    return out


def credited_records(lessons: Collection[LessonDocument]) -> set[str]:
    """The bibliographic records a course credits (2.5)."""
    credits = [c for d in lessons for c in shown_credits(d.header, d.blocks)]
    return {c.source for c in credits if c.source.startswith("openalex:")}


def assemble_course(
    course: CourseFiles,
    lessons: Mapping[str, LessonDocument],
    records: Mapping[str, ShownBibliographicRecord],
    *,
    checker: str | None,
) -> CourseDocument:
    """`lessons`: every listed lesson's document. `records`: the reviewed, stored records."""
    keys = course.parts.keys()
    outline = cover_spine(course.parts)
    listed = {key: lessons[key] for key in keys}
    documents = list(listed.values())
    written = [d for d in documents if d.written]
    writers = sorted({d.writer for d in written})
    document = CourseDocument(
        topic=course.topic,
        contract_version=CONTRACT_VERSION,
        verifier_version=VERIFY_VERSION,
        compute_version=COMPUTE_VERSION,
        lexicons_sha256=LEXICONS_SHA256,
        outline=outline,
        outline_sha256=OutlineHashes(**course.outline_sha256),
        lessons={key: summary(d) for key, d in listed.items()},
        glossary=_glossary((*course.library_terms, *course.course_terms), listed),
        notation=[*course.library_notation, *course.course_notation],
        records=[records[r] for r in sorted(credited_records(documents))],
        coverage=Coverage(
            lessons=len(documents),
            written=len(written),
            unwritten=len(documents) - len(written),
            shared=sum(d.shared for d in documents),
            part_gaps=sum(p.gap is not None for p in outline),
            needs_review=sum(d.needs_review for d in documents),
            writers=writers,
            checker=checker,
            writer_checker_same=checker is not None and checker in writers,
        ),
    )
    return document.model_copy(update={"version_hash": version_hash(document, listed)})


# ---------------------------------------------------------------- canonical form (1.5)
def _lesson_object(lesson: LessonDocument) -> dict[str, Any]:
    value = lesson.model_dump(mode="json")
    del value["review"], value["footer"]["review_state"]
    return value


def _course_object(course: CourseDocument) -> dict[str, Any]:
    value = course.model_dump(mode="json")
    del value["version_hash"]
    for entry in value["lessons"].values():
        del entry["review"]
    return value


def _bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def canonical_bytes(course: CourseDocument, lessons: Mapping[str, LessonDocument]) -> bytes:
    return _bytes(
        {
            "course": _course_object(course),
            "lessons": {k: _lesson_object(d) for k, d in lessons.items()},
        }
    )


def version_hash(course: CourseDocument, lessons: Mapping[str, LessonDocument]) -> str:
    return hashlib.sha256(canonical_bytes(course, lessons)).hexdigest()


def lesson_bytes(lesson: LessonDocument) -> bytes:
    return _bytes(_lesson_object(lesson))


def lesson_hash(lesson: LessonDocument) -> str:
    return hashlib.sha256(lesson_bytes(lesson)).hexdigest()
