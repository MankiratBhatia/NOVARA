"""The course evaluator's comparison of growth rates (protocol 5.4.3, 5.4.4, 5.4.7): the relations
under W1 to W10 and W18 to W20, and what must stay undecided. Each expected value is derived in
the comment beside it, from the definitions."""

from __future__ import annotations

import math
import random
from fractions import Fraction

import pytest
from eval.course3_growth import Comparison, GrowthFormError, Path, compare, displayed_form
from eval.course3_lp import Unbounded, maximise
from eval.course3_rows import Variable, parse_asymptotic, parse_exact

TOP_K = [Variable("N"), Variable("d"), Variable("k", 1, "N")]
FREE = [Variable("N"), Variable("d"), Variable("k")]


def relation(
    f: str, g: str, growing: str, variables: list[Variable] = TOP_K, *, exact_g: bool = False
) -> Comparison:
    right = parse_exact(g) if exact_g else parse_asymptotic(f"Theta({g})").body
    return compare(parse_asymptotic(f"Theta({f})").body, right, variables, growing)


# ------------------------------------------------------------------ the worked cases

WORKED = [
    # case, lesson f, register g, growing, f in O(g), g in O(f)
    ("W1", "N*log(N) + N", "N*log(N)", "N", True, True),  # N <= N log N from N = 2 (base 2)
    # With k growing, log k >= 1, so N <= N log k: both ways.
    ("W2", "N*log(k)", "N + N*log(k)", "Nk", True, True),
    # k held at 1: f = 0 and g = N. So g is not in O(f); f <= g always.
    ("W3", "N*log(k)", "N + N*log(k)", "N", True, False),
    # k <= N gives f <= g. Take k = log N: g / f = log N / log log N has no bound.
    ("W4", "N*log(k)", "N*log(N)", "Nk", True, False),
    ("W5", "N^2", "N*log(N)", "N", False, True),  # N / log N has no bound
    ("W6", "N", "N*log(N)", "N", True, False),
    ("W7", "N", "N*log(N)", "N", True, False),  # W6's pair; the lesson's bound symbol differs
    ("W8", "N^2", "N*log(N)", "N", False, True),
    # log N * log d against (log N)^1.5 + (log d)^1.5: with N = d the quotient is
    # (log N)^2 / (2 (log N)^1.5), unbounded; with d fixed large and N growing the other way.
    ("W18", "log(N)*log(d)", "log(N)^1.5 + log(d)^1.5", "Nd", False, False),
    ("W19", "N^2", "N*log(N)", "N", False, True),
    ("W20", "N", "N*log(N)", "N", True, False),
]


@pytest.mark.parametrize(("case", "f", "g", "growing", "up", "down"), WORKED)
def test_worked_cases(case: str, f: str, g: str, growing: str, up: bool, down: bool) -> None:
    assert relation(f, g, growing) == Comparison(up, down), case


def test_worked_cases_against_an_exact_row() -> None:
    """W9 and W10: R1 is the exact row N*d, with d held."""
    assert relation("N*d", "N*d", "N", exact_g=True).same is True  # W9
    assert relation("N", "N*d", "N", exact_g=True).same is True  # d is a constant
    # W10: log N <= N * d, and N * d / log N has no bound.
    assert relation("log(N)", "N*d", "N", exact_g=True) == Comparison(True, False)


def test_the_logarithmic_level_needs_one_set_of_weights() -> None:
    """W18: each ray alone passes, so a ray-by-ray check would say yes. The bound is true with
    the exponents 2: log N * log d <= ((log N)^2 + (log d)^2) / 2."""
    assert relation("log(N)*log(d)", "log(N)^2 + log(d)^2", "Nd").f_in_o_g is True
    # The same on the polynomial level (5.4.4 step 5's own example).
    assert relation("N*d", "N^1.5 + d^1.5", "Nd").f_in_o_g is False


# ------------------------------------------------------------------ where step 6 to the letter errs


