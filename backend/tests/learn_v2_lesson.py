"""One made-up lesson about knots, verified without files: helpers for the verifier's tests."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

from app.learn.format3.models import LessonFile, SymbolEntry
from app.learn.format3.verify import (
    RecordFacts,
    Scope,
    VerifiedLesson,
    apply_checks,
    check_text,
    settle,
)
from app.learn.retrieve import Candidate
from app.learn.verify import CheckOutcome, PaperFacts, PaperMetadata, PassageFacts, VerifyScope
from tests.learn_v2_world import LESSON, PAPER, RECORD

OTHER = "2101.00002"
REFERENCE = "A rope is made of yarn that is twisted by hand in a long shed near the old harbour."
LONG = "A loop " + "and a loop " * 60 + "hold."
SAID = {
    1: (
        PAPER,
        "Loops beat the bare rope on slip. GripLoop held for 40 turns. Do loops hold in rain? "
        "A wet rope slips. A dry rope holds.",
    ),
    2: (OTHER, "Wet loops slip on the bare rope. Loops slip in rain."),
    3: (OTHER, REFERENCE),
    4: (PAPER, LONG),
}


def quote(text: str, passage_id: int = 1) -> dict[str, Any]:
    start = SAID[passage_id][1].index(text)
    return {
        "passage_id": passage_id,
        "char_start": start,
        "char_end": start + len(text),
        "quote": text,
    }


def block(name: str, kind: str, label: str = "teaching", **more: Any) -> dict[str, Any]:
    found = {"id": name, "section": "core", "label": label, "kind": kind, **more}
    if label == "teaching":
        found.setdefault("claim_class", "explanation")
    return found


def prose(name: str, *sentences: str | dict[str, Any], **more: Any) -> dict[str, Any]:
    return block(name, "prose", **{"sentences": list(sentences or ["A loop holds."]), **more})


def record(**more: Any) -> dict[str, Any]:
    return {"function": "dot", "inputs": {"a": [1, 2], "b": [3, 4]}, "precision": 2, **more}


def finding(name: str = "f1", **more: Any) -> dict[str, Any]:
    return {
        "id": name,
        "section": "research_exploration",
        "part": "R4",
        "label": "research",
        "kind": "finding",
        "paper_id": PAPER,
        "role": "result",
        "investigated": "The slip of loops.",
        "setup": {"datasets": [], "metric": "slip", "compared": ["bare rope"]},
        "result": "Loops beat the bare rope.",
        "quotes": [quote("Loops beat the bare rope on slip.")],
        "links": [{"block": "b1", "sentence": None, "relation": "result_discussed"}],
        **more,
    }


def other_finding(name: str = "f2", **more: Any) -> dict[str, Any]:
    return finding(
        name,
        **{
            "paper_id": OTHER,
            "result": "Wet loops slip.",
            "setup": {"datasets": [], "metric": "slip", "compared": ["bare rope"]},
            "quotes": [quote("Wet loops slip on the bare rope.", 2)],
            "investigated": "Wet loops.",
            **more,
        },
    )


def research(name: str, text: str = "A wet rope slips.", **more: Any) -> dict[str, Any]:
    return {
        "id": name,
        "section": "research_exploration",
        "part": "R3",
        "label": "research",
        "kind": "research",
        "paper_id": PAPER,
        **(quote(text) if text != LONG else {}),
        "sentences": [text],
        "links": [{"block": "b1", "sentence": None, "relation": "illustrates"}],
        **more,
    }


def table(**more: Any) -> dict[str, Any]:
    """An R6 comparison: one quoted cell and one computed cell."""
    quoted = {"text": "Loops beat the bare rope.", "source": {"block": "f1", "quote": 0}}
    computed = {"text": "11", "source": {"record": 0}}
    return {
        "id": "t1",
        "section": "research_exploration",
        "part": "R6",
        "label": "research",
        "kind": "comparison",
        "header": ["Rope", "Finding", "Product"],
        "row_labels": ["Loops"],
        "rows": [[quoted, computed]],
        "records": [record()],
        "links": [{"block": "b1", "sentence": None, "relation": "illustrates"}],
        **more,
    }


def disagreement(**more: Any) -> dict[str, Any]:
    text = {"text": "Loops held in one test and slipped in another.", "synthesis": True}
    return {
        "id": "d1",
        "section": "research_exploration",
        "part": "R7",
        "label": "research",
        "kind": "disagreement",
        "findings": ["f1", "f2"],
        "sentence": {**text, "claim_class": "explanation", "links": ["f1", "f2"]},
        "links": [{"block": "b1", "sentence": None, "relation": "qualifies"}],
        **more,
    }


def quiz(name: str = "q1", **more: Any) -> dict[str, Any]:
    return block(
        name,
        "quiz",
        "practice",
        **{
            "objective": "o1",
            "question": "Which one holds?",
            "options": [
                {"text": "The loop", "correct": True, "why": "It grips."},
                {"text": "The hook", "correct": False, "why": "It slides."},
                {"text": "The hand", "correct": False, "why": "It tires."},
            ],
            "item_type": "apply",
            **more,
        },
    )


def exercise(**more: Any) -> dict[str, Any]:
    return block(
        "e1",
        "exercise",
        "practice",
        **{
            "objective": "o1",
            "exercise_type": "problem",
            "prompt": ["Find the product."],
            "solution": [{"sentence": "Multiply."}, {"sentence": "Add."}],
            **more,
        },
    )


def code(name: str, *lines: str, **more: Any) -> dict[str, Any]:
    return block(name, "code", lines=list(lines), **more)


def formula(name: str = "m1", expression: str = "y = 2 * x", **more: Any) -> dict[str, Any]:
    symbols = [{"symbol": s, "meaning": "a length"} for s in ("x", "y")]
    words = {"symbols": symbols, "sentences": ["The length is doubled."]}
    return block(name, "formula", **{"expression": expression, **words, **more})


def derivation(last: str = "y = 2 * x", **more: Any) -> dict[str, Any]:
    symbols = [{"symbol": s, "meaning": "a length"} for s in ("x", "y")]
    steps = [
        {"expression": "y = x + x", "justification": "The rope is folded."},
        {"expression": last, "justification": "Terms are added."},
    ]
    return block(
        "v1", "derivation", **{"steps": steps, "final": {"block": "m1"}, "symbols": symbols, **more}
    )


def row(name: str, expression: str = "n", **more: Any) -> dict[str, Any]:
    return {
        "id": name,
        "step": "query.wrap",
        "component": "work",
        "unit": "scalar_writes",
        "form": "exact",
        "expression": expression,
        **more,
    }


def complexity(*rows: dict[str, Any], name: str = "c1", **more: Any) -> dict[str, Any]:
    variables = [
        {"symbol": "n", "meaning": "turns", "lower": 1, "upper": None},
        {"symbol": "k", "meaning": "turns kept", "lower": 1, "upper": "n"},
    ]
    return block(
        name,
        "complexity",
        **{
            "algorithm": "local:tie",
            "variant": None,
            "code_block": None,
            "variables": variables,
            "assumptions": [],
            "rows": list(rows or [row("r1")]),
            "sentences": ["Each turn is written once."],
            **more,
        },
    )


class Found:
    """Retrieval that returns the reference passage for every sentence."""

    def course(self, sentence: str, paper_ids: frozenset[str]) -> list[Candidate]:
        text = SAID[1][1]
        return [Candidate(paper_id=PAPER, text=text, passage_id=1)] if paper_ids else []

    def reference(self, sentence: str) -> list[Candidate]:
        return [Candidate(paper_id=OTHER, text=REFERENCE, passage_id=3, source_id=9)]


def scope(**more: Any) -> Scope:
    papers = {
        PAPER: PaperFacts(
            PAPER,
            "Pulling loops until they slip",
            abstract="We pull a GripLoop.",
            authors=("Ada Quill",),
            methods=("GripLoop",),
        ),
        OTHER: PaperFacts(OTHER, "Rain on ropes", abstract="Rain.", authors=("Bo Reed",)),
    }
    dates = {p: PaperMetadata(p, published_on=date(2021, 1, d + 1)) for d, p in enumerate(papers)}
    base = VerifyScope(
        scope="topic",
        papers=papers,
        passages={n: PassageFacts(n, paper, 9, text) for n, (paper, text) in SAID.items()},
        course_paper_ids=frozenset(papers),
        metadata=dates,
    )
    book = RecordFacts(
        RECORD, "W77", "A book of knots", ("Cy Marsh",), 1950, names=frozenset({"Oldknot"})
    )
    turns = SymbolEntry(symbol="t", meaning="turns")
    return Scope(**{"base": base, "records": {RECORD: book}, "notation": (turns,), **more})


def draft(*blocks: dict[str, Any], credits: Sequence[Mapping[str, Any]] = ()) -> LessonFile:
    return LessonFile.model_validate(
        {
            "key": LESSON,
            "title": "Knots",
            "writer": "development session",
            "credits": list(credits),
            "blocks": list(blocks),
        }
    )


def verify(
    *blocks: dict[str, Any],
    credits: Sequence[Mapping[str, Any]] = (),
    outcome: CheckOutcome | None = None,
    allowed: Sequence[int] = (9,),
    quoted: Mapping[str, int] | None = None,
    within: Scope | None = None,
) -> VerifiedLesson:
    lesson = draft(*blocks, credits=credits)
    ranked = lambda rule, query, papers: sorted(papers)  # noqa: E731
    verified = check_text(lesson, within or scope(), Found(), ranker=ranked)
    apply_checks(verified, outcome, allow_listed_sources=allowed)
    settle(verified, course_quotes=quoted)
    return verified


def dropped(verified: VerifiedLesson) -> list[tuple[str, str]]:
    """(block, rule) of every log entry but the sentences merely left standard."""
    return [(e.block_id, e.rule) for e in verified.log if e.rule != "support_consulted"]


def shown(verified: VerifiedLesson) -> dict[str, list[str]]:
    return {w.block.id: [u.text for u in w.kept()] for w in verified.work if w.alive}
