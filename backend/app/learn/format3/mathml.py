"""Expressions as MathML, from the parsed tree (`contract_v2` section 3.8).

No inline style and no script: every tag and attribute is written here, and every name and the
source text are escaped. The source text is the accessible label. Display never changes what is
compared.

Dependency rule: standard library and `app.learn.format3.expressions` only.
"""

from __future__ import annotations

from html import escape
from typing import Final

from app.learn.format3.expressions import (
    Application,
    Binder,
    Call,
    Expression,
    Negative,
    Number,
    Power,
    Product,
    Statement,
    Sum,
    Symbol,
)

_LOWER = (
    *("alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta"),
    *("iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi"),
    *("rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega"),
)
_LOWER_LETTERS = "αβγδεζηθικλμνξοπρστυφχψω"
GREEK: Final = {
    **dict(zip(_LOWER, _LOWER_LETTERS, strict=True)),
    **{n.capitalize(): c.upper() for n, c in zip(_LOWER, _LOWER_LETTERS, strict=True)},
}
_RELATIONS: Final = {
    "=": "=",
    "!=": "≠",
    "<": "<",
    "<=": "≤",
    ">": ">",
    ">=": "≥",
    "~=": "≈",
    "->": "→",
    "in": "∈",
    "propto": "∝",
}
_FENCES: Final = {
    "norm": ("‖", "‖"),
    "abs": ("|", "|"),
    "card": ("|", "|"),
    "floor": ("⌊", "⌋"),
    "ceil": ("⌈", "⌉"),
    "vec": ("[", "]"),  # not round: a one-item vector is not a bracketed expression
}
_BIG: Final = {"sum": "∑", "prod": "∏"}
_THIN_SPACE: Final = '<mspace width="0.1667em"/>'


def _op(sign: str) -> str:
    return f"<mo>{escape(sign)}</mo>"


def _row(*parts: str) -> str:
    return parts[0] if len(parts) == 1 else f"<mrow>{''.join(parts)}</mrow>"


def _fenced(inside: str, left: str = "(", right: str = ")") -> str:
    # `stretchy` is the default for these signs, so no attribute is needed.
    return f"<mrow>{_op(left)}{inside}{_op(right)}</mrow>"


def _name(name: str) -> str:
    return f"<mi>{escape(GREEK.get(name, name))}</mi>"


def _list(arguments: tuple[Expression, ...], separators: tuple[str, ...]) -> str:
    parts = [_show(arguments[0])]
    for separator, argument in zip(separators, arguments[1:], strict=True):
        parts += [_op(separator), _show(argument)]
    return _row(*parts)


def _is_open(node: Expression) -> bool:
    """Whether a factor after this node could be read as part of its last sum."""
    if isinstance(node, Product):
        return node.rest[-1][0] == "*" and _is_open(node.rest[-1][1])
    return isinstance(node, Binder)


def _factor(node: Expression, *, last: bool) -> str:
    """A node inside a product, in brackets where the sign beside it would bind first."""
    loose = isinstance(node, Sum | Negative) or (isinstance(node, Call) and node.function == "dot")
    if loose or (_is_open(node) and not last):
        return _fenced(_show(node))
    return _show(node)


def _has_times(node: Expression) -> bool:
    """Whether a product is drawn on one line, where its dots would mix with `dot`'s."""
    return isinstance(node, Product) and node.rest[-1][0] == "*"


def _term(node: Expression) -> str:
    """A node after a `+` or `-`."""
    return _fenced(_show(node)) if isinstance(node, Sum | Negative) else _show(node)


def _base(node: Expression) -> str:
    """A node that carries a superscript."""
    plain = isinstance(node, Number | Symbol | Application) or (
        isinstance(node, Call) and node.function in _FENCES
    )
    return _show(node) if plain else _fenced(_show(node))


def _starts_with_number(node: Expression) -> bool:
    match node:
        case Number():
            return True
        case Power(base, _):
            return _starts_with_number(base)
        case Product(first, _):  # a fraction too: `2*(3/4)` must not read as two and 3/4
            return _starts_with_number(first)
    return False


