"""Expressions of course format 3: tokens, syntax trees and the general grammar
(`docs/PHASE_8_LEARNING_A4_CONTRACT_V2.md` 3.1 and 3.2, with DR-14, DR-16 and DR-17).

Written from the contract and protocol text only; nothing here reads application code. The exact
and asymptotic grammars of 3.6 are in `eval/course3_rows.py` and share this tokeniser and tree.

Two kinds of failure are kept apart:
- `ParseError`: the text breaks the contract (the size limits of DR-16 included);
- `EvaluatorLimit`: a guard of this program only. The contract does not name it, so a caller must
  report "not measured", never a fail.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

MAX_NESTING = 40  # DR-16; `(` and `{` are counted together (DR-25)
MAX_NUMBER_CHARS = 1_000  # DR-16
MAX_VALUE_BITS = 10_000  # DR-16; the numerator and the denominator each on its own (DR-25)
MAX_TOKENS = 20_000  # this evaluator's own guard

RELATIONS = frozenset({"=", "!=", "<", "<=", ">", ">=", "~=", "->", "in", "propto"})
BINDERS = frozenset({"sum", "prod", "min", "max", "argmin", "argmax"})
# Function name -> (fewest arguments, most arguments; None = no upper limit)
FUNCTIONS: dict[str, tuple[int, int | None]] = {
    **dict.fromkeys(
        ("exp", "ln", "sqrt", "floor", "ceil", "abs", "norm", "card", "transpose"), (1, 1)
    ),
    **dict.fromkeys(("log", "dot", "diff"), (2, 2)),
    "min": (2, None),
    "max": (2, None),
    "vec": (1, None),
}
RESERVED = frozenset(FUNCTIONS) | BINDERS | {"in", "propto", "O", "Theta", "Omega"}


class ParseError(ValueError):
    """The text is not an expression of its grammar."""


class EvaluatorLimit(RuntimeError):
    """This program will not compute the answer (too large). Never a verdict on the lesson."""


class NoValue(ArithmeticError):
    """No normal form or value: undefined, or over the 10,000-bit limit (DR-17)."""


# ------------------------------------------------------------------ tokens (3.1)


@dataclass(frozen=True)
class Token:
    kind: str  # "number" | "name" | "op" | "end"
    text: str


_TOKEN = re.compile(
    r"(?P<number>[0-9]+(?:\.[0-9]+)?)"
    r"|(?P<name>[A-Za-z][A-Za-z0-9]*)"
    r"|(?P<op>\.\.|<=|>=|!=|~=|->|[-+*/^(),|_{}=<>])"
)
END = Token("end", "")


def tokenise(text: str) -> list[Token]:
    tokens: list[Token] = []
    at = 0
    while at < len(text):
        if text[at] == " ":
            at += 1
            continue
        match = _TOKEN.match(text, at)
        if match is None:
            raise ParseError(f"unexpected character at {at}")
        kind, value = str(match.lastgroup), match.group()
        if kind == "number" and len(value) > MAX_NUMBER_CHARS:
            raise ParseError("a number of more than 1,000 characters")
        if value in ("in", "propto"):
            kind = "op"
        tokens.append(Token(kind, value))
        if len(tokens) > MAX_TOKENS:
            raise EvaluatorLimit("more than 20,000 tokens")
        at = match.end()
    return tokens


# ------------------------------------------------------------------ the tree


@dataclass(frozen=True)
class Num:
    value: Fraction


@dataclass(frozen=True)
class Sym:
    """A symbol. `key` is its text with any braces removed, so `x_i` and `x_{i}` are one."""

    base: str
    key: str
    subscript: tuple[Expr, ...] = ()
    reserved_subscript: bool = False  # `x_max`: allowed only when declared whole (DR-14)


@dataclass(frozen=True)
class Neg:
    of: Expr


@dataclass(frozen=True)
class Add:
    terms: tuple[tuple[str, Expr], ...]  # ("+" | "-", term); the first is always "+"


@dataclass(frozen=True)
class Mul:
    factors: tuple[tuple[str, Expr], ...]  # ("*" | "/", factor); the first is always "*"


@dataclass(frozen=True)
class Pow:
    base: Expr
    exponent: Expr


@dataclass(frozen=True)
class Call:
    function: str
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class Apply:
    function: Sym
    args: tuple[Expr, ...]


@dataclass(frozen=True)
class Bind:
    """`sum(i=1..d, body)` (low, high) or `max(c in C, body)` (over)."""

    binder: str
    index: str
    body: Expr
    low: Expr | None = None
    high: Expr | None = None
    over: Expr | None = None


Expr = Num | Sym | Neg | Add | Mul | Pow | Call | Apply | Bind


@dataclass(frozen=True)
class Statement:
    sides: tuple[Expr, ...]
    relations: tuple[str, ...]


# ------------------------------------------------------------------ the general grammar (3.2)


class Cursor:
    """A place in the token list, with the bracket limit. Shared by the three grammars."""

    def __init__(self, text: str) -> None:
        self.tokens = tokenise(text)
        self.at = 0
        self.depth = 0

    def peek(self, ahead: int = 0) -> Token:
        place = self.at + ahead
        return self.tokens[place] if place < len(self.tokens) else END

    def sees(self, *ops: str) -> bool:
        token = self.peek()
        return token.kind == "op" and token.text in ops

    def take(self) -> Token:
        token = self.peek()
        self.at += 1
        return token

    def expect(self, op: str) -> None:
        if not self.sees(op):
            raise ParseError(f"expected {op!r}, found {self.peek().text!r}")
        self.at += 1

    def open(self, op: str) -> None:
        self.expect(op)
        self.depth += 1
        if self.depth > MAX_NESTING:
            raise ParseError("brackets nested deeper than 40")

    def close(self, op: str) -> None:
        self.expect(op)
        self.depth -= 1

    def finish(self) -> None:
        if self.peek() is not END:
            raise ParseError(f"unexpected {self.peek().text!r}")


class _General:
    def __init__(self, cursor: Cursor) -> None:
        self.c = cursor

    def statement(self) -> Statement:
        sides, relations = [self.expr()], []
        while self.c.peek().kind == "op" and self.c.peek().text in RELATIONS:
            relations.append(self.c.take().text)
            sides.append(self.expr())
        self.c.finish()
        return Statement(tuple(sides), tuple(relations))

    def expr(self) -> Expr:
        negative = self.c.sees("-")
        if negative:
            self.c.take()
        first = self.term()
        terms = [("+", Neg(first) if negative else first)]
        while self.c.sees("+", "-"):
            sign = self.c.take().text
            terms.append((sign, self.term()))
        return terms[0][1] if len(terms) == 1 else Add(tuple(terms))

    def term(self) -> Expr:
        factors = [("*", self.power())]
        while self.c.sees("*", "/"):
            op = self.c.take().text
            factors.append((op, self.power()))
        return factors[0][1] if len(factors) == 1 else Mul(tuple(factors))

    def power(self) -> Expr:
        base = self.primary()
        if not self.c.sees("^"):
            return base
        self.c.take()
        negative = self.c.sees("-")
        if negative:
            self.c.take()
        exponent = self.primary()
        return Pow(base, Neg(exponent) if negative else exponent)

    def primary(self) -> Expr:
        token = self.c.peek()
        if token.kind == "number":
            self.c.take()
            return Num(Fraction(token.text))
        if self.c.sees("("):
            self.c.open("(")
            inner = self.expr()
            self.c.close(")")
            return inner
        if token.kind != "name":
            raise ParseError(f"expected a value, found {token.text!r}")
        if token.text in RESERVED:
            return self.binder() if self.is_binder() else self.call()
        symbol = self.symbol()
        return Apply(symbol, self.args("(", ")")) if self.c.sees("(") else symbol

    def is_binder(self) -> bool:
        after = self.c.peek(3)
        return (
            self.c.peek().text in BINDERS
            and self.c.peek(1).text == "("
            and self.c.peek(2).kind == "name"
            and after.kind == "op"
            and after.text in ("=", "in")
        )

    def binder(self) -> Expr:
        binder = self.c.take().text
        self.c.open("(")
        index = self.c.take().text
        if index in RESERVED:
            raise ParseError(f"{index!r} is reserved")
        low = high = over = None
        if self.c.take().text == "=":
            low = self.expr()
            self.c.expect("..")
            high = self.expr()
        else:
            over = self.expr()
        self.c.expect(",")
        body = self.expr()
        self.c.close(")")
        return Bind(binder, index, body, low, high, over)

    def call(self) -> Expr:
        name = self.c.take().text
        if name not in FUNCTIONS:
            raise ParseError(f"{name!r} is reserved")
        args = self.args("(", ")")
        fewest, most = FUNCTIONS[name]
        if len(args) < fewest or (most is not None and len(args) > most):
            raise ParseError(f"{name!r} does not take {len(args)} argument(s)")
        return Call(name, args)

    def args(self, opening: str, closing: str) -> tuple[Expr, ...]:
        self.c.open(opening)
        args = [self.expr()]
        while self.c.sees(",", "|"):
            self.c.take()
            args.append(self.expr())
        self.c.close(closing)
        return tuple(args)

    def symbol(self) -> Sym:
        base = self.c.take().text
        if not self.c.sees("_"):
            return Sym(base, base)
        self.c.take()
        if self.c.sees("{"):
            start = self.c.at + 1
            args = self.args("{", "}")
            inside = "".join(
                "," if t.text == "|" else t.text for t in self.c.tokens[start : self.c.at - 1]
            )
            return Sym(base, f"{base}_{inside}", args)
        token = self.c.take()
        key = f"{base}_{token.text}"
        if token.kind == "number":
            return Sym(base, key, (Num(Fraction(token.text)),))
        if token.text in RESERVED:  # `in` and `propto` are names too, though they read as operators
            return Sym(base, key, (), reserved_subscript=True)
        if token.kind != "name":
            raise ParseError("a subscript is a name, a number or {...}")
        return Sym(base, key, (Sym(token.text, token.text),))


def parse_statement(text: str) -> Statement:
    """One general statement (3.2); an expression with no relation is a statement of one side."""
    return _General(Cursor(text)).statement()


def read_symbol(cursor: Cursor) -> Sym:
    """The symbol at the cursor: a name, or a name with its subscript."""
    token = cursor.peek()
    if token.kind != "name" or token.text in RESERVED:
        raise ParseError(f"expected a symbol, found {token.text!r}")
    return _General(cursor).symbol()


def parse_symbol(text: str) -> Sym:
    """A declared symbol, alone."""
    cursor = Cursor(text)
    symbol = read_symbol(cursor)
    cursor.finish()
    return symbol


# ------------------------------------------------------------------ guarded rational arithmetic


def checked(value: Fraction) -> Fraction:
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_VALUE_BITS:
        raise NoValue("a value of more than 10,000 bits")
    return value


def integer_power(base: Fraction, exponent: int) -> Fraction:
    """`base ** exponent`, refused before it is computed when it cannot fit the limit."""
    if base == 0 and exponent < 0:
        raise NoValue("division by zero")
    if base in (0, 1, -1):
        return base ** (exponent % 2 + 2) if exponent else Fraction(1)
    bits = max(base.numerator.bit_length(), base.denominator.bit_length())
    if (bits - 1) * abs(exponent) > MAX_VALUE_BITS:
        raise NoValue("a value of more than 10,000 bits")
    return checked(base**exponent)
