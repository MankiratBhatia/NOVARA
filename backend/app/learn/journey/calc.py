"""The calculations of a lesson: every shown number is computed here, never written.

| Function | Each item's result |
|---|---|
| `distance` | straight-line distance from the query |
| `dot` | dot product with the query |
| `cosine` | cosine similarity with the query |
| `shares` | softmax of the items' single values: shares that add up to 1 |
| `blend` | the item's values times its weight; `total` is their sum |

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.learn.compute import ComputeError, cosine, dot, softmax
from app.learn.journey.models import Calculation


@dataclass(frozen=True)
class Computed:
    results: tuple[float, ...]  # one per item; empty for `blend`
    parts: tuple[tuple[float, ...], ...] = ()  # `blend`: each item's weighted values
    total: tuple[float, ...] = ()  # `blend`

    def numbers(self) -> list[float]:
        return [*self.results, *(v for p in self.parts for v in p), *self.total]


def compute(block: Calculation) -> Computed:
    """Exact results; `ComputeError` when the inputs do not fit the function."""
    rows = [list(i.values) for i in block.items]
    width = len(rows[0])
    if any(len(r) != width for r in rows):
        raise ComputeError("every item has the same number of values")
    if any(not math.isfinite(v) for r in rows for v in r):
        raise ComputeError("a value is not a number")
    if block.columns and len(block.columns) != width:
        raise ComputeError("one column name per value")
    if (block.function == "blend") != bool(block.weights):
        raise ComputeError("weights belong to blend, and blend needs them")
    if block.view == "plane" and width != 2:
        raise ComputeError("a plane shows items with two values")
    if block.function in ("distance", "dot", "cosine"):
        if block.query is None or len(block.query.values) != width:
            raise ComputeError("the query has as many values as the items")
        query = list(block.query.values)
        if block.function == "distance":
            return Computed(tuple(math.dist(query, r) for r in rows))
        run = dot if block.function == "dot" else cosine
        return Computed(tuple(run(query, r) for r in rows))
    if block.query is not None:
        raise ComputeError(f"{block.function} has no query")
    if block.function == "shares":
        if width != 1:
            raise ComputeError("shares needs one value per item")
        return Computed(tuple(softmax([r[0] for r in rows])))
    if len(block.weights) != len(rows):
        raise ComputeError("one weight per item")
    parts = tuple(tuple(w * v for v in r) for w, r in zip(block.weights, rows, strict=True))
    return Computed((), parts, tuple(math.fsum(column) for column in zip(*parts, strict=True)))


def allowed_numbers(block: Calculation, computed: Computed) -> list[float]:
    """What the lesson's text may state: the block's inputs and its results."""
    out = [v for i in block.items for v in i.values] + list(block.weights) + computed.numbers()
    return out + (list(block.query.values) if block.query else [])
