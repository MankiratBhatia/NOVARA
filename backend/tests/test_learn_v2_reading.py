"""V2-4a E5: the reading copy (`contract_v2` section 11)."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.learn.format3 import drawing
from app.learn.format3.assemble import shown_quotes
from app.learn.format3.document import (
    LessonDocument,
    ShownComplexity,
    ShownDiagram,
    ShownEdge,
    ShownPlot,
)
from app.learn.format3.reading import HIDDEN, reading_copy
from app.pipeline.course3_build import Course3BuildReport
from tests import learn_v2_course as course
from tests import learn_v2_world as world
from tests.learn_v2_world import LESSON

VOID = {"meta", "br"}
ALLOWED = {
    *("html", "head", "meta", "title", "style", "body", "main", "article", "section", "h1", "h2"),
    *("h3", "h4", "p", "div", "span", "b", "q", "ul", "ol", "li", "pre", "code", "br"),
    *("table", "thead", "tbody", "tr", "th", "td"),
    *("svg", "defs", "marker", "path", "rect", "line", "circle", "polyline", "text"),
    *("math", "semantics", "annotation", "mi", "mn", "mo", "mrow", "mspace"),
    *("mfrac", "msqrt", "msub", "msup", "munder", "munderover"),
}
Address = tuple[str, str, str, str]  # lesson, block, which, value


@dataclass
class _Element:
    tag: str
    attributes: dict[str, str | None]
    text: str = ""
    children: int = 0
    hidden: bool = False


@dataclass
class Page(HTMLParser):
    """Every element of a page, checked for balance, with the addressed ones kept."""

    open: list[_Element] = field(default_factory=list)
    addressed: dict[Address, _Element] = field(default_factory=dict)
    seen: Counter[str] = field(default_factory=Counter)
    text: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__(convert_charrefs=True)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.seen[tag] += 1
        given = dict(attrs)
        assert len(given) == len(attrs), "an attribute twice"
        inside = bool(self.open) and self.open[-1].hidden
        element = _Element(tag, given, hidden=inside or given.get("class") == "hidden")
        for outer in self.open:
            outer.children += 1
        for which in ("sentence", "quote", "row", "reference"):
            value = given.get(f"data-{which}")
            if which == "sentence" and "data-reference" in given:
                continue  # a reference quote names its sentence, and is not it
            if which == "reference" and value is not None:
                value = f"{given['data-sentence']}.{value}"
            if value is not None:
                key = (str(given["data-lesson"]), str(given["data-block"]), which, value)
                assert key not in self.addressed, key
                self.addressed[key] = element
        if tag not in VOID:
            self.open.append(element)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.open.pop()

    def handle_endtag(self, tag: str) -> None:
        assert self.open.pop().tag == tag

    def handle_data(self, data: str) -> None:
        for element in self.open:
            element.text += data
        self.text.append(data)


def parse(html: str) -> Page:
    page = Page()
    page.feed(html)
    page.close()
    assert page.open == []
    return page


@pytest.fixture
def report(db_session: Session, db_engine: Engine, tmp_path: Path) -> Course3BuildReport:
    course.seed(db_session)
    world.write(tmp_path / "data", course.contents())
    return course.run(db_session, db_engine, tmp_path / "data")


@pytest.fixture
def html(report: Course3BuildReport) -> str:
    return reading_copy(report.document, report.lessons)


def expected(lesson: LessonDocument) -> dict[Address, str]:
    out: dict[Address, str] = {}
    for block in lesson.blocks:
        for at, sentence in enumerate(block.sentences):
            out[lesson.key, block.id, "sentence", str(at)] = sentence.text
        for at, quote in enumerate(shown_quotes(block)):
            out[lesson.key, block.id, "quote", str(at)] = quote.quote
    return out


def test_every_sentence_and_quote_is_addressed_once_and_nothing_else(
    report: Course3BuildReport, html: str
) -> None:
    page = parse(html)
    wanted = {k: v for lesson in report.lessons.values() for k, v in expected(lesson).items()}
    rows = {
        (lesson.key, b.id, "row", r.id)
        for lesson in report.lessons.values()
        for b in lesson.blocks
        if isinstance(b, ShownComplexity)
        for r in b.rows
    }
    assert rows
    texts = {k: e for k, e in page.addressed.items() if k[2] != "row"}
    assert {k: e.text for k, e in texts.items()} == wanted
    assert all(e.children == 0 for e in texts.values())  # the text of one element
    assert set(page.addressed) - set(texts) == rows


def test_the_page_runs_nothing_and_loads_nothing(html: str) -> None:
    page = parse(html)
    assert set(page.seen) <= ALLOWED
    assert "default-src 'none'" in html
    html = html.replace("http://www.w3.org/1998/Math/MathML", "")  # a namespace: a name, not a link
    assert not re.search(r"\son\w+=|href|src=|url\((?!#)|@import|javascript:|https?://", html)


def test_what_the_product_hides_is_marked(html: str) -> None:
    page = parse(html)

    def hidden(block: str) -> set[str]:
        return {k[3] for k, e in page.addressed.items() if k[1] == block and e.hidden}

    assert hidden("p1") == {"1"}  # the answer
    assert hidden("q1") == {"2", "4", "6"}  # each `why`
    assert hidden("e1") == {"1", "2", "3"}  # the hint and the solution
    assert hidden("b1") == hidden("f1") == set()
    marked = [e for e in page.addressed.values() if e.hidden]
    assert len(marked) == 1 + 3 + 3 + 3  # and the closing quiz's
    assert html.count(HIDDEN) == html.count('class="hidden"')
    assert "solution.py" not in re.sub(r'<div class="hidden">.*?</div>', "", html)


def test_what_a_reader_is_never_shown(report: Course3BuildReport, html: str) -> None:
    page = parse(html)
    text = " ".join(page.text)
    lesson = report.lessons[LESSON]
    assert lesson.completeness and lesson.needs_review
    for word in ("needs_review", "needs review", "incomplete", "objective_untaught", "duty_missing",
                 "completeness", "support_consulted", "claim_class", "plain_steps", "taught_by",
                 "assessed_by", "D1"):  # fmt: skip
        assert word not in text, word
    assert "explanation" not in text and "definition" not in text
    # A record's counters are shown in a trace and nowhere else.
    traces = sum(b.kind == "trace" and bool(b.record.counters) for b in lesson.blocks)
    assert html.count("Counted step") == traces


def test_what_a_reader_is_told(report: Course3BuildReport, html: str) -> None:
    text = " ".join(parse(html).text)
    for words in (
        report.document.version_hash,
        "contract_v2",
        "drafted with an AI assistant",
        "Support check of Teaching sentences: not checked",
        "(estimate)",
        "Not applicable: nothing to draw",
        "Credit: GripLoop, Ada Quill (2021), arXiv:2101.00001",
        "Follows: Oldknot, Cy Marsh (1950). Not on arXiv; OpenAlex record W77",
        "bears on b1: illustrates",
        "Teaching · standard · synthesis",
        "Rule of thumb",
        "rope radius",
        "bights",
    ):
        assert words in text, words
    assert text.count("Credit: GripLoop") == 1


def test_expressions_and_visuals_stand_beside_their_source(html: str) -> None:
    assert "<math" in html and "<code>y = 2 * x</code>" in html
    page = parse(html)
    assert page.seen["svg"] == 4  # the diagram, the plot, the matrix and the graph


HOSTILE = "<img src=x onerror=alert(1)></span><script>alert(1)</script>\"'&"


def test_text_of_the_documents_is_never_markup(report: Course3BuildReport, html: str) -> None:
    """Whatever a document holds, at every place that holds text."""
    lesson = report.lessons[LESSON]

    def spoil(value: object, key: str = "") -> object:
        if isinstance(value, dict):
            return {k: spoil(v, k) for k, v in value.items()}
        if isinstance(value, list):
            return [spoil(v, key) for v in value]
        free = {"text", "title", "line", "reason", "meaning", "x_label", "y_label", "algorithm",
                "query", "row_labels", "column_labels", "header", "quote", "short_name", "metric",
                "compared", "units", "lines", "name", "step", "reference_quote"}  # fmt: skip
        return f"{value}{HOSTILE}" if isinstance(value, str) and key in free else value

    spoilt = LessonDocument.model_validate(spoil(lesson.model_dump()), strict=False)
    page = parse(reading_copy(report.document, {**report.lessons, LESSON: spoilt}))
    assert set(page.seen) <= ALLOWED
    wanted = expected(spoilt)
    assert {k: e.text for k, e in page.addressed.items() if k[0] == LESSON and k[2] != "row"} == (
        wanted
    )


def test_a_reference_quote_has_its_own_address(report: Course3BuildReport) -> None:
    """DR-23: beside its sentence, by its place among all the support records, as inert text."""
    lesson = report.lessons[LESSON]
    raw = lesson.model_dump()
    block, at = next(
        (b, i)
        for b in raw["blocks"]
        if b["label"] == "teaching"
        for i, s in enumerate(b["sentences"])
        if not s["synthesis"]
    )
    quote = f"A quoted reference.{HOSTILE}"
    block["sentences"][at] |= {
        "support": "referenced",
        "support_checked": True,
        "support_records": [
            {"passage_id": 7},
            {"passage_id": 8, "reference_quote": quote, "char_start": 0, "char_end": len(quote)},
        ],
    }
    changed = LessonDocument.model_validate(raw, strict=False)
    page = parse(reading_copy(report.document, {**report.lessons, LESSON: changed}))
    found = {k: e for k, e in page.addressed.items() if k[2] == "reference"}
    assert {k: e.text for k, e in found.items()} == {
        (LESSON, block["id"], "reference", f"{at}.1"): quote
    }
    sentence = page.addressed[(LESSON, block["id"], "sentence", str(at))]
    assert sentence.text == block["sentences"][at]["text"]


@pytest.mark.parametrize(
    "values", [(0, 0), (-3, 5), (1e308, -1e308), (1, 1e-300)], ids=["same", "sign", "huge", "tiny"]
)
@pytest.mark.parametrize("kind", ["scatter", "line", "bar", "vectors"])
def test_a_plot_is_drawn_inside_its_frame(
    report: Course3BuildReport, values: tuple[float, float], kind: str
) -> None:
    drawn = next(b for b in report.lessons[LESSON].blocks if isinstance(b, ShownPlot))
    first = drawn.series[0].points[0]
    points = [
        first.model_copy(
            update={
                "x": first.x.model_copy(update={"value": value}),
                "y": first.y.model_copy(update={"value": value}),
                "label": "p",
            }
        )
        for value in values
    ]
    series = [drawn.series[0].model_copy(update={"points": points})] * 2
    svg = drawing.plot(drawn.model_copy(update={"series": series, "plot_type": kind}))
    assert "nan" not in svg and "inf" not in svg
    places = [float(n) for n in re.findall(r' (?:cx|cy|x1|x2|y1|y2|x|y)="([^"]+)"', svg)]
    assert places and all(-1 <= n <= drawing.WIDTH for n in places)


@pytest.mark.parametrize("nodes", [2, 9, 60])
def test_a_long_arc_stays_inside_the_frame(report: Course3BuildReport, nodes: int) -> None:
    shown = next(b for b in report.lessons[LESSON].blocks if isinstance(b, ShownDiagram))
    many = [shown.nodes[0].model_copy(update={"id": f"n{i}"}) for i in range(nodes)]
    ends = [("n0", f"n{nodes - 1}"), (f"n{nodes - 1}", "n0"), ("n0", "n0")]
    edges = [ShownEdge.model_validate({"from": a, "to": b, "text": None}) for a, b in ends]
    svg = drawing.diagram(shown.model_copy(update={"nodes": many, "edges": edges}))
    arcs = re.findall(r'd="M(\d+) \d+C(-?\d+) ', svg)
    assert len(arcs) == 3
    for side, far in arcs:
        assert 0 <= int(side) + 0.75 * (int(far) - int(side)) <= drawing.WIDTH


def test_a_converted_row_shows_its_factor_as_an_expression(report: Course3BuildReport) -> None:
    lesson = report.lessons[LESSON]
    shown = next(b for b in lesson.blocks if isinstance(b, ShownComplexity))
    rows = [shown.rows[0].model_copy(update={"converted_from": "r0", "factor": "4 * n"})]
    changed = [
        b if b is not shown else shown.model_copy(update={"rows": rows}) for b in lesson.blocks
    ]
    page = reading_copy(
        report.document,
        {**report.lessons, LESSON: lesson.model_copy(update={"blocks": changed})},
    )
    assert re.search(r"factor: <math.*?</math> <code>4 \* n</code>", page)
