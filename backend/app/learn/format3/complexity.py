"""Complexity blocks (`contract_v2` section 3.6): the variables, the rows, instances and totals.

`check` says which rows are invalid and computes every instance. What needs the evaluator's
register (the bounds themselves, completeness, the equality of asymptotic totals) is not checked.

An exact expression must be defined at every point of the input grid of protocol 6.2.4, and an exact
total or conversion equal there. The grid covers the variables an expression uses and the ones
that bound them; a row that needs more than `MAX_POINTS` points is refused.

Dependency rule: `app.learn.*` and the standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Final

from app.learn.format3.expressions import (
    Call,
    Expression,
    ExpressionError,
    Symbol,
    children,
    evaluate_exact,
    parse_asymptotic,
    parse_exact,
    parse_symbol,
    source,
)
from app.learn.format3.models import Complexity, Row, ShowAs, Variable
from app.learn.format3.symbolic import constants, literals, numbers_in

MAX_POINTS: Final = 20_000
ALGORITHM: Final = re.compile(r"[a-z][a-z0-9_]{0,60}\Z")
LOCAL: Final = re.compile(r"local:[a-z0-9][a-z0-9-]{0,60}\Z")
_STEP = re.compile(r"(?:build|query|insert|delete|space)\.[a-z_]+\Z")
_SHAPE = re.compile(r"[a-z][a-z0-9_]*(?:,[a-z][a-z0-9_]*)*\Z")
_BYTES: Final = {"KB": 10**3, "MB": 10**6, "GB": 10**9, "TB": 10**12}
_EXPECTED = ("distribution", "distribution_text")
_AMORTISED = (
    "sequence",
    "length_variable",
    "operation_sequence",
    "initial_state",
    "growth_policy",
)
_ASYMPTOTIC = ("case", "growing", *_EXPECTED, *_AMORTISED)


class RowError(ValueError):
    pass


@dataclass(frozen=True)
class Instance:
    result: int | str  # an integer, or a reduced fraction "p/q"
    shown: str | None


@dataclass(frozen=True)
class Checked:
    invalid: dict[str, str] = field(default_factory=dict)  # row id -> reason
    instances: dict[str, Instance] = field(default_factory=dict)


def block_problem(block: Complexity) -> str | None:
    """Why the whole block is unusable: its algorithm's id or its variables."""
    local = LOCAL.match(block.algorithm)
    if not local and not ALGORITHM.match(block.algorithm):
        return f"{block.algorithm!r} is not an algorithm id"
    if block.variant is None and not local:
        return "a listed algorithm has a variant"
    if block.variant is not None and not ALGORITHM.match(block.variant):
        return f"{block.variant!r} is not a variant id"
    names: set[str] = set()
    for variable in block.variables:
        try:
            name = source(parse_symbol(variable.symbol))
        except ExpressionError:
            return f"{variable.symbol!r} is not a symbol"
        if name in names:
            return f"{variable.symbol!r} is declared twice"
        names.add(name)
    uppers = {v.symbol: v.upper for v in block.variables}
    for start in uppers:
        seen, at = {start}, uppers[start]
        while at is not None:
            if at not in uppers or at in seen:
                return f"{start!r} has no usable upper bound"
            seen.add(at)
            at = uppers[at]
    return None


def check(block: Complexity) -> Checked:
    """Every row on its own, then those that name another row, until nothing changes."""
    rows = {row.id: row for row in block.rows}
    result = Checked()
    for row in block.rows:
        try:
            _check_alone(row, block)
            if row.instance is not None:
                result.instances[row.id] = _instance(row, block)
        except (RowError, ExpressionError) as exc:
            result.invalid[row.id] = str(exc)
    for row_id, reason in broken_references(block, set(result.invalid)).items():
        result.invalid.setdefault(row_id, reason)
    for row in block.rows:
        if row.id not in result.invalid:
            try:
                _check_against_others(row, rows, block)
            except (RowError, ExpressionError) as exc:
                result.invalid[row.id] = str(exc)
    for row_id, reason in broken_references(block, set(result.invalid)).items():
        result.invalid.setdefault(row_id, reason)
    return result


def broken_references(block: Complexity, gone: Collection[str]) -> dict[str, str]:
    """The rows that name, directly or through others, a row that is gone or themselves."""
    needs = {
        r.id: [*(r.total_of or ()), *([r.converted_from] if r.converted_from else ())]
        for r in block.rows
    }
    sound = {row_id for row_id, needed in needs.items() if not needed} - set(gone)
    while True:
        more = {
            row_id
            for row_id, needed in needs.items()
            if row_id not in sound and row_id not in gone and set(needed) <= sound
        }
        if not more:
            break
        sound |= more
    return {
        row_id: "names a row that is gone, or itself"
        for row_id in needs
        if row_id not in sound and row_id not in gone
    }