def test_step_6_keeps_no_monomial_but_the_bound_is_true() -> None:
    """N*d <= (N^2 + d^2) / 2. The only weights are (1/2, 1/2), tight on every ray; neither N^2
    nor d^2 has N*d's exponents there, so step 6 as written has nothing left and would say no."""
    assert relation("N*d", "N^2 + d^2", "Nd", FREE).f_in_o_g is True


def test_step_6_passes_but_the_bound_is_false() -> None:
    """At d = log N, f = N * (log N)^2.5 and g = N * (log N)^2 + N * (log N)^1.2, so f / g grows
    like (log N)^0.5. Step 6 as written keeps both monomials on the ray of N and N * (log N)^2
    passes there."""
    f, g = "N*d*log(N)^1.5", "N*log(N)^2 + N*d^1.2"
    assert relation(f, g, "Nd", FREE).f_in_o_g is False


def test_a_counterexample_that_needs_a_logarithmic_offset() -> None:
    """N = d = e^T, k = e^T / T^(1/3): f = e^(3T) * T^(2/3), and each term of g is at most about
    e^(3T) (the last: e^(3T) / T * T). So f / g grows like T^(2/3)."""
    f, g = "N*d*k*log(N)", "N^3 + d^3 + k^3*log(k)"
    assert relation(f, g, "Ndk", FREE).f_in_o_g is False
    assert relation("N*d*k", g, "Ndk", FREE).f_in_o_g is True  # the mean of three cubes


# ------------------------------------------------------------------ ranges, max, min, held


def test_ranges_shape_the_cone() -> None:
    assert relation("k", "N", "Nk").f_in_o_g is True  # k <= N
    assert relation("k", "N", "Nk", FREE).f_in_o_g is False  # no range
    chain = [Variable("N"), Variable("k", 1, "N"), Variable("m", 1, "k")]
    assert relation("m", "N", "Nkm", chain).f_in_o_g is True  # through k, which neither uses
    assert relation("m^2", "N*k", "Nkm", chain).f_in_o_g is True
    assert relation("m*N", "k^2", "Nkm", chain).f_in_o_g is False  # N alone can be large


def test_two_variables_bounded_by_the_same_one() -> None:
    """a <= N and b <= N. With a = b = N, a * b is N^2 and beats N^1.5; with b fixed or with a
    fixed it does not, so the direction in which all three grow together is needed."""
    two = [Variable("N"), Variable("a", 1, "N"), Variable("b", 1, "N")]
    assert relation("a*b", "N^2", "Nab", two).f_in_o_g is True
    assert relation("a*b", "N^1.5", "Nab", two).f_in_o_g is False
    assert relation("a*b", "a^2 + b^2", "Nab", two).f_in_o_g is True
    assert relation("a", "b", "Nab", two).f_in_o_g is False  # they do not bound each other
    assert relation("a*b", "N*max(a, b)", "Nab", two).f_in_o_g is True


def test_a_forced_tie_between_bounded_variables() -> None:
    """k <= N. k^2 * log N beats N * k only near k = N (elsewhere N / k is a power of N): there
    f / g is log N. The path found must keep k <= N."""
    found = relation("k^2*log(N)", "N*k", "Nk")
    assert found == Comparison(False, False)
    assert found.f_escapes is not None
    (cn, pn, xn), (ck, pk, xk) = (found.f_escapes.speeds[v] for v in "Nk")
    assert (cn, pn) == (ck, pk) and xk <= xn
    assert relation("k^2", "N*k", "Nk").f_in_o_g is True


def test_max_and_min() -> None:
    assert relation("max(N, d)", "N + d", "Nd").same is True
    assert relation("min(N, k)", "k", "Nk").same is True
    undecided = relation("min(N, d)", "N", "Nd")
    assert undecided == Comparison(None, None, "a minimum of terms that do not compare")
    assert undecided.same is None


