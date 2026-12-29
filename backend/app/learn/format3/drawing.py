"""The visuals of a reading copy as SVG, from the values a document holds (`contract_v2` 6.5, 11).

Every drawing stands beside a table of the same values. Colours come from the page's style sheet by
class name. Every text that comes from a document is escaped here.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from typing import Any, Final

from app.learn.format3.document import ShownDiagram, ShownGraph, ShownMatrix, ShownPlot

WIDTH: Final = 480
HEIGHT: Final = 300
_MARGIN: Final = 48


def figure(value: Any) -> str:
    """A number as the document holds it."""
    return repr(value) if isinstance(value, float) else str(value)


def _n(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _svg(body: Sequence[str], label: str, height: int = HEIGHT) -> str:
    return (
        f'<svg viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}" role="img"'
        f' aria-label="{escape(label, quote=True)}">{"".join(body)}</svg>'
    )


def _text(x: float, y: float, text: str, anchor: str = "middle") -> str:
    return f'<text x="{_n(x)}" y="{_n(y)}" text-anchor="{anchor}">{escape(text)}</text>'


def _line(x1: float, y1: float, x2: float, y2: float, kind: str) -> str:
    return f'<line class="{kind}" x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}"/>'


class _Scale:
    """Values to pixels along one axis. One value, or equal ones, sit in the middle."""

    def __init__(self, values: Sequence[float], start: float, end: float) -> None:
        self.low, self.high = min(values), max(values)
        self._start, self._end = start, end

    def __call__(self, value: float) -> float:
        # Halved first, so that two huge values of opposite sign do not overflow.
        span = self.high / 2 - self.low / 2
        share = (value / 2 - self.low / 2) / span if span else 0.5
        return self._start + share * (self._end - self._start)


def _axes(x: _Scale, y: _Scale, x_label: str, y_label: str) -> list[str]:
    bottom, right = HEIGHT - _MARGIN, WIDTH - _MARGIN
    return [
        _line(_MARGIN, bottom, right, bottom, "axis"),
        _line(_MARGIN, _MARGIN, _MARGIN, bottom, "axis"),
        _text(x(x.low), bottom + 16, figure(x.low)),
        *([_text(x(x.high), bottom + 16, figure(x.high))] if x.high != x.low else []),
        _text(_MARGIN - 6, y(y.low), figure(y.low), "end"),
        *([_text(_MARGIN - 6, y(y.high), figure(y.high), "end")] if y.high != y.low else []),
        _text(WIDTH / 2, HEIGHT - 8, x_label),
        _text(8, 20, y_label, "start"),
    ]


def plot(block: ShownPlot) -> str:
    points = [(p.x.value, p.y.value) for s in block.series for p in s.points]
    zero = [0] if block.plot_type in ("bar", "vectors") else []  # both are drawn from zero
    x = _Scale(
        [p[0] for p in points] + (zero if block.plot_type == "vectors" else []),
        _MARGIN + 16,
        WIDTH - _MARGIN - 16,
    )
    y = _Scale([p[1] for p in points] + zero, HEIGHT - _MARGIN - 16, _MARGIN + 16)
    body = _axes(x, y, block.x_label, block.y_label)
    count = len(block.series)
    for at, series in enumerate(block.series):
        kind = f"s{at % 6}"
        placed = [(x(p.x.value), y(p.y.value), p.label) for p in series.points]
        if block.plot_type == "line":
            path = " ".join(f"{_n(a)},{_n(b)}" for a, b, _ in placed)
            body.append(f'<polyline class="{kind} line" points="{path}"/>')
        for a, b, label in placed:
            top = b
            if block.plot_type == "bar":
                left, top = a + (at - count / 2) * 10, min(b, y(0))
                body.append(
                    f'<rect class="{kind}" x="{_n(left)}" y="{_n(top)}" width="9"'
                    f' height="{_n(abs(y(0) - b))}"/>'
                )
            elif block.plot_type == "vectors":
                body.append(_line(x(0), y(0), a, b, f"{kind} line"))
            if block.plot_type != "bar":
                body.append(f'<circle class="{kind}" cx="{_n(a)}" cy="{_n(b)}" r="4"/>')
            if label is not None:
                body.append(_text(a, top - 8, label))
        body.append(_text(WIDTH - 8, 20 + 14 * at, series.name, "end"))
        body.append(
            f'<rect class="{kind}" x="{WIDTH - 6}" y="{12 + 14 * at}" width="5" height="9"/>'
        )
    return _svg(body, f"{block.y_label} against {block.x_label}")


def matrix(block: ShownMatrix) -> str:
    rows: list[list[float]] = block.values.value
    values = [v for row in rows for v in row]
    if not values:
        return ""
    shade = _Scale(values, 0.08, 0.7)
    wide = (WIDTH - 2 * _MARGIN) / len(rows[0])
    tall = 30
    body = []
    for i, row in enumerate(rows):
        top = 30 + i * tall
        body.append(_text(4, top + 19, block.row_labels[i], "start"))
        for j, value in enumerate(row):
            left = 2 * _MARGIN + j * wide * 0.95
            body.append(
                f'<rect class="cell" x="{_n(left)}" y="{top}" width="{_n(wide * 0.93)}"'
                f' height="28" fill-opacity="{_n(shade(value))}"/>'
            )
            body.append(_text(left + wide * 0.46, top + 19, figure(value)))
    for j, label in enumerate(block.column_labels):
        body.append(_text(2 * _MARGIN + (j + 0.5) * wide * 0.95, 20, label))
    return _svg(body, "matrix of values", 40 + tall * len(rows))


def graph(block: ShownGraph) -> str:
    if not block.nodes:
        return ""
    x = _Scale([n["x"] for n in block.nodes], _MARGIN, WIDTH - _MARGIN)
    y = _Scale([n["y"] for n in block.nodes], HEIGHT - _MARGIN, _MARGIN)
    at = {n["id"]: (x(n["x"]), y(n["y"])) for n in block.nodes}
    drawn = sorted({(min(a, b), max(a, b)) for a, b in block.edges})
    body = [_line(*at[a], *at[b], "axis") for a, b in drawn if a in at and b in at]
    for node in block.nodes:
        a, b = at[node["id"]]
        visited = node["visited"]
        kind = "s0" if visited is not None else "node"
        body.append(f'<circle class="{kind}" cx="{_n(a)}" cy="{_n(b)}" r="9"/>')
        order = "" if visited is None else f" (visit {visited})"
        body.append(_text(a, b - 14, f"{node['id']}{order}"))
    return _svg(body, f"layer {block.layer} of the index")


def diagram(block: ShownDiagram) -> str:
    """The nodes in a column by number, each edge an arc from one to the other. The texts stand in
    the list beside it, once."""
    step = 44
    middle = {n.id: 28 + i * step for i, n in enumerate(block.nodes)}
    body = [
        '<defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8"'
        ' markerHeight="8" orient="auto"><path class="axis" d="M0 0L8 4L0 8"/></marker></defs>'
    ]
    for i, node in enumerate(block.nodes):
        y = middle[node.id]
        body.append(f'<rect class="node" x="60" y="{y - 14}" width="120" height="28" rx="4"/>')
        body.append(_text(120, y + 5, f"{i + 1}. {node.id}"))
    for edge in block.edges:
        a, b = middle[edge.source], middle[edge.to]
        # Down on the right, up on the left; a longer edge bends further out,
        # as far as the frame allows (a curve reaches three quarters of its bend).
        reach = abs(b - a)
        side, bend = (180, min(380, 40 + reach // 3)) if b >= a else (60, -min(75, 40 + reach // 6))
        end = b + (8 if a == b else 0)
        body.append(
            f'<path class="line axis" marker-end="url(#arrow)"'
            f' d="M{side} {a}C{side + bend} {a} {side + bend} {end} {side} {end}"/>'
        )
    return _svg(body, f"{block.diagram_type} diagram", 28 + step * len(block.nodes))
