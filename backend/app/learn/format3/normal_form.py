"""The normal form of a general expression, and structural equality (`contract_v2` section 3.3).

Two statements are equal when their normal forms are identical. A normal form is a sum: terms with
rational coefficients, each term a product of scalar factors with rational exponents (sorted) and
of vector and matrix factors (in the order written). Everything else is one factor.

Sound under ordinary algebra where everything under a root is non-negative. With a negative number
under a root, rule 5 of the contract itself finds unequal things equal (`sqrt(-x)*sqrt(-y)` and
`-sqrt(x*y)`); the evaluator implements the same text, so the rule stays as written
(owner, 2026-12-29). The same holds where the kind rule calls a vector scalar, as it does an
`argmin` over vectors: a product's order is then ignored. On purpose not complete: a product is
never distributed over a sum.

Some points the contract's text leaves to the reader (all of them: section 5.1 of
`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`):
a number 1 under a root is dropped; an opaque power whose exponents add up to an integer is read
again as that power (`sqrt(x^2)*sqrt(x^2)` is `x^2`); a statement with no relation is compared as
an expression and never equals an equation; `A*A` is not `A^2` for a matrix; every binder but
`sum` and `prod` is scalar.

Dependency rule: standard library and `app.learn.format3.expressions` only.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from app.learn.format3.expressions import (
    Application,
    Binder,
    Call,
    Declaration,
    Expression,
    ExpressionError,
    Kind,
    Negative,
    Number,
    Power,
    Product,
    Statement,
    Sum,
    Symbol,
    Symbols,
    checked,
    rational_power,
    source,
)

_ONE = Fraction(1)
_HALF = Fraction(1, 2)
_ORDERED: frozenset[Kind] = frozenset({"vector", "matrix"})


@dataclass(frozen=True)
class _Factor:
    """One thing a product multiplies. `shape` identifies it: nested tuples of strings, or of
    other shapes, so any two factors compare. `inner` is the value of a group or opaque power."""

    shape: tuple[Any, ...]
    scalar: bool = True
    inner: _Form | None = field(default=None, compare=False)


@dataclass(frozen=True)
class _Term:
    scalars: tuple[tuple[_Factor, Fraction], ...] = ()
    ordered: tuple[_Factor, ...] = ()


@dataclass(frozen=True)
class _Form:
    """A normalised sum; no terms is zero."""

    terms: tuple[tuple[_Term, Fraction], ...]

    @property
    def number(self) -> Fraction | None:
        if not self.terms:
            return Fraction(0)
        if len(self.terms) == 1 and self.terms[0][0] == _Term():
            return self.terms[0][1]
        return None

    @property
    def scalar(self) -> bool:
        return all(
            not term.ordered and all(f.scalar for f, _ in term.scalars) for term, _ in self.terms
        )


def _q(value: Fraction) -> str:
    return f"{value.numerator:x}/{value.denominator:x}"  # hex: no limit on the digits


def _order(shape: Any) -> str:
    return repr(shape)


def _term_shape(term: _Term) -> tuple[Any, ...]:
    return (
        tuple((f.shape, _q(e)) for f, e in term.scalars),
        tuple(f.shape for f in term.ordered),
    )


def _shape(form: _Form) -> tuple[Any, ...]:
    return tuple((_term_shape(term), _q(c)) for term, c in form.terms)


def _lone_sum(term: _Term, coefficient: Fraction) -> _Form | None:
    """Rule 6: 1 or -1 times exactly one sum is not a product but that sum, signs changed."""
    if coefficient not in (1, -1) or len(term.scalars) + len(term.ordered) != 1:
        return None
    factor, exponent = term.scalars[0] if term.scalars else (term.ordered[0], _ONE)
    return factor.inner if exponent == 1 and factor.shape[0] == "group" else None


def _add(parts: Iterable[tuple[_Form, Fraction]]) -> _Form:
    total: dict[_Term, Fraction] = {}
    for form, scale in parts:
        for term, coefficient in form.terms:
            total[term] = total.get(term, Fraction(0)) + coefficient * scale
    kept = [(term, c) for term, c in total.items() if c != 0]
    if any(_lone_sum(term, c) for term, c in kept):  # `3*(a+b) - 2*(a+b)` leaves a plain sum
        return _add((_lone_sum(t, c) or _Form(((t, _ONE),)), c) for t, c in kept)
    return _Form(tuple(sorted(kept, key=lambda tc: _order(_term_shape(tc[0])))))


def _constant(value: Fraction) -> _Form:
    return _Form(((_Term(), value),)) if value else _Form(())


def _of(factor: _Factor, exponent: Fraction = _ONE) -> _Form:
    term = _Term(((factor, exponent),)) if factor.scalar else _Term(ordered=(factor,))
    return _Form(((term, _ONE),))


def _group(form: _Form) -> _Factor:
    return _Factor(("group", _shape(form)), form.scalar, form)


def _multiply(forms: Iterable[_Form]) -> _Form:
    coefficient = _ONE
    scalars: dict[_Factor, Fraction] = {}
    ordered: list[_Factor] = []
    todo = list(forms)
    while todo:
        form = todo.pop(0)
        if not form.terms:
            return _Form(())
        if len(form.terms) > 1:  # rule 6: a sum inside a product is one factor
            form = _of(_group(form))
        ((term, c),) = form.terms
        coefficient = checked(coefficient * c)
        for factor, exponent in term.scalars:
            scalars[factor] = scalars.get(factor, Fraction(0)) + exponent
        ordered += term.ordered
    # Factors that have become plain again: a number or an opaque power to an integer.
    kept: dict[_Factor, Fraction] = {}
    reopened: list[_Form] = []
    for factor, exponent in scalars.items():
        if exponent == 0:
            continue
        inner = factor.inner
        if exponent.denominator == 1 and factor.shape[0] in ("root", "number") and inner:
            reopened.append(_power(inner, exponent))
        else:
            kept[factor] = exponent
    if reopened:
        rest = _Form(((_sorted_term(kept, ordered), coefficient),))
        return _multiply([rest, *reopened])
    return _add([(_Form(((_sorted_term(kept, ordered), _ONE),)), coefficient)])


def _sorted_term(scalars: Mapping[_Factor, Fraction], ordered: Iterable[_Factor]) -> _Term:
    items = sorted(scalars.items(), key=lambda fe: _order(fe[0].shape))
    return _Term(tuple(items), tuple(ordered))


def _number_power(value: Fraction, exponent: Fraction) -> _Form:
    if exponent.denominator == 1:
        return _constant(rational_power(value, exponent.numerator))
    if value == 1:
        return _constant(_ONE)
    if value == 0:
        if exponent < 0:
            raise ExpressionError("division by zero")
        return _constant(Fraction(0))
    return _of(_Factor(("number", _q(value)), inner=_constant(value)), exponent)


def _power(base: _Form, exponent: Fraction) -> _Form:
    """Rule 5, for a rational exponent."""
    if exponent == 1:
        return base
    number = base.number
    if number is not None:
        return _number_power(number, exponent)
    if not base.scalar:  # a power of a vector or matrix is one factor, kept in place
        return _of(_Factor(("power", _shape(base), _q(exponent)), scalar=False))
    if exponent == 0:
        return _constant(_ONE)
    if len(base.terms) > 1:
        return _of(_group(base), exponent)
    ((term, coefficient),) = base.terms
    parts = [_number_power(coefficient, exponent)]
    for factor, inner in term.scalars:
        if exponent.denominator == 1:
            parts.append(_of(factor, inner * exponent))
        elif inner == 1:
            parts.append(_of(factor, exponent))
        else:
            power = _of(factor, inner)
            parts.append(_of(_Factor(("root", _shape(power)), inner=power), exponent))
    return _multiply(parts)


@dataclass(frozen=True)
class _Bound:
    name: str  # by nesting depth, so the written name does not matter
    kind: Kind


class _Normaliser:
    def __init__(self, symbols: Symbols) -> None:
        self._symbols = symbols

    def form(self, node: Expression, bound: Mapping[str, _Bound], depth: int) -> _Form:
        def sub(child: Expression) -> _Form:
            return self.form(child, bound, depth)

        match node:
            case Number():
                return _constant(node.value)
            case Symbol():
                return _of(self._symbol(node, bound, depth))
            case Negative(operand):
                return _multiply([_constant(Fraction(-1)), sub(operand)])
            case Sum(first, rest):
                minus = _constant(Fraction(-1))
                terms = [sub(first)]
                terms += [sub(t) if s == "+" else _multiply([minus, sub(t)]) for s, t in rest]
                return _add((t, _ONE) for t in terms)
            case Product(first, rest):
                return _multiply(
                    [
                        sub(first),
                        *(sub(f) if op == "*" else _power(sub(f), Fraction(-1)) for op, f in rest),
                    ]
                )
            case Power(base, exponent):
                base_form, exponent_form = sub(base), sub(exponent)
                number = exponent_form.number
                if number is not None:
                    return _power(base_form, number)
                scalar = base_form.scalar and exponent_form.scalar
                return _of(_Factor(("power", _shape(base_form), _shape(exponent_form)), scalar))
            case Call(function, arguments):
                return self._call(function, [sub(a) for a in arguments])
            case Application(function, arguments):
                symbol = self._symbol(function, bound, depth)
                declared = self._symbols.whole(function) or self._symbols.base(function.base)
                scalar = declared is None or declared.result not in _ORDERED
                parts = (_shape(sub(a)) for a in arguments)
                return _of(_Factor(("apply", symbol.shape, *parts), scalar))
            case Binder():
                return self._binder(node, bound, depth)
        raise AssertionError(node)

    def _symbol(self, node: Symbol, bound: Mapping[str, _Bound], depth: int) -> _Factor:
        if node.subscript or node.base not in bound:
            whole = self._symbols.whole(node)
            if whole is not None:
                return _Factor(("symbol", source(node)), whole.kind not in _ORDERED)
        index = bound.get(node.base)
        declared = self._symbols.base(node.base)
        kind = index.kind if index else declared.kind if declared else "scalar"
        count = len(node.subscript)
        if kind == "matrix" and count == 1:
            kind = "vector"
        elif (kind == "matrix" and count == 2) or (kind == "vector" and count == 1):
            kind = "scalar"
        name = ("bound", index.name) if index else ("symbol", node.base)
        parts = tuple(_shape(self.form(p, bound, depth)) for p in node.subscript)
        return _Factor((*name, *parts), kind not in _ORDERED)

    def _call(self, function: str, arguments: list[_Form]) -> _Form:
        if function == "sqrt":
            return _power(arguments[0], _HALF)
        if function in ("dot", "min", "max"):
            arguments = sorted(arguments, key=lambda a: _order(_shape(a)))
        if function in ("min", "max"):
            arguments = list(dict.fromkeys(arguments))
            if len(arguments) == 1:
                return arguments[0]
        scalar = function != "vec"
        if function in ("transpose", "diff"):
            scalar = all(a.scalar for a in arguments)
        return _of(_Factor(("call", function, *map(_shape, arguments)), scalar))

    def _binder(self, node: Binder, bound: Mapping[str, _Bound], depth: int) -> _Form:
        lower = self.form(node.lower, bound, depth)
        if node.upper is None:
            limits: tuple[Any, ...] = ("in", _shape(lower))
            kind = self._element_kind(node.lower, bound)
        else:
            limits = ("range", _shape(lower), _shape(self.form(node.upper, bound, depth)))
            kind = "scalar"
        inside = {**bound, node.index: _Bound(f"#{depth}", kind)}
        body = self.form(node.body, inside, depth + 1)
        scalar = node.kind not in ("sum", "prod") or body.scalar
        return _of(_Factor(("binder", node.kind, *limits, _shape(body)), scalar))

    def _element_kind(self, domain: Expression, bound: Mapping[str, _Bound]) -> Kind:
        """Over anything but a declared set, a name bound with `in` is scalar (DR-14)."""
        if not isinstance(domain, Symbol):
            return "scalar"
        declared = None
        if domain.subscript or domain.base not in bound:  # as in `_symbol`
            declared = self._symbols.whole(domain)
        if declared is None and domain.base not in bound:
            declared = self._symbols.base(domain.base)
        return declared.elements if declared and declared.kind == "set" else "scalar"


def normal_form(statement: Statement, symbols: Symbols) -> tuple[Any, ...]:
    """What two structurally equal statements share. Raises `ExpressionError` when the statement
    divides by zero or holds a number too large to write out."""
    normaliser = _Normaliser(symbols)
    sides = statement.sides
    if statement.relations and set(statement.relations) == {"="}:
        sides = (sides[0], sides[-1])
    shapes = tuple(_shape(normaliser.form(side, {}, 0)) for side in sides)
    relations = ("=",) if set(statement.relations) == {"="} else statement.relations
    return (relations, shapes)


def structurally_equal(
    a: Statement, b: Statement, declared: Mapping[str, Declaration] | Symbols
) -> bool:
    symbols = declared if isinstance(declared, Symbols) else Symbols(declared)
    return normal_form(a, symbols) == normal_form(b, symbols)
