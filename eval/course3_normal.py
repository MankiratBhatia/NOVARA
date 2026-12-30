"""The normal form and structural equality of general expressions (`contract_v2` 3.3, with DR-14
and DR-17).

A normal form is a `Product` (a rational coefficient, scalar factors with rational exponents in a
fixed order, then vector and matrix factors in the order written) or a `Sum` of two or more
products. A number is a product with no factors. Everything else a product can hold is an atom: a
nested tuple that starts with a tag. Whether a factor is scalar is decided when its atom is made,
so two equal normal forms always agree about it.

The rules are applied as written, their declared limits included: `-1` is distributed over exactly
one sum and nothing else is distributed; a root is never simplified through a power.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from eval.course3_expr import (
    Add,
    Apply,
    Bind,
    Call,
    Expr,
    Mul,
    Neg,
    NoValue,
    Num,
    Pow,
    Statement,
    Sym,
    checked,
    integer_power,
    parse_statement,
    parse_symbol,
)

ONE = Fraction(1)

# ------------------------------------------------------------------ declared symbols


@dataclass(frozen=True)
class Declared:
    kind: str = "scalar"  # scalar | vector | matrix | set | function
    result: str = "scalar"  # of a function
    elements: str = "scalar"  # of a set


UNDECLARED = Declared()


class Symbols:
    """The symbols a block may use, by their text without braces."""

    def __init__(self, declared: Mapping[str, Declared] | None = None) -> None:
        self.by_key = {parse_symbol(text).key: d for text, d in (declared or {}).items()}

    @classmethod
    def from_entries(cls, entries: Iterable[Mapping[str, Any]]) -> Symbols:
        """From a formula's `symbols` or the notation table (3.4, 10.2)."""
        return cls(
            {
                str(e["symbol"]): Declared(
                    e.get("kind") or "scalar",
                    e.get("result") or "scalar",
                    e.get("elements") or "scalar",
                )
                for e in entries
            }
        )

    def whole(self, symbol: Sym) -> Declared | None:
        return self.by_key.get(symbol.key)

    def of(self, symbol: Sym) -> Declared:
        """The declaration of a symbol, or of its base with the subscripts taken off."""
        whole = self.whole(symbol)
        return whole or self.by_key.get(symbol.base, UNDECLARED)


def keeps_order(kind: str) -> bool:
    """Rule 7 (DR-25): only vectors and matrices keep their order as factors. A set or a function
    does not, and is treated as a scalar factor by every rule."""
    return kind in ("vector", "matrix")


def subscripted(kind: str, subscripts: int) -> str:
    """3.3, "Scalar or not": what a subscript makes of a kind. More than it has: unchanged."""
    if kind == "vector" and subscripts == 1:
        return "scalar"
    if kind == "matrix" and subscripts in (1, 2):
        return "vector" if subscripts == 1 else "scalar"
    return kind


# ------------------------------------------------------------------ normal forms

Atom = tuple[Any, ...]


@dataclass(frozen=True)
class Product:
    coefficient: Fraction
    scalars: tuple[tuple[Atom, Fraction], ...] = ()
    ordered: tuple[Atom, ...] = ()

    @property
    def is_number(self) -> bool:
        return not self.scalars and not self.ordered


@dataclass(frozen=True)
class Sum:
    terms: tuple[Product, ...]


Form = Product | Sum


def number(value: Fraction) -> Product:
    return Product(checked(value))


def is_scalar(form: Form) -> bool:
    if isinstance(form, Sum):
        return all(is_scalar(term) for term in form.terms)
    return not form.ordered


def _order(value: object) -> str:
    """The fixed total order: the text of the form, which is the same for equal forms only."""
    return repr(value)


def _of_atom(atom: Atom, scalar: bool) -> Product:
    return Product(ONE, ((atom, ONE),)) if scalar else Product(ONE, (), (atom,))


# Atoms with a rule of their own:
#   ("sum", Sum)          a sum inside a product (rule 6)
#   ("number", q)         a number under a fractional power (rule 5)
#   ("power", atom, p)    x^p under another fractional power: opaque (rule 5)


def product(forms: Sequence[Form]) -> Form:
    """Rules 4, 6 and 7."""
    coefficient = ONE
    exponents: dict[Atom, Fraction] = {}
    ordered: list[Atom] = []
    for form in forms:
        if isinstance(form, Sum):
            if is_scalar(form):
                exponents[("sum", form)] = exponents.get(("sum", form), Fraction(0)) + 1
            else:
                ordered.append(("sum", form))
            continue
        coefficient = checked(coefficient * form.coefficient)
        ordered.extend(form.ordered)
        for atom, exponent in form.scalars:
            exponents[atom] = checked(exponents.get(atom, Fraction(0)) + exponent)
    return _finish(coefficient, exponents, ordered)


