"""What every function of the evaluator's own `compute_v2` shares (`contract_v2` 6.1): the result
of a record, its counters, refusals, reading inputs, and the arithmetic.

Written from the contract and protocol text only; nothing here reads application code.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

BYTES_PER_VALUE = 4  # 32-bit floats (protocol 6.2.3)
MAX_STATE_VALUES = 1_000_000  # DR-22, DR-23

Inputs = Mapping[str, Any]
State = dict[str, Any]
Vector = list[float]


class Refused(ValueError):
    """The record is refused (`record_invalid`) and its block is not shown."""


@dataclass(frozen=True)
class Count:
    step: str
    unit: str
    shape: str | None
    value: int


@dataclass
class Result:
    """Unrounded outputs, trace states and counters. `states` is empty for a function that 6.3
    does not list."""

    outputs: Any
    states: list[State] = field(default_factory=list)
    counters: list[Count] = field(default_factory=list)


Function = Callable[[Inputs], Result]


def sorted_counts(counts: Mapping[tuple[str, str, str | None], int]) -> list[Count]:
    """By step, then unit, then shape (6.1)."""
    keys = sorted(counts, key=lambda k: (k[0], k[1], k[2] or ""))
    return [Count(*key, counts[key]) for key in keys]


# ------------------------------------------------------------------ inputs


def only_keys(inputs: Inputs, needed: Sequence[str], optional: Sequence[str] = ()) -> None:
    missing = [key for key in needed if key not in inputs]
    unknown = [key for key in inputs if key not in needed and key not in optional]
    if missing or unknown:
        raise Refused(f"missing {missing}, unknown {unknown}")


def number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Refused(f"{name}: not a number")
    try:
        read = float(value)
    except OverflowError:
        raise Refused(f"{name}: too large for a float") from None
    if not math.isfinite(read):
        raise Refused(f"{name}: not finite")
    return read


def integer(inputs: Inputs, key: str, least: int | None = None, most: int | None = None) -> int:
    value = inputs[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise Refused(f"{key}: not an integer")
    if (least is not None and value < least) or (most is not None and value > most):
        raise Refused(f"{key}: outside its range")
    return int(value)


def vector(value: Any, name: str, length: int | None = None) -> Vector:
    if not isinstance(value, list) or not value:
        raise Refused(f"{name}: not a list of numbers")
    if length is not None and len(value) != length:
        raise Refused(f"{name}: not of length {length}")
    return [number(x, name) for x in value]


def vectors(value: Any, name: str, length: int | None = None) -> list[Vector]:
    """One or more vectors of one length."""
    if not isinstance(value, list) or not value:
        raise Refused(f"{name}: not a list of vectors")
    first = vector(value[0], name, length)
    return [first, *(vector(row, name, len(first)) for row in value[1:])]


def choice(inputs: Inputs, key: str, options: Sequence[str], default: str | None = None) -> str:
    value = inputs.get(key, default)
    if not isinstance(value, str) or value not in options:
        raise Refused(f"{key}: not one of {', '.join(options)}")
    return value


def text(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise Refused(f"{name}: not a text")
    return value


def items(value: Any, name: str) -> list[Any]:
    """A list with something in it."""
    if not isinstance(value, list) or not value:
        raise Refused(f"{name}: not a list, or empty")
    return value


def texts(value: Any, name: str) -> list[str]:
    if not isinstance(value, list):
        raise Refused(f"{name}: not a list")
    return [text(item, name) for item in value]


# ------------------------------------------------------------------ arithmetic (6.1)


def fsum(values: Iterable[float]) -> float:
    try:
        return math.fsum(values)
    except ValueError:  # infinities of both signs
        raise Refused("no finite result") from None


def fdot(a: Sequence[float], b: Sequence[float]) -> float:
    return fsum(x * y for x, y in zip(a, b, strict=True))


def fsq(a: Sequence[float], b: Sequence[float]) -> float:
    return fsum((x - y) * (x - y) for x, y in zip(a, b, strict=True))


def exponentials(x: Sequence[float]) -> list[float]:
    """e to the (x_i - max x), as 6.3 states them."""
    top = max(x)
    return [math.exp(v - top) for v in x]


def softmax(x: Sequence[float]) -> list[float]:
    raised = exponentials(x)
    total = fsum(raised)
    return [e / total for e in raised]


# ------------------------------------------------------------------ the end of a record


def tidy(value: Any) -> Any:
    """A copy with every negative zero as 0.0 (DR-15), refusing a number no float can hold."""
    if isinstance(value, Mapping):
        return {key: tidy(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [tidy(item) for item in value]
    if isinstance(value, (int, float)):
        read = number(value, "result")
        return 0.0 if read == 0 and isinstance(value, float) else value
    return value


def shown(value: Any, precision: int) -> Any:
    """A result as a document shows it: floats rounded to the declared precision, then negative
    zeros made 0.0, since rounding -0.001 to two decimals makes a new one (DR-15). TS10's
    comparison must use this on the evaluator's side, not `tidy` alone."""
    if isinstance(value, Mapping):
        return {key: shown(item, precision) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [shown(item, precision) for item in value]
    return round(value, precision) + 0.0 if isinstance(value, float) else value


def count_values(value: Any) -> int:
    """The numbers and texts in the values of a state; keys do not count (DR-23)."""
    if isinstance(value, Mapping):
        return sum(count_values(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return sum(count_values(item) for item in value)
    return 1
