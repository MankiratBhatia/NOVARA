"""Complexity rows of course format 3: the exact and asymptotic grammars, exact evaluation, and
the input grid (`contract_v2` 3.6; protocol 5.4 and 6.2.4; DR-16, DR-17, DR-23).

Every value is a `Fraction`; no floating-point logarithm is used.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction

from eval.course3_expr import (
    RESERVED,
    Add,
    Call,
    Cursor,
    Expr,
    Mul,
    NoValue,
    Num,
    ParseError,
    Pow,
    Sym,
    checked,
    integer_power,
    parse_symbol,
)

GRID_LIMIT = 20_000  # DR-20, DR-21, DR-23
BOUNDS = ("O", "Theta", "Omega")


@dataclass(frozen=True)
class Variable:
    """A declared variable: a positive integer, `lower` <= v and v <= the variable `upper`."""

    symbol: str
    lower: int = 1
    upper: str | None = None


# ------------------------------------------------------------------ shared by both grammars


class _Row:
    def __init__(self, text: str) -> None:
        self.c = Cursor(text)

    def variable(self) -> Sym:
        """A name, or a name with a subscript declared whole (3.6)."""
        token = self.c.peek()
        if token.kind != "name" or token.text in RESERVED:
            raise ParseError(f"expected a value, found {token.text!r}")
        base = self.c.take().text
        if not self.c.sees("_"):
            return Sym(base, base)
        self.c.take()
        if not self.c.sees("{"):
            token = self.c.take()
            if token.kind not in ("name", "number") and token.text not in RESERVED:
                raise ParseError("a subscript is a name, a number or {...}")
            return Sym(base, f"{base}_{token.text}")
        self.c.open("{")
        inside: list[str] = []
        while not self.c.sees("}"):
            if self.c.peek().kind == "end" or self.c.sees("{"):
                raise ParseError("a subscript that does not close")
            inside.append(self.c.take().text)
        self.c.close("}")
        return parse_symbol(f"{base}_{{{' '.join(inside)}}}")

    def integer(self) -> int:
        token = self.c.take()
        if token.kind != "number" or "." in token.text:
            raise ParseError(f"expected an integer, found {token.text!r}")
        return int(token.text)


# ------------------------------------------------------------------ the exact grammar


class _Exact(_Row):
    def parse(self) -> Expr:
        tree = self.sum()
        self.c.finish()
        return tree

    def sum(self) -> Expr:
        terms = [("+", self.term())]
        while self.c.sees("+", "-"):
            sign = self.c.take().text
            terms.append((sign, self.term()))
        return terms[0][1] if len(terms) == 1 else Add(tuple(terms))

    def term(self) -> Expr:
        factors = [("*", self.power())]
        while self.c.sees("*", "/"):
            op = self.c.take().text
            if op == "*":
                factors.append((op, self.power()))
                continue
            divisor = self.integer()
            if divisor < 1:
                raise ParseError("a divisor is at least 1")
            factors.append((op, Num(Fraction(divisor))))
        return factors[0][1] if len(factors) == 1 else Mul(tuple(factors))

    def power(self) -> Expr:
        base = self.primary()
        if not self.c.sees("^"):
            return base
        self.c.take()
        return Pow(base, Num(Fraction(self.integer())))

    def primary(self) -> Expr:
        token = self.c.peek()
        if token.kind == "number":
            return Num(Fraction(self.integer()))
        if self.c.sees("("):
            self.c.open("(")
            inner = self.sum()
            self.c.close(")")
            return inner
        if token.text in ("floor", "ceil"):
            self.c.take()
            self.c.open("(")
            inner = self.log() if self.c.peek().text == "log" else self.sum()
            self.c.close(")")
            return Call(token.text, (inner,))
        if token.text in ("min", "max"):
            self.c.take()
            self.c.open("(")
            args = [self.sum()]
            while self.c.sees(","):
                self.c.take()
                args.append(self.sum())
            self.c.close(")")
            if len(args) < 2:
                raise ParseError(f"{token.text!r} takes at least two arguments")
            return Call(token.text, tuple(args))
        return self.variable()

    def log(self) -> Expr:
        self.c.take()
        self.c.open("(")
        of = self.sum()
        self.c.expect(",")
        base = self.integer()
        self.c.close(")")
        if base < 2:
            raise ParseError("a log base is at least 2")
        return Call("log", (of, Num(Fraction(base))))


def parse_exact(text: str) -> Expr:
    return _Exact(text).parse()


# ------------------------------------------------------------------ the asymptotic grammar


@dataclass(frozen=True)
class Bound:
    symbol: str  # O | Theta | Omega
    body: Expr


class _Asymptotic(_Row):
    def parse(self) -> Bound:
        symbol = self.c.take().text
        if symbol not in BOUNDS:
            raise ParseError("an asymptotic row starts with O, Theta or Omega")
        self.c.open("(")
        body = self.sum()
        self.c.close(")")
        self.c.finish()
        return Bound(symbol, body)

    def sum(self) -> Expr:
        terms = [("+", self.term())]
        while self.c.sees("+"):
            self.c.take()
            terms.append(("+", self.term()))
        return terms[0][1] if len(terms) == 1 else Add(tuple(terms))

    def term(self) -> Expr:
        factors = [("*", self.power())]
        while self.c.sees("*"):
            self.c.take()
            factors.append(("*", self.power()))
        return factors[0][1] if len(factors) == 1 else Mul(tuple(factors))

    def power(self) -> Expr:
        base = self.primary()
        if not self.c.sees("^"):
            return base
        self.c.take()
        return Pow(base, self.number())

    def number(self) -> Num:
        token = self.c.take()
        if token.kind != "number":
            raise ParseError(f"expected a number, found {token.text!r}")
        value = Fraction(token.text)
        if value <= 0:
            raise ParseError("a number is positive")
        return Num(value)

    def primary(self) -> Expr:
        token = self.c.peek()
        if token.kind == "number":
            return self.number()
        if self.c.sees("("):
            self.c.open("(")
            inner = self.sum()
            self.c.close(")")
            return inner
        if token.text in ("log", "min", "max"):
            self.c.take()
            self.c.open("(")
            args = [self.sum()]
            while self.c.sees(","):
                self.c.take()
                args.append(self.sum())
            self.c.close(")")
            if (token.text == "log") != (len(args) == 1):
                raise ParseError(f"{token.text!r} does not take {len(args)} argument(s)")
            return Call(token.text, tuple(args))
        return self.variable()


def parse_asymptotic(text: str) -> Bound:
    return _Asymptotic(text).parse()


def variables_of(expr: Expr) -> set[str]:
    """The variables a row's expression uses, by their text without braces."""
    if isinstance(expr, Sym):
        return {expr.key}
    if isinstance(expr, Add):
        return set().union(*(variables_of(t) for _, t in expr.terms))
    if isinstance(expr, Mul):
        return set().union(*(variables_of(f) for _, f in expr.factors))
    if isinstance(expr, Pow):
        return variables_of(expr.base)
    if isinstance(expr, Call):
        return set().union(*(variables_of(a) for a in expr.args))
    return set()


