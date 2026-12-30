"""Check a journey's lessons and write a page to read them on. Free: sends no request.

    python scripts/journey.py transformers            # check, then write the reading page
    python scripts/journey.py transformers --check    # check only

Opens the database read-only. A lesson with a serious fault is left off the page and the command
ends with an error.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.learn.format3.expressions import parse_general, parse_symbol  # noqa: E402
from app.learn.format3.mathml import to_mathml  # noqa: E402
from app.learn.journey.calc import Computed, compute  # noqa: E402
from app.learn.journey.models import (  # noqa: E402
    Calculation,
    Comparison,
    Diagram,
    Exercise,
    Formula,
    JourneyLesson,
    JourneyPlan,
    Misconception,
    Paper,
    Part,
    Prose,
    Steps,
)
from app.pipeline.journey import load_lessons, load_plan, open_world  # noqa: E402

JOURNEYS = ROOT / "data" / "curriculum" / "journeys"
LEVELS = {1: "Level 1 · The idea", 2: "Level 2 · How it works", 3: "Level 3 · Reading research"}
ROLES = {"analogy": "Analogy", "example": "Made-up example", "assumption": "Simplified here"}
EXERCISES = {
    "explain": "Explain it",
    "apply": "Try a new case",
    "scenario": "Find the cause",
    "calculate": "Work it out",
    "spot_the_error": "Spot the mistake",
    "read_the_paper": "Read the paper",
}
PHASES = {
    "preparation": "before the first question",
    "training": "during training",
    "use": "each time it is used",
    "both": "in training and in use",
}
CSS = """
:root{color-scheme:light;--page:#f9f9f7;--card:#fff;--ink:#0b0b0b;--soft:#52514e;--line:#e1e0d9;
--mark:#2a78d6;--wash:#eef4fc;--paper:#f4f3ee}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--page:#0d0d0d;--card:#1a1a19;
--ink:#fff;--soft:#c3c2b7;--line:#2c2c2a;--mark:#3987e5;--wash:#16222f;--paper:#22221f}}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);
font:1.0625rem/1.65 Georgia,"Times New Roman",serif}
main{max-width:43rem;margin:0 auto;padding:2.5rem 1.25rem 5rem}
h1{font-size:2.1rem;line-height:1.2;margin:.3rem 0 .6rem}h2,h3{line-height:1.3}
p{margin:0 0 .85rem}section,figure,details.q{margin:1.6rem 0}figure{margin-inline:0}
.ui,.tag,th,td,summary,svg text,dt{font-family:system-ui,-apple-system,"Segoe UI",sans-serif}
.ui{color:var(--soft);font-size:.9rem}.tag{display:block;font-size:.8rem;font-weight:600;
color:var(--soft);margin:0 0 .4rem}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1.1rem 1.25rem}
.aside{border-left:3px solid var(--line);padding-left:1.1rem}.box>:last-child,
.aside>:last-child{margin-bottom:0}
.paper{background:var(--paper)}blockquote{margin:0 0 .9rem;font-style:italic}
dl{margin:0;display:grid;grid-template-columns:8.5rem 1fr;gap:.5rem 1rem}
dt{font-size:.88rem;font-weight:600;color:var(--soft);padding-top:.2rem}dd{margin:0}
@media(max-width:34rem){dl{grid-template-columns:1fr;gap:.1rem}dd{margin-bottom:.6rem}}
.wide{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.92rem;
font-variant-numeric:tabular-nums;margin:.4rem 0 1rem}
th,td{text-align:left;padding:.4rem .6rem;border-bottom:1px solid var(--line)}
th{color:var(--soft);font-weight:600}td.n,th.n{text-align:right}td.n{white-space:nowrap}
tr.sum td{font-weight:700}
svg{display:block;width:100%;min-width:30rem;height:auto;margin:.4rem 0 1rem}
svg text{fill:var(--ink);
font-size:14px}svg .dim{fill:var(--soft);font-size:12.5px}.bar,.dot{fill:var(--mark)}
.axis{stroke:var(--soft);stroke-width:1;fill:none}.ring{fill:var(--card);stroke:var(--mark);stroke-width:3}
.node{fill:var(--wash);stroke:var(--mark);stroke-width:1}.flow{stroke:var(--soft);
stroke-width:1.5;fill:none}.tip{fill:var(--soft)}
a{color:var(--mark)}article{border-top:1px solid var(--line);margin-top:3.5rem;
padding-top:2rem}
summary{cursor:pointer;font-size:.92rem;font-weight:600;color:var(--mark);padding:.25rem 0}
summary:focus-visible{outline:2px solid var(--mark);outline-offset:3px}
.q p.ask{font-weight:600}ol.plan{padding-left:2.2rem}ol.plan li{margin:.25rem 0}
"""


def readable(quote: str) -> str:
    """The quote without the paper's typesetting codes for symbols; its words stay as they are."""
    plain = re.sub(r"\$([^$]*)\$", lambda m: re.sub(r"[{}\\]", "", m[1]), quote)
    return re.sub(r" \.$", ".", plain)


