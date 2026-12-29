"""Write the shape of a format 3 course to docs/contract_v2/document.schema.json: `make course-schema`.

The evaluator is written without sight of the engine, so it reads names and types here (protocol
row DR-23). The file holds shape only: descriptions, which come from the engine's docstrings, are
left out. Its sha256 is in the protocol, so a change to it needs a dated row there.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import TypeAdapter  # noqa: E402

from app.learn.format3.document import CourseDocument, LessonDocument  # noqa: E402
from app.learn.format3.log import LogEntry  # noqa: E402
from app.storage.repositories import ClaimRecord  # noqa: E402

OUT = ROOT / "docs" / "contract_v2" / "document.schema.json"
PARTS: dict[str, Any] = {
    "course": CourseDocument,
    "lesson": LessonDocument,
    "log_entry": LogEntry,
    "claim_row": ClaimRecord,
}


def _shape(value: Any, *, names: bool = False) -> Any:
    """Without descriptions. `names`: the keys are field or model names, not JSON Schema words."""
    if isinstance(value, list):
        return [_shape(v) for v in value]
    if not isinstance(value, dict):
        return value
    return {
        k: _shape(v, names=not names and k in ("properties", "$defs"))
        for k, v in value.items()
        if names or k != "description"
    }


def schema() -> dict[str, Any]:
    return {k: _shape(TypeAdapter(v).json_schema(mode="serialization")) for k, v in PARTS.items()}


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(schema()), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
