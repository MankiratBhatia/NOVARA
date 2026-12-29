"""Block models of course format 3: sentence order (`contract_v2` 2.4) and what a model refuses."""

from __future__ import annotations

from typing import Any, get_args

import pytest
from pydantic import TypeAdapter, ValidationError

from app.learn.format3 import document, models
from app.learn.format3.models import Block, FileBlock

ADAPTER: TypeAdapter[Any] = TypeAdapter(Block)
RECORD = {"function": "dot", "inputs": {"a": [1], "b": [2]}, "precision": 2}
REF = {"record": 0, "path": "/outputs/0"}
QUOTE = {"passage_id": 1, "char_start": 0, "char_end": 1, "quote": "q"}
PAPER = {"paper_id": "2101.00001"}
SYMBOL = {"symbol": "n", "meaning": "=n", "units": "=u"}
STEP = {"expression": "n", "justification": "1"}

# kind -> (label, fields, the string fields' expected texts). Sentences are numbered in the order
# of 2.4; a shown string starts with "=".
KINDS: dict[str, tuple[str, dict[str, Any], int]] = {
    "prose": ("teaching", {"sentences": ["1", "2"]}, 2),
    "steps": ("teaching", {"sentences": ["1", "2"]}, 2),
    "comparison": (
        "teaching",
        {
            "header": ["1", "2"],
            "rows": [{"label": "3", "cells": ["4"]}, {"label": "5", "cells": ["6"]}],
        },  # noqa: E501
        6,
    ),
    "diagram": (
        "teaching",
        {
            "diagram_type": "flow",
            "edges": [{"from": "a", "to": "b", "text": "3"}],
            "nodes": [{"id": "a", "text": "1"}, {"id": "b", "text": "2"}],
        },
        3,
    ),
    "misconception": ("teaching", {"correction": "2", "belief": "1"}, 2),
    "code": ("teaching", {"lines": ["x = 1"]}, 0),
    "formula": ("teaching", {"expression": "n", "symbols": [SYMBOL], "sentences": ["1"]}, 1),
    "derivation": (
        "teaching",
        {
            "steps": [STEP, {**STEP, "justification": "2"}],
            "final": {"expression": "n"},
            "sentences": ["3"],
            "constants": [{"value": 4, "meaning": "=c"}],
        },
        3,
    ),
    "complexity": (
        "teaching",
        {
            "algorithm": "a",
            "variant": "v",
            "code_block": None,
            "variables": [{"symbol": "n", "meaning": "=n", "lower": 1}],
            "assumptions": ["2"],
            "rows": [
                {"id": "r1", "step": "query.x", "component": "work", "justification": "3"},
                {"id": "r2", "step": "query.y", "component": "work", "not_applicable": "4"},
            ],
            "sentences": ["1"],
        },
        4,
    ),
    "example": ("example", {"sentences": ["1"], "records": [RECORD]}, 1),
    "trace": ("example", {"sentences": ["1"], "record": RECORD}, 1),
    "plot": (
        "example",
        {
            "sentences": ["1"],
            "records": [RECORD],
            "plot_type": "line",
            "x_label": "=x",
            "y_label": "=y",
            "series": [{"name": "=s", "points": [{"x": REF, "y": REF, "label": "=p"}]}],
        },
        1,
    ),
    "matrix": (
        "example",
        {
            "sentences": ["1"],
            "records": [RECORD],
            "values": REF,
            "row_labels": ["=r"],
            "column_labels": ["=c"],
        },  # noqa: E501
        1,
    ),
    "graph": ("example", {"sentences": ["1"], "records": [RECORD], "record": 0, "layer": 0}, 1),
    "widget": (
        "example",
        {"widget": "rank-fusion", "inputs": {"=k": ["=v"]}, "sentences": ["1"]},
        1,
    ),
    "computed": ("computed", {"rule": "bm25", "query": "=q", "sentences": ["1"]}, 1),
    "research": ("research", {**PAPER, **QUOTE, "sentences": ["1"]}, 1),
    "finding": (
        "research",
        {
            **PAPER,
            "role": "result",
            "result": "2",
            "investigated": "1",
            "setup": {"datasets": ["=d"], "metric": "=m", "compared": ["=c"]},
            "sentences": ["3"],
            "quotes": [QUOTE],
        },
        3,
    ),
    "disagreement": ("research", {"findings": ["a", "b"], "sentence": "1"}, 1),
    "metadata": ("metadata", {**PAPER, "fields": ["title"]}, 0),
    "evolution": ("metadata", {"entries": [PAPER, {"record_id": "openalex:W7"}]}, 0),
    "check": ("practice", {"answer": "2", "question": "1", "check_kind": "apply"}, 2),
    "quiz": (
        "practice",
        {
            "question": "1",
            "options": [
                {"why": "3", "correct": True, "text": "2"},
                {"why": "5", "correct": False, "text": "4"},
            ],
            "item_type": "apply",
        },
        5,
    ),
    "exercise": (
        "practice",
        {
            "exercise_type": "problem",
            "solution": [{"sentence": "3"}, {"sentence": "4", "expression": "n"}],
            "hints": ["2"],
            "prompt": ["1"],
        },
        4,
    ),
    "lab": ("practice", {"lab_id": "tie-one", "prompt": ["1"]}, 1),
    "gap": ("gap", {"evidence": True, "missing": "=m"}, 0),
}


