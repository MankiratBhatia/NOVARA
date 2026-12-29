"""A small made-up course in files, for the format 3 tests: boats, ropes and one invented paper."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from app.learn.format3 import files
from app.learn.format3.files import CourseFiles, read_course

TOPIC = "boats"
LESSON = "boats/knots"
LESSON_FILE = "courses/boats/lessons_v2/knots.yaml"
SHARED = "library/ropes"
SHARED_FILE = "curriculum/lessons_v2/ropes.yaml"
COURSE_OUTLINE = "courses/boats/outline_v2.yaml"
LAB = "courses/boats/labs_v2/knots/tie-one/"
PAPER = "2101.00001"
RECORD = "openalex:W77"

_VERBS = {
    "core": (("describe", "Describe"), ("trace", "Trace")),
    "deeper": (("compare", "Compare"), ("apply", "Apply")),
    "under_the_hood": (("derive", "Derive"), ("implement", "Implement")),
}


def entry(title: str) -> dict[str, Any]:
    objectives = []
    for level, verbs in _VERBS.items():
        for verb, words in verbs:
            name = f"o{len(objectives) + 1}"
            text = f"{words} a knot in a rope."
            objectives.append(
                {"id": name, "level": level, "verb": verb, "text": text, "mechanisms": ["m1"]}
            )
    return {
        "title": title,
        "objectives": objectives,
        "mechanisms": [{"id": "m1", "name": "The simple loop"}],
        "split_from": None,
    }


def prose(name: str, text: str = "A loop holds a rope.", **more: Any) -> dict[str, Any]:
    block = {"id": name, "section": "core", "label": "teaching", "kind": "prose"}
    return {**block, "claim_class": "explanation", "sentences": [text], **more}


def finding(name: str, **more: Any) -> dict[str, Any]:
    return {
        "id": name,
        "section": "research_exploration",
        "part": "R4",
        "label": "research",
        "kind": "finding",
        "paper_id": PAPER,
        "role": "result",
        "investigated": "Loops were pulled.",
        "setup": {"datasets": [], "metric": "slip", "compared": ["bare rope"]},
        "result": {"text": "Loops held.", "sid": "held"},
        "quotes": [{"passage_id": 1, "char_start": 0, "char_end": 11, "quote": "Loops held."}],
        "links": [{"block": "b1", "sentence": "s1", "relation": "supports"}],
        **more,
    }


def quiz(name: str, **more: Any) -> dict[str, Any]:
    return {
        "id": name,
        "section": "core",
        "label": "practice",
        "kind": "quiz",
        "objective": "o1",
        "question": "Which one holds?",
        "options": [
            {"text": "The loop", "correct": True, "why": "It grips."},
            {"text": "The hook", "correct": False, "why": "It slides."},
            {"text": "The hand", "correct": False, "why": "It tires."},
        ],
        "item_type": "apply",
        **more,
    }


def lesson() -> dict[str, Any]:
    code = {
        "id": "b2",
        "section": "core",
        "label": "teaching",
        "kind": "code",
        "lines": ["def tie(rope):", "    return rope"],
        "implements": {"tie": {"algorithm": "tie", "variant": "plain"}},
    }
    cost = {
        "id": "b5",
        "section": "under_the_hood",
        "label": "teaching",
        "claim_class": "explanation",
        "kind": "complexity",
        "algorithm": "local:tie",
        "variant": None,
        "code_block": {"block": "b2", "function": "tie"},
        "variables": [{"symbol": "n", "meaning": "turns", "lower": 1, "upper": None}],
        "assumptions": [],
        "rows": [
            {
                "id": "r1",
                "step": "build.wrap",
                "component": "work",
                "unit": "scalar_writes",
                "form": "exact",
                "expression": "n",
            }
        ],
    }
    lab = {
        "id": "b4",
        "section": "core",
        "label": "practice",
        "kind": "lab",
        "objective": "o2",
        "lab_id": "tie-one",
        "prompt": ["Tie one."],
    }
    first = {"text": "A bight is a bend in a rope.", "sid": "s1", "claim_class": "definition"}
    return {
        "key": LESSON,
        "title": "Knots",
        "writer": "development session",
        "concept_ids": ["ropes"],
        "prerequisites": [SHARED],
        "credits": [{"name": "GripLoop", "source": PAPER}],
        "mechanisms": {
            "m1": {
                "credit": "GripLoop",
                "not_applicable": [{"target": "visual", "reason": "nothing to draw"}],
            }
        },
        "blocks": [
            prose("b1", sentences=[{**first, "defines": "bight"}]),
            code,
            quiz("b3"),
            lab,
            cost,
            finding("b6"),
            prose("b7", section="summary", level="core", recap=True),
            quiz("b8", section="summary", level="core", closing=True),
        ],
    }


def world() -> dict[str, Any]:
    """Every file by path: a mapping, or the text of a file."""
    shared = {
        "key": SHARED,
        "title": "Ropes",
        "writer": "development session",
        "blocks": [prose("a1", "A rope is twisted yarn.")],
    }
    concept = {
        "slug": "ropes",
        "label": "Ropes",
        "aliases": [],
        "kind": "foundation",
        "level": 1,
        "prerequisites": [],
        "link_terms": [],
    }
    return {
        "curriculum/concepts.yaml": {"concepts": [concept]},
        "curriculum/outline_v2.yaml": {"lessons": {SHARED: entry("Ropes")}},
        "curriculum/glossary_v2.yaml": {"terms": [{"term": "yarn", "home": SHARED}]},
        "curriculum/notation_v2.yaml": {"symbols": [{"symbol": "n", "meaning": "turns"}]},
        "curriculum/credit_records.yaml": {
            "records": [
                {"record_id": RECORD, "names": ["Oldknot"], "reason": "a book", "reviewed": True}
            ]
        },
        "curriculum/reference_papers.yaml": {
            "papers": [{"arxiv_id": PAPER, "reason": "loops", "reviewed": True}]
        },
        SHARED_FILE: shared,
        COURSE_OUTLINE: {
            "topic": TOPIC,
            "parts": {"p01": [SHARED], "p02": [LESSON]},
            "lessons": {LESSON: entry("Knots")},
        },
        "courses/boats/glossary_v2.yaml": {
            "terms": [{"term": "bight", "variants": ["bights"], "home": LESSON}]
        },
        "courses/boats/notation_v2.yaml": {"symbols": [{"symbol": "r", "meaning": "rope radius"}]},
        LESSON_FILE: lesson(),
        LAB + "starter.py": "def tie(rope):\n    raise NotImplementedError\n",
        LAB + "solution.py": "import math\n\n\ndef tie(rope):\n    return math.floor(rope)\n",
        LAB + "test_lab.py": "import unittest\n\nfrom lab import tie\n",
    }


class FolderReader:
    """Reads the files under a folder, and records which."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.asked: list[str] = []

    def read(self, path: str) -> bytes | None:
        self.asked.append(path)
        file = self.root / path
        if file.is_symlink():
            raise files.Unreadable("a link")
        return file.read_bytes() if file.exists() else None


def write(root: Path, contents: dict[str, Any]) -> FolderReader:
    for path, content in contents.items():
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        # JSON is YAML, and never writes an alias.
        file.write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")
    return FolderReader(root)


def read(root: Path, contents: dict[str, Any] | None = None) -> CourseFiles:
    return read_course(write(root, copy.deepcopy(contents or world())), TOPIC)
