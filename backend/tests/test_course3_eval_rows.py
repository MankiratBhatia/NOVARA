"""The course evaluator's complexity rows for format 3 (contract_v2 3.6; protocol 6.2.4; DR-16,
DR-23): the exact and asymptotic grammars, exact values and the input grid."""

from __future__ import annotations

from fractions import Fraction

import pytest
from eval.course3_expr import NoValue, ParseError
from eval.course3_rows import (
    Variable,
    evaluate,
    grid,
    grid_count,
    parse_asymptotic,
    parse_exact,
    variables_of,
    with_bounding,
)


def value(text: str, **values: int) -> Fraction:
    return evaluate(parse_exact(text), values)


# ------------------------------------------------------------------ grammars


@pytest.mark.parametrize(
    "text",
    [
        "-N",
        "N/d",
        "N/0",
        "1.5*N",
        "N^k",
        "N^2^2",
        "log(N,2)",
        "floor(log(N,1))",
        "floor(log(N))",
        "floor(log(N,2)+1)",
        "floor(N,2)",
        "min(N)",
        "O(N)",
        "f(N)",
        "sqrt(N)",
        "N = d",
        "n_{a b}",
        "n_{",
    ],
)
def test_the_exact_grammar_refuses(text: str) -> None:
    with pytest.raises(ParseError):
        parse_exact(text)


@pytest.mark.parametrize(
    "text",
    [
        "N",
        "O(N - 1)",
        "O(N/2)",
        "O(0)",
        "O(N^0)",
        "O(N^k)",
        "Theta(N + O(d))",
        "O(log(N, 2))",
        "O(min(N))",
        "O(N) + O(d)",
        "o(N)",
        "O(sqrt(N))",
        "O(-N)",
    ],
)
def test_the_asymptotic_grammar_refuses(text: str) -> None:
    with pytest.raises(ParseError):
        parse_asymptotic(text)


def test_rows_parse_and_name_their_variables() -> None:
    bound = parse_asymptotic("Omega(N^1.5*log(max(d, k)) + 2)")
    assert bound.symbol == "Omega"
    assert variables_of(bound.body) == {"N", "d", "k"}
    exact = parse_exact("N*ceil(log(n_list,2)) + ef_{c}^2")
    assert variables_of(exact) == {"N", "n_list", "ef_c"}
    with pytest.raises(ParseError):
        parse_exact("(" * 41 + "N" + ")" * 41)


def test_brackets_and_braces_are_counted_together() -> None:
    """DR-25, in both row grammars: a subscript's own brackets add to those around it."""
    for around in ("(", "floor("):
        parse_exact(around * 38 + "n_{(i)}" + ")" * 38)
        with pytest.raises(ParseError):
            parse_exact(around * 39 + "n_{(i)}" + ")" * 39)
    parse_asymptotic("O" + "(" * 38 + "n_{(i)}" + ")" * 38)
    with pytest.raises(ParseError):
        parse_asymptotic("O" + "(" * 39 + "n_{(i)}" + ")" * 39)


# ------------------------------------------------------------------ values


def test_exact_values_by_hand() -> None:
    assert value("4*N*d", N=1_000_000, d=384) == 1_536_000_000
    assert value("N*(N-1)/2", N=7) == 21
    assert value("N/2 - d", N=3, d=2) == Fraction(-1, 2)
    assert value("floor(N/2) + ceil(N/2)", N=7) == 3 + 4
    assert value("floor(d-N/2)", N=7, d=1) == -3  # floor(-2.5)
    assert value("min(N, d, 5)*max(N, d)", N=3, d=9) == 27
    assert value("(N-1)^0", N=1) == 1
    # 2^3 = 8 <= 10 < 16 = 2^4; an exact power has equal floor and ceiling.
    assert value("floor(log(N,2))", N=10) == 3 and value("ceil(log(N,2))", N=10) == 4
    assert value("floor(log(N,2))", N=8) == 3 and value("ceil(log(N,2))", N=8) == 3
    # 1/3 lies between 2^-2 and 2^-1.
    assert value("floor(log(N/3,2))", N=1) == -2 and value("ceil(log(N/3,2))", N=1) == -1
    # A float logarithm gives 2.9999999999999996 for log10(1000) in some forms; this is exact.
    assert value("floor(log(N,10))", N=1000) == 3
    assert value("ceil(log(N,2))", N=2**60 + 1) == 61


