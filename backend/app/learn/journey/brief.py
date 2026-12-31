"""What the writer and the reviewer are given, as text.

`choose_passages` gives a lesson the passages its plan names, then the founding papers' own,
then other papers'. Stored paper text is sanitised for the prompt (`spans.prompt_copy`); a quote
is always checked against the stored text.

Dependency rule: `app.learn.*` and the standard library.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.learn import spans
from app.learn.compute import ComputeError, bm25
from app.learn.journey.calc import compute
from app.learn.journey.checks import MAX_NEW, Fault
from app.learn.journey.models import Calculation, Concept, JourneyLesson, JourneyPlan
from app.learn.journey.view import shown_number
from app.learn.journey.wire import compact
from app.learn.verify import PassageFacts

MAX_FOUNDING = 8  # searched for in the founding papers, beside those the plan names
MAX_OTHER = 4  # searched for in other papers
MIN_CHARS = 80  # a shorter passage is a heading or a caption
PASSAGE_CHARS = 1800
_TAGS = ("BEGIN", "END")
SHEET = "PLANNING SHEET"
BRIEF = "LESSON BRIEF"
REVIEW = "REVIEW"
REVISION = "REVISION"


def ref(passage: PassageFacts) -> str:
    return f"p{passage.passage_id}"


def _copy(text: str, cap: int = PASSAGE_CHARS) -> str:
    return spans.prompt_copy(text, cap, tags=_TAGS)


def choose_passages(
    plan: JourneyPlan, lesson_id: str, papers: Mapping[str, Sequence[PassageFacts]]
) -> list[PassageFacts]:
    """`papers`: every stored passage by paper id. Founding papers always come first."""
    planned = plan.lesson(lesson_id)
    stored = {ref(p): p for passages in papers.values() for p in passages}
    chosen = [stored[r] for r in dict.fromkeys(planned.passages) if r in stored]
    names = [n for c in planned.teaches for n in plan.concept(c).names]
    query = spans.words(" ".join([planned.title, planned.outcome, *names]))

    def best(pool: list[PassageFacts], limit: int) -> list[PassageFacts]:
        pool = [p for p in pool if len(p.text) >= MIN_CHARS and p not in chosen]
        scores = bm25(query, [spans.words(p.text) for p in pool])
        ranked = sorted(zip(scores, pool, strict=True), key=lambda x: (-x[0], x[1].passage_id))
        return [p for score, p in ranked[:limit] if score > 0]

    founding = [pid for pid in plan.founding_papers if pid in papers]
    chosen += best([p for pid in founding for p in papers[pid]], MAX_FOUNDING)
    others = sorted(set(papers) - set(founding))
    chosen += best([p for pid in others for p in papers[pid]], MAX_OTHER)
    return chosen


def _concepts(concepts: Sequence[Concept]) -> list[str]:
    return [f"- {c.id}: {c.label}. {c.meaning}" for c in concepts] or ["- nothing yet"]


def lesson_brief(
    plan: JourneyPlan,
    lesson_id: str,
    passages: Sequence[PassageFacts],
    titles: Mapping[str, str],
) -> str:
    lesson = plan.lesson(lesson_id)
    index = plan.lessons.index(lesson)
    following = plan.lessons[index + 1].title if index + 1 < len(plan.lessons) else "none"
    parts = [c for c in plan.components if c.id in lesson.components]
    example = plan.running_example
    lines = [
        f"TOPIC: {plan.title}",
        "LESSON",
        f"level: {lesson.level}",
        f"title: {lesson.title}",
        f"outcome: {lesson.outcome}",
        f"mathematics: {lesson.math}",
        f"visual: {lesson.visual or 'none'}",
        f"calculation: {lesson.numbers or 'none'}",
        "components: " + ("; ".join(f"{c.id} ({c.label}, {c.phase})" for c in parts) or "none"),
        f"next lesson: {following}",
        "ALREADY TAUGHT",
        *_concepts(plan.taught_before(lesson_id)),
        "TEACH NOW",
        *_concepts([plan.concept(c) for c in lesson.teaches]),
        "NOT YET",
        *[f"- {c.label}" for c in plan.not_yet(lesson_id)],
        "RUNNING EXAMPLE",
        f"situation: {example.situation}",
        f"input: {example.input}",
        f"result: {example.result}",
        "RESEARCH PASSAGES",
    ]
    for p in passages:
        lines.append(f"[{ref(p)}] from {_copy(titles.get(p.paper_id, p.paper_id), 200)}")
        lines.append(_copy(p.text))
    # No reference text has been downloaded, and the writer is told so.
    lines += ["REFERENCE PASSAGES", "none"]
    return "\n".join(lines)


def _wrap(name: str, body: str) -> str:
    return f"<<<BEGIN {name}>>>\n{body}\n<<<END {name}>>>"


def writer_message(brief: str) -> str:
    return _wrap(BRIEF, brief)


def results_line(block: Calculation) -> str | None:
    """What the learner sees beside a calculation, which the block itself does not hold. None when
    it cannot be worked out: the program's checks name that fault."""
    try:
        done = compute(block)
    except ComputeError:
        return None

    def shown(values: Sequence[float]) -> str:
        return ", ".join(shown_number(v, block.decimals) for v in values)

    rows: Sequence[Sequence[float]] = done.parts or [[r] for r in done.results]
    found = [f"{i.label} {shown(row)}" for i, row in zip(block.items, rows, strict=True)]
    if done.total:
        found.append(f"added up {shown(done.total)}")
    return f"RESULTS of {block.id}, worked out by the program and shown: {'; '.join(found)}"