def test_held_variables_in_logarithms() -> None:
    two = [Variable("N"), Variable("k", 2, "N")]
    assert relation("N*log(k)", "N", "N", two).same is True  # k >= 2: log k > 0
    assert relation("N*log(k)", "N", "N").same is False  # k may be 1
    assert relation("N*log(2*k)", "N", "N").same is True  # log(2k) >= log 2
    assert relation("log(N*k)", "log(N)", "N").same is True  # log N + a constant
    # j <= k: "k is 1 and j is more" cannot be, and in each other case log j <= c * log k ...
    chain = [Variable("N"), Variable("k", 1, "N"), Variable("j", 1, "k")]
    assert relation("N*log(j)", "N*log(k)", "N", chain).f_in_o_g is True
    # ... while "j is 1 and k is more" can.
    assert relation("N*log(j)", "N*log(k)", "N", chain).g_in_o_f is False


HELD = [Variable("N"), Variable("k"), Variable("j")]
ABOVE = [Variable("N"), Variable("k", 3), Variable("j")]


@pytest.mark.parametrize(
    ("f", "g", "variables", "up", "down"),
    [
        # k = 1 makes the minimum 1 and f = 0, while g = N.
        ("N*log(min(2, k))", "N", HELD, True, False),
        ("N*log(min(k, 2))", "N", HELD, True, False),
        # Both are 0 at k = 1 and a constant times N for k >= 2.
        ("N*log(k)", "N*log(min(2, k))", HELD, True, True),
        ("N*log(k)", "N*log(min(k, 2))", HELD, True, True),
        # k = 2, j = 1: f = 0 and g = N. Whenever g is 0 (k = 1), so is f.
        ("N*log(min(k, j))", "N*log(k)", HELD, True, False),
        ("N*log(min(j, k))", "N*log(k)", HELD, True, False),
        # A maximum is 1 only when both are: g = 0 with f = N at k = 1, j = 2.
        ("N*log(max(k, j))", "N*log(k)", HELD, False, True),
        ("N*log(max(j, k))", "N*log(k)", HELD, False, True),
        ("N*log(max(k, k))", "N*log(k)", HELD, True, True),  # not log(k + k), which is above 0
        ("N*log(max(1, 1))", "N", HELD, True, False),  # 0, not log 2
        ("N*log(max(2, k))", "N", HELD, True, True),
        ("N*log(max(k, 2))", "N", HELD, True, True),
        # Nested: min(k, max(j, 2)) is 1 exactly when k is; max(1, min(k, j)) when either is.
        ("N*log(min(k, max(j, 2)))", "N*log(k)", HELD, True, True),
        ("N*log(min(max(2, j), k))", "N*log(k)", HELD, True, True),
        ("N*log(max(1, min(k, j)))", "N*log(k)", HELD, True, False),
        # What grows is the larger one in the end, so this is N * log k.
        ("N*log(min(N, k))", "N*log(k)", HELD, True, True),
        ("N*log(min(k, N))", "N*log(k)", HELD, True, True),
        ("N*log(N*min(2, k))", "N*log(N)", HELD, True, True),  # the constant is lost beside N
        ("N*log(min(2, k)^0.5)", "N*log(k)", HELD, True, True),
        ("N*log(j*min(2, k))", "N*log(k)", HELD, False, True),  # j = 2, k = 1
        # k >= 3: min(2, k) = 2, and min(k, j) is 1 when j is.
        ("N*log(min(2, k))", "N", ABOVE, True, True),
        ("N*log(min(k, j))", "N", ABOVE, True, False),
        ("N*log(0.5*k)", "N", ABOVE, True, True),  # at least log 1.5
        # 0.5 * k may be 1/2 or 1, so its logarithm may be negative.
        ("N*log(max(0.5, 0.5*k))", "N", HELD, None, None),
        ("N*log(log(k))", "N", HELD, None, None),
        # DR-25, step 3: a sum of held variables is an expression of constants like the others.
        ("N*log(k + j)", "N", HELD, True, True),  # at least log 2
        ("N*log(0.5*k + 0.5*j)", "N", HELD, True, False),  # log 1 at k = j = 1, else above it
        ("N*log(0.25*k + 0.5*j)", "N", HELD, None, None),  # 3/4 at k = j = 1
        ("N*log(N + k)", "N", HELD, None, None),  # what grows is not held: a logarithm of a sum
    ],
)
def test_min_and_max_of_constants_inside_a_logarithm(
    f: str, g: str, variables: list[Variable], up: bool | None, down: bool | None
) -> None:
    found = relation(f, g, "N", variables)
    assert (found.f_in_o_g, found.g_in_o_f) == (up, down)


