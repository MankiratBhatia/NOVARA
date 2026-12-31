"""The committed shape of a format 3 course (protocol row DR-23) matches the engine's models."""

from __future__ import annotations

import json
from typing import Any

from scripts.export_course_schema import OUT, PARTS, render, schema


def test_the_committed_shape_is_current() -> None:
    assert OUT.exists(), "docs/contract_v2/document.schema.json is missing: `make course-schema`"
    assert OUT.read_text(encoding="utf-8") == render(schema()), (
        "a format 3 document changed shape: that needs a dated protocol row, then "
        "`make course-schema`"
    )


def test_it_holds_shape_and_no_word_about_the_engine() -> None:
    document = json.loads(OUT.read_text(encoding="utf-8"))
    assert set(document) == set(PARTS)

    def check(value: Any, names: bool = False) -> None:
        if isinstance(value, dict):
            assert names or not isinstance(value.get("description"), str)
            for key, inner in value.items():
                check(inner, not names and key in ("properties", "$defs"))
        elif isinstance(value, list):
            for inner in value:
                check(inner)

    check(document)
    for part in ("course", "lesson"):  # nothing in the hash says when or by which job it was built
        text = json.dumps(document[part])
        assert not any(f'"{w}"' in text for w in ("built_at", "job_id", "seconds", "timings"))
