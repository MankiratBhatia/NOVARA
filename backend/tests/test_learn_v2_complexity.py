"""Complexity rows (`contract_v2` section 3.6), and the numbers beside them (3.7)."""

from __future__ import annotations

from typing import Any

import pytest

from app.learn.format3 import complexity as rows_of
from app.learn.format3.models import Complexity
from tests.learn_v2_lesson import complexity, dropped, row, verify

BOUND = {"form": "asymptotic", "case": "worst", "growing": ["n"]}
AMORTISED = {**BOUND, "case": "amortised", "sequence": "inserts", "length_variable": "n"}
TEXTS = {"operation_sequence": "Turns.", "initial_state": "Empty.", "growth_policy": "Doubling."}


def bad(*rows: dict[str, Any], **more: Any) -> list[str]:
    return sorted(rows_of.check(Complexity.model_validate(complexity(*rows, **more))).invalid)


def without(made: dict[str, Any], name: str) -> dict[str, Any]:
    return {k: v for k, v in made.items() if k != name}


@pytest.mark.parametrize(
    ("made", "sound"),
    [
        (row("r1", "n * ceil(log(n, 2))"), True),
        (row("r1", "floor(log(n - 1, 2))"), False),  # undefined at n = 1
        (row("r1", "floor(log(k, 2))"), True),
        (row("r1", "min(n - k, 1)"), True),  # k never passes n
        (row("r1", "floor(log(max(16 - n, 15 - k, k - 15), 2))"), False),  # n = 16, k = 15
        (row("r1", "z"), False),
        (row("r1", "n log n"), False),
        (row("r1", step="wrap"), False),
        (row("r1", step="fetch.wrap"), False),
        (without(row("r1"), "unit"), False),
        (row("r1", unit="entries"), False),
        (row("r1", unit="entries", shape="id,score"), True),
        (row("r1", unit="entries", shape="score,id"), False),
        (row("r1", shape="id"), False),
        (row("r1", case="worst"), False),
        (row("r1", "O(n)", **BOUND), True),
        (row("r1", "n", **BOUND), False),
        (row("r1", "O(n)", **without(BOUND, "case")), False),
        (row("r1", "O(n)", **without(BOUND, "growing")), False),
        (row("r1", "O(n)", **{**BOUND, "growing": ["z"]}), False),
        (row("r1", "O(k)", **{**BOUND, "growing": ["k"]}), False),  # n holds k
        (row("r1", "O(k)", **{**BOUND, "growing": ["k", "n"]}), True),
        (row("r1", "O(n)", **BOUND, instance={"values": {"n": 2}}), False),
        (row("r1", "O(n)", **{**BOUND, "case": "expected"}), False),
        (row("r1", "O(n)", **{**BOUND, "case": "expected"}, distribution="uniform"), True),
        (row("r1", "O(n)", **{**BOUND, "case": "expected"}, distribution="other"), False),
        (row("r1", "O(n)", **BOUND, distribution="uniform"), False),
        (row("r1", "O(1)", **AMORTISED), True),
        (row("r1", "O(1)", **without(AMORTISED, "length_variable")), False),
        (row("r1", "O(1)", **{**AMORTISED, "length_variable": "k"}), False),
        (row("r1", "O(1)", **{**AMORTISED, "sequence": "other"}), False),
        (row("r1", "O(1)", **{**AMORTISED, "sequence": "other"}, **TEXTS), True),
        (row("r1", "O(1)", **AMORTISED, **TEXTS), False),
        (row("r1", not_applicable="It is not tied."), False),
    ],
)
def test_a_row_has_the_fields_of_its_form(made: dict[str, Any], sound: bool) -> None:
    assert bad(made) == ([] if sound else ["r1"])


def total(expression: str, *of: str, **more: Any) -> dict[str, Any]:
    return row("r9", expression, **{"step": "query.total", "total_of": list(of), **more})


@pytest.mark.parametrize(
    ("made", "sound"),
    [
        (total("n + k", "r1", "r2"), True),
        (total("k + n", "r1", "r2"), True),
        (total("2 * n", "r1", "r2"), False),  # equal only at k = n
        (total("n", "r1"), False),
        (total("n + k", "r1", "r2", step="query.wrap"), False),
        (total("n + k", "r1", "r2", unit="node_visits"), False),
        (total("n + k", "r1", "r2", component="payload"), False),
        (total("n + k", "r1", "r8"), False),  # no such row
        (total("n + k", "r1", "r9"), False),  # itself
    ],
)
def test_an_exact_total_equals_its_rows_everywhere(made: dict[str, Any], sound: bool) -> None:
    assert bad(row("r1"), row("r2", "k"), made) == ([] if sound else ["r9"])


def test_a_total_of_an_upper_bound_is_an_upper_bound() -> None:
    parts = (row("r1", "O(n)", **BOUND), row("r2", "Theta(n)", **BOUND))
    assert bad(*parts, total("O(n)", "r1", "r2", **BOUND)) == []
    assert bad(*parts, total("Theta(n)", "r1", "r2", **BOUND)) == ["r9"]
    assert bad(*parts, total("O(n)", "r1", "r2", **{**BOUND, "case": "all_inputs"})) == ["r9"]


