"""Expressions of course format 3 (`contract_v2` sections 3.1 to 3.3, 3.6 and 3.8)."""

from __future__ import annotations

import itertools
import re
from fractions import Fraction
from xml.etree import ElementTree

import pytest

from app.learn.format3.expressions import (
    MAX_DEPTH,
    Declaration,
    ExpressionError,
    Symbols,
    evaluate_exact,
    parse_asymptotic,
    parse_exact,
    parse_general,
    symbol_problems,
)
from app.learn.format3.mathml import to_mathml
from app.learn.format3.normal_form import normal_form, structurally_equal

KINDS = {
    "A": Declaration("matrix"),
    "B": Declaration("matrix"),
    "u": Declaration("vector"),
    "v": Declaration("vector"),
    "C": Declaration("set", elements="vector"),
    "S": Declaration("set"),
    "f": Declaration("function"),
    "g": Declaration("function", result="vector"),
}


def equal(a: str, b: str) -> bool:
    forwards = structurally_equal(parse_general(a), parse_general(b), KINDS)
    assert forwards == structurally_equal(parse_general(b), parse_general(a), KINDS)
    return forwards


# --------------------------------------------------------------------------- 3.3's table
@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("N*(N-1)/2", "(N-1)*N/2", True),
        ("N*(N-1)/2", "(N^2-N)/2", False),
        ("a/b*c", "c*a/b", True),
        ("sqrt(x)*sqrt(x)", "x", True),
        ("-(a-b)", "b-a", True),
        ("2*(a+b)", "2*a+2*b", False),
        ("A*B", "B*A", False),
        ("dot(a,b)/(norm(a)*norm(b))", "dot(b,a)/norm(b)/norm(a)", True),
        ("sum(i=1..d, a_i*b_i)", "sum(j=1..d, b_j*a_j)", True),
        ("2^(1/2)", "sqrt(2)", True),
        ("sqrt(x^2)", "x", False),
        ("sqrt(x)^2", "x", True),
        ("-(a-b)*c", "(b-a)*c", False),
        ("x^n*x", "x*x^n", True),
    ],
)
def test_the_contracts_reference_cases(a: str, b: str, same: bool) -> None:
    assert equal(a, b) is same


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        # rules 1 to 4: numbers, sums, products
        ("0.1+0.2", "0.3", True),
        ("1/3+1/3+1/3", "1", True),
        ("a+b-a", "b", True),
        ("a-a", "0", True),
        ("0*x", "0", True),
        ("2*a+3*a", "5*a", True),
        ("(a+b)+c", "c+(b+a)", True),
        ("a*(b*c)", "(c*a)*b", True),
        ("x/x", "1", True),
        ("x*x", "x^2", True),
        ("a/(b*c)", "a/b/c", True),
        ("1/(1/x)", "x", True),
        ("a-b", "b-a", False),
        ("a/b", "b/a", False),
        # rule 5: powers
        ("(x^2)^3", "x^6", True),
        ("x^-1", "1/x", True),
        ("(4*x)^(1/2)", "4^(1/2)*sqrt(x)", True),
        ("(2*x)^2", "4*x^2", True),
        ("sqrt(x*y)", "sqrt(x)*sqrt(y)", True),
        ("sqrt(x^2)*sqrt(x^2)", "x^2", True),
        ("sqrt(2)*sqrt(2)", "2", True),
        ("sqrt(x)^4", "x^2", True),
        ("x^(1/2)*x^(1/2)", "x", True),
        ("x^n*x", "x^(n+1)", False),
        ("x^(n+n)", "x^(2*n)", True),
        ("2^n*2", "2^(n+1)", False),
        # rule 6: sums inside products
        ("(a+b)*(a+b)", "(b+a)^2", True),
        ("(a+b)^2/(a+b)", "a+b", True),
        ("3*(a+b)-2*(a+b)", "a+b", True),
        ("(a+b)-(a+b)", "0", True),
        ("c+(a+b)", "a+b+c", True),
        ("c-(a+b)", "c-a-b", True),
        ("-(-(a+b))", "a+b", True),
        # rule 7: vectors and matrices keep their order
        ("2*A*x*B", "x*A*2*B", True),
        ("A+B", "B+A", True),
        ("A*A", "A^2", False),  # one factor beside two: sound, not complete
        ("A_{i,j}*B_{i,j}", "B_{i,j}*A_{i,j}", True),
        ("A_i*B_j", "B_j*A_i", False),
        ("u_i*v_i", "v_i*u_i", True),
        ("u*v", "v*u", False),
        ("(A*B)*A", "A*(B*A)", True),
        ("transpose(A)*B", "B*transpose(A)", False),
        ("transpose(x)*y", "y*transpose(x)", True),
        ("vec(a,b)*u", "u*vec(a,b)", False),
        ("f(x)*f(y)", "f(y)*f(x)", True),
        ("g(x)*g(y)", "g(y)*g(x)", False),
        ("norm(u)*norm(v)", "norm(v)*norm(u)", True),
        ("sum(c in C, c)*u", "u*sum(c in C, c)", False),
        ("sum(c in S, c)*x", "x*sum(c in S, c)", True),
        # rule 8: arguments
        ("min(a,b,a)", "min(b,a)", True),
        ("max(a,a)", "a", True),
        ("min(a,b)", "max(a,b)", False),
        ("log(a,b)", "log(b,a)", False),
        ("diff(L,x)", "diff(x,L)", False),
        ("f(x | y)", "f(x, y)", True),  # `|` differs only in display
        # bound names
        ("sum(i=1..n, sum(j=1..m, a_{i,j}))", "sum(j=1..n, sum(i=1..m, a_{j,i}))", True),
        ("sum(i=1..n, sum(j=1..m, a_{i,j}))", "sum(i=1..n, sum(j=1..m, a_{j,i}))", False),
        ("sum(i=1..n, i)", "sum(i=1..n, j)", False),
        ("sum(i=1..n, i)", "prod(i=1..n, i)", False),
        ("sum(i=1..n, i)", "sum(i=0..n, i)", False),
        ("sum(i in S, i)", "sum(k in S, k)", True),
        ("argmin(c in C, norm(x-c)^2)", "argmin(k in C, norm(x-k)^2)", True),
        ("x_i", "x_{i}", True),
        ("x_1", "x_{1}", True),
        # statements
        ("L = x = y", "L = y", True),
        ("L = y", "y = L", False),
        ("a <= b = c", "a <= c", False),
        ("a <= b", "a < b", False),
        ("a -> 2*b", "a -> b*2", True),
        ("L", "L = L", False),
    ],
)
def test_structural_equality(a: str, b: str, same: bool) -> None:
    assert equal(a, b) is same