def test_a_minimum_outside_a_logarithm_keeps_its_zero() -> None:
    """min(3, log k) is 0 at k = 1, in either order."""
    for f in ("N*min(3, log(k))", "N*min(log(k), 3)"):
        assert relation(f, "N*log(k)", "N", HELD).same is True
        assert relation(f, "N", "N", HELD).same is False


def test_form_errors_of_the_growing_set() -> None:
    for f, growing in (("N", "k"), ("N", ""), ("N", "Nz"), ("z", "N")):
        with pytest.raises(GrowthFormError):  # k is bounded by N, which is held
            relation(f, f, growing)


@pytest.mark.parametrize(
    "f",
    [
        "log(N + d)",  # a logarithm of a sum
        "log(log(N))",
        "log(N*log(N))",
        "(N + d)^1.5",  # a fractional power of a sum
        "(N + d + k)^150",  # too many terms: this program's guard
        "(N + d)^100000",
        "N*log(0.5*k)",  # negative at k = 1
    ],
)
def test_undecided_terms(f: str) -> None:
    found = relation(f, "N", "N" if "0.5" in f else "Ndk", FREE)
    assert found.f_in_o_g is None and found.g_in_o_f is None and found.reason


def test_undecided_terms_of_exact_rows() -> None:
    for g in ("N - 1", "floor(N/2)", "N*ceil(log(N,2))"):
        assert relation("N", g, "N", exact_g=True).same is None
    assert relation("N", "3*N/4", "N", exact_g=True).same is True


def test_integer_powers_of_sums_expand() -> None:
    assert relation("(N + d)^2", "N^2 + d^2", "Nd").same is True


def test_displayed_form() -> None:
    def shown(f: str, growing: str) -> tuple[str, ...] | None:
        return displayed_form(parse_asymptotic(f"O({f})").body, FREE, growing)

    assert shown("3*N*log(N) + N + 7", "N") == ("N*log(N)",)
    assert shown("N*d + N^2 + d^2", "Nd") == ("N^2", "d^2")
    assert shown("N*d^1.5*k", "Nd") == ("N*d^(3/2)",)
    assert shown("log(N + d)", "Nd") is None


# ------------------------------------------------------------------ a check by numbers

SHAPES = [
    {"N": None, "d": None},
    {"N": None, "k": "N"},
    {"N": None, "d": None, "k": "N"},
    {"N": None, "a": "N", "b": "N"},
    {"N": None, "k": "N", "m": "k"},
]
Exponents = dict[str, tuple[Fraction, Fraction]]  # variable -> its power and its log's


def along(path: Path, names: list[str], T: int) -> dict[str, Fraction]:
    """t_v = log v along a path. Only log T is a float; the powers of T must cancel exactly, so
    T is taken as another power of itself where a speed is not whole."""
    whole = math.lcm(*(p.denominator for _, p, _ in path.speeds.values()))
    log_t = Fraction(math.log(T))
    out = {}
    for v in names:
        c, p, x = path.speeds.get(v, (Fraction(0),) * 3)
        # A constant of 10 for what does not move.
        out[v] = c * T ** int(p * whole) + x * whole * log_t + (10 if c == x == 0 else 0)
    return out


