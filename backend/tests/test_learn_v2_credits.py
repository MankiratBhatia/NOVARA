"""Credited names of course format 3 (`contract_v2` 8.1 to 8.3). The names are made up."""

from __future__ import annotations

import pytest

from app.learn.format3.credits import CreditSource, find_names, resolve, uncredited
from app.learn.format3.models import CreditEntry
from app.learn.verify import Detector, NameLists

RECORD = "openalex:W77"


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Loop and GripLoop.", ["Loop", "GripLoop"]),
        ("GripLoop Pro is new", ["GripLoop Pro"]),
        ("GripLoops, loop, 2Loop", []),
        ("Loop-Loop (Loop)", ["Loop", "Loop", "Loop"]),
    ],
)
def test_names_are_whole_phrases_and_the_longest_wins(text: str, found: list[str]) -> None:
    names = ["Loop", "GripLoop", "GripLoop Pro"]
    assert [name for _, _, name in find_names(text, names)] == found


@pytest.mark.parametrize(
    ("source", "name", "texts", "rule", "checked"),
    [
        ("2101.00001", "Loop", ("A Loop.",), None, True),
        ("2101.00001", "Loop", ("A loop.",), "credit_name_absent", True),
        ("2101.00009", "Loop", (), "credit_unresolved", True),
        (RECORD, "Oldknot", ("Oldknot.",), None, True),
        (RECORD, "Oldknot", (), None, False),
        (RECORD, "Oldknot", ("A book.",), "credit_name_absent", True),
        (RECORD, "Loop", ("A Loop.",), "credit_name_absent", True),
    ],
)
def test_a_credit_holds_only_where_its_source_has_the_name(
    source: str, name: str, texts: tuple[str, ...], rule: str | None, checked: bool
) -> None:
    listed = frozenset({"Oldknot"}) if source == RECORD else frozenset()
    stored = {
        key: CreditSource("On ropes", ("Ada Quill",), texts, listed)
        for key in ("2101.00001", RECORD)
    }
    found = resolve(CreditEntry(name=name, source=source), stored)
    assert (found.rule, found.name_checked) == (rule, checked)


def test_a_credit_covers_its_own_sentence_only() -> None:
    detector = Detector(NameLists(("Ada Quill",), ("GripLoop",), (), ("Pulling loops",), ()))
    sources = {"2101.00001": CreditSource("Pulling loops", ("Ada Quill",), ("GripLoop",))}
    entry = CreditEntry(name="GripLoop", source="2101.00001")
    credits = [resolve(entry, sources)]
    assert uncredited("GripLoop is by Ada Quill.", detector, credits, sources) is None
    assert uncredited("A loop by Ada Quill.", detector, credits, sources) is not None
    assert uncredited("GripLoop holds.", detector, [], sources) == "GripLoop"
    follows = CreditEntry(name="GripLoop", source="2101.00001", relation="follows", block="b1")
    held = [resolve(follows, sources)]
    assert uncredited("GripLoop holds.", detector, held, sources) == "GripLoop"
