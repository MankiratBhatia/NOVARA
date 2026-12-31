"""The course evaluator's general expressions for format 3 (contract_v2 3.1 to 3.3, DR-14, DR-16,
DR-17): parsing, normal form and structural equality. Synthetic strings only."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from eval.course3_expr import (
    EvaluatorLimit,
    NoValue,
    ParseError,
    Statement,
    parse_statement,
    tokenise,
)
from eval.course3_normal import Declared, Symbols, normal_form, structurally_equal

MATRICES = Symbols({"A": Declared("matrix"), "B": Declared("matrix")})


def test_the_evaluator_imports_no_application_code() -> None:
    """Protocol 18: the format 3 modules import `eval.course3_*` and the standard library only."""
    root = Path(__file__).resolve().parents[2] / "eval"
    files = sorted(root.glob("course3_*.py"))
    assert len(files) >= 8
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert not name.startswith("app"), f"{file.name}: {name}"
                assert not name.startswith("eval") or name.startswith("eval.course3_"), file.name


# ------------------------------------------------------------------ 3.1, 3.2


def test_tokens_take_the_longest_match() -> None:
    texts = [t.text for t in tokenise("x_{i}<=1..d->2.50 ~=y!=3")]
    assert texts == [
        "x",
        "_",
        "{",
        "i",
        "}",
        "<=",
        "1",
        "..",
        "d",
        "->",
        "2.50",
        "~=",
        "y",
        "!=",
        "3",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "a = b = c",
        "-x^2 + y",
        "x^-1",
        "sum(i=1..d, a_i*b_i)",
        "argmin(c in C, norm(x - c))",
        "min(a, b, c)",
        "p(y | x)",
        "idf(t)",
        "x_{i,j+1}",
        "x_max",  # refused only when it is not declared whole; that is a symbol check
        "d in D",
        "log(x, 2)",
        "(((x)))",
    ],
)
def test_the_general_grammar_accepts(text: str) -> None:
    assert isinstance(parse_statement(text), Statement)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "2N",
        "a b",
        "a^b^c",
        "a * -b",
        "--a",
        "a +",
        "x\ty",
        "x²",
        ".5",
        "1.",
        "(a",
        "a)",
        "exp(a, b)",
        "log(x)",
        "dot(a)",
        "min(a)",
        "vec()",
        "sum(a, b)",
        "sum",
        "Theta(N)",
        "O",
        "x_{max}",
        "sum(max=1..d, a)",
        "sum(i=1..d)",
        "a = ",
        "x__i",
    ],
)
def test_the_general_grammar_refuses(text: str) -> None:
    with pytest.raises(ParseError):
        parse_statement(text)


def test_size_limits_of_dr_16() -> None:
    parse_statement("(" * 40 + "x" + ")" * 40)
    with pytest.raises(ParseError):
        parse_statement("(" * 41 + "x" + ")" * 41)
    # DR-25: `(` and `{` are counted together.
    parse_statement("(" * 38 + "x_{(i)}" + ")" * 38)
    with pytest.raises(ParseError):
        parse_statement("(" * 39 + "x_{(i)}" + ")" * 39)
    parse_statement("9" * 1000)
    with pytest.raises(ParseError):
        parse_statement("9" * 1001)
    with pytest.raises(EvaluatorLimit):  # this program's guard: never a verdict on a lesson
        parse_statement("+".join(["x"] * 20_000))


# ------------------------------------------------------------------ 3.3

REFERENCE = [  # the fourteen cases of contract 3.3, in its order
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
]


@pytest.mark.parametrize(("a", "b", "equal"), REFERENCE)
def test_reference_cases_of_the_contract(a: str, b: str, equal: bool) -> None:
    assert structurally_equal(a, b, MATRICES) is equal
    assert structurally_equal(b, a, MATRICES) is equal


@pytest.mark.parametrize(
    ("a", "b", "equal"),
    [
        ("0.5*x", "x/2", True),  # rule 1
        ("a - a", "0", True),  # rule 3
        ("x + 2*x", "3*x", True),
        ("x/x", "1", True),  # rule 4
        ("x^2*x^(1/2)", "x^(5/2)", True),
        ("sqrt(4*x)", "2*sqrt(x)", False),  # rule 5: sqrt(4) stays symbolic (DR-14)
        ("sqrt(4)*sqrt(4)", "4", True),  # its exponents add to a whole number
        ("sqrt(x*y)", "sqrt(x)*sqrt(y)", True),
        ("(x^3)^2", "x^6", True),
        ("sqrt(x^2)*sqrt(x^2)", "x^2", True),  # DR-14: read again as that power
        ("sqrt(1)", "1", True),
        ("0^(1/2)", "0", True),
        ("1^n", "1", False),  # DR-17: stays opaque
        ("x^(2*n)", "x^(n+n)", True),
        ("(a+b)*(a+b)", "(b+a)^2", True),  # rule 6
        ("c-(a-b)", "c-a+b", True),
        ("3*(a+b)-2*(a+b)", "a+b", True),
        ("min(a,b,a)", "min(b,a)", True),  # rule 8
        ("max(a,a)", "a", True),
        ("log(a,b)", "log(b,a)", False),
        ("x_i", "x_{i}", True),
        ("p(y | x)", "p(y, x)", True),  # differs only in display
    ],
)
def test_rules_of_the_normal_form(a: str, b: str, equal: bool) -> None:
    assert structurally_equal(a, b) is equal


def test_bound_names_are_renamed_by_depth_before_sorting() -> None:
    a = "sum(i=1..n, sum(j=1..i, a_i*b_j))"
    assert structurally_equal(a, "sum(z=1..n, sum(k=1..z, b_k*a_z))")
    assert not structurally_equal(a, "sum(z=1..n, sum(k=1..z, b_z*a_k))")
    # The index is in scope in the last argument only: the bound's own `i` is the outer one.
    assert not structurally_equal("sum(i=1..i, a_i)", "sum(j=1..j, a_j)")


def test_vector_and_matrix_factors_keep_their_order() -> None:
    kinds = Symbols(
        {
            "v": Declared("vector"),
            "M": Declared("matrix"),
            "S": Declared("set", elements="vector"),
            "T": Declared("set"),
            "f": Declared("function", result="matrix"),
            "g": Declared("function"),
        }
    )
    for a, b, equal in [
        ("v_i*v_j", "v_j*v_i", True),  # one subscript makes a vector scalar
        ("M_{i}*M_{j}", "M_{j}*M_{i}", False),  # and a matrix a vector
        ("M_{i,j}*M_{j,i}", "M_{j,i}*M_{i,j}", True),
        ("2*M*x", "x*M*2", True),  # scalars move, the matrix stays
        ("f(x)*M", "M*f(x)", False),
        ("g(x)*g(y)", "g(y)*g(x)", True),
        ("transpose(M)*M", "M*transpose(M)", False),
        ("transpose(x)*x", "x*transpose(x)", True),
        ("M*M", "M^2", False),  # DR-14
        ("sum(s in S, s*dot(s,v)*v)", "sum(s in S, v*dot(s,v)*s)", False),
        ("sum(s in T, s*v)", "sum(s in T, v*s)", True),
        ("sum(i=1..n, M)*v", "v*sum(i=1..n, M)", False),
        ("norm(v)*norm(M)", "norm(M)*norm(v)", True),
        ("-(v-M)", "M-v", True),
    ]:
        assert structurally_equal(a, b, kinds) is equal, (a, b)


def test_only_vectors_and_matrices_keep_their_order() -> None:
    """DR-25: a set and a function do not; an application has its function's `result` kind."""
    kinds = Symbols(
        {
            "v": Declared("vector"),
            "w": Declared("vector"),
            "S": Declared("set", elements="vector"),
            "T": Declared("set", elements="set"),
            "g": Declared("function"),
            "h": Declared("function"),
            "F": Declared("function", result="vector"),
            "s": Declared("function", result="set"),
        }
    )
    for a, b, equal in [
        ("S*T", "T*S", True),
        ("S*v", "v*S", True),  # one ordered factor alone has nothing to change places with
        ("S*v*w", "S*w*v", False),
        ("S*S", "S^2", True),  # a set is a scalar factor in every rule (rule 4)
        ("g*h", "h*g", True),
        ("F*h", "h*F", True),  # the name of a function, not an application of it
        ("F(x)*v", "v*F(x)", False),
        ("F(x)*F(y)", "F(y)*F(x)", False),
        ("s(x)*s(y)", "s(y)*s(x)", True),
        ("transpose(S)*T", "T*transpose(S)", True),
        # Members: vectors under S, with a subscript or without; sets under T.
        ("sum(a in S_i, a*v)", "sum(a in S_i, v*a)", False),
        ("sum(a in S_i, a*x)", "sum(a in S_i, x*a)", True),
        ("sum(a in S_{i,j}, a*v)", "sum(a in S_{i,j}, v*a)", False),
        ("sum(a in T, a*S)", "sum(a in T, S*a)", True),
        ("sum(a in T_i, a*v)", "sum(a in T_i, v*a)", True),
    ]:
        assert structurally_equal(a, b, kinds) is equal, (a, b)


