"""The reading copy: a course as one static HTML file (`contract_v2` section 11).

`reading_copy` reads the frozen documents and nothing else. The page has no script, no link and no
outside resource, and its own policy forbids them. Every text of the documents is escaped.

- **Addressed**, once each: a shown sentence (`data-sentence`), a quote (`data-quote`) and a
  complexity row (`data-row`), with `data-lesson` and `data-block`. A sentence's element holds its
  text and nothing else; its address, label and credit line stand beside it. A reference quote's
  element has its sentence's address and `data-reference` (its place in `support_records`).
- **Marked as hidden**: what the product hides until a learner asks for it: answers, which option is
  right and why, hints, solutions, and the numbers an item was made from.
- **Left out**: the log, `completeness`, `needs_review`, a record's counters outside a `trace`,
  `claim_class`, the tags of 2.7 and what is read from them, and the kind of a question.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from html import escape
from typing import Any, Final

from app.learn.format3 import drawing
from app.learn.format3.document import (
    CourseDocument,
    LessonDocument,
    ShownBlock,
    ShownCheck,
    ShownCode,
    ShownComparison,
    ShownComplexity,
    ShownComplexityRow,
    ShownComputed,
    ShownCredit,
    ShownDerivation,
    ShownDiagram,
    ShownExample,
    ShownExercise,
    ShownFinding,
    ShownFormula,
    ShownGraph,
    ShownLab,
    ShownLink,
    ShownMatrix,
    ShownMisconception,
    ShownPaperComparison,
    ShownPlot,
    ShownPractice,
    ShownQuiz,
    ShownQuote,
    ShownRecord,
    ShownResearch,
    ShownSentence,
    ShownTrace,
    ShownWidget,
)
from app.learn.format3.drawing import figure
from app.learn.format3.expressions import (
    Expression,
    ExpressionError,
    Statement,
    parse_asymptotic,
    parse_exact,
    parse_general,
    parse_symbol,
)
from app.learn.format3.mathml import to_mathml
from app.learn.format3.models import Constant, SymbolEntry

HIDDEN: Final = "Hidden in the product until asked for"
SECTION_NAMES: Final = {
    "header": "Header",
    "core": "Core (Beginner)",
    "deeper": "Deeper (Intermediate)",
    "under_the_hood": "Under the hood (Advanced)",
    "research_exploration": "Research exploration",
    "summary": "Summary",
}
LABEL_NAMES: Final = {
    "teaching": "Teaching",
    "rule_of_thumb": "Rule of thumb: practitioner judgement, not evidence",
    "research": "Research",
    "example": "Example: made-up inputs, computed results",
    "computed": "Computed on the course's papers",
    "metadata": "Metadata",
    "practice": "Practice: made-up or computed numbers; not verified as fact",
    "gap": "Gap",
    "about": "About NOVARA",
}
_POLICY: Final = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
)
_STYLE: Final = """
body{font:16px/1.55 Georgia,serif;color:#1c1c1c;background:#fff;max-width:52rem;margin:2rem auto;
padding:0 1rem}
h1,h2,h3,h4,.note,.label,th,svg{font-family:system-ui,sans-serif}
h2{margin-top:3rem;border-top:3px solid #1c1c1c;padding-top:1rem}
h3{margin-top:2rem}
h4{margin:1.6rem 0 .3rem;font-size:.85rem;color:#444;font-weight:600}
.note,.label{font-size:.8rem;color:#555}
.label{margin-left:.4rem}
[data-sentence]::before{content:attr(data-block) "." attr(data-sentence) " ";font:.7rem monospace;
color:#6b6b6b}
[data-quote]{display:block;border-left:3px solid #888;margin:.5rem 0;padding-left:.8rem}
.hidden{border:1px dashed #8a6d00;padding:.4rem .8rem;margin:.6rem 0}
.hidden>.note{color:#6b5300}
pre,code{font:.85rem/1.45 monospace;white-space:pre-wrap;overflow-wrap:anywhere}
pre{background:#f5f5f3;padding:.7rem}
table{border-collapse:collapse;margin:.6rem 0;font-size:.9rem}
th,td{border:1px solid #bbb;padding:.25rem .5rem;text-align:left;vertical-align:top}
svg{max-width:100%;height:auto;font-size:11px;fill:#1c1c1c;display:block;margin:.6rem 0}
.axis{stroke:#666;fill:none}.line{fill:none;stroke-width:2}.node{fill:#e6e6e2;stroke:#666}
.cell{fill:#2b6cb0}
.s0{fill:#2b6cb0;stroke:#2b6cb0}.s1{fill:#b7561b;stroke:#b7561b}.s2{fill:#2f7d4f;stroke:#2f7d4f}
.s3{fill:#7b4fa3;stroke:#7b4fa3}.s4{fill:#8a6d00;stroke:#8a6d00}.s5{fill:#555;stroke:#555}
.s0.line,.s1.line,.s2.line,.s3.line,.s4.line,.s5.line{fill:none}
"""


def _t(value: Any) -> str:
    return escape(value if isinstance(value, str) else figure(value), quote=True)


def _data(value: Any) -> str:
    return f"<code>{_t(json.dumps(value, ensure_ascii=False))}</code>"


def _note(text: str) -> str:
    return f'<p class="note">{_t(text)}</p>'


def _markup_table(head: Iterable[str], rows: Iterable[Sequence[str]]) -> str:
    top = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{top}</tr></thead><tbody>{body}</tbody></table>"


def _table(head: Iterable[str], rows: Iterable[Sequence[str]]) -> str:
    """`head` holds text, `rows` markup."""
    return _markup_table(map(_t, head), rows)


def _list(items: Iterable[str], tag: str = "ul") -> str:
    return f"<{tag}>" + "".join(f"<li>{i}</li>" for i in items) + f"</{tag}>"


def _hidden(*parts: str) -> str:
    return f'<div class="hidden">{_note(HIDDEN)}{"".join(parts)}</div>'


def _math(text: str, parse: Callable[[str], Statement | Expression] = parse_general) -> str:
    """An expression as MathML with its source beside it."""
    shown = f"<code>{_t(text)}</code>"
    try:
        return f"{to_mathml(parse(text), text)} {shown}"
    except ExpressionError:  # never stored; the source still says what it is
        return shown


def _symbols(symbols: Sequence[SymbolEntry], constants: Sequence[Constant] = ()) -> str:
    out = ""
    if symbols:
        rows = [
            (_math(s.symbol, parse_symbol), _t(s.meaning), _t(s.kind), _t(s.units or ""))
            for s in symbols
        ]
        out += _table(("Symbol", "Meaning", "Kind", "Units"), rows)
    return out + (
        _table(("Constant", "Meaning"), [(_t(c.value), _t(c.meaning)) for c in constants])
        if constants
        else ""
    )


def _credit_lines(credits: Iterable[ShownCredit]) -> str:
    lines = []
    for credit in credits:
        if credit.line is not None:
            how = "Follows" if credit.relation == "follows" else "Credit"
            lines.append(_note(f"{how}: {credit.line}"))
    return "".join(lines)


def _record(record: ShownRecord, *, counters: bool = False) -> str:
    rows = [
        ("Function", _t(record.function)),
        *((f"Input {_t(k)}", _data(v)) for k, v in record.inputs.items()),
        ("Result", _data(record.outputs)),
        ("Decimals", _t(record.precision)),
    ]
    out = _table(("Computed", ""), rows)
    if counters and record.counters:
        counted = [
            (_t(c.step), _t(c.unit), _t(c.shape or ""), _t(c.value)) for c in record.counters
        ]
        out += _table(("Counted step", "Unit", "Entry", "Count"), counted)
    return out


class _Block:
    """One block of a lesson. `s(i)` writes sentence `i`; each is written exactly once."""

    def __init__(self, lesson_key: str, block: ShownBlock) -> None:
        self.block = block
        self._place = f'data-lesson="{_t(lesson_key)}" data-block="{_t(block.id)}"'

    def s(self, index: int) -> str:
        sentence = self.block.sentences[index]
        text = f'<span {self._place} data-sentence="{index}">{_t(sentence.text)}</span>'
        return text + self._beside(index, sentence)

    def _beside(self, index: int, sentence: ShownSentence) -> str:
        label = ""
        if sentence.support is not None:
            parts = ["Teaching", sentence.support, *(["synthesis"] if sentence.synthesis else [])]
            label = f'<span class="label">{_t(" · ".join(parts))}</span>'
        quoted = [
            f'<p class="note">Reference (passage {_t(r.passage_id)}): <q {self._place} '
            f'data-sentence="{index}" data-reference="{at}">{_t(r.reference_quote)}</q></p>'
            for at, r in enumerate(sentence.support_records or ())
            if r.reference_quote is not None
        ]
        return label + _credit_lines(sentence.credits or ()) + "".join(quoted)

    def every(self, start: int = 0) -> str:
        return "".join(f"<div>{self.s(i)}</div>" for i in range(start, len(self.block.sentences)))

    def quote(self, index: int, quote: ShownQuote, paper_id: str) -> str:
        where = "the abstract" if quote.abstract else f"passage {quote.passage_id}"
        text = f'<q {self._place} data-quote="{index}">{_t(quote.quote)}</q>'
        return text + _note(f"Quoted from {where} of arXiv:{paper_id}")

    def links(self, links: Sequence[ShownLink]) -> str:
        out = []
        for link in links:
            at = link.block if link.sentence is None else f"{link.block}.{link.sentence}"
            out.append(_note(f"bears on {at}: {link.relation}"))
        return "".join(out)

    def show(self) -> str:
        b = self.block
        part = "" if b.part is None else f" · part {b.part}"
        head = f"{b.id} · {SECTION_NAMES[b.section]}{part} · {LABEL_NAMES[b.label]}"
        return f"<section><h4>{_t(head)}</h4>{self._body()}{_credit_lines(b.credits)}</section>"

    def _body(self) -> str:
        b = self.block
        if isinstance(b, ShownPractice):
            return self._practice(b)
        if isinstance(b, ShownResearch):
            return (
                self.every() + self.quote(0, b, b.paper_id) + self._short(b) + self.links(b.links)
            )
        if isinstance(b, ShownFinding):
            return self._finding(b)
        if isinstance(b, ShownComparison):
            rows = [
                [self.s(i) for i in ([] if r.label is None else [r.label]) + r.cells]
                for r in b.rows
            ]
            return _markup_table([self.s(i) for i in b.header], rows)
        if isinstance(b, ShownPaperComparison):
            return self._from_papers(b)
        if isinstance(b, ShownDiagram):
            names = {n.id: f"{i}. {n.id}" for i, n in enumerate(b.nodes, start=1)}
            nodes = [f"<b>{_t(n.id)}</b> {self.s(n.text)}" for n in b.nodes]
            edges = [
                _t(f"{names[e.source]} → {names[e.to]}")
                + ("" if e.text is None else f": {self.s(e.text)}")
                for e in b.edges
            ]
            return drawing.diagram(b) + _list(nodes, "ol") + (_list(edges) if edges else "")
        if isinstance(b, ShownMisconception):
            return (
                f"<p><b>Wrong belief:</b> {self.s(b.belief)}</p>"
                f"<p><b>Correction:</b> {self.s(b.correction)}</p>"
            )
        if isinstance(b, ShownCode):
            return self._code(b)
        if isinstance(b, ShownFormula):
            math = f"<p>{_math(b.expression)}</p>"
            return math + _symbols(b.symbols, b.constants) + self.every()
        if isinstance(b, ShownDerivation):
            return self._derivation(b)
        if isinstance(b, ShownComplexity):
            return self._complexity(b)
        if isinstance(b, ShownWidget):
            inputs = [(_t(k), _data(v)) for k, v in b.inputs.items()]
            return _note(f"Interactive in the product: {b.widget}") + (
                _table(("Input", "Value"), inputs) + self.every()
            )
        if isinstance(b, ShownComputed):
            ranked = _list((_t(f"arXiv:{p}") for p in b.paper_ids), "ol")
            return _note(f"Ranked by {b.rule} for the query: {b.query}") + ranked + self.every()
        if b.kind == "disagreement":
            return self.every() + _note(f"Rests on: {', '.join(b.findings)}") + self.links(b.links)
        if b.kind == "steps":
            return _list((self.s(i) for i in range(len(b.sentences))), "ol")
        return self.every() + self._visual()

    def _visual(self) -> str:
        """The computed kinds: the caption came first, then the drawing and its values."""
        b = self.block
        if isinstance(b, ShownExample):
            return "".join(_record(r) for r in b.records)
        if isinstance(b, ShownTrace):
            states = [(_t(i), _data(state)) for i, state in enumerate(b.states)]
            return _record(b.record, counters=True) + _table(("State", "Value"), states)
        if isinstance(b, ShownPlot):
            rows = [
                (_t(s.name), _t(p.x.value), _t(p.y.value), _t(p.label or ""))
                for s in b.series
                for p in s.points
            ]
            values = _table(("Series", b.x_label, b.y_label, "Label"), rows)
            return drawing.plot(b) + values + "".join(_record(r) for r in b.records)
        if isinstance(b, ShownMatrix):
            grid = [
                (_t(label), *(_t(v) for v in row))
                for label, row in zip(b.row_labels, b.values.value, strict=True)
            ]
            values = _table(("", *b.column_labels), grid)
            return drawing.matrix(b) + values + "".join(_record(r) for r in b.records)
        if isinstance(b, ShownGraph):
            linked: dict[int, list[str]] = {n["id"]: [] for n in b.nodes}
            for source, to in b.edges:
                linked[source].append(str(to))
            nodes = [
                (
                    _t(n["id"]),
                    _t(n["x"]),
                    _t(n["y"]),
                    _t("" if n["visited"] is None else n["visited"]),
                    _t(", ".join(linked[n["id"]])),
                )
                for n in b.nodes
            ]
            values = _table(("Node", "x", "y", "Visit", "Links to"), nodes)
            return drawing.graph(b) + values + "".join(_record(r) for r in b.records)
        return ""

    def _short(self, b: ShownResearch | ShownFinding) -> str:
        return "" if b.short_name is None else _note(f"Short name: {b.short_name}")

    def _finding(self, b: ShownFinding) -> str:
        setup = [
            (name, ", ".join(values))
            for name, values in (
                ("Datasets", b.setup.datasets),
                ("Metric", [b.setup.metric] if b.setup.metric else []),
                ("Compared", b.setup.compared),
            )
            if values
        ]
        rest = [i for i in range(len(b.sentences)) if i not in (b.investigated, b.result)]
        return (
            _note(f"Finding: {b.role}")
            + f"<p><b>Investigated:</b> {self.s(b.investigated)}</p>"
            + (_table(("Setup", ""), [(_t(k), _t(v)) for k, v in setup]) if setup else "")
            + f"<p><b>Result:</b> {self.s(b.result)}</p>"
            + "".join(f"<div>{self.s(i)}</div>" for i in rest)
            + "".join(self.quote(i, q, b.paper_id) for i, q in enumerate(b.quotes))
            + self._short(b)
            + self.links(b.links)
        )

    def _from_papers(self, b: ShownPaperComparison) -> str:
        rows = []
        for label, cells in zip(b.row_labels, b.rows, strict=True):
            row = [_t(label)]
            for cell in cells:
                source = (
                    f"computed, record {cell.source.record}"
                    if cell.source.block is None
                    else f"{cell.source.block}, quote {cell.source.quote}"
                )
                row.append(f'{_t(cell.text)} <span class="label">{_t(source)}</span>')
            rows.append(row)
        return _table(b.header, rows) + "".join(_record(r) for r in b.records) + self.links(b.links)

    def _code(self, b: ShownCode) -> str:
        declared = [
            _note(
                f"{name}: {what.none}"
                if what.none is not None
                else f"{name} implements {what.algorithm}, variant {what.variant}"
            )
            for name, what in b.implements.items()
        ]
        return f"<pre>{_t(chr(10).join(b.lines))}</pre>" + "".join(declared)

    def _derivation(self, b: ShownDerivation) -> str:
        steps = _list(
            (f"{_math(s.expression)}<div>{self.s(s.justification)}</div>" for s in b.steps), "ol"
        )
        final = (
            f"<p>Final form: {_math(b.final.expression)}</p>"
            if b.final.expression is not None
            else _note(f"Final form: the formula of {b.final.block}")
        )
        return steps + final + _symbols(b.symbols, b.constants) + self.every(len(b.steps))

    def _complexity(self, b: ShownComplexity) -> str:
        names = [v.symbol for v in b.variables]
        about = f"{b.algorithm}" + ("" if b.variant is None else f", variant {b.variant}")
        if b.code_block is not None:
            about += f"; code: {b.code_block.function} in {b.code_block.block}"
        in_rows = {i for r in b.rows for i in (r.justification, r.not_applicable) if i is not None}
        first = [i for i in range(len(b.sentences)) if i not in {*in_rows, *b.assumptions}]
        ranges = [
            (_math(v.symbol, parse_symbol), _t(v.meaning), _t(f"{v.lower} to {v.upper or 'any'}"))
            for v in b.variables
        ]
        head = "".join(
            f"<th>{h}</th>"
            for h in ("Row", "Step", "Counts", "Cost", "Holds for", "Why", "Instance")
        )
        rows = "".join(self._row(r, names) for r in b.rows)
        return (
            _note(about)
            + "".join(f"<div>{self.s(i)}</div>" for i in first)
            + _table(("Variable", "Meaning", "Range"), ranges)
            + _symbols((), b.constants)
            + ("<p>Assumptions:</p>" + _list(map(self.s, b.assumptions)) if b.assumptions else "")
            + f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>"
        )

    def _row(self, r: ShownComplexityRow, names: list[str]) -> str:
        parse = parse_exact if r.form == "exact" else parse_asymptotic
        cost = "" if r.expression is None else _math(r.expression, lambda text: parse(text, names))
        counts = ", ".join(t for t in (r.component, r.unit, r.shape) if t is not None)
        case = [
            ("case", None if r.case is None else r.case.replace("_", " ")),
            ("growing", ", ".join(r.growing) if r.growing else None),
            ("distribution", r.distribution),
            ("", r.distribution_text),
            ("sequence", r.sequence),
            ("length", r.length_variable),
            ("operations", r.operation_sequence),
            ("starts from", r.initial_state),
            ("growth", r.growth_policy),
            ("converted from", r.converted_from),
            ("total of", ", ".join(r.total_of) if r.total_of else None),
        ]
        holds = "<br>".join(
            _t(f"{name}: {value}" if name else value) for name, value in case if value is not None
        )
        if r.factor is not None:
            holds += f"<br>factor: {_math(r.factor, lambda text: parse_exact(text, names))}"
        text = r.justification if r.not_applicable is None else r.not_applicable
        why = "" if text is None else self.s(text)
        if r.not_applicable is not None:
            why = f"Not applicable: {why}"
        instance = ""
        if r.instance is not None:
            values = ", ".join(f"{k} = {v}" for k, v in r.instance.values.items())
            shown = "" if r.instance.shown is None else f" ({r.instance.shown})"
            instance = _t(f"{values}: {r.instance.result}{shown}")
        cells = (_t(r.id), _t(r.step), _t(counts), cost, holds, why, instance)
        return (
            f'<tr {self._place} data-row="{_t(r.id)}">'
            + "".join(f"<td>{c}</td>" for c in cells)
            + "</tr>"
        )

    # --- practice ---
    def _made_from(self, b: ShownPractice) -> str:
        given = [(_t(g.value), _t(g.role)) for g in b.givens]
        records = "".join(_record(r) for r in b.records)
        return records + (_table(("Number", "Role"), given) if given else "")

    def _practice(self, b: ShownPractice) -> str:
        if isinstance(b, ShownCheck):
            answer = f"<p>{self.s(b.answer)}</p>"
            return f"<p>{self.s(b.question)}</p>" + _hidden(answer, self._made_from(b))
        if isinstance(b, ShownQuiz):
            pick = _note("More than one option may be right.") if b.multi_select else ""
            options = _list((self.s(o.text) for o in b.options), "ol")
            why = _list(
                (f"{'Right' if o.correct else 'Wrong'}: {self.s(o.why)}" for o in b.options), "ol"
            )
            return f"<p>{self.s(b.question)}</p>{pick}{options}" + _hidden(why, self._made_from(b))
        if isinstance(b, ShownExercise):
            steps = _list(
                (
                    self.s(s.sentence)
                    + ("" if s.expression is None else f"<div>{_math(s.expression)}</div>")
                    for s in b.solution
                ),
                "ol",
            )
            final = "" if b.final is None else f"<p>Final form: {_math(b.final)}</p>"
            hints = _hidden("<p>Hints</p>", _list(map(self.s, b.hints))) if b.hints else ""
            return (
                "".join(f"<div>{self.s(i)}</div>" for i in b.prompt)
                + _symbols(b.symbols)
                + hints
                + _hidden("<p>Solution</p>", steps, final, self._made_from(b))
            )
        assert isinstance(b, ShownLab)
        return (
            self.every()
            + _note(f"Starter: {b.starter.path}")
            + _note(f"Tests: {b.tests.path}")
            + _note(f"Command: {b.command}")
            + _hidden(_note(f"Solution: {b.solution.path}"), self._made_from(b))
        )


def _lesson(lesson: LessonDocument) -> str:
    header, footer = lesson.header, lesson.footer
    time = header.time_estimate
    facts = [
        f"{lesson.key}, version {lesson.version}",
        f"Written in a {lesson.writer}, drafted with an AI assistant",
        f"Support check of Teaching sentences: {lesson.support_state.replace('_', ' ')}",
        f"Prerequisites: {', '.join(lesson.prerequisites) or 'none'}",
        f"Time (estimate): {time.reading_minutes} min reading, "
        f"{time.practice_minutes} min practice",
    ]
    objectives = [f"{_t(SECTION_NAMES[o.level])}: {_t(o.text)}" for o in header.objectives]
    mechanisms = []
    for mechanism in header.mechanisms:
        text = _t(mechanism.name)
        if mechanism.credit is not None:
            text += f' <span class="label">credited: {_t(mechanism.credit)}</span>'
        text += "".join(_note(f"Not applicable: {w.reason}") for w in mechanism.not_applicable)
        mechanisms.append(text)
    counted = [
        (_t(name.replace("_", " ")), _t("none" if value is None else value))
        for name, value in footer.model_dump().items()
    ]
    return (
        f"<article><h2>{_t(lesson.title)}</h2>"
        + "".join(map(_note, facts))
        + f"<h3>Objectives</h3>{_list(objectives)}<h3>Mechanisms</h3>{_list(mechanisms)}"
        + _credit_lines(header.credits)
        + "".join(_Block(lesson.key, block).show() for block in lesson.blocks)
        + f"<h3>In this lesson</h3>{_table(('What', 'Count'), counted)}</article>"
    )


def reading_copy(course: CourseDocument, lessons: Mapping[str, LessonDocument]) -> str:
    """The page of a frozen course. The same documents give the same bytes."""
    parts = []
    body = []
    for part in course.outline:
        titles = [_t(lessons[key].title) for key in part.lessons]
        parts.append(_t(part.title) + (f": {_t(part.gap)}" if part.gap else _list(titles, "ol")))
        body += [_lesson(lessons[key]) for key in part.lessons]
    glossary = [
        (_t(t.term), _t(", ".join(t.variants)), _t(lessons[t.home].title)) for t in course.glossary
    ]
    title = f"NOVARA course: {course.topic}"
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{_POLICY}">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{_t(title)}</title><style>{_STYLE}</style></head><body><main>"
        f"<h1>{_t(title)}</h1>"
        + _note(f"Contract {course.contract_version}")
        + _note(f"Version {course.version_hash}")
        + f"<h2>Outline</h2>{_list(parts, 'ol')}"
        + "".join(body)
        + "<h2>Glossary</h2>"
        + _table(("Term", "Also", "Defined in"), glossary)
        + "<h2>Notation</h2>"
        + _symbols(course.notation)
        + "</main></body></html>\n"
    )