def test_a_symbol_declared_whole_is_one_identifier() -> None:
    whole = {"n_list": Declaration(), "A_x": Declaration("matrix"), "A": Declaration("vector")}
    a, b = parse_general("A_x*A_y*n_list*A_x"), parse_general("n_list*A_y*A_x*A_x")
    assert structurally_equal(a, b, whole)  # A_y is an entry of a vector, a scalar
    c, d = parse_general("A_x*A"), parse_general("A*A_x")
    assert not structurally_equal(c, d, whole)


@pytest.mark.parametrize("text", ["a/0", "a/(b-b)", "0^-1", "2^1000000"])
def test_an_undefined_or_huge_statement_has_no_normal_form(text: str) -> None:
    with pytest.raises(ExpressionError):
        normal_form(parse_general(text), Symbols({}))


def test_the_known_limit_of_rule_5() -> None:
    """Not a wish: rule 5 as written makes these equal, though at x = y = -1 they are 1 and -1.
    The owner kept the rule (plan section 5.1, E2-9)."""
    assert equal("sqrt(-x)*sqrt(-y)", "-sqrt(x*y)")


def test_equality_is_sound_on_random_values() -> None:
    """Every pair of small expressions found equal has one value at made-up positive points."""
    atoms = ["x", "y", "2", "(x+y)", "sqrt(x)"]
    texts = [f"{a}{op}{b}" for a, b in itertools.product(atoms, atoms) for op in "+-*/"]
    texts += [f"-({t})*{a}" for t in texts[::7] for a in atoms]

    def value(text: str, x: float, y: float) -> float:
        code = text.replace("sqrt(x)", "(x**0.5)")
        return float(eval(code, {}, {"x": x, "y": y}))  # noqa: S307 - our own text above

    forms: dict[object, list[str]] = {}
    for text in texts:
        forms.setdefault(normal_form(parse_general(text), Symbols({})), []).append(text)
    groups = [g for g in forms.values() if len(g) > 1]
    assert len(groups) > 10
    for group in groups:
        for x, y in ((1.7, 0.3), (5.0, 11.0)):
            values = [value(t, x, y) for t in group]
            assert max(values) - min(values) < 1e-9, group