def paragraphs(sentences: Sequence[str]) -> str:
    return "".join(f"<p>{escape(s)}</p>" for s in sentences)


def number(value: float, decimals: int) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.{decimals}f}"


def svg(width: int, height: int, label: str, body: str) -> str:
    drawn = f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="{label}">{body}</svg>'
    return f'<div class="wide">{drawn}</div>'


def bars(block: Calculation, done: Computed) -> str:
    # Room for the longest label, at about 8 units a character; the bars get what is left.
    left = max(100, 20 + 8 * max(len(i.label) for i in block.items))
    width, row = 430 - left, 44
    top = max([abs(v) for v in done.results] + [1.0])
    out = []
    for i, (item, value) in enumerate(zip(block.items, done.results, strict=True)):
        y = 30 + i * row
        shown = number(value, block.decimals)
        given = " · ".join(number(v, 2) for v in item.values)
        long = max(3.0, width * abs(value) / top)
        out.append(
            f'<g><title>{escape(item.label)}: {shown}</title><text x="{left - 12}" y="{y + 16}"'
            f' text-anchor="end">{escape(item.label)}</text>'
            f'<path class="bar" d="M{left} {y}h{long - 4:.1f}'
            f'q4 0 4 4v14q0 4 -4 4h-{long - 4:.1f}z"/>'
            f'<text x="{left + long + 8:.1f}" y="{y + 16}">{shown}</text>'
            f'<text class="dim" x="560" y="{y + 16}" text-anchor="end">{escape(given)}</text></g>'
        )
    height = 30 + row * len(block.items)
    name = "share" if block.function == "shares" else block.function
    head = (
        f'<text class="dim" x="{left}" y="16">{name}</text>'
        f'<text class="dim" x="560" y="16" text-anchor="end">'
        f"{escape(' · '.join(block.columns) or 'value')}</text>"
        f'<path class="axis" d="M{left} 24V{height - 8}"/>'
    )
    label = escape(block.question, quote=True)
    return svg(580, height, label, head + "".join(out))


def plane(block: Calculation, done: Computed) -> str:
    """Items with two values as points; the blend (or the query) as an open ring."""
    points = [(i.label, i.values, False) for i in block.items]
    if done.total:
        points.append(("the blend", list(done.total), True))
    elif block.query is not None:
        points.append((block.query.label, block.query.values, True))
    top = max(1.0, *(abs(v) for _, values, _ in points for v in values)) * 1.15
    low = 0.0 if all(v >= 0 for _, values, _ in points for v in values) else -top

    def x(v: float) -> float:
        return 60 + 460 * (v - low) / (top - low)

    def y(v: float) -> float:
        return 290 - 260 * (v - low) / (top - low)

    names = block.columns or ["first value", "second value"]
    out = [
        '<path class="axis" d="M60 20V290H530"/>',
        f'<text class="dim" x="530" y="312" text-anchor="end">more {escape(names[0])}</text>',
        f'<text class="dim" x="60" y="12">more {escape(names[1])}</text>',
    ]
    if block.function == "cosine":  # cosine compares directions, so the directions are drawn
        out += [
            f'<path class="axis" d="M{x(0):.1f} {y(0):.1f}L{x(a):.1f} {y(b):.1f}"/>'
            for _, (a, b), _ in points
        ]
    for label, (a, b), special in points:
        kind = 'class="ring" r="8"' if special else 'class="dot" r="6"'
        where = f"{number(a, block.decimals)}, {number(b, block.decimals)}"
        # About 8 units a character: a long label near the right edge goes to the left of its dot.
        left = x(a) + 13 + 8 * len(f"{label} ({where})") > 600 and x(a) > 300
        side = f'x="{x(a) - 13:.1f}" text-anchor="end"' if left else f'x="{x(a) + 13:.1f}"'
        out.append(
            f"<g><title>{escape(label)}: {where}</title>"
            f'<circle {kind} cx="{x(a):.1f}" cy="{y(b):.1f}"/>'
            f'<text {side} y="{y(b) + (-12 if left else 5):.1f}">{escape(label)}'
            f' <tspan class="dim">({where})</tspan></text></g>'
        )
    label = escape(block.question, quote=True)
    return svg(600, 320, label, "".join(out))