def test_values_that_do_not_exist() -> None:
    with pytest.raises(NoValue):
        value("floor(log(k-1,2))", k=1)  # the contract's own example of an undefined row
    with pytest.raises(NoValue):
        value("N^99999999999", N=2)
    with pytest.raises(NoValue):
        value("2^9999*2^9999")
    with pytest.raises(NoValue):
        value("N")
    assert value("2^9999") == 2**9999
    # DR-25: 3^6309 has exactly 10,000 bits, 3^6310 has 10,002; each half counts on its own.
    assert value("3^6309") == 3**6309
    assert value("(N/3)^6309", N=2) == Fraction(2, 3) ** 6309
    for text in ("3^6310", "(N/3)^6310"):
        with pytest.raises(NoValue):
            value(text, N=2)


# ------------------------------------------------------------------ the grid

N, D = Variable("N"), Variable("d")
K = Variable("k", 1, "N")


def test_the_grid_of_top_k_by_hand() -> None:
    """N and d take {1, 2, 3, 7, 16}. k takes {1, 2, 3, 7, 16, ceil(N/2), N-1, N} within [1, N]:
    N = 1: {1}; 2: {1, 2}; 3: {1, 2, 3}; 7: {1, 2, 3, 4, 6, 7}; 16: {1, 2, 3, 7, 8, 15, 16}.
    That is 1 + 2 + 3 + 6 + 7 = 19 pairs, times 5 values of d."""
    points = list(grid([N, D, K]))
    assert len(points) == 95 == grid_count([N, D, K])
    assert sorted({p["k"] for p in points if p["N"] == 7}) == [1, 2, 3, 4, 6, 7]
    assert sorted({p["k"] for p in points if p["N"] == 16}) == [1, 2, 3, 7, 8, 15, 16]
    assert list(grid([K, D, N]))[0].keys() == {"N", "d", "k"}  # any order of declaration


def test_a_value_that_leaves_no_room_is_in_no_point() -> None:
    """m has lower bound 3, so N = 1 and N = 2 cannot be: N = 3 gives {3}, 7 gives {3, 4, 5, 6, 7}
    (ceil(7/2) = 4, 6, 7, and 3, 4, 5), 16 gives {3, 4, 5, 7, 8, 15, 16}."""
    variables = [N, Variable("m", 3, "N")]
    points = list(grid(variables))
    assert {p["N"] for p in points} == {3, 7, 16}
    assert len(points) == 1 + 5 + 7 == grid_count(variables)


def test_the_counts_of_dr_23() -> None:
    """The plan's table, which was counted by another script."""

    def free(*names: str) -> list[Variable]:
        return [Variable(name) for name in names]

    hnsw = [N, D, Variable("M", 2), Variable("ef_construction"), Variable("ef"), K]
    ivf_pq = [N, D, Variable("C"), Variable("nprobe", 1, "C"), Variable("m", 1, "d"), K]
    shared = [N, *(Variable(name, 1, "N") for name in "abcde")]
    assert grid_count(hnsw) == 11_875
    assert grid_count(free(*"abcdef")) == 15_625
    assert grid_count([*ivf_pq, Variable("K", 2)]) == 34_295
    assert grid_count(ivf_pq) == 6_859
    assert grid_count(free(*"abcdefg")) == 78_125
    assert grid_count(shared) == 24_859
    assert grid_count(hnsw) == sum(1 for _ in grid(hnsw))
    assert grid_count(free(*(f"v{i}" for i in range(60)))) == 5**60  # counted, never listed


def test_bounding_variables_and_bad_ranges() -> None:
    chain = [N, D, K, Variable("j", 1, "k")]
    assert [v.symbol for v in with_bounding(chain, ["j"])] == ["N", "k", "j"]
    for bad in (
        [Variable("a", 1, "b"), Variable("b", 1, "a")],
        [Variable("a", 1, "z")],
        [N, N],
    ):
        with pytest.raises(ValueError):
            grid_count(bad)
