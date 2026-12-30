"""Expressions: one tokeniser and three grammars (`contract_v2` sections 3.1, 3.2 and 3.6).

- `parse_general`: formulas, derivations and derivation exercises;
- `parse_exact` and `evaluate_exact`: exact counts, in rational arithmetic;
- `parse_asymptotic`: O, Theta and Omega bounds.

All three build the same trees. Equality is in `normal_form`, display in `mathml`. A subscript
that is a bare name may be any name (`x_max`), as the grammar says; a reserved name is refused
everywhere else.

Dependency rule: standard library only.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import Final, Literal, TypeVar

Kind = Literal["scalar", "vector", "matrix", "set", "function"]

BINDERS: Final = frozenset({"sum", "prod", "min", "max", "argmin", "argmax"})
# Function -> (fewest, most) arguments; None = no limit.
FUNCTIONS: Final[Mapping[str, tuple[int, int | None]]] = {
    **dict.fromkeys(
        ("exp", "ln", "sqrt", "floor", "ceil", "abs", "norm", "card", "transpose"), (1, 1)
    ),
    **dict.fromkeys(("log", "dot", "diff"), (2, 2)),
    **dict.fromkeys(("min", "max"), (2, None)),
    "vec": (1, None),
}
BOUND_KINDS: Final = ("O", "Theta", "Omega")
RESERVED: Final = BINDERS | set(FUNCTIONS) | {"in", "propto", *BOUND_KINDS}
RELATIONS: Final = frozenset({"=", "!=", "<", "<=", ">", ">=", "~=", "->", "in", "propto"})

# Limits of this implementation, far above any real formula, so no text can stall a build or
# exhaust the stack: brackets inside brackets, digits of one number, and bits of any value.
MAX_DEPTH: Final = 40
MAX_DIGITS: Final = 1_000
MAX_BITS: Final = 10_000

_TOKEN = re.compile(
    r" *(?:(?P<number>[0-9]+(?:\.[0-9]+)?)|(?P<name>[A-Za-z][A-Za-z0-9]*)"
    r"|(?P<op>\.\.|<=|>=|!=|~=|->|[-+*/^(),|_{}=<>]))"
)


class ExpressionError(ValueError):
    """The text is outside its grammar, or its value is undefined."""


# ------------------------------------------------------------------------------- trees
@dataclass(frozen=True)
class Number:
    text: str

    @property
    def value(self) -> Fraction:
        return Fraction(self.text)


@dataclass(frozen=True)
class Symbol:
    """A name and its subscript arguments. `x_i` and `x_{i}` are the same tree."""

    base: str
    subscript: tuple[Expression, ...] = ()
    separators: tuple[str, ...] = ()  # "," or "|", between the arguments


@dataclass(frozen=True)
class Call:
    """A function of the closed list, or a bound (`O`, `Theta`, `Omega`)."""

    function: str
    arguments: tuple[Expression, ...]
    separators: tuple[str, ...] = ()


@dataclass(frozen=True)
class Application:
    """A declared function applied to arguments."""

    function: Symbol
    arguments: tuple[Expression, ...]
    separators: tuple[str, ...] = ()


@dataclass(frozen=True)
class Binder:
    """`kind(index = lower .. upper, body)`, or `kind(index in lower, body)` with no `upper`."""

    kind: str
    index: str
    lower: Expression
    upper: Expression | None
    body: Expression


@dataclass(frozen=True)
class Negative:
    operand: Expression


@dataclass(frozen=True)
class Sum:
    first: Expression
    rest: tuple[tuple[str, Expression], ...]  # ("+" or "-", term)


@dataclass(frozen=True)
class Product:
    first: Expression
    rest: tuple[tuple[str, Expression], ...]  # ("*" or "/", factor)


@dataclass(frozen=True)
class Power:
    base: Expression
    exponent: Expression


Expression = Number | Symbol | Call | Application | Binder | Negative | Sum | Product | Power


@dataclass(frozen=True)
class Statement:
    """Sides joined by relations; one side and no relation is a plain expression."""

    sides: tuple[Expression, ...]
    relations: tuple[str, ...] = ()


@dataclass(frozen=True)
class Declaration:
    """What a formula or the course notation says about one symbol (3.4)."""

    kind: Kind = "scalar"
    result: Kind = "scalar"  # of a function
    elements: Kind = "scalar"  # of a set


def source(expression: Expression) -> str:
    """The expression in the grammar's own notation, with every operand in brackets where it
    needs them. Used to compare symbols, whose subscripts may be written in two ways."""
    match expression:
        case Number(text):
            return text
        case Symbol(base, subscript, separators):
            return f"{base}_{{{_joined(subscript, separators)}}}" if subscript else base
        case Call(function, arguments, separators):
            return f"{function}({_joined(arguments, separators)})"
        case Application(function, arguments, separators):
            return f"{source(function)}({_joined(arguments, separators)})"
        case Binder(kind, index, lower, None, body):
            return f"{kind}({index} in {source(lower)},{source(body)})"
        case Binder(kind, index, lower, upper, body) if upper is not None:
            return f"{kind}({index}={source(lower)}..{source(upper)},{source(body)})"
        case Negative(operand):
            return f"(-{source(operand)})"
        case Sum(first, rest) | Product(first, rest):
            return f"({source(first)}{''.join(op + source(e) for op, e in rest)})"
        case Power(base, exponent):
            return f"({source(base)}^{source(exponent)})"
    raise AssertionError(expression)


def _joined(arguments: tuple[Expression, ...], separators: tuple[str, ...]) -> str:
    return "".join(s + source(a) for s, a in zip(("", *separators), arguments, strict=True))


# ----------------------------------------------------------------------------- parsing
@dataclass(frozen=True)
class _Token:
    kind: str  # "number", "name", "op" or "end"
    text: str


def _tokens(text: str) -> list[_Token]:
    tokens: list[_Token] = []
    stripped, at = text.rstrip(" "), 0
    while at < len(stripped):
        found = _TOKEN.match(stripped, at)
        if found is None:
            raise ExpressionError(f"unexpected character at {at} in {text!r}")
        kind = str(found.lastgroup)
        value = found.group(kind)
        if kind == "number" and len(value) > MAX_DIGITS:
            raise ExpressionError("a number in the expression is too large")
        # `in` and `propto` are operators that are spelt as names.
        tokens.append(_Token("op" if value in ("in", "propto") else kind, value))
        at = found.end()
    return [*tokens, _Token("end", "")]


class _Parser:
    """Shared by the three grammars; each has its own entry point below."""

    def __init__(self, text: str) -> None:
        self.text = text
        self._tokens = _tokens(text)
        self._at = 0
        depth = deepest = 0
        for token in self._tokens:
            depth += (token.text in ("(", "{")) - (token.text in (")", "}"))
            deepest = max(deepest, depth)
        if deepest > MAX_DEPTH:
            raise ExpressionError("the expression is nested too deeply")

    def peek(self, ahead: int = 0) -> _Token:
        return self._tokens[min(self._at + ahead, len(self._tokens) - 1)]

    def next(self) -> _Token:
        token = self.peek()
        self._at += 1
        return token

    def is_op(self, *texts: str) -> bool:
        return self.peek().kind == "op" and self.peek().text in texts

    def take(self, *texts: str) -> str | None:
        return self.next().text if self.is_op(*texts) else None

    def expect(self, text: str) -> None:
        if self.take(text) is None:
            raise self.error(f"expected {text!r}")

    def error(self, reason: str) -> ExpressionError:
        found = self.peek().text or "the end"
        return ExpressionError(f"{reason} before {found!r} in {self.text!r}")

    def end(self) -> None:
        if self.peek().kind != "end":
            raise self.error("unexpected text")

    # -- general grammar (3.2)
    def statement(self) -> Statement:
        sides, relations = [self.expr()], []
        while self.is_op(*RELATIONS):
            relations.append(self.next().text)
            sides.append(self.expr())
        return Statement(tuple(sides), tuple(relations))

    def expr(self) -> Expression:
        negative = self.take("-") is not None
        first = self.term()
        if negative:
            first = Negative(first)
        rest = []
        while sign := self.take("+", "-"):
            rest.append((sign, self.term()))
        return Sum(first, tuple(rest)) if rest else first

    def term(self) -> Expression:
        first, rest = self.power(), []
        while op := self.take("*", "/"):
            rest.append((op, self.power()))
        return Product(first, tuple(rest)) if rest else first

    def power(self) -> Expression:
        base = self.primary()
        if self.take("^") is None:
            return base
        negative = self.take("-") is not None
        exponent = self.primary()
        return Power(base, Negative(exponent) if negative else exponent)

    def primary(self) -> Expression:
        token = self.peek()
        if token.kind == "number":
            return Number(self.next().text)
        if self.take("("):
            inside = self.expr()
            self.expect(")")
            return inside
        if token.kind != "name":
            raise self.error("expected a number, a name or '('")
        follows = self.peek(1).text == "("
        if token.text in BINDERS and follows and self._opens_binder():
            return self.binder()
        if token.text in FUNCTIONS and follows:
            return self.call()
        symbol = self.symbol()
        if self.take("("):
            arguments, separators = self.arguments()
            self.expect(")")
            return Application(symbol, arguments, separators)
        return symbol

    def _opens_binder(self) -> bool:
        return self.peek(2).kind == "name" and self.peek(3).text in ("=", "in")

    def binder(self) -> Binder:
        kind = self.next().text
        self.expect("(")
        index = self.name()
        upper = None
        if self.take("="):
            lower = self.expr()
            self.expect("..")
            upper = self.expr()
        else:
            self.expect("in")
            lower = self.expr()
        self.expect(",")
        body = self.expr()
        self.expect(")")
        return Binder(kind, index, lower, upper, body)

    def call(self) -> Call:
        function = self.next().text
        self.expect("(")
        arguments, separators = self.arguments()
        self.expect(")")
        _check_count(function, len(arguments))
        return Call(function, arguments, separators)

    def arguments(self) -> tuple[tuple[Expression, ...], tuple[str, ...]]:
        found, separators = [self.expr()], []
        while separator := self.take(",", "|"):
            separators.append(separator)
            found.append(self.expr())
        return tuple(found), tuple(separators)

    def name(self) -> str:
        if self.peek().kind != "name":
            raise self.error("expected a name")
        if self.peek().text in RESERVED:
            raise self.error("a reserved name may not be a symbol")
        return self.next().text

    def symbol(self) -> Symbol:
        base = self.name()
        if self.take("_") is None:
            return Symbol(base)
        if self.take("{"):
            subscript, separators = self.arguments()
            self.expect("}")
            return Symbol(base, subscript, separators)
        token = self.next()
        if token.kind == "name":
            return Symbol(base, (Symbol(token.text),))
        if token.kind == "number":
            return Symbol(base, (Number(token.text),))
        raise ExpressionError(f"expected a subscript in {self.text!r}")


def _check_count(function: str, count: int) -> None:
    fewest, most = FUNCTIONS[function]
    if count < fewest or (most is not None and count > most):
        raise ExpressionError(f"`{function}` does not take {count} argument(s)")


_Result = TypeVar("_Result")


def _parse(text: str, rule: Callable[[_Parser], _Result]) -> _Result:
    if not text.isascii():
        raise ExpressionError(f"{text!r} is not ASCII")
    parser = _Parser(text)
    result = rule(parser)
    parser.end()
    return result


def parse_general(text: str) -> Statement:
    return _parse(text, _Parser.statement)


def parse_symbol(text: str) -> Symbol:
    """A symbol as a file declares it: `d`, `n_list`, `x_{i,j}`."""
    return _parse(text, _Parser.symbol)


# ------------------------------------------------------------------------------ symbols
class Symbols:
    """The declared symbols of a block, looked up as 3.2 says: whole first, then by base."""

    def __init__(self, declared: Mapping[str, Declaration]) -> None:
        self._declared: dict[str, Declaration] = {}
        for text, declaration in declared.items():
            key = source(parse_symbol(text))
            if key in self._declared:
                raise ExpressionError(f"`{text}` is declared twice")
            self._declared[key] = declaration

    def whole(self, symbol: Symbol) -> Declaration | None:
        return self._declared.get(source(symbol))

    def base(self, name: str) -> Declaration | None:
        return self._declared.get(name)


def symbol_problems(statement: Statement, symbols: Symbols) -> tuple[str, ...]:
    """What is used without being declared or bound, and what is applied without being a
    declared function, in reading order."""
    found: dict[str, None] = {}

    def visit_symbol(symbol: Symbol, bound: frozenset[str]) -> Declaration | None:
        whole = symbols.whole(symbol) if symbol.subscript or symbol.base not in bound else None
        if whole is not None:
            return whole
        base = None if symbol.base in bound else symbols.base(symbol.base)
        if base is None and symbol.base not in bound:
            found[f"`{symbol.base}` is not declared"] = None
        for part in symbol.subscript:
            visit(part, bound)
        return base

    def visit(node: Expression, bound: frozenset[str]) -> None:
        match node:
            case Symbol():
                visit_symbol(node, bound)
            case Application(function, arguments):
                declaration = visit_symbol(function, bound)
                if declaration is None or declaration.kind != "function":
                    found[f"`{source(function)}` is not a declared function"] = None
                for argument in arguments:
                    visit(argument, bound)
            case Binder(_, index, lower, upper, body):
                visit(lower, bound)
                if upper is not None:
                    visit(upper, bound)
                visit(body, bound | {index})  # in scope in the last argument only
            case _:
                for child in children(node):
                    visit(child, bound)

    for side in statement.sides:
        visit(side, frozenset())
    return tuple(found)


def children(node: Expression) -> Iterator[Expression]:
    match node:
        case Number():
            return
        case Symbol(_, subscript):
            yield from subscript
        case Call(_, arguments):
            yield from arguments
        case Application(function, arguments):
            yield function
            yield from arguments
        case Binder(_, _, lower, upper, body):
            yield lower
            if upper is not None:
                yield upper
            yield body
        case Negative(operand):
            yield operand
        case Sum(first, rest) | Product(first, rest):
            yield first
            for _, operand in rest:
                yield operand
        case Power(base, exponent):
            yield base
            yield exponent


# --------------------------------------------------------------- exact and asymptotic (3.6)
class _CountParser:
    """The two complexity grammars, over the declared variables of the block."""

    def __init__(self, parser: _Parser, variables: Collection[str], *, exact: bool) -> None:
        self._p = parser
        self._variables = {source(parse_symbol(v)) for v in variables}
        self._exact = exact

    def bound(self) -> Call:
        kind = self._p.next()
        if kind.text not in BOUND_KINDS:
            raise ExpressionError(f"{self._p.text!r} is not an O, Theta or Omega bound")
        self._p.expect("(")
        inside = self.sum()
        self._p.expect(")")
        return Call(kind.text, (inside,))

    def sum(self) -> Expression:
        first, rest = self.term(), []
        while sign := self._p.take("+", "-") if self._exact else self._p.take("+"):
            rest.append((sign, self.term()))
        return Sum(first, tuple(rest)) if rest else first

    def term(self) -> Expression:
        first = self.power()
        rest: list[tuple[str, Expression]] = []
        while op := self._p.take("*", "/") if self._exact else self._p.take("*"):
            rest.append((op, self.integer(1) if op == "/" else self.power()))
        return Product(first, tuple(rest)) if rest else first

    def power(self) -> Expression:
        base = self.primary()
        if self._p.take("^") is None:
            return base
        return Power(base, self.integer(0) if self._exact else self.positive())

    def integer(self, smallest: int) -> Number:
        token = self._p.peek()
        if token.kind != "number" or "." in token.text or int(token.text) < smallest:
            raise self._p.error(f"expected an integer >= {smallest}")
        return Number(self._p.next().text)

    def positive(self) -> Number:
        token = self._p.peek()
        if token.kind != "number" or Fraction(token.text) <= 0:
            raise self._p.error("expected a positive number")
        return Number(self._p.next().text)

    def primary(self) -> Expression:
        token = self._p.peek()
        if token.kind == "number":
            return self.integer(0) if self._exact else self.positive()
        if self._p.take("("):
            inside = self.sum()
            self._p.expect(")")
            return inside
        if self._p.peek(1).text == "(":
            if token.text in ("min", "max"):
                return self.call(self.sum)
            if self._exact and token.text in ("floor", "ceil"):
                return self.call(self._rounded)
            if not self._exact and token.text == "log":
                return self.call(self.sum)
        symbol = self._p.symbol()
        if source(symbol) not in self._variables:
            raise ExpressionError(f"`{source(symbol)}` is not a declared variable")
        return symbol

    def call(self, argument: Callable[[], Expression]) -> Call:
        function = self._p.next().text
        self._p.expect("(")
        found = [argument()]
        while function in ("min", "max") and self._p.take(","):
            found.append(argument())
        self._p.expect(")")
        if function in ("min", "max"):
            _check_count(function, len(found))
        return Call(function, tuple(found), (",",) * (len(found) - 1))

    def _rounded(self) -> Expression:
        """The inside of `floor` or `ceil`: a count, or one logarithm with its base."""
        if self._p.peek().text != "log" or self._p.peek(1).text != "(":
            return self.sum()
        self._p.next()
        self._p.expect("(")
        inside = self.sum()
        self._p.expect(",")
        base = self.integer(2)
        self._p.expect(")")
        return Call("log", (inside, base), (",",))


def parse_exact(text: str, variables: Collection[str]) -> Expression:
    return _parse(text, lambda p: _CountParser(p, variables, exact=True).sum())


def parse_asymptotic(text: str, variables: Collection[str]) -> Call:
    return _parse(text, lambda p: _CountParser(p, variables, exact=False).bound())


def checked(value: Fraction) -> Fraction:
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_BITS:
        raise ExpressionError("a number in the expression is too large")
    return value


def rational_power(base: Fraction, exponent: int) -> Fraction:
    if base == 0 and exponent < 0:
        raise ExpressionError("division by zero")
    # The limit is on the value itself (DR-25). An n-bit number to the e has more than (n - 1) * e
    # bits, so what cannot fit is refused before it is computed, and the rest is small enough.
    size = max(base.numerator.bit_length(), base.denominator.bit_length())
    if base not in (0, 1, -1) and (size - 1) * abs(exponent) >= MAX_BITS:
        raise ExpressionError("a number in the expression is too large")
    return checked(base**exponent)


def _log_floor(value: Fraction, base: int) -> int:
    """The largest e with base^e <= value, with no floating-point logarithm."""
    exponent, power = 0, Fraction(1)
    while power * base <= value:
        power, exponent = power * base, exponent + 1
    while power > value:
        power, exponent = power / base, exponent - 1
    return exponent


def _rounded_log(function: str, value: Fraction, base: int) -> Fraction:
    if value <= 0:
        raise ExpressionError("the logarithm of a number that is not positive")
    floor = _log_floor(value, base)
    exact = Fraction(base) ** floor == value
    return Fraction(floor if function == "floor" or exact else floor + 1)


def evaluate_exact(expression: Expression, values: Mapping[str, int]) -> Fraction:
    """The value of a tree from `parse_exact` at `values` (symbol -> integer)."""
    known = {source(parse_symbol(name)): Fraction(value) for name, value in values.items()}

    def value(node: Expression) -> Fraction:
        return checked(raw(node))

    def raw(node: Expression) -> Fraction:
        match node:
            case Number():
                return node.value
            case Symbol():
                if source(node) not in known:
                    raise ExpressionError(f"`{source(node)}` has no value")
                return known[source(node)]
            case Sum(first, rest):
                total = value(first)
                for sign, term in rest:
                    total += value(term) if sign == "+" else -value(term)
                return total
            case Product(first, rest):
                total = value(first)
                for op, factor in rest:
                    total = checked(total * value(factor) if op == "*" else total / value(factor))
                return total
            case Power(base, exponent):
                return rational_power(value(base), int(value(exponent)))
            case Call("min", arguments):
                return min(value(a) for a in arguments)
            case Call("max", arguments):
                return max(value(a) for a in arguments)
            case Call(function, (Call("log", (inside, base)),)):
                return _rounded_log(function, value(inside), int(value(base)))
            case Call("floor", (inside,)):
                return Fraction(math.floor(value(inside)))
            case Call("ceil", (inside,)):
                return Fraction(math.ceil(value(inside)))
        raise AssertionError(node)

    return value(expression)