def table(block: Calculation, done: Computed) -> str:
    """Every number behind the picture, so it can be followed by hand."""
    names = block.columns or [f"value {i + 1}" for i in range(len(block.items[0].values))]
    d = block.decimals

    def row(cells: Sequence[str], kind: str = "td", css: str = "") -> str:
        first, *rest = cells
        body = "".join(f'<{kind} class="n">{c}</{kind}>' for c in rest)
        return f"<tr{css}><{kind}>{first}</{kind}>{body}</tr>"

    if block.function == "blend":
        # Weights that add up to 1 are shares; otherwise the lists are simply added.
        shares = abs(sum(block.weights) - 1) < 0.02
        amount = "share" if shares else "times"
        rows = [row(["", amount, *(f"{amount} × {escape(n)}" for n in names)], "th")]
        for item, weight, parts in zip(block.items, block.weights, done.parts, strict=True):
            sums = [
                f"{number(weight, d)} × {number(v, d)} = {number(p, d)}"
                for v, p in zip(item.values, parts, strict=True)
            ]
            rows.append(row([escape(item.label), number(weight, d), *sums]))
        rows.append(row(["added up", "", *(number(t, d) for t in done.total)], css=' class="sum"'))
    else:
        rows = [row(["", *(escape(n) for n in names), "result"], "th")]
        if block.query is not None:
            rows.append(
                row([escape(block.query.label), *(number(v, d) for v in block.query.values), ""])
            )
        rows += [
            row([escape(i.label), *(number(v, d) for v in i.values), number(r, d)])
            for i, r in zip(block.items, done.results, strict=True)
        ]
    return f'<div class="wide"><table>{"".join(rows)}</table></div>'


def heat(block: Calculation, done: Computed) -> str:
    values = done.results or tuple(block.weights)
    top = max([abs(v) for v in values] + [1e-9])
    wide = 560 / len(values)
    out = []
    for i, (item, v) in enumerate(zip(block.items, values, strict=True)):
        x = 10 + i * wide
        out.append(
            f'<rect class="bar" x="{x:.1f}" y="8" width="{wide - 2:.1f}" height="30" rx="4"'
            f' fill-opacity="{0.12 + 0.88 * abs(v) / top:.2f}"/>'
            f'<text x="{x + wide / 2:.1f}" y="60" text-anchor="middle">{escape(item.label)}</text>'
            f'<text class="dim" x="{x + wide / 2:.1f}" y="78" text-anchor="middle">'
            f"{number(v, block.decimals)}</text>"
        )
    label = escape(block.question, quote=True)
    return svg(580, 88, label, "".join(out))


def diagram(block: Diagram) -> str:
    """The nodes from top to bottom. An arrow between neighbours carries its label beside it; any
    other goes round the right-hand side, further out the longer it is."""
    step = 92
    at = {n.id: 10 + i * step for i, n in enumerate(block.nodes)}
    far = [e for e in block.edges if at[e.target] - at[e.source] != step]
    width = 330 if far else 440
    middle, edge = 60 + width // 2, 60 + width
    out = [
        '<defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8"'
        ' markerHeight="8" orient="auto"><path class="tip" d="M0 0L8 4L0 8z"/></marker></defs>'
    ]
    for n in block.nodes:
        out.append(
            f'<rect class="node" x="60" y="{at[n.id]}" width="{width}" height="46" rx="8"/>'
            f'<text x="{middle}" y="{at[n.id] + 28}" text-anchor="middle">{escape(n.text)}</text>'
        )
    for e in block.edges:
        a, b = at[e.source], at[e.target]
        if e not in far:
            path, x, y = f"M{middle} {a + 46}V{b - 2}", middle + 14, a + 74
        else:
            start, end = (a + 31, b + 15) if b > a else (a + 15, b + 31)
            out_by = edge + 20 + 22 * abs(b - a) // step
            path = f"M{edge} {start}C{out_by + 14} {start} {out_by + 14} {end} {edge + 2} {end}"
            x, y = out_by + 10, (start + end) // 2 + 4
        out.append(f'<path class="flow" marker-end="url(#tip)" d="{path}"/>')
        if e.text:
            out.append(f'<text class="dim" x="{x}" y="{y}">{escape(e.text)}</text>')
    label = escape(block.caption, quote=True)
    return svg(600, at[block.nodes[-1].id] + 56, label, "".join(out))


