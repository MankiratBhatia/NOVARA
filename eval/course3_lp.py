"""A small linear program solver in exact rational arithmetic (two-phase simplex, Bland's rule).

Used by `eval/course3_growth.py`, whose answers may not rest on floating-point tolerances
(protocol 5.4.4, the soundness requirement). Problems there have a handful of variables.
"""

from __future__ import annotations

from collections.abc import Sequence
from fractions import Fraction

Row = tuple[Sequence[Fraction | int], str, Fraction | int]  # coefficients, "<=" | ">=" | "=", bound


class Unbounded(ArithmeticError):
    """The objective has no maximum."""


def maximise(
    objective: Sequence[Fraction | int], rows: Sequence[Row]
) -> tuple[Fraction, list[Fraction]] | None:
    """The maximum of `objective` over x >= 0 meeting every row, with a point that reaches it.
    None when no x meets the rows."""
    n = len(objective)
    slacks = sum(1 for _, sense, _ in rows if sense != "=")
    width = n + slacks + len(rows)  # the last len(rows) columns are artificial
    table: list[list[Fraction]] = []
    slack = n
    for i, (coefficients, sense, bound) in enumerate(rows):
        line = [Fraction(c) for c in coefficients] + [Fraction(0)] * (width - n)
        if sense != "=":
            line[slack] = Fraction(1 if sense == "<=" else -1)
            slack += 1
        line.append(Fraction(bound))
        if line[-1] < 0:
            line = [-c for c in line]
        line[n + slacks + i] = Fraction(1)
        table.append(line)
    basis = [n + slacks + i for i in range(len(rows))]

    first = [Fraction(0)] * (n + slacks) + [Fraction(-1)] * len(rows)
    if _improve(table, basis, first, width) != 0:
        return None
    # Move artificial columns out of the basis; a line with nothing else in it says 0 = 0.
    for i in reversed(range(len(table))):
        if basis[i] >= n + slacks:
            column = next((j for j in range(n + slacks) if table[i][j] != 0), None)
            if column is None:
                del table[i], basis[i]
            else:
                _pivot(table, basis, i, column)
    second = [Fraction(c) for c in objective] + [Fraction(0)] * (width - n)
    value = _improve(table, basis, second, n + slacks)
    point = [Fraction(0)] * n
    for i, column in enumerate(basis):
        if column < n:
            point[column] = table[i][-1]
    return value, point


def _improve(
    table: list[list[Fraction]], basis: list[int], costs: list[Fraction], usable: int
) -> Fraction:
    """Pivot until no column among the first `usable` raises the objective; its value."""
    while True:
        priced = [(costs[b], line) for b, line in zip(basis, table, strict=True) if costs[b]]
        entering = None
        for j in range(usable):
            if costs[j] > sum((cost * line[j] for cost, line in priced if line[j]), Fraction(0)):
                entering = j
                break
        if entering is None:
            return sum((cost * line[-1] for cost, line in priced), Fraction(0))
        leaving = min(
            (
                (line[-1] / line[entering], basis[i], i)
                for i, line in enumerate(table)
                if line[entering] > 0
            ),
            default=None,
        )
        if leaving is None:
            raise Unbounded
        _pivot(table, basis, leaving[2], entering)


def _pivot(table: list[list[Fraction]], basis: list[int], row: int, column: int) -> None:
    by = table[row][column]
    table[row] = [c / by if c else c for c in table[row]]
    for i, line in enumerate(table):
        if i != row and line[column] != 0:
            times = line[column]
            table[i] = [c - times * p if p else c for c, p in zip(line, table[row], strict=True)]
    basis[row] = column