def test_a_conversion_is_its_row_times_the_factor() -> None:
    made = {"unit": "bytes", "converted_from": "r1", "factor": "4"}
    assert bad(row("r1"), row("r2", "4 * n", **made)) == []
    assert bad(row("r1"), row("r2", "8 * n", **made)) == ["r2"]
    assert bad(row("r1"), row("r2", "4 * n", **without(made, "factor"))) == ["r2"]
    assert bad(row("r1"), row("r2", "4 * n", **made, component="payload")) == ["r2"]


def test_a_row_falls_with_the_row_it_names() -> None:
    made = {"unit": "bytes", "converted_from": "r2", "factor": "4"}
    double = {**made, "converted_from": "r3", "factor": "1"}
    rows = (row("r2", "z"), row("r3", "4 * n", **made), row("r4", "4 * n", **double))
    assert bad(row("r1"), *rows) == ["r2", "r3", "r4"]


@pytest.mark.parametrize(
    ("expression", "instance", "result", "shown"),
    [
        ("4 * n", {"values": {"n": 1500}}, 6000, None),
        (
            "4 * n",
            {"values": {"n": 1500}, "show_as": {"unit": "KB", "decimals": 1}},
            6000,
            "6.0 KB",
        ),  # noqa: E501
        ("n", {"values": {"n": 5}, "show_as": {"unit": "KB", "decimals": 2}}, 5, "0.00 KB"),
        ("n / 4", {"values": {"n": 6}}, "3/2", None),
        ("k", {"values": {"n": 6, "k": 6}}, 6, None),
        ("k", {"values": {"n": 6, "k": 7}}, None, None),  # above its range
        ("k", {"values": {"k": 7}}, None, None),
        ("n", {"values": {"n": 0}}, None, None),
        ("n + k", {"values": {"n": 6}}, None, None),
        ("n", {"values": {"n": 6, "z": 1}}, None, None),
    ],
)
def test_instances_are_computed_exactly(
    expression: str, instance: dict[str, Any], result: Any, shown: str | None
) -> None:
    made = row("r1", expression, unit="bytes", instance=instance)
    found = rows_of.check(Complexity.model_validate(complexity(made)))
    if result is None:
        assert list(found.invalid) == ["r1"]
    else:
        assert found.invalid == {}
        assert found.instances["r1"] == rows_of.Instance(result, shown)


def test_a_written_result_is_replaced_and_logged() -> None:
    made = row("r1", "4 * n", instance={"values": {"n": 3}, "result": 13})
    done = verify(complexity(made, sentences=["It is 12."]))
    assert dropped(done) == [("c1", "computed_value")]
    assert done.by_id["c1"].checked.instances["r1"].result == 12


@pytest.mark.parametrize(
    ("text", "sound"),
    [
        ("Each of 4 bytes.", True),  # a literal
        ("From 1 up.", True),  # a bound
        ("Of 8 bits.", True),  # a constant
        ("With 3 it is 12.", True),  # an instance
        ("It is 13.", False),
    ],
)
def test_numbers_beside_rows_come_from_the_rows(text: str, sound: bool) -> None:
    made = row("r1", "4 * n", instance={"values": {"n": 3}})
    bits = [{"value": 8, "meaning": "bits in a byte"}]
    done = verify(complexity(made, sentences=["Turns.", text], constants=bits))
    assert dropped(done) == ([] if sound else [("c1", "uncomputed_number")])


@pytest.mark.parametrize(
    "change",
    [
        {"algorithm": "Tie It"},
        {"algorithm": "tie"},  # a listed algorithm names its variant
        {"algorithm": "tie", "variant": "Plain One"},
        {"variables": [{"symbol": "n", "meaning": "turns", "lower": 1, "upper": "n"}]},
        {"variables": [{"symbol": "2n", "meaning": "turns", "lower": 1, "upper": None}]},
    ],
)
def test_a_block_with_a_bad_head_falls_whole(change: dict[str, Any]) -> None:
    done = verify(complexity(**change))
    assert dropped(done)[0] == ("c1", "complexity_invalid")
    assert not done.by_id["c1"].alive


def test_a_row_too_large_to_check_is_refused() -> None:
    names = [f"n_{i}" for i in range(8)]
    many = [{"symbol": s, "meaning": "turns", "lower": 1, "upper": None} for s in names]
    assert bad(row("r1", " + ".join(names)), variables=many) == ["r1"]
    assert bad(row("r1", " + ".join(names[:3])), variables=many) == []


def test_a_variable_the_row_does_not_use_still_limits_the_grid() -> None:
    """With k from 5 up to n, n is never below 5."""
    head = [
        {"symbol": "n", "meaning": "turns", "lower": 1, "upper": None},
        {"symbol": "k", "meaning": "turns kept", "lower": 5, "upper": "n"},
    ]
    assert bad(row("r1", "floor(log(n - 4, 2))"), variables=head) == []
    assert bad(row("r1", "floor(log(n - 7, 2))"), variables=head) == ["r1"]
