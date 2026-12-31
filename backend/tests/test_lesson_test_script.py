"""The lesson test's reading page (`scripts/lesson_test.py`): what the owner reads."""

from __future__ import annotations

import sys
from types import SimpleNamespace

from app.config import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT))

from scripts.lesson_test import render_block  # noqa: E402


def test_a_check_shows_its_question_once_and_hides_its_answer() -> None:
    page = render_block(
        SimpleNamespace(
            kind="check",
            label="teaching",
            layer="core",
            sentences=["Why?", "Because <b>."],
            question="Why?",
            answer="Because <b>.",
        )
    )
    assert page.count("Why?") == 1 and page.count("Because") == 1
    assert page.index("<details>") < page.index("Because") and "<b>" not in page


def test_a_misconception_is_shown_once() -> None:
    page = render_block(
        SimpleNamespace(
            kind="misconception",
            label="teaching",
            layer="core",
            sentences=["Old idea.", "New idea."],
            belief="Old idea.",
            correction="New idea.",
        )
    )
    assert page.count("Old idea.") == page.count("New idea.") == 1