def _product(node: Product) -> str:
    shown = _factor(node.first, last=False)
    if node.rest[0][0] == "/":  # alone above the line, it needs no brackets
        shown = _show(node.first)
    for at, (op, factor) in enumerate(node.rest):
        if op == "/":
            shown = f"<mfrac>{shown}{_show(factor)}</mfrac>"
            continue
        last = at == len(node.rest) - 1
        times = _op("·") if _starts_with_number(factor) else _THIN_SPACE
        shown = _row(shown, times, _factor(factor, last=last))
    return shown


def _call(function: str, arguments: tuple[Expression, ...], separators: tuple[str, ...]) -> str:
    first = arguments[0]
    if function in _FENCES:
        return _fenced(_list(arguments, separators), *_FENCES[function])
    if function == "sqrt":
        return f"<msqrt>{_show(first)}</msqrt>"
    if function == "transpose":
        return f"<msup>{_base(first)}{_op('⊤')}</msup>"
    if function == "dot":
        left, right = (
            _fenced(_show(a)) if _has_times(a) else _factor(a, last=i == 1)
            for i, a in enumerate(arguments)
        )
        return _row(left, _op("·"), right)
    if function == "diff":
        top = _row(_op("∂"), _factor(first, last=True))
        return f"<mfrac>{top}{_row(_op('∂'), _factor(arguments[1], last=True))}</mfrac>"
    if function == "log" and len(arguments) == 2:
        name = f"<msub><mi>log</mi>{_show(arguments[1])}</msub>"
        return _row(name, _fenced(_show(first)))
    name = {"O": "O", "Theta": "Θ", "Omega": "Ω"}.get(function, function)
    return _row(f"<mi>{name}</mi>", _fenced(_list(arguments, separators)))


def _binder(node: Binder) -> str:
    index = _name(node.index)
    sign = _op(_BIG[node.kind]) if node.kind in _BIG else f"<mi>{node.kind}</mi>"
    if node.upper is None:
        head = f"<munder>{sign}{_row(index, _op('∈'), _show(node.lower))}</munder>"
    elif node.kind in _BIG:
        head = (
            f"<munderover>{sign}{_row(index, _op('='), _show(node.lower))}"
            f"{_show(node.upper)}</munderover>"
        )
    else:
        limits = _row(_show(node.lower), _op("≤"), index, _op("≤"), _show(node.upper))
        head = f"<munder>{sign}{limits}</munder>"
    return _row(head, _term(node.body))


def _show(node: Expression) -> str:
    match node:
        case Number(text):
            return f"<mn>{text}</mn>"
        case Symbol(base, subscript, separators):
            if not subscript:
                return _name(base)
            return f"<msub>{_name(base)}{_list(subscript, separators)}</msub>"
        case Call(function, arguments, separators):
            return _call(function, arguments, separators)
        case Application(function, arguments, separators):
            return _row(_show(function), _fenced(_list(arguments, separators)))
        case Binder():
            return _binder(node)
        case Negative(operand):
            return _row(_op("−"), _term(operand))
        case Sum(first, rest):
            parts = [_show(first)]
            for sign, term in rest:
                parts += [_op("+" if sign == "+" else "−"), _term(term)]
            return _row(*parts)
        case Product():
            return _product(node)
        case Power(base, exponent):
            return f"<msup>{_base(base)}{_show(exponent)}</msup>"
    raise AssertionError(node)


def to_mathml(shown: Statement | Expression, label: str) -> str:
    """One `<math>` element for a parsed expression; `label` is its source text."""
    if isinstance(shown, Statement):
        parts = [_show(shown.sides[0])]
        for relation, side in zip(shown.relations, shown.sides[1:], strict=True):
            parts += [_op(_RELATIONS[relation]), _show(side)]
        inside = _row(*parts)
    else:
        inside = _show(shown)
    return (
        '<math xmlns="http://www.w3.org/1998/Math/MathML" role="math"'
        f' aria-label="{escape(label, quote=True)}">{inside}</math>'
    )
