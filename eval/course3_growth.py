"""Comparing growth: is f in O(g) on D(G)? (protocol 5.4.3 and 5.4.4)

The answer is True, False or None (undecided), in exact rational arithmetic. Steps 1 to 4 of 5.4.4
are done as registered: parse, replace held variables, expand to monomials c * prod v^a (log v)^b,
and take the cone of growth directions from the declared ranges.

Steps 5 and 6 (the two levels) are those of DR-25, which replaced the registered ones because step 6
to the letter broke 5.4.4's soundness requirement ("must never return a pass or a fail that the
definitions of 5.4.3 contradict") both ways:

- N*d against N^2 + d^2: the only weights are (1/2, 1/2), tight on every ray, and neither monomial
  of g agrees with N*d there, so nothing is left to compare and the test "fails". But
  N*d <= (N^2 + d^2) / 2.
- N*d*(log N)^1.5 against N*(log N)^2 + N*d^1.2: tight on the ray of N only; both monomials of g
  agree there, and the first passes the logarithmic test. But at d = log N, f is N*(log N)^2.5 and
  g is about N*(log N)^2.

So each answer here rests on a proof instead, with the same inequalities:

- **True** when one set of weights (>= 0, sum 1) meets the polynomial inequalities on every ray of
  the cone and the logarithmic ones on every ray where its polynomial ones are tight. With t the
  logarithms and s = log t, the weighted mean of g's monomials then exceeds f's by
  h(t) + l(s), where h >= 0 vanishes only on the face F of the tight rays and l >= 0 on F. Off F,
  h grows at least like a constant times the distance t_w - t_v (or t_v) from F, which outgrows any
  multiple of s_w - s_v (or s_v). So f <= C * g.
- **False** when a family of inputs is found on which f / g has no bound: some variables with
  t_v = c_v * T^(p_v) + x_v * log T, others with t_v = x_v * log T, T growing. Each choice of
  levels is a linear program.
- **None** otherwise.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import combinations, product

from eval.course3_expr import (
    Add,
    Call,
    Expr,
    Mul,
    Num,
    Pow,
    Sym,
)
from eval.course3_lp import Row, maximise
from eval.course3_rows import Variable, order_by_bounds, variables_of

MAX_MONOMIALS = 20  # this evaluator's guards: past them the answer is "undecided"
MAX_RAYS = 64
MAX_LEVEL_VARIABLES = 6
MAX_HELD_IN_LOGS = 6

ZERO = Fraction(0)


class GrowthFormError(ValueError):
    """The growing set breaks 5.4.5 (a): a form error of the row, not an undecided comparison."""


class Undecided(Exception):
    """5.4.4 step 7."""


# ------------------------------------------------------------------ monomials (step 3)

Exponents = tuple[tuple[str, Fraction], ...]  # sorted by variable, no zeros


def _exponents(values: Mapping[str, Fraction]) -> Exponents:
    return tuple(sorted((v, e) for v, e in values.items() if e))


def _added(a: Exponents, b: Exponents, times: Fraction = Fraction(1)) -> Exponents:
    out = dict(a)
    for v, e in b:
        out[v] = out.get(v, ZERO) + times * e
    return _exponents(out)


@dataclass(frozen=True)
class Monomial:
    """A positive constant * prod v^powers * prod (log v)^logs, over growing variables only. The
    constant is dropped: it never decides a growth rate. Where a constant's value does matter,
    inside a logarithm, `_range` works from the expression itself."""

    powers: Exponents = ()
    logs: Exponents = ()


Terms = list[Monomial]  # no terms: the expression is 0


def _collect(terms: Iterable[Monomial]) -> Terms:
    found = list(dict.fromkeys(terms))
    if len(found) > MAX_MONOMIALS:
        raise Undecided("too many terms")
    return found


def _times(a: Terms, b: Terms) -> Terms:
    return _collect(
        Monomial(_added(x.powers, y.powers), _added(x.logs, y.logs)) for x in a for y in b
    )


@dataclass(frozen=True)
class Setting:
    """Which variables grow, how they bound each other, and which held ones are 1 (step 2)."""

    growing: frozenset[str]
    parent: Mapping[str, str | None]  # growing variable -> the growing variable that bounds it
    lower: Mapping[str, int]
    ones: frozenset[str] = field(default_factory=frozenset)


def _expand(expr: Expr, setting: Setting) -> Terms:
    if isinstance(expr, Num):
        return [Monomial()] if expr.value else []
    if isinstance(expr, Sym):
        return [Monomial(((expr.key, Fraction(1)),) if expr.key in setting.growing else ())]
    if isinstance(expr, Add):
        if any(sign == "-" for sign, _ in expr.terms):
            raise Undecided("a difference")
        return _collect(m for _, term in expr.terms for m in _expand(term, setting))
    if isinstance(expr, Mul):
        out: Terms = [Monomial()]
        for op, factor in expr.factors:
            if op == "/":
                if not isinstance(factor, Num):
                    raise Undecided("a quotient of variables")
                continue  # by a constant
            else:
                out = _times(out, _expand(factor, setting))
        return out
    if isinstance(expr, Pow) and isinstance(expr.exponent, Num):
        return _to_power(_expand(expr.base, setting), expr.exponent.value)
    if isinstance(expr, Call):
        if expr.function == "log" and len(expr.args) == 1:
            return _log(expr.args[0], setting)
        if expr.function == "max":
            return _collect(m for a in expr.args for m in _expand(a, setting))
        if expr.function == "min":
            return _smallest([_expand(a, setting) for a in expr.args], setting)
        raise Undecided(f"{expr.function} is outside the monomial form")
    raise Undecided("a term outside the monomial form")


def _to_power(terms: Terms, p: Fraction) -> Terms:
    if p == 0:
        return [Monomial()]
    if not terms:
        return []
    if len(terms) == 1:
        (m,) = terms
        return [Monomial(_added((), m.powers, p), _added((), m.logs, p))]
    if p.denominator != 1:
        raise Undecided("a fractional power of a sum")
    if p > MAX_MONOMIALS:
        raise Undecided("too many terms")
    out: Terms = [Monomial()]
    for _ in range(p.numerator):
        out = _times(out, terms)
    return out


def _log(inside: Expr, setting: Setting) -> Terms:
    values = _range(inside, setting)
    if not values.grows:
        if values.most == 1 and values.least == 1:
            return []
        if values.least > 1:
            return [Monomial()]
        raise Undecided("a logarithm that may be 0 or negative")
    terms = _expand(inside, setting)
    if len(terms) != 1:
        raise Undecided("a logarithm of a sum")
    (m,) = terms
    if m.logs:
        raise Undecided("a logarithm of a logarithm")
    # log v grows without bound, so the logarithm of any constant beside it is lost
    return [Monomial((), ((v, Fraction(1)),)) for v, _ in m.powers]


@dataclass(frozen=True)
class _Values:
    """What an expression inside a logarithm can be, for one fixing of the held variables and
    every growing variable large. It grows without bound, or it is a constant between `least` and
    `most` (None: no upper limit known). It is 0 only when `most` is 0; otherwise it is positive,
    also when `least` is 0."""

    least: Fraction = ZERO
    most: Fraction | None = None
    grows: bool = False


def _range(expr: Expr, setting: Setting) -> _Values:
    """Unlike `_expand`, which drops constants, this may not replace a value by one of the same
    growth: log(min(2, k)) is 0 at k = 1, though 2 and k are both constants."""
    if isinstance(expr, Num):
        return _Values(expr.value, expr.value)
    if isinstance(expr, Sym):
        if expr.key in setting.growing:
            return _Values(grows=True)
        if expr.key in setting.ones:
            return _Values(Fraction(1), Fraction(1))
        return _Values(Fraction(max(setting.lower[expr.key], 2)))
    if isinstance(expr, Add):
        parts = [_range(term, setting) for _, term in expr.terms]
        if any(sign == "-" for sign, _ in expr.terms):
            raise Undecided("a logarithm of a difference")
        if any(part.grows for part in parts):
            return _Values(grows=True)  # `_log` leaves the logarithm of such a sum undecided
        known = [part.most for part in parts if part.most is not None]
        most = sum(known, ZERO) if len(known) == len(parts) else None
        return _Values(sum((part.least for part in parts), ZERO), most)
    if isinstance(expr, Mul) and all(op == "*" for op, _ in expr.factors):
        parts = [_range(factor, setting) for _, factor in expr.factors]
        if any(part.most == 0 for part in parts):
            return _Values(ZERO, ZERO)
        if any(part.grows for part in parts):
            return _Values(grows=True)
        least, most = Fraction(1), Fraction(1)
        for part in parts:
            least *= part.least
            most *= part.most or 0
        return _Values(least, None if any(part.most is None for part in parts) else most)
    if isinstance(expr, Pow) and isinstance(expr.exponent, Num) and expr.exponent.value > 0:
        base, p = _range(expr.base, setting), expr.exponent.value
        if base.grows or (base.least == base.most and base.most in (0, 1)):
            return base
        # x^p >= 1 + p * (1 - 1/x) for x >= 1 and p > 0: enough to see that it is above 1
        return _Values(1 + p * (1 - 1 / base.least) if base.least >= 1 else ZERO)
    if isinstance(expr, Call) and expr.function in ("min", "max"):
        return _extreme([_range(a, setting) for a in expr.args], expr.function)
    if isinstance(expr, Call) and expr.function == "log" and len(expr.args) == 1:
        inside = _range(expr.args[0], setting)
        if inside.grows:
            return inside
        if inside.least == inside.most == 1:
            return _Values(ZERO, ZERO)
        if inside.least > 1:
            return _Values()  # positive; its size depends on the base, which has no meaning here
    raise Undecided("a logarithm of a term outside the monomial form")


def _extreme(parts: list[_Values], which: str) -> _Values:
    """min or max. Beside a constant, what grows is the larger one, for large enough inputs."""
    constants = [part for part in parts if not part.grows]
    if not constants or (which == "max" and len(constants) < len(parts)):
        return _Values(grows=True)
    known = [part.most for part in constants if part.most is not None]
    if which == "min":
        return _Values(min(part.least for part in constants), min(known, default=None))
    most = max(known) if len(known) == len(constants) else None
    return _Values(max(part.least for part in constants), most)


def _smallest(options: list[Terms], setting: Setting) -> Terms:
    for i, option in enumerate(options):
        others = options[:i] + options[i + 1 :]
        if all(_terms_in_o(option, other, setting).holds for other in others):
            return option
    raise Undecided("a minimum of terms that do not compare")


# ------------------------------------------------------------------ the cone (step 4)


def _parents(names: Collection[str], parent: Mapping[str, str | None]) -> dict[str, str | None]:
    """The ranges seen by `names` alone: a variable neither side uses is skipped over."""
    out: dict[str, str | None] = {}
    for v in names:
        up = parent[v]
        while up is not None and up not in names:
            up = parent[up]
        out[v] = up
    return out


def _rays(parent: Mapping[str, str | None]) -> list[frozenset[str]]:
    """The extreme rays of {t >= 0, t_v <= t_parent(v)}, each as the set of variables that are 1
    on it: a root and any part of the tree below it that is closed upwards."""
    children: dict[str | None, list[str]] = {}
    for v in sorted(parent):
        children.setdefault(parent[v], []).append(v)

    def rooted(v: str) -> list[frozenset[str]]:
        out = [frozenset({v})]
        for child in children.get(v, []):
            below = rooted(child)
            out += [a | b for a in out for b in below]
            if len(out) > MAX_RAYS:
                raise Undecided("too many directions of growth")
        return out

    rays = [ray for root in children.get(None, []) for ray in rooted(root)]
    if len(rays) > MAX_RAYS:
        raise Undecided("too many directions of growth")
    return rays


# ------------------------------------------------------------------ one monomial (steps 5, 6)

Direction = dict[str, Fraction]


@dataclass(frozen=True)
class _Gap:
    """One monomial of g measured against the monomial of f: g's exponents minus f's."""

    powers: Direction
    logs: Direction


def _gap(f: Monomial, g: Monomial, names: Collection[str]) -> _Gap:
    fp, gp, fl, gl = dict(f.powers), dict(g.powers), dict(f.logs), dict(g.logs)
    return _Gap(
        {v: gp.get(v, ZERO) - fp.get(v, ZERO) for v in names},
        {v: gl.get(v, ZERO) - fl.get(v, ZERO) for v in names},
    )


def _on(direction: Direction, where: Iterable[str]) -> Fraction:
    return sum((direction[v] for v in where), ZERO)


def _dominated(gaps: Sequence[_Gap], rays: Sequence[frozenset[str]]) -> bool:
    """Is there one set of weights as the module text asks? A ray that every choice still open
    leaves tight joins the logarithmic test; the rest can be strict together, by convexity."""
    if any(_alone(gap, rays) for gap in gaps):
        return True
    rows: list[Row] = [([1] * len(gaps), "=", 1)]
    rows += [([_on(g.powers, ray) for g in gaps], ">=", 0) for ray in rays]
    loose = list(rays)
    while True:
        if maximise([0] * len(gaps), rows) is None:
            return False
        tight = [ray for ray in loose if not _can_be_strict(gaps, ray, rows)]
        if not tight:
            return True
        loose = [ray for ray in loose if ray not in tight]
        rows += [([_on(g.logs, ray) for g in gaps], ">=", 0) for ray in tight]


def _alone(gap: _Gap, rays: Sequence[frozenset[str]]) -> bool:
    """All the weight on one monomial of g: the usual case, with no linear program."""
    return all(
        (power := _on(gap.powers, ray)) > 0 or (power == 0 and _on(gap.logs, ray) >= 0)
        for ray in rays
    )


def _can_be_strict(gaps: Sequence[_Gap], ray: frozenset[str], rows: Sequence[Row]) -> bool:
    best = maximise([_on(g.powers, ray) for g in gaps], rows)
    return best is not None and best[0] > 0


@dataclass(frozen=True)
class Path:
    """A counterexample: inputs v = e^(t_v) with t_v = c * T^p + x * log T, for (c, p, x) in
    `speeds`, on which f / g grows without bound with T. A variable with c = x = 0 stays at a
    large constant. Variables neither side uses are left out."""

    speeds: Mapping[str, tuple[Fraction, Fraction, Fraction]]


@dataclass(frozen=True)
class _Search:
    """A family of inputs built level by level: at level i, t_v = c_v * T^(p_i) + x_v * log T,
    with p_1 > p_2 > ... > 0; the variables in `rest` take t_v = x_v * log T."""

    active: tuple[_Gap, ...]  # monomials of g not yet outgrown
    levels: tuple[tuple[str, ...], ...]
    rest: tuple[str, ...]
    bonds: tuple[tuple[str, str], ...] = ()  # v <= w with c_v = c_w forced, so x_v <= x_w
    sizes: Mapping[str, Fraction] = field(default_factory=dict)  # the c of each placed variable


def _escape(gaps: Sequence[_Gap], parent: Mapping[str, str | None]) -> Path | None:
    """A family of inputs on which the monomial of f outgrows every monomial of g, if one is
    found."""
    names = tuple(sorted(parent))
    waiting = [_Search(tuple(gaps), (), names)]
    while waiting:
        at = waiting.pop()
        path = _logs_settle(at, parent) if at.levels else None
        if path is not None:
            return path
        if len(names) > MAX_LEVEL_VARIABLES and at.levels:
            continue  # only the first level, all variables at one speed, is tried
        for group in _groups(at.rest, parent):
            if len(names) > MAX_LEVEL_VARIABLES and group != names:
                break
            after = _level(at, group, parent)
            if after is not None:
                waiting.append(after)
    return None


def _groups(rest: tuple[str, ...], parent: Mapping[str, str | None]) -> Iterator[tuple[str, ...]]:
    """The sets of variables that may share the next lower speed: nothing left behind bounds
    them. The largest set comes first."""
    for size in range(len(rest), 0, -1):
        for group in combinations(rest, size):
            if all(parent[v] not in rest or parent[v] in group for v in group):
                yield group


def _level(at: _Search, group: tuple[str, ...], parent: Mapping[str, str | None]) -> _Search | None:
    """Put `group` on the next level, with the c that outgrows the most monomials of g and ties
    the fewest bounds (one c does both, by convexity). None when g outgrows f for every c."""
    n = len(group)
    rows: list[Row] = [([int(i == j) for j in range(n)], ">=", 1) for i in range(n)]
    bounds: list[tuple[str, str, list[int]]] = []
    for i, v in enumerate(group):
        up = parent[v]
        if up is not None and up in group:
            bounds.append((v, up, [int(group[j] == up) - int(j == i) for j in range(n)]))
    ahead = [[-gap.powers[v] for v in group] for gap in at.active]
    rows += [(line, ">=", 0) for _, _, line in bounds]
    rows += [(line, ">=", 0) for line in ahead]

    met = maximise([0] * n, rows)
    if met is None:
        return None
    points = [met[1]]

    def possible(line: Sequence[Fraction | int]) -> bool:
        strict = maximise([0] * n, [*rows, (line, ">=", 1)])
        if strict is not None:
            points.append(strict[1])
        return strict is not None

    active = tuple(g for g, line in zip(at.active, ahead, strict=True) if not possible(line))
    tied = tuple((v, up) for v, up, line in bounds if not possible(line))
    # The mean of the points is strict wherever one of them is.
    mean = {v: sum((p[i] for p in points), ZERO) / len(points) for i, v in enumerate(group)}
    return _Search(
        active,
        (*at.levels, group),
        tuple(v for v in at.rest if v not in group),
        (*at.bonds, *tied),
        {**at.sizes, **mean},
    )


def _logs_settle(at: _Search, parent: Mapping[str, str | None]) -> Path | None:
    """Compare what is still active at the scale log T, over the speeds p and the x (any sign on
    a level; >= 0 in `rest`, where 0 means a large constant)."""
    levelled = [v for group in at.levels for v in group]
    first = len(at.levels)
    plus = {v: first + i for i, v in enumerate([*levelled, *at.rest])}
    minus = {v: first + len(plus) + i for i, v in enumerate(levelled)}
    n = first + len(plus) + len(minus)

    def line(
        speeds: Mapping[int, Fraction | int], x: Mapping[str, Fraction | int]
    ) -> list[Fraction]:
        out = [ZERO] * n
        for i, c in speeds.items():
            out[i] += c
        for v, c in x.items():
            out[plus[v]] += c
            if v in minus:
                out[minus[v]] -= c
        return out

    # Speeds are strictly ordered; ">= 1" loses nothing, since any solution can be scaled up.
    rows: list[Row] = [(line({i: 1, i + 1: -1}, {}), ">=", 1) for i in range(first - 1)]
    rows.append((line({first - 1: 1}, {}), ">=", 1))
    bonds = [*at.bonds]
    for v in at.rest:
        up = parent[v]
        if up is not None and up in at.rest:
            bonds.append((v, up))
    rows += [(line({}, {up: 1, v: -1}), ">=", 0) for v, up in bonds]
    for gap in at.active:
        speeds = {i: -_on(gap.logs, group) for i, group in enumerate(at.levels)}
        rows.append((line(speeds, {v: -e for v, e in gap.powers.items()}), ">=", 1))
    found = maximise([0] * n, rows)
    if found is None:
        return None
    x = {v: found[1][i] - (found[1][minus[v]] if v in minus else 0) for v, i in plus.items()}
    speed = {v: found[1][i] for i, group in enumerate(at.levels) for v in group}
    return Path({v: (at.sizes.get(v, ZERO), speed.get(v, ZERO), x[v]) for v in plus})


# ------------------------------------------------------------------ f in O(g)


@dataclass(frozen=True)
class _Answer:
    holds: bool | None
    path: Path | None = None  # with False, when g is not simply 0


def _terms_in_o(f: Terms, g: Terms, setting: Setting) -> _Answer:
    if not f:
        return _Answer(True)
    if not g:
        return _Answer(False)
    holds: bool | None = True
    for m in f:
        names = sorted({v for term in (m, *g) for v, _ in (*term.powers, *term.logs)})
        gaps = [_gap(m, other, names) for other in g]
        parent = _parents(names, setting.parent)
        if _dominated(gaps, _rays(parent)):
            continue
        path = _escape(gaps, parent)
        if path is not None:
            return _Answer(False, path)
        holds = None
    return _Answer(holds)


def _held_in_logs(expr: Expr, growing: frozenset[str], inside: bool = False) -> set[str]:
    if isinstance(expr, Sym):
        return {expr.key} if inside and expr.key not in growing else set()
    if isinstance(expr, Call):
        inside = inside or expr.function == "log"
        parts: Iterable[Expr] = expr.args
    elif isinstance(expr, Add):
        parts = (t for _, t in expr.terms)
    elif isinstance(expr, Mul):
        parts = (f for _, f in expr.factors)
    elif isinstance(expr, Pow):
        parts = (expr.base,)
    else:
        return set()
    return set().union(*(_held_in_logs(p, growing, inside) for p in parts))


def _settings(
    exprs: Sequence[Expr], variables: Sequence[Variable], growing: frozenset[str]
) -> Iterator[Setting]:
    """Step 2: one setting for each way the held variables inside logarithms can be 1 or more.
    A combination the ranges forbid is left out (v <= w: w is 1 only if v is)."""
    ordered = order_by_bounds(variables)
    by_symbol = {v.symbol: v for v in ordered}
    parent = {v: by_symbol[v].upper for v in growing}
    held = sorted(set().union(*(_held_in_logs(e, growing) for e in exprs)))
    if len(held) > MAX_HELD_IN_LOGS:
        raise Undecided("too many held variables in logarithms")
    for choice in product((False, True), repeat=len(held)):
        ones = {v for v, one in zip(held, choice, strict=True) if one}
        most_is_one = set(ones)  # and everything they bound
        possible = True
        for v in ordered:
            if v.upper in most_is_one:
                most_is_one.add(v.symbol)
            if v.symbol in most_is_one and (
                v.lower > 1 or v.symbol in growing or (v.symbol in held and v.symbol not in ones)
            ):
                possible = False
        if possible:
            lower = {v.symbol: v.lower for v in ordered}
            yield Setting(growing, parent, lower, frozenset(ones))


def _check_growing(
    exprs: Sequence[Expr], variables: Sequence[Variable], growing: Collection[str]
) -> frozenset[str]:
    by_symbol = {v.symbol: v for v in variables}
    unknown = (set(growing) | set().union(*(variables_of(e) for e in exprs))) - set(by_symbol)
    if unknown:
        raise GrowthFormError(f"undeclared: {', '.join(sorted(unknown))}")
    if not growing:
        raise GrowthFormError("no growing variable")
    for v in growing:
        upper = by_symbol[v].upper
        if upper is not None and upper not in growing:
            raise GrowthFormError(f"{v} grows but is bounded by {upper}, which is held")
    return frozenset(growing)


@dataclass(frozen=True)
class Comparison:
    """How f and g grow. Each answer is True, False or None (undecided, with the reason)."""

    f_in_o_g: bool | None
    g_in_o_f: bool | None
    reason: str = ""
    f_escapes: Path | None = field(default=None, compare=False)  # why f is not in O(g)
    g_escapes: Path | None = field(default=None, compare=False)

    @property
    def same(self) -> bool | None:
        """f in Theta(g)."""
        if self.f_in_o_g is False or self.g_in_o_f is False:
            return False
        return True if self.f_in_o_g and self.g_in_o_f else None


def compare(
    f: Expr, g: Expr, variables: Sequence[Variable], growing: Collection[str]
) -> Comparison:
    """Two expressions (the body of an asymptotic row, or an exact row) over the same declared
    variables and growing set. `GrowthFormError` when the growing set is not allowed."""
    grows = _check_growing((f, g), variables, growing)
    ways: list[tuple[_Answer, _Answer]] = []
    try:
        for setting in _settings((f, g), variables, grows):
            a, b = _expand(f, setting), _expand(g, setting)
            ways.append((_terms_in_o(a, b, setting), _terms_in_o(b, a, setting)))
    except Undecided as why:
        return Comparison(None, None, str(why))
    forward, back = (_every(answers) for answers in zip(*ways, strict=True))
    undecided = forward.holds is None or back.holds is None
    reason = "no weights and no counterexample" if undecided else ""
    return Comparison(forward.holds, back.holds, reason, forward.path, back.path)


def _every(answers: Sequence[_Answer]) -> _Answer:
    """A relation holds when it holds in every setting, and fails when it fails in one."""
    failed = [answer for answer in answers if answer.holds is False]
    if failed:
        return failed[0]
    return _Answer(None if any(answer.holds is None for answer in answers) else True)


# ------------------------------------------------------------------ the displayed form


def displayed_form(
    f: Expr, variables: Sequence[Variable], growing: Collection[str]
) -> tuple[str, ...] | None:
    """The non-dominated monomials with constants dropped, for reports only (5.4.4). Held
    variables are constants, taken above 1. None when f does not expand."""
    grows = _check_growing((f,), variables, growing)
    parent = {v.symbol: v.upper for v in variables if v.symbol in grows}
    setting = Setting(grows, parent, {v.symbol: v.lower for v in variables})
    try:
        kept = _expand(f, setting)
        for m in list(kept):
            others = [other for other in kept if other is not m]
            if others and _terms_in_o([m], others, setting).holds:
                kept = others
    except Undecided:
        return None
    return tuple(sorted(_shown(m) for m in kept))


def _shown(m: Monomial) -> str:
    def raised(text: str, e: Fraction) -> str:
        return text if e == 1 else f"{text}^{e if e.denominator == 1 else f'({e})'}"

    parts = [raised(v, e) for v, e in m.powers] + [raised(f"log({v})", e) for v, e in m.logs]
    return "*".join(parts) or "1"