# ------------------------------------------------------------------------------- grammar
@pytest.mark.parametrize(
    "text",
    [
        "",
        "2x",
        "a b",
        "(a)(b)",
        "a^b^c",
        "a**b",
        "a + ",
        "--a",
        "a * -b",
        "(a",
        "a)",
        "1.",
        ".5",
        "1e5",
        "x_",
        "x_i_j",
        "sum",
        "exp + 1",
        "exp(a, b)",
        "log(x)",
        "dot(a)",
        "min(a)",
        "vec()",
        "f()",
        "sum(i=1..n)",
        "sum(i=1, i)",
        "sum(exp=1..n, 1)",
        "O(n)",
        "in",
        "a in",
        "propto",
        "= a",
        "a == b",
        "a \u2264 b",
        "\u03b1",
        "a\nb",
        "a\tb",
        "a;b",
        "a!",
        "(" * (MAX_DEPTH + 1) + "a" + ")" * (MAX_DEPTH + 1),
        "1" * 5000,
    ],
)
def test_the_general_grammar_refuses(text: str) -> None:
    with pytest.raises(ExpressionError):
        parse_general(text)


def test_statements_and_longest_tokens() -> None:
    parsed = parse_general("a<=b ->c in S propto d ~= e != f >= g")
    assert parsed.relations == ("<=", "->", "in", "propto", "~=", "!=", ">=")
    assert parse_general("sum(i=1..3, i)") == parse_general("sum( i = 1 .. 3 , i )")


@pytest.mark.parametrize(
    ("text", "problems"),
    [
        ("a_i*b", ["`i` is not declared"]),
        ("sum(i=1..n, a_i)", ["`n` is not declared"]),
        ("sum(i=i..3, a_i)", ["`i` is not declared"]),  # in scope in the last argument only
        ("sum(i=1..3, a_i) + i", ["`i` is not declared"]),
        ("k_list + a", []),
        ("k_other", ["`k` is not declared", "`other` is not declared"]),
        ("idf(a)", []),
        ("a(b)", ["`a` is not a declared function"]),
        ("z(b)", ["`z` is not declared", "`z` is not a declared function"]),
        ("p_a(b | a)", []),
    ],
)
def test_undeclared_symbols(text: str, problems: list[str]) -> None:
    function = Declaration("function")
    symbols = Symbols(
        {"a": Declaration(), "b": Declaration(), "k_list": Declaration()}
        | {"idf": function, "p": function}
    )
    assert list(symbol_problems(parse_general(text), symbols)) == problems


def test_a_symbol_is_declared_once() -> None:
    with pytest.raises(ExpressionError):
        Symbols({"x_i": Declaration(), "x_{i}": Declaration()})


# ------------------------------------------------------------------- exact and asymptotic
@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("N*(N-1)/2", 45),
        ("4*N*d", 120),
        ("N/4", Fraction(5, 2)),
        ("floor(N/4) + ceil(N/4)", 5),
        ("min(N, d, 7) + max(N, d)", 13),
        ("N^0 + d^3", 28),
        ("floor(log(N, 2))", 3),
        ("ceil(log(N, 2))", 4),
        ("floor(log(8, 2)) + ceil(log(8, 2))", 6),
        ("floor(log(1/10, 10)) + ceil(log(1/10, 10))", -2),
        ("ceil(log(1/3, 2))", -1),
        ("floor(log(10^30, 10))", 30),  # a float logarithm gives 29.999...
        ("floor(log(10^30 - 1, 10))", 29),
        ("n_list - 1", 6),
    ],
)
def test_exact_counts(text: str, value: int | Fraction) -> None:
    tree = parse_exact(text, ["N", "d", "n_list"])
    assert evaluate_exact(tree, {"N": 10, "d": 3, "n_list": 7}) == value