def test_a_symbol_declared_whole_is_one_identifier() -> None:
    whole = Symbols({"n_list": Declared(), "x_max": Declared("vector")})
    assert structurally_equal("sum(list=1..3, n_list)", "sum(k=1..3, n_list)", whole)
    assert not structurally_equal("sum(list=1..3, n_list)", "sum(k=1..3, n_list)")
    assert not structurally_equal("x_max*vec(1)", "vec(1)*x_max", whole)


def test_statements() -> None:
    assert structurally_equal("L = x = y", "L = y")
    assert not structurally_equal("L = y", "y = L")
    assert not structurally_equal("L <= x <= y", "L <= y")
    assert not structurally_equal("L = y", "y")
    assert structurally_equal("a < b + c", "a < c + b")


def test_what_has_no_normal_form_equals_nothing() -> None:
    """DR-17. The limits are met before anything large is computed."""
    for text in ("1/0", "0^-1", "2^99999999999", "10^(10^30)", "2^9999*2^9999"):
        assert not structurally_equal(text, text)
        with pytest.raises(NoValue):
            normal_form(parse_statement(text).sides[0])
    assert structurally_equal("x^99999999999", "x^99999999999")
    assert structurally_equal("2^9999", "2^9998*2")


def test_the_bits_counted_are_those_of_each_half_of_the_value() -> None:
    """DR-25. log2(3) * 6309 = 9999.5, so 3^6309 has 10,000 bits and 3^6310 has 10,002; an
    estimate of 2 bits a factor would refuse both. 2^9999 has 10,000 bits, 2^10000 one more."""
    for text in ("3^6309", "2^9999", "2^9999/3^6309", "2^-9999", "(2/3)^6309"):
        normal_form(parse_statement(text).sides[0])
        assert structurally_equal(text, text), text
    for text in ("3^6310", "2^10000", "2^-10000", "2^9999*2", "1/3^6310"):
        with pytest.raises(NoValue):
            normal_form(parse_statement(text).sides[0])