def _finish(coefficient: Fraction, exponents: dict[Atom, Fraction], ordered: list[Atom]) -> Form:
    """Read numbers and opaque powers with whole exponents again, drop zero exponents, and undo a
    product that is one sum (times 1 or -1)."""
    again = True
    while again:
        again = False
        for atom in list(exponents):
            exponent = exponents[atom]  # read now: an earlier turn may have changed it
            if exponent.denominator != 1 or atom[0] not in ("number", "power"):
                continue
            del exponents[atom]
            if atom[0] == "number":
                power = integer_power(atom[1], exponent.numerator)
                coefficient = checked(coefficient * power)
            elif exponent:
                inner, p = atom[1], atom[2]
                exponents[inner] = checked(exponents.get(inner, Fraction(0)) + p * exponent)
                again = True
    if coefficient == 0:
        return Product(Fraction(0))
    scalars = tuple(sorted(((a, e) for a, e in exponents.items() if e), key=_order))
    alone: Atom | None = None
    if not ordered and len(scalars) == 1 and scalars[0][1] == 1:
        alone = scalars[0][0]
    elif len(ordered) == 1 and not scalars:
        alone = ordered[0]
    if alone is not None and alone[0] == "sum" and abs(coefficient) == 1:
        inside: Sum = alone[1]
        if coefficient == 1:
            return inside
        return total([Product(-t.coefficient, t.scalars, t.ordered) for t in inside.terms])
    return Product(coefficient, scalars, tuple(ordered))


def total(forms: Sequence[Form]) -> Form:
    """Rule 3."""
    collected: dict[tuple[Any, Any], Fraction] = {}
    waiting = list(reversed(forms))
    while waiting:
        form = waiting.pop()
        if isinstance(form, Sum):
            waiting.extend(reversed(form.terms))
            continue
        key = (form.scalars, form.ordered)
        collected[key] = checked(collected.get(key, Fraction(0)) + form.coefficient)
    terms: list[Product] = []
    reopened = False
    for (scalars, ordered), coefficient in collected.items():
        if coefficient == 0:
            continue
        term = _finish(coefficient, dict(scalars), list(ordered))
        if isinstance(term, Sum):  # collecting left one sum times 1 or -1
            terms.extend(term.terms)
            reopened = True
        else:
            terms.append(term)
    if reopened:
        return total(terms)
    if not terms:
        return Product(Fraction(0))
    return terms[0] if len(terms) == 1 else Sum(tuple(sorted(terms, key=_order)))


def power(base: Form, exponent: Form) -> Form:
    """Rule 5 (DR-14: 1 to any rational power is 1; 0 to a positive one is 0)."""
    if not (isinstance(exponent, Product) and exponent.is_number):
        scalar = is_scalar(base) and is_scalar(exponent)
        return _of_atom(("opaque power", base, exponent), scalar)
    q = exponent.coefficient
    if q == 1:
        return base
    if not is_scalar(base):
        return _of_atom(("opaque power", base, exponent), scalar=False)
    if q == 0:
        return Product(ONE)
    if isinstance(base, Sum):
        return Product(ONE, ((("sum", base), q),))
    if q.denominator == 1:
        exponents = {atom: checked(e * q) for atom, e in base.scalars}
        return _finish(integer_power(base.coefficient, q.numerator), exponents, [])
    if base.coefficient == 0:
        if q < 0:
            raise NoValue("division by zero")
        return Product(Fraction(0))
    factors: dict[Atom, Fraction] = {}
    if base.coefficient != 1:
        factors[("number", base.coefficient)] = q
    for atom, e in base.scalars:
        factors[atom if e == 1 else ("power", atom, e)] = q
    return _finish(ONE, factors, [])


# ------------------------------------------------------------------ from the tree

Bound = Mapping[str, tuple[int, str]]  # index -> (nesting depth, kind)


