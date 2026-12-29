"""Course format 3 (`app/learn/format3/`): the import rules of the V2-4a plan, section 4."""

from __future__ import annotations

import ast
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FORMAT3 = ROOT / "backend" / "app" / "learn" / "format3"
ALLOWED_APP = ("app.learn", "app.ml.bm25", "app.config")
MODULES = sorted(FORMAT3.rglob("*.py"))
CLOCK = {"now", "today", "utcnow", "time", "monotonic", "perf_counter"}


def _allowed(module: str) -> bool:
    if module == "app" or module.startswith("app."):
        return any(module == a or module.startswith(a + ".") for a in ALLOWED_APP)
    return module.split(".", 1)[0] in sys.stdlib_module_names | {"pydantic", "yaml", "numpy"}


@pytest.mark.parametrize("path", MODULES, ids=lambda p: p.name)
def test_a_module_imports_only_what_it_may(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None and _allowed(node.module)
        elif isinstance(node, ast.Import):
            assert all(_allowed(a.name) for a in node.names)
        elif isinstance(node, ast.Call):
            called = node.func
            name = called.attr if isinstance(called, ast.Attribute) else getattr(called, "id", "")
            assert name not in CLOCK, f"{path.name} reads the clock"
            if isinstance(called, ast.Name):
                assert name not in {"eval", "exec", "compile", "__import__"}
    if path.name != "__init__.py":
        assert "Dependency rule:" in (ast.get_docstring(tree) or "")


def test_the_word_lists_are_the_contracts() -> None:
    copy = (FORMAT3 / "lexicons.json").read_bytes()
    assert copy == (ROOT / "docs" / "contract_v2" / "lexicons.json").read_bytes()
    pinned = "6a58e64e36be5d7aef23a50efd9e80ef001911f0b7f2fee67214e4287c16e44b"
    assert hashlib.sha256(copy).hexdigest() == pinned