# ------------------------------------------------------------------ exact evaluation


def floor_log(x: Fraction, base: int) -> int:
    """The largest integer e with base^e <= x, for x > 0."""
    if x <= 0:
        raise NoValue("a logarithm of a number that is not positive")
    e, reached = 0, Fraction(1)
    while reached * base <= x:
        e, reached = e + 1, reached * base
    while reached > x:
        e, reached = e - 1, reached / base
    return e


def ceil_log(x: Fraction, base: int) -> int:
    """The smallest integer e with base^e >= x, for x > 0."""
    below = floor_log(x, base)
    return below if Fraction(base) ** below == x else below + 1


def evaluate(expr: Expr, values: Mapping[str, int | Fraction]) -> Fraction:
    """The value of an exact expression. `NoValue` when it is undefined or over 10,000 bits."""
    if isinstance(expr, Num):
        return expr.value
    if isinstance(expr, Sym):
        if expr.key not in values:
            raise NoValue(f"{expr.key!r} has no value")
        return checked(Fraction(values[expr.key]))
    if isinstance(expr, Add):
        out = Fraction(0)
        for sign, term in expr.terms:
            value = evaluate(term, values)
            out = checked(out + value if sign == "+" else out - value)
        return out
    if isinstance(expr, Mul):
        out = Fraction(1)
        for op, factor in expr.factors:
            value = evaluate(factor, values)
            out = checked(out * value if op == "*" else out / value)
        return out
    if isinstance(expr, Pow) and isinstance(expr.exponent, Num):
        return integer_power(evaluate(expr.base, values), expr.exponent.value.numerator)
    if isinstance(expr, Call) and expr.function in ("min", "max"):
        args = [evaluate(a, values) for a in expr.args]
        return min(args) if expr.function == "min" else max(args)
    if isinstance(expr, Call) and expr.function in ("floor", "ceil"):
        inner = expr.args[0]
        if isinstance(inner, Call) and inner.function == "log":
            of, base = (evaluate(a, values) for a in inner.args)
            logarithm = floor_log if expr.function == "floor" else ceil_log
            return Fraction(logarithm(of, base.numerator))
        value = evaluate(inner, values)
        whole = value.numerator // value.denominator
        return Fraction(whole if expr.function == "floor" or value == whole else whole + 1)
    raise TypeError(f"not an exact expression: {type(expr).__name__}")