class _Normaliser:
    def __init__(self, symbols: Symbols) -> None:
        self.symbols = symbols

    def form(self, expr: Expr, bound: Bound, depth: int) -> Form:
        if isinstance(expr, Num):
            return number(expr.value)
        if isinstance(expr, Sym):
            atom, kind = self.symbol(expr, bound, depth)
            return _of_atom(atom, not keeps_order(kind))
        if isinstance(expr, Neg):
            return product([number(Fraction(-1)), self.form(expr.of, bound, depth)])
        if isinstance(expr, Add):
            terms = []
            for sign, term in expr.terms:
                form = self.form(term, bound, depth)
                terms.append(form if sign == "+" else product([number(Fraction(-1)), form]))
            return total(terms)
        if isinstance(expr, Mul):
            factors = []
            for op, factor in expr.factors:
                form = self.form(factor, bound, depth)
                factors.append(form if op == "*" else power(form, number(Fraction(-1))))
            return product(factors)
        if isinstance(expr, Pow):
            base = self.form(expr.base, bound, depth)
            return power(base, self.form(expr.exponent, bound, depth))
        if isinstance(expr, Call):
            return self.call(expr, bound, depth)
        if isinstance(expr, Apply):
            head, _ = self.symbol(expr.function, bound, depth)
            args = tuple(self.form(a, bound, depth) for a in expr.args)
            declared = self.symbols.of(expr.function)
            return _of_atom(("apply", head, args), not keeps_order(declared.result))
        return self.bind(expr, bound, depth)

    def symbol(self, symbol: Sym, bound: Bound, depth: int) -> tuple[Atom, str]:
        whole = self.symbols.whole(symbol) if symbol.key != symbol.base else None
        if whole is not None or symbol.reserved_subscript:
            return ("symbol", symbol.key), (whole or UNDECLARED).kind
        if symbol.base in bound:
            level, kind = bound[symbol.base]
            head: Atom = ("bound", level)
        else:
            kind = self.symbols.of(symbol).kind
            head = ("symbol", symbol.base)
        if not symbol.subscript:
            return head, kind
        args = tuple(self.form(a, bound, depth) for a in symbol.subscript)
        return ("subscript", head, args), subscripted(kind, len(args))

    def call(self, expr: Call, bound: Bound, depth: int) -> Form:
        name = expr.function
        args = [self.form(a, bound, depth) for a in expr.args]
        if name == "sqrt":
            return power(args[0], number(Fraction(1, 2)))
        if name == "dot":
            args.sort(key=_order)
        if name in ("min", "max"):
            args = sorted(dict.fromkeys(args), key=_order)
            if len(args) == 1:
                return args[0]
        scalar = name != "vec"
        if name in ("transpose", "diff"):
            scalar = all(is_scalar(a) for a in args)
        return _of_atom(("call", name, tuple(args)), scalar)

    def bind(self, expr: Bind, bound: Bound, depth: int) -> Form:
        around: tuple[Form, ...]
        kind = "scalar"
        if expr.over is not None:
            around = (self.form(expr.over, bound, depth),)
            if isinstance(expr.over, Sym):
                kind = self.elements(expr.over, bound)
        else:
            assert expr.low is not None and expr.high is not None
            around = (self.form(expr.low, bound, depth), self.form(expr.high, bound, depth))
        body = self.form(expr.body, {**bound, expr.index: (depth, kind)}, depth + 1)
        scalar = expr.binder not in ("sum", "prod") or is_scalar(body)
        way = "in" if expr.over is not None else "from"
        return _of_atom(("bind", expr.binder, way, around, body), scalar)

    def elements(self, symbol: Sym, bound: Bound) -> str:
        """The kind of a name bound with `in` over `symbol`. A declared set with a subscript
        (`D_i`) keeps its `elements` kind (DR-25)."""
        if symbol.base in bound and (symbol.key == symbol.base or not self.symbols.whole(symbol)):
            return "scalar"
        declared = self.symbols.of(symbol)
        return declared.elements if declared.kind == "set" else "scalar"


def normal_form(expr: Expr, symbols: Symbols | None = None) -> Form:
    """The normal form of one expression. `NoValue` when it has none (DR-17)."""
    return _Normaliser(symbols or Symbols()).form(expr, {}, 0)


# ------------------------------------------------------------------ equality


def _sides(statement: Statement) -> tuple[Expr, ...]:
    chain = bool(statement.relations) and set(statement.relations) == {"="}
    return (statement.sides[0], statement.sides[-1]) if chain else statement.sides


def _relations(statement: Statement) -> tuple[str, ...]:
    return ("=",) if set(statement.relations) == {"="} else statement.relations


def statements_equal(a: Statement, b: Statement, symbols: Symbols | None = None) -> bool:
    """3.3, "Statements". An expression with no normal form equals nothing (DR-17)."""
    if _relations(a) != _relations(b):
        return False
    try:
        left = [normal_form(side, symbols) for side in _sides(a)]
        right = [normal_form(side, symbols) for side in _sides(b)]
    except NoValue:
        return False
    return left == right


def structurally_equal(a: str, b: str, symbols: Symbols | None = None) -> bool:
    """Two texts in the general grammar; `ParseError` when one does not parse."""
    return statements_equal(parse_statement(a), parse_statement(b), symbols)
