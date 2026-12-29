"""Formulas and derivations, and the numbers of symbolic blocks (`contract_v2` 3.4, 3.5, 3.7).

Each check returns `(rule, what failed)`, or None.

Dependency rule: `app.learn.*` and the standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from fractions import Fraction

from app.learn.format3.expressions import (
    Declaration,
    ExpressionError,
    Statement,
    Symbols,
    parse_general,
    parse_symbol,
    source,
    symbol_problems,
)
from app.learn.format3.log import Rule
from app.learn.format3.models import Constant, SymbolEntry
from app.learn.format3.normal_form import normal_form
from app.learn.spans import number_key, number_tokens

Problem = tuple[Rule, str]
_SUBSCRIPT = re.compile(r"_\{[^}]*\}|_[A-Za-z0-9]+")
_LITERAL = re.compile(r"(?<![A-Za-z0-9])(?<![0-9]\.)[0-9]+(?:\.[0-9]+)?")


def declared_symbols(own: Iterable[SymbolEntry], notation: Iterable[SymbolEntry]) -> Symbols:
    """The block's symbols, then the notation table's that it does not redeclare. Raises
    `ExpressionError` for a symbol that does not parse or is declared twice in the block."""
    declared = {
        e.symbol: Declaration(kind=e.kind, result=e.result, elements=e.elements) for e in own
    }
    if len(declared) != len(list(own)):
        raise ExpressionError("a symbol is declared twice")
    mine = {source(parse_symbol(text)) for text in declared}
    for entry in notation:
        if source(parse_symbol(entry.symbol)) not in mine:
            declared[entry.symbol] = Declaration(
                kind=entry.kind, result=entry.result, elements=entry.elements
            )
    return Symbols(declared)


def read(expression: str, symbols: Symbols) -> Statement | Problem:
    try:
        statement = parse_general(expression)
    except ExpressionError:
        return "expression_invalid", expression
    if symbol_problems(statement, symbols):
        return "undeclared_symbol", expression
    return statement


def expressions_problem(
    expressions: Sequence[str],
    own: Sequence[SymbolEntry],
    notation: Sequence[SymbolEntry],
    *,
    final: tuple[str, Sequence[SymbolEntry]] | None = None,
) -> Problem | None:
    """The expressions parse and use declared symbols. With `final` (an expression and the
    symbols of its own block), the last one is structurally equal to it."""
    try:
        symbols = declared_symbols(own, notation)
    except ExpressionError:
        return "expression_invalid", ", ".join(e.symbol for e in own)
    last: Statement | None = None
    for expression in expressions:
        found = read(expression, symbols)
        if not isinstance(found, Statement):
            return found
        last = found
    if final is None:
        return None
    text, theirs = final
    try:
        other = declared_symbols(theirs, notation)
        target = read(text, other)
        if not isinstance(target, Statement):
            return target if theirs is own else ("final_form", text)
        same = last is not None and normal_form(last, symbols) == normal_form(target, other)
    except ExpressionError:
        same = False
    return None if same else ("final_form", text)


def literals(expression: str, *, subscripts: bool = True) -> set[Fraction]:
    """The numbers written in an expression; `x_1` holds one only with `subscripts`."""
    return {Fraction(t) for t in literal_tokens(expression, subscripts=subscripts)}


def literal_tokens(expression: str, *, subscripts: bool = True) -> list[str]:
    """The same, as written. The 10 of `1..10` is a number; the 5 of `x5` is not."""
    found: list[str] = _LITERAL.findall(
        expression if subscripts else _SUBSCRIPT.sub("", expression)
    )
    return found


def constants(entries: Iterable[Constant]) -> set[Fraction]:
    return {Fraction(str(c.value)) for c in entries}


def numbers_in(text: str) -> set[Fraction]:
    return {n for n in map(number, number_tokens(text)) if n is not None}


def number(token: str) -> Fraction | None:
    """A token's value; "1.2.3" (a version, a section) has none."""
    try:
        return Fraction(number_key(token))
    except ValueError:
        return None