@pytest.mark.parametrize(
    "text",
    [
        "x",
        "N/d",
        "N/0",
        "1.5*N",
        "N^d",
        "N^-1",
        "-N",
        "log(N, 2)",
        "floor(log(N, 1))",
        "floor(log(N))",
        "floor(log(N, 2) + 1)",
        "min(N)",
        "sqrt(N)",
        "N = 3",
        "O(N)",
        "sum(i=1..N, i)",
    ],
)
def test_the_exact_grammar_refuses(text: str) -> None:
    with pytest.raises(ExpressionError):
        parse_exact(text, ["N", "d"])


def test_a_product_of_powers_cannot_stall() -> None:
    long = "floor(log(" + "*".join(["2^5000"] * 1000) + ", 2))"
    with pytest.raises(ExpressionError):
        evaluate_exact(parse_exact(long, []), {})
    with pytest.raises(ExpressionError):
        normal_form(parse_general("*".join(["2^5000"] * 1000)), Symbols({}))


def test_only_a_declared_set_gives_its_members_a_kind() -> None:
    """DR-14, and DR-25 for a set with a subscript."""
    kinds = {
        "v": Declaration("vector"),
        "C": Declaration("set", elements="vector"),
        "D_i": Declaration("set", elements="vector"),
        "near": Declaration("function", result="set", elements="vector"),
    }

    def commutes(domain: str, around: str = "{}") -> bool:
        texts = [around.format(f"sum(a in {domain}, {body})") for body in ("a*v", "v*a")]
        return structurally_equal(parse_general(texts[0]), parse_general(texts[1]), kinds)

    assert not commutes("C")
    assert not commutes("C_i")
    assert commutes("near(q)")
    assert not commutes("D_i", "sum(D=1..2, {})")  # declared whole, so not the bound `D`
    assert commutes("C_i", "sum(C=1..2, {})")


def test_the_size_limit_is_on_the_value_itself() -> None:
    """DR-25: 10,000 bits for the numerator and for the denominator, each on its own."""
    assert evaluate_exact(parse_exact("2^9999", []), {}) == 2**9999
    assert evaluate_exact(parse_exact("3^6309", []), {}) == 3**6309  # 10,000 bits
    assert evaluate_exact(parse_exact("(2/3)^6309", []), {}) == Fraction(2, 3) ** 6309
    assert structurally_equal(parse_general("2^9999"), parse_general("2*2^9998"), Symbols({}))
    for text in ("2^10000", "3^6310", "(1/2)^10000", "2^9999*2"):
        with pytest.raises(ExpressionError):
            evaluate_exact(parse_exact(text, []), {})


@pytest.mark.parametrize("text", ["floor(log(N-1, 2))", "ceil(log(0-N, 2))", "(N^9999)^9999"])
def test_an_exact_count_without_a_value(text: str) -> None:
    with pytest.raises(ExpressionError):
        evaluate_exact(parse_exact(text, ["N"]), {"N": 1 if "log" in text else 3})


@pytest.mark.parametrize(
    "text", ["O(N*log(k))", "Theta(N*d + k*log(N)^2)", "Omega(min(N, k)^0.5)", "O(1)", "O(2*(N+k))"]
)
def test_the_asymptotic_grammar_accepts(text: str) -> None:
    assert parse_asymptotic(text, ["N", "d", "k"]).function in ("O", "Theta", "Omega")


@pytest.mark.parametrize(
    "text",
    [
        "N",
        "o(N)",
        "O(N) + O(k)",
        "O(N-k)",
        "O(N/k)",
        "O(log(N, 2))",
        "O(N^k)",
        "O(0)",
        "O(z)",
        "O(floor(N))",
        "O(N, k)",
        "O()",
        "O(max(N))",
    ],
)
def test_the_asymptotic_grammar_refuses(text: str) -> None:
    with pytest.raises(ExpressionError):
        parse_asymptotic(text, ["N", "k"])


# -------------------------------------------------------------------------------- MathML
def shown(text: str) -> str:
    markup = to_mathml(parse_general(text), text)
    ElementTree.fromstring(markup)  # well formed
    return re.sub(r"</?mrow>|</?math[^>]*>", "", markup)