def _need(condition: object, reason: str) -> None:
    if not condition:
        raise RowError(reason)


def _check_alone(row: Row, block: Complexity) -> None:
    _need(_STEP.match(row.step), f"{row.step!r} is not a step id")
    given = {
        name
        for name in Row.model_fields
        if name not in ("id", "step", "component") and getattr(row, name) is not None
    }
    if row.not_applicable is not None:
        _need(given == {"not_applicable"}, "a row that is not applicable has only its reason")
        return
    _need({"unit", "form", "expression"} <= given, "`unit`, `form` and `expression` are needed")
    _need(("shape" in given) == (row.unit == "entries"), "`shape` belongs to `entries`")
    if row.shape is not None:
        fields = row.shape.split(",")
        _need(_SHAPE.match(row.shape), f"{row.shape!r} is not a list of fields")
        _need(fields == sorted(set(fields)), "the fields of `shape` are in alphabetical order")
    _need((row.converted_from is None) == (row.factor is None), "a conversion has both its fields")
    if row.total_of is not None:
        _need(len(set(row.total_of)) == len(row.total_of) >= 2, "a total has two rows or more")
        _need(row.step.endswith(".total"), "a total's step is `<operation>.total`")
    symbols = {v.symbol for v in block.variables}
    if row.factor is not None:
        _defined(parse_exact(row.factor, symbols), block)
    if row.form == "exact":
        _need(not given & set(_ASYMPTOTIC), "an exact row has no field of a bound")
        _defined(parse_exact(row.expression or "", symbols), block)
        return
    _need("instance" not in given, "a bound has no instance")
    parse_asymptotic(row.expression or "", symbols)
    _check_case(row, given, {v.symbol: v for v in block.variables})


def _check_case(row: Row, given: set[str], variables: Mapping[str, Variable]) -> None:
    growing = row.growing or []
    _need(row.case is not None, "a bound has a case")
    _need(growing and len(set(growing)) == len(growing), "a bound names what grows, once")
    for symbol in growing:
        _need(symbol in variables, f"{symbol!r} is not declared")
        upper = variables[symbol].upper
        _need(upper is None or upper in growing, f"{symbol!r} is held by {upper!r}")
    _need((row.case == "expected") == ("distribution" in given), "`distribution`: expected only")
    _need((row.distribution == "other") == ("distribution_text" in given), "`distribution_text`")
    if row.distribution not in (None, "other"):
        _need(ALGORITHM.match(row.distribution or ""), "not a distribution id")
    if row.case != "amortised":
        _need(not given & set(_AMORTISED), "the fields of a sequence belong to amortised")
        return
    _need({"sequence", "length_variable"} <= given, "an amortised bound names its sequence")
    _need(row.length_variable in growing, "`length_variable` grows")
    texts = given & {"operation_sequence", "initial_state", "growth_policy"}
    _need(len(texts) == (3 if row.sequence == "other" else 0), "the three texts: `other` only")
    if row.sequence != "other":
        _need(ALGORITHM.match(row.sequence or ""), "not a sequence id")


def _check_against_others(row: Row, rows: Mapping[str, Row], block: Complexity) -> None:
    symbols = {v.symbol for v in block.variables}
    if row.converted_from is not None:
        other = rows[row.converted_from]
        _need(
            (row.step, row.component, row.form, row.case)
            == (other.step, other.component, other.form, other.case),
            "a conversion keeps the step, component, form and case",
        )
        if row.form == "exact":
            _equal_everywhere(row, [f"({other.expression}) * ({row.factor})"], symbols, block)
    if row.total_of is None:
        return
    parts = [rows[i] for i in row.total_of]
    operation = row.step.partition(".")[0]
    for part in parts:
        _need(
            (part.unit, part.shape, part.component, part.form)
            == (row.unit, row.shape, row.component, row.form),
            "a total's rows have its unit, shape, component and form",
        )
        _need(part.step.partition(".")[0] == operation, "a total's rows are of its operation")
        _need(part.case == row.case, "a total's rows have its case")
        _need(set(part.growing or ()) == set(row.growing or ()), "a total's rows grow as it does")
    if row.form == "exact":
        _equal_everywhere(row, [p.expression or "" for p in parts], symbols, block)
    elif any(_bound(p, symbols) == "O" for p in parts):
        _need(_bound(row, symbols) == "O", "a total with an O row is stated as O")


def _bound(row: Row, symbols: Collection[str]) -> str:
    parsed: Call = parse_asymptotic(row.expression or "", symbols)
    return parsed.function