def render_lesson(lesson: JourneyLesson, *, as_written: bool = False) -> str:
    """The blocks as JSON, one a line: exact, and easy to name a block in. A calculation is
    followed by its results. `as_written`: in the compact form a model writes blocks in
    (`wire.py`), for the one who corrects them."""
    lines = [f"title: {lesson.title}"]
    for block in lesson.blocks:
        d = block.model_dump(mode="json")
        d = compact(d) if as_written else d
        lines.append(json.dumps(d, ensure_ascii=False, separators=(", ", ": ")))
        if isinstance(block, Calculation) and (results := results_line(block)) is not None:
            lines.append(results)
    lines += [f"term {t.concept} (block {t.block}): {t.meaning}" for t in lesson.terms]
    return "\n".join(lines)


def review_message(brief: str, lesson: JourneyLesson) -> str:
    return _wrap(REVIEW, f"{brief}\n\nTHE LESSON\n{render_lesson(lesson)}")


def render_faults(faults: Sequence[Fault]) -> str:
    lines = [f"- block {f.where} ({f.rule}, {f.severity}): {f.message}" for f in faults]
    return "\n".join(lines) or "none"


def revision_message(
    brief: str, lesson: JourneyLesson, faults: Sequence[Fault], suggestions: Sequence[Fault]
) -> str:
    """`faults` are the program's and must be corrected; `suggestions` are the reviewer's."""
    shown = render_lesson(lesson, as_written=True)
    lists = f"FAULTS\n{render_faults(faults)}\n\nSUGGESTIONS\n{render_faults(suggestions)}"
    return _wrap(REVISION, f"{brief}\n\nTHE LESSON\n{shown}\n\n{lists}")


@dataclass(frozen=True)
class SheetInputs:
    topic: str
    title: str
    basics: Sequence[Concept]  # what the shared basics lessons teach
    founding: Mapping[str, str]  # paper id -> title
    themes: Sequence[str]
    concepts: Sequence[str]
    passages: Sequence[PassageFacts]


def planning_message(sheet: SheetInputs) -> str:
    lines = [
        f"TOPIC: {sheet.title}",
        "SHARED BASICS LESSONS",
        *[f"- {c.basics}: {c.label}. {c.meaning}" for c in sheet.basics],
        "FOUNDING PAPERS",
        *[f"- {_copy(title, 200)}" for title in sheet.founding.values()],
        "THEMES IN ITS PAPERS",
        *[f"- {_copy(t, 200)}" for t in sheet.themes],
        "IDEAS IN ITS PAPERS",
        *[f"- {_copy(c, 100)}" for c in sheet.concepts],
        f"NEW IDEAS ALLOWED IN A LESSON: {MAX_NEW}",
        "PASSAGES",
    ]
    lines += [f"[{ref(p)}] {_copy(p.text, 500)}" for p in sheet.passages]
    return _wrap(SHEET, "\n".join(lines))