THIN = '<mspace width="0.1667em"/>'


@pytest.mark.parametrize(
    ("text", "markup"),
    [
        ("a*b", f"<mi>a</mi>{THIN}<mi>b</mi>"),
        ("a*2", "<mi>a</mi><mo>·</mo><mn>2</mn>"),
        ("2*(3/4)", "<mn>2</mn><mo>·</mo><mfrac><mn>3</mn><mn>4</mn></mfrac>"),
        ("a/b", "<mfrac><mi>a</mi><mi>b</mi></mfrac>"),
        ("norm(x)", "<mo>‖</mo><mi>x</mi><mo>‖</mo>"),
        ("card(S)", "<mo>|</mo><mi>S</mi><mo>|</mo>"),
        ("floor(x)", "<mo>⌊</mo><mi>x</mi><mo>⌋</mo>"),
        ("sqrt(x)", "<msqrt><mi>x</mi></msqrt>"),
        ("transpose(A)", "<msup><mi>A</mi><mo>⊤</mo></msup>"),
        ("dot(a,b)", "<mi>a</mi><mo>·</mo><mi>b</mi>"),
        ("tau + Sigma", "<mi>τ</mi><mo>+</mo><mi>Σ</mi>"),
        ("x_i^2", "<msup><msub><mi>x</mi><mi>i</mi></msub><mn>2</mn></msup>"),
        ("a <= b", "<mi>a</mi><mo>≤</mo><mi>b</mi>"),
        ("a < b", "<mi>a</mi><mo>&lt;</mo><mi>b</mi>"),
        ("(a+b)*c", f"<mo>(</mo><mi>a</mi><mo>+</mo><mi>b</mi><mo>)</mo>{THIN}<mi>c</mi>"),
        ("a-(b-c)", "<mi>a</mi><mo>−</mo><mo>(</mo><mi>b</mi><mo>−</mo><mi>c</mi><mo>)</mo>"),
        (
            "sum(i=1..n, i)",
            "<munderover><mo>∑</mo><mi>i</mi><mo>=</mo><mn>1</mn><mi>n</mi></munderover><mi>i</mi>",
        ),
    ],
)
def test_mathml(text: str, markup: str) -> None:
    assert shown(text) == markup


@pytest.mark.parametrize(
    ("grouped", "plain"),
    [
        ("(a+b)*c", "a+b*c"),
        ("(a*b)^2", "a*b^2"),
        ("(a/b)^2", "a/b^2"),
        ("(-a)^2", "-a^2"),
        ("(-a)*b", "-(a*b)"),
        ("(a^b)^c", "a^(b^c)"),
        ("a-(b+c)", "a-b+c"),
        ("sum(i=1..n, i)*c", "sum(i=1..n, i*c)"),
        ("sum(i=1..n, i)^2", "sum(i=1..n, i^2)"),
        ("(a*sum(i=1..n, i))*c", "a*sum(i=1..n, i*c)"),
        ("sum(i=1..n, i+c)", "sum(i=1..n, i)+c"),
        ("sqrt(x)^2", "sqrt(x^2)"),
        ("dot(a,b)^2", "dot(a,b^2)"),
        ("dot(a,b)*c", "dot(a,b*c)"),
        ("transpose(A*B)", "A*transpose(B)"),
        ("dot(a,2*b)", "a*2*b"),
        ("dot(a*2,b)", "a*2*b"),
        ("vec(a+b)*c", "(a+b)*c"),
        ("diff(f(x)+1, x)", "diff(f(x), x)+1"),
    ],
)
def test_two_meanings_never_look_the_same(grouped: str, plain: str) -> None:
    assert shown(grouped) != shown(plain)


def test_the_label_is_the_escaped_source() -> None:
    markup = to_mathml(parse_general("a < b"), 'a < b"><script>')
    assert 'aria-label="a &lt; b&quot;&gt;&lt;script&gt;"' in markup
    assert "style" not in markup and "<script" not in markup
    bound = to_mathml(parse_asymptotic("Theta(N*log(k))", ["N", "k"]), "x")
    assert "<mi>Θ</mi>" in bound and "<mi>log</mi>" in bound