def _equal_everywhere(
    row: Row, parts: Sequence[str], symbols: Collection[str], block: Complexity
) -> None:
    whole = parse_exact(row.expression or "", symbols)
    trees = [parse_exact(part, symbols) for part in parts]
    for point in _grid([whole, *trees], block):
        if evaluate_exact(whole, point) != sum(evaluate_exact(tree, point) for tree in trees):
            raise RowError(f"does not equal its rows at {_at(point)}")


def _defined(expression: Expression, block: Complexity) -> None:
    for point in _grid([expression], block):
        try:
            evaluate_exact(expression, point)
        except ExpressionError as exc:
            raise RowError(f"undefined at {_at(point)}: {exc}") from exc


def _at(point: Mapping[str, int]) -> str:
    return ", ".join(f"{k} = {v}" for k, v in sorted(point.items()))


def _used(node: Expression) -> Iterator[str]:
    if isinstance(node, Symbol):
        yield source(node)
        return
    for child in children(node):
        yield from _used(child)


def _grid(expressions: Sequence[Expression], block: Complexity) -> list[dict[str, int]]:
    """Protocol 6.2.4: from its lower bound 0, 1 and 2 more, 7 and 16; under a bound w also
    ceil(w/2), w - 1 and w; every combination within the ranges."""
    by_name = {source(parse_symbol(v.symbol)): v for v in block.variables}
    names: list[str] = []  # each after the variable that bounds it

    def add(name: str) -> None:
        upper = by_name[name].upper
        if upper is not None:
            add(source(parse_symbol(upper)))
        if name not in names:
            names.append(name)

    for name in sorted({n for e in expressions for n in _used(e)}):
        add(name)
    under: dict[str, list[str]] = {}
    for name, variable in by_name.items():
        if variable.upper is not None:
            under.setdefault(source(parse_symbol(variable.upper)), []).append(name)

    def least(name: str) -> int:
        """The smallest value that leaves room for every variable it bounds, used or not."""
        return max([by_name[name].lower, *(least(other) for other in under.get(name, ()))])

    points: list[dict[str, int]] = [{}]
    for name in names:
        low, upper, floor = by_name[name].lower, by_name[name].upper, least(name)
        grown: list[dict[str, int]] = []
        for point in points:
            values = {low, low + 1, low + 2, 7, 16}
            top = None
            if upper is not None:
                top = point[source(parse_symbol(upper))]
                values |= {(top + 1) // 2, top - 1, top}
            grown += [
                {**point, name: v}
                for v in sorted(values)
                if v >= floor and (top is None or v <= top)
            ]
            _need(len(grown) <= MAX_POINTS, "too many variables to check")
        points = grown
    return points


def _instance(row: Row, block: Complexity) -> Instance:
    assert row.instance is not None
    values, show_as = row.instance.values, row.instance.show_as
    variables = {v.symbol: v for v in block.variables}
    expression = parse_exact(row.expression or "", set(variables))
    for symbol, value in values.items():
        _need(symbol in variables, f"{symbol!r} is not declared")
        variable = variables[symbol]
        _need(value >= variable.lower, f"{symbol} = {value} is below its range")
        if variable.upper is not None:
            _need(variable.upper in values, f"the instance gives no {variable.upper}")
            _need(value <= values[variable.upper], f"{symbol} = {value} is above its range")
    named = {source(parse_symbol(symbol)): value for symbol, value in values.items()}
    _need(set(_used(expression)) <= set(named), "the instance leaves out a variable")
    result = evaluate_exact(expression, named)
    _need(result >= 0, "a count below zero")
    _need(show_as is None or row.unit == "bytes", "`show_as` belongs to bytes")
    exact: int | str = result.numerator
    if result.denominator != 1:
        exact = f"{result.numerator}/{result.denominator}"
    return Instance(exact, _shown(result, show_as) if show_as else None)


def _shown(value: Fraction, show_as: ShowAs) -> str:
    scaled = round(value / _BYTES[show_as.unit] * 10**show_as.decimals)
    digits = str(scaled).rjust(show_as.decimals + 1, "0")
    if show_as.decimals:
        digits = f"{digits[: -show_as.decimals]}.{digits[-show_as.decimals :]}"
    return f"{digits} {show_as.unit}"


def numbers(
    block: Complexity, rows: Sequence[Row], instances: Mapping[str, Instance]
) -> set[Fraction]:
    """What 3.7 lets the block's texts say: literals, bounds, constants, and instances."""
    allowed = constants(block.constants) | {Fraction(v.lower) for v in block.variables}
    for row in rows:
        for expression in (row.expression, row.factor):
            allowed |= literals(expression) if expression else set()
        if row.instance is not None and row.id in instances:
            allowed |= {Fraction(v) for v in row.instance.values.values()}
            made = instances[row.id]
            allowed |= numbers_in(str(made.result)) | numbers_in(made.shown or "")
    return allowed