def log_ratio(f: Exponents, g: list[Exponents], t: dict[str, Fraction]) -> Fraction:
    """log(f / the largest term of g), from the exponents the test drew."""
    logs = {
        v: Fraction(math.log(value.numerator) - math.log(value.denominator))
        for v, value in t.items()
    }

    def value(m: Exponents) -> Fraction:
        return sum((a * t[v] + b * logs[v] for v, (a, b) in m.items()), Fraction(0))

    return value(f) - max(value(m) for m in g)  # often far past what a float holds


def written(m: Exponents) -> str:
    parts = [v if a == 1 else f"{v}^{float(a)}" for v, (a, _) in m.items() if a]
    parts += [f"log({v})^{float(b)}" for v, (_, b) in m.items() if b]
    return "*".join(parts) or "1"


def test_random_pairs_against_sample_paths() -> None:
    """Seeded pairs of one monomial against one to three. Where the answer is False, f / g must
    grow along the path the procedure gives, inside the ranges; where it is True, f / g must stay
    small along random paths, those given for other pairs among them. The ratio is computed from
    the drawn exponents, not by the procedure's code."""
    rng = random.Random("20261214:v2-growth")
    exponents = [Fraction(e, 2) for e in (0, 0, 2, 2, 4, 1, 3)]
    held: dict[int, list[tuple[Exponents, list[Exponents]]]] = {}
    paths: dict[int, list[Path]] = {}
    answers = {True: 0, False: 0, None: 0}
    for _ in range(500):
        shape = rng.randrange(len(SHAPES))
        bounds = SHAPES[shape]
        names = list(bounds)

        def drawn(names: list[str] = names) -> Exponents:
            return {v: (rng.choice(exponents), rng.choice(exponents)) for v in names}

        f, g = drawn(), [drawn() for _ in range(rng.choice([1, 2, 3]))]
        variables = [Variable(v, 1, upper) for v, upper in bounds.items()]
        found = relation(written(f), " + ".join(map(written, g)), "".join(names), variables)
        answers[found.f_in_o_g] += 1
        if found.f_in_o_g:
            held.setdefault(shape, []).append((f, g))
        if found.f_in_o_g is False:
            path = found.f_escapes
            assert path is not None
            paths.setdefault(shape, []).append(path)
            near, far = (along(path, names, T) for T in (10**20, 10**60))
            for v, upper in bounds.items():
                if upper in path.speeds and v in path.speeds:
                    assert 0 < far[v] <= far[upper]
            assert log_ratio(f, g, far) - log_ratio(f, g, near) > 60, (written(f), g, path)
    assert answers[True] > 100 and answers[False] > 200 and answers[None] <= 3
    for shape, pairs in held.items():
        names = list(SHAPES[shape])
        inside = [
            t
            for path in paths[shape]
            for t in [along(path, names, 10**60)]
            if all(up is None or t[v] <= t[up] for v, up in SHAPES[shape].items())
        ]
        assert len(inside) >= 20
        for f, g in pairs:
            assert max(log_ratio(f, g, t) for t in rng.sample(inside, 15)) < 25, (written(f), g)


# ------------------------------------------------------------------ the solver


def test_linear_programs_by_hand() -> None:
    # max x + y with x + 2y <= 4 and 3x + y <= 6: the corner x = 8/5, y = 6/5.
    best = maximise([1, 1], [([1, 2], "<=", 4), ([3, 1], "<=", 6)])
    assert best == (Fraction(14, 5), [Fraction(8, 5), Fraction(6, 5)])
    assert maximise([0], [([1], ">=", 2), ([1], "<=", 1)]) is None
    assert maximise([-1], [([1], ">=", 2)]) == (Fraction(-2), [Fraction(2)])
    assert maximise([1, 0], [([1, 1], "=", 1), ([2, 2], "=", 2)]) == (1, [1, 0])  # a spare row
    with pytest.raises(Unbounded):
        maximise([1], [([1], ">=", 0)])