# ------------------------------------------------------------------ the grid (protocol 6.2.4)


def order_by_bounds(variables: Sequence[Variable]) -> list[Variable]:
    """The variables with each one after the variable that bounds it."""
    by_symbol = {v.symbol: v for v in variables}
    if len(by_symbol) != len(variables):
        raise ValueError("a variable is declared twice")
    placed: dict[str, Variable] = {}
    waiting = list(variables)
    while waiting:
        ready = [v for v in waiting if v.upper is None or v.upper in placed]
        if not ready:
            raise ValueError("an upper bound is undeclared, or the bounds form a circle")
        placed.update({v.symbol: v for v in ready})
        waiting = [v for v in waiting if v.symbol not in placed]
    return list(placed.values())


def with_bounding(variables: Sequence[Variable], needed: Iterable[str]) -> list[Variable]:
    """The variables in `needed` and those that bound them, directly or through others."""
    by_symbol = {v.symbol: v for v in variables}
    keep: set[str] = set()
    for symbol in needed:
        at: str | None = symbol
        while at is not None and at not in keep:
            keep.add(at)
            at = by_symbol[at].upper
    return [v for v in variables if v.symbol in keep]


def grid_values(variable: Variable, bound: int | None) -> list[int]:
    """The values of one variable, given the value of the variable that bounds it."""
    lo = variable.lower
    values = {lo, lo + 1, lo + 2, 7, 16}
    if bound is not None:
        values |= {(bound + 1) // 2, bound - 1, bound}
    return sorted(v for v in values if v >= lo and (bound is None or v <= bound))


def grid(variables: Sequence[Variable]) -> Iterator[dict[str, int]]:
    """Every combination of the values above that satisfies every range. A value that leaves no
    room for a variable it bounds is in no combination."""
    ordered = order_by_bounds(variables)

    def extend(at: int, point: dict[str, int]) -> Iterator[dict[str, int]]:
        if at == len(ordered):
            yield dict(point)
            return
        variable = ordered[at]
        bound = None if variable.upper is None else point[variable.upper]
        for value in grid_values(variable, bound):
            yield from extend(at + 1, {**point, variable.symbol: value})

    yield from extend(0, {})


def grid_count(variables: Sequence[Variable]) -> int:
    """How many points `grid` has, without listing them (DR-23: over all of a variant's
    variables)."""
    ordered = order_by_bounds(variables)
    bounded: dict[str | None, list[Variable]] = {}
    for v in ordered:
        bounded.setdefault(v.upper, []).append(v)
    known: dict[tuple[str | None, int | None], int] = {}

    def below(symbol: str | None, value: int | None) -> int:
        """The combinations of all variables bounded by `symbol`, when it has `value`."""
        if (symbol, value) not in known:
            count = 1
            for v in bounded.get(symbol, []):
                count *= sum(below(v.symbol, x) for x in grid_values(v, value))
            known[(symbol, value)] = count
        return known[(symbol, value)]

    return below(None, None)