def calculation(block: Calculation) -> str:
    done = compute(block)
    drawn = {"bars": bars, "plane": plane, "heat": heat}.get(block.view)
    picture = drawn(block, done) if drawn else ""
    # The bars carry every number already; any other view keeps its table in sight.
    detail = "" if block.view == "bars" else table(block, done)
    return (
        f'<figure class="box"><span class="tag">Made-up numbers, calculated here</span>'
        f"<p><strong>{escape(block.question)}</strong></p>{picture}{detail}"
        f"{paragraphs(block.sentences)}</figure>"
    )


def symbol_list(block: Formula) -> str:
    rows = "".join(
        f"<dt>{to_mathml(parse_symbol(s.symbol), s.symbol)}</dt><dd>{escape(s.meaning)}</dd>"
        for s in block.symbols
    )
    return f"<dl>{rows}</dl>"


def definitions(rows: Sequence[tuple[str, str]]) -> str:
    return "<dl>" + "".join(f"<dt>{escape(a)}</dt><dd>{escape(b)}</dd>" for a, b in rows) + "</dl>"


def show(block: object, plan: JourneyPlan, titles: dict[str, str]) -> str:
    if isinstance(block, Prose):
        body = paragraphs(block.sentences)
        if block.heading:
            body = f"<h2>{escape(block.heading)}</h2>{body}"
        if block.role == "explanation":
            return f"<section>{body}</section>"
        return (
            f'<section class="aside"><span class="tag">{ROLES[block.role]}</span>{body}</section>'
        )
    if isinstance(block, Steps):
        return f"<ol>{''.join(f'<li>{escape(s)}</li>' for s in block.sentences)}</ol>"
    if isinstance(block, Comparison):
        head = "".join(f"<th>{escape(c)}</th>" for c in block.header)
        rows = "".join(
            f"<tr>{''.join(f'<td>{escape(c)}</td>' for c in r)}</tr>" for r in block.rows
        )
        return f'<div class="wide"><table><tr>{head}</tr>{rows}</table></div>'
    if isinstance(block, Diagram):
        caption = f'<p class="ui">{escape(block.caption)}</p>'
        return f'<figure class="box">{diagram(block)}{caption}</figure>'
    if isinstance(block, Calculation):
        return calculation(block)
    if isinstance(block, Formula):
        shown = to_mathml(parse_general(block.expression), block.expression)
        return (
            f'<figure class="box"><p><strong>{escape(block.question)}</strong></p>'
            f'<p style="font-size:1.3em">{shown}</p>'
            f"{symbol_list(block)}<br>"
            f"{paragraphs(block.sentences)}</figure>"
        )
    if isinstance(block, Part):
        label = next(c.label for c in plan.components if c.id == block.component)
        rows = [
            ("Receives", block.receives),
            ("Does", block.does),
            ("Passes on", block.passes_on),
            ("Why it is there", block.purpose),
            ("Without it", block.without),
        ]
        return (
            f'<section class="box"><p><strong>{escape(label)}</strong> '
            f'<span class="ui">works {PHASES[block.phase]}</span></p>{definitions(rows)}</section>'
        )
    if isinstance(block, Paper):
        rows = [
            ("The authors say", " ".join(block.says)),
            ("In plain words", " ".join(block.plain)),
            ("Why it matters", block.matters),
            ("Where it fits", block.connects),
        ]
        if block.limits:
            rows.append(("Limits", block.limits))
        source = titles.get(block.source, "")
        return (
            f'<section class="box paper"><span class="tag">From the paper: {escape(source)}</span>'
            f"<blockquote>“{escape(readable(block.quote))}”</blockquote>{definitions(rows)}</section>"
        )
    if isinstance(block, Misconception):
        rows = [
            ("Easy to believe", block.belief),
            ("Because", block.tempting),
            ("In fact", block.truth),
        ]
        return (
            '<section class="box"><span class="tag">A common misunderstanding</span>'
            f"{definitions(rows)}</section>"
        )
    assert isinstance(block, Exercise)
    return (
        f'<section class="box q"><span class="tag">{EXERCISES[block.type]}</span>'
        f'<p class="ask">{escape(block.question)}</p>'
        f"<details><summary>Hint</summary><p>{escape(block.hint)}</p></details>"
        f"<details><summary>Answer, and why</summary><p>{escape(block.answer)}</p>"
        f"<p>{escape(block.why)}</p></details></section>"
    )


