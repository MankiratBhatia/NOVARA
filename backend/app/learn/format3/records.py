"""Compute records of a block: what they give, what a caption may say, and what a visual refers
to (`contract_v2` sections 5.5, 6.1, 6.3 and 6.5).

Dependency rule: `app.learn.*` and the standard library only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.learn.compute import ComputeError, flatten_numbers
from app.learn.format3.compute import Run, run
from app.learn.format3.models import Graph, Matrix, Plot, RecordInput, Ref
from app.learn.spans import number_key, number_tokens

BUILD = "hnsw_build_trace"
SEARCH = "hnsw_search_trace"
_MISSING = object()


def texts_of(value: Any, *, keys: bool) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        found = [str(k) for k in value] if keys else []
        return found + [t for v in value.values() for t in texts_of(v, keys=keys)]
    if isinstance(value, list):
        return [t for v in value for t in texts_of(v, keys=keys)]
    return []


def input_numbers(inputs: Mapping[str, Any]) -> frozenset[float]:
    """The inputs' numbers, and those written inside their texts ("d7"), as v1's C7."""
    inside = [t for text in texts_of(inputs, keys=False) for t in number_tokens(text)]
    return frozenset(flatten_numbers(inputs)) | {_value(t) for t in inside}


def _value(token: str) -> float:
    try:
        return float(number_key(token))
    except ValueError:  # "1.2.3" is no value
        return float("nan")


@dataclass(frozen=True)
class Pool:
    """The numbers a text beside a record may hold: its inputs exactly, and what it computed, as
    rounded to the decimals the text shows."""

    inputs: frozenset[float]
    computed: tuple[float, ...]

    def has(self, token: str) -> bool:
        value = _value(token)
        decimals = len(number_key(token).partition(".")[2])
        near = 0.5 * 10.0**-decimals + 1e-12
        return value in self.inputs or any(abs(value - c) <= near for c in self.computed)


def compute(records: Sequence[RecordInput]) -> list[Run] | None:
    """Every record computed, or None when one cannot be."""
    try:
        return [run(record.function, record.inputs) for record in records]
    except ComputeError:
        return None


def pool(record: RecordInput, result: Run, *, states: bool, counters: bool) -> Pool:
    numbers = flatten_numbers(result.outputs)
    if states:
        numbers += [n for state in result.states or () for n in flatten_numbers(state)]
    if counters:
        numbers += [float(c.value) for c in result.counters]
    return Pool(input_numbers(record.inputs), tuple(numbers))


def resolve(ref: Ref, records: Sequence[RecordInput], runs: Sequence[Run]) -> Any:
    """The value at a JSON pointer (RFC 6901) into a record, or `ComputeError`."""
    if ref.record >= len(runs):
        raise ComputeError(f"no record {ref.record}")
    result = runs[ref.record]
    value: Any = {
        "inputs": records[ref.record].inputs,
        "outputs": result.outputs,
        "states": list(result.states or ()),
    }
    if not ref.path.startswith("/"):
        raise ComputeError(f"{ref.path!r} is not a JSON pointer")
    for part in ref.path[1:].split("/"):
        key = part.replace("~1", "/").replace("~0", "~")
        if isinstance(value, dict):
            value = value.get(key, _MISSING)
        elif isinstance(value, list | tuple) and key.isascii() and key.isdigit():
            at = int(key) if len(key) < 10 and (key == "0" or key[0] != "0") else len(value)
            value = value[at] if at < len(value) else _MISSING
        else:
            value = _MISSING
        if value is _MISSING:
            raise ComputeError(f"nothing at {ref.path!r}")
    return value


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def built(record: RecordInput) -> Run:
    """The index a graph is drawn from: the record's own, or the one its search built."""
    inputs = {k: v for k, v in record.inputs.items() if k not in ("query", "k", "ef")}
    return run(BUILD, inputs if record.function == SEARCH else record.inputs)


def visual_problem(block: Any, runs: Sequence[Run]) -> str | None:
    """Why a visual cannot be drawn from its records, or None."""
    try:
        if isinstance(block, Plot):
            for point in (p for s in block.series for p in s.points):
                if not all(
                    _is_number(resolve(ref, block.records, runs)) for ref in (point.x, point.y)
                ):
                    return "a point that is not a number"
        elif isinstance(block, Matrix):
            rows = resolve(block.values, block.records, runs)
            if (
                not isinstance(rows, list | tuple)
                or len(rows) != len(block.row_labels)
                or not all(
                    isinstance(row, list | tuple)
                    and len(row) == len(block.column_labels)
                    and all(_is_number(v) for v in row)
                    for row in rows
                )
            ):
                return "values that do not fit the labels"
        elif isinstance(block, Graph):
            if block.record >= len(runs):
                return f"no record {block.record}"
            record = block.records[block.record]
            if record.function not in (BUILD, SEARCH):
                return f"{record.function} builds no graph"
            if block.layer >= len(built(record).outputs["layers"]):
                return f"no layer {block.layer}"
    except ComputeError as exc:
        return str(exc)
    return None