def _load(kind: str, **more: Any) -> FileBlock:
    label, fields, _ = KINDS[kind]
    base = {"id": "b1", "section": "core", "label": label, "kind": kind}
    block: FileBlock = ADAPTER.validate_python({**base, **fields, **more})
    return block


def _marked(value: Any) -> int:
    """How many shown strings a block's fields hold."""
    if isinstance(value, dict):
        return sum(_marked(v) for kv in value.items() for v in kv)
    if isinstance(value, list):
        return sum(_marked(v) for v in value)
    return isinstance(value, str) and value.startswith("=")


@pytest.mark.parametrize("kind", KINDS)
def test_sentences_are_in_the_contracts_order_and_every_string_is_given(kind: str) -> None:
    block = _load(kind)
    _, fields, count = KINDS[kind]
    assert [s.text for s in block.written()] == [str(i) for i in range(1, count + 1)]
    assert len(block.strings()) == _marked(fields)
    assert all(s.startswith("=") for s in block.strings())


@pytest.mark.parametrize("kind", KINDS)
def test_an_unknown_key_is_refused(kind: str) -> None:
    with pytest.raises(ValidationError, match="extra"):
        _load(kind, colour="red")


def test_a_file_and_a_document_have_the_same_kinds() -> None:
    def kinds(union: Any) -> set[str]:
        return {
            k for model in get_args(union) for k in get_args(model.model_fields["kind"].annotation)
        }

    assert kinds(get_args(Block)[0]) == set(KINDS) == kinds(document.ShownBlock)


@pytest.mark.parametrize(
    ("kind", "fields"),
    [
        ("example", {"records": [{**RECORD, "function": "guess"}]}),
        ("example", {"records": [{**RECORD, "inputs": {1: 2}}]}),
        ("example", {"records": [{**RECORD, "precision": 13}]}),
        ("comparison", {"rows": [{"cells": ["4"]}, {"label": "5", "cells": ["6"]}]}),
        ("comparison", {"rows": [{"label": "3", "cells": ["4", "5"]}]}),
        ("comparison", {"row_labels": ["a"]}),
        ("diagram", {"edges": [{"from": "a", "to": "z"}]}),
        ("code", {"implements": {"f": {"none": "no reason"}}}),
        ("code", {"implements": {"f": {"algorithm": "a"}}}),
        ("derivation", {"final": {}}),
        ("research", {"abstract": True}),
        ("finding", {"quotes": [QUOTE] * 4}),
        ("metadata", {"paper_id": None, "record_id": "openalex:W7", "fields": ["licence"]}),
        ("evolution", {"entries": [PAPER]}),
    ],
)
def test_a_shape_no_reading_could_use_is_refused(kind: str, fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _load(kind, **fields)


SHOWN: TypeAdapter[Any] = TypeAdapter(document.ShownBlock)
PLACE = {"id": "b1", "section": "core", "label": "example"}
SHOWN_QUOTE = {**QUOTE, "abstract": False, "source_id": 2, "abstract_sha256": None}


@pytest.mark.parametrize(
    "block",
    [
        {
            "kind": "graph",
            "records": [],
            "record": 0,
            "layer": 0,
            "nodes": [],
            "edges": [[0, 1]],
        },
        {
            "kind": "diagram",
            "diagram_type": "flow",
            "nodes": [{"id": "a", "text": 0}],
            "edges": [{"from": "a", "to": "a", "text": None}],
        },
        {"kind": "research", **PAPER, **SHOWN_QUOTE, "short_name": None, "links": []},
        {
            "kind": "quiz",
            "objective": "o1",
            "question": 0,
            "options": [{"text": 1, "correct": True, "why": 2}],
            "multi_select": False,
            "item_type": "apply",
            "records": [],
            "givens": [{"value": 5, "role": "distractor"}],
        },
        {
            "kind": "comparison",
            "header": ["Knot"],
            "row_labels": ["Loop"],
            "rows": [[{"text": "x", "source": {"block": "b6", "quote": 0, "record": None}}]],
            "records": [],
            "links": [],
        },
    ],
    ids=lambda b: b["kind"],
)
def test_a_stored_block_reads_back_the_same(block: dict[str, Any]) -> None:
    shown = SHOWN.validate_python({**PLACE, **block})
    stored = shown.model_dump(mode="json")
    assert {k: stored[k] for k in block} == block
    assert SHOWN.validate_python(stored) == shown
    assert SHOWN.validate_json(shown.model_dump_json()) == shown


def test_a_stored_bibliographic_record_reads_back_the_same() -> None:
    fields = {
        "record_id": "openalex:W7",
        "source": "openalex",
        "work_id": "W7",
        "title": "Knots",
        "authors": ["Ada Quill"],
        "year": 1950,
        "venue": None,
        "fetched_on": "2026-12-29",
        "record_sha256": "0" * 64,
    }
    record = document.ShownBibliographicRecord.model_validate(fields)
    assert record.model_dump(mode="json") == fields


def test_every_waivable_target_is_a_duty_or_an_element() -> None:
    elements = {e for level in models.ELEMENTS.values() for e in level}
    assert elements == set(get_args(models.Element))
    assert elements - models.WAIVABLE == {
        "purpose",
        "plain_steps",
        "worked_example",
        "failure",
        "check",
        "second_example",
    }