def lesson_html(plan: JourneyPlan, lesson: JourneyLesson, titles: dict[str, str]) -> str:
    planned = plan.lesson(lesson.id)
    count = plan.lessons.index(planned) + 1
    out = [
        f'<article id="{lesson.id}"><p class="ui">{escape(plan.title)} · {LEVELS[planned.level]}'
        f" · Lesson {count} of {len(plan.lessons)}</p><h1>{escape(lesson.title)}</h1>"
    ]
    for block in lesson.blocks:
        body = show(block, plan, titles)
        if block.layer == "deeper":
            body = f"<details><summary>Going deeper (you can skip this)</summary>{body}</details>"
        out.append(body)
    terms = [(plan.concept(t.concept).label, t.meaning) for t in lesson.terms]
    out.append(
        f"<section><h2>New words in this lesson</h2>{definitions(terms)}</section></article>"
    )
    return "".join(out)


def page(plan: JourneyPlan, lessons: Sequence[JourneyLesson], titles: dict[str, str]) -> str:
    written = {x.id for x in lessons}
    contents = []
    for level, name in LEVELS.items():
        items = []
        for number, x in enumerate(plan.lessons, 1):
            if x.level != level:
                continue
            title = escape(x.title)
            shown = (
                f'<a href="#{x.id}">{title}</a>' if x.id in written else f"{title} (not written)"
            )
            items.append(f'<li value="{number}">{shown}</li>')
        contents.append(f'<h3>{name}</h3><ol class="plan">{"".join(items)}</ol>')
    basics = [(c.label, c.meaning) for c in plan.concepts if c.basics is not None]
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(plan.title)}</title><style>{CSS}</style></head><body><main>"
        f'<header id="top"><h1>{escape(plan.title)}: from the idea to the paper</h1>'
        '<p class="ui">Written by an AI. Quotes are checked word for word against the papers, and '
        "calculations are done by a program. The explanations have not been checked by an "
        f"independent expert.</p>{''.join(contents)}"
        f'<section class="box"><span class="tag">Before you start, you should know these</span>'
        f"{definitions(basics)}</section></header>"
        f"{''.join(lesson_html(plan, x, titles) for x in lessons)}</main></body></html>\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("topic")
    parser.add_argument("--check", action="store_true", help="write no page")
    parser.add_argument("--db", type=Path, default=ROOT / "data" / "app.db")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    plan = load_plan(JOURNEYS, args.topic)
    lessons = load_lessons(JOURNEYS, plan)
    engine = create_engine(f"sqlite:///file:{args.db.resolve()}?mode=ro&uri=true")
    ready = []
    failed = False
    with Session(engine) as session:
        world = open_world(session, plan, [])
        for lesson in lessons.values():
            faults = world.check(plan, lesson)
            serious = [f for f in faults if f.severity == "serious"]
            failed = failed or bool(serious)
            print(f"{lesson.id}: {'held back' if serious else 'passes the program checks'}")
            for fault in faults:
                print(f"  {fault.severity}: {fault.where} ({fault.rule}): {fault.message}")
            if not serious:
                ready.append(lesson)
        titles = {
            f"p{p.passage_id}": paper.facts.title
            + (f" ({day.year})" if (day := paper.metadata.published_on) else "")
            for paper in world.papers.values()
            for p in paper.passages
        }
    if not args.check and ready:
        out = args.out or ROOT / "data" / "release" / "reading" / f"{args.topic}-journey.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page(plan, ready, titles), encoding="utf-8")
        print(f"wrote {out}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
