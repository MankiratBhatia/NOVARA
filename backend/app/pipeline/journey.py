"""Journeys (teaching method v2) against stored papers: read-only on the database.

A journey lives in files, `<root>/<topic>/plan.yaml` and `<root>/<topic>/lessons/<id>.yaml`,
whether a development session or a model wrote it, so it needs no table and no migration. The
same checks run on both. Stored passages give each lesson its quotes; founding papers come first.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.learn.journey.author import Author, Outcome, split_lesson
from app.learn.journey.brief import choose_passages, lesson_brief, ref
from app.learn.journey.checks import Fault, lesson_faults, plan_faults
from app.learn.journey.models import JourneyLesson, JourneyPlan
from app.learn.verify import Detector, PassageFacts, VerifyScope, build_name_lists
from app.pipeline.course_inputs import StoredPaper, load_papers
from app.storage.models import Passage, Source


def _read(path: Path) -> Any:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_plan(root: Path, topic: str) -> JourneyPlan:
    return JourneyPlan.model_validate(_read(root / topic / "plan.yaml"))


def load_lessons(root: Path, plan: JourneyPlan) -> dict[str, JourneyLesson]:
    """The lessons written so far, in the plan's order."""
    out: dict[str, JourneyLesson] = {}
    for planned in plan.lessons:
        path = root / plan.topic / "lessons" / f"{planned.id}.yaml"
        if path.is_file():
            lesson = JourneyLesson.model_validate(_read(path))
            if lesson.id != planned.id:
                raise ValueError(f"{path.name} holds the lesson {lesson.id}")
            out[planned.id] = lesson
    return out


@dataclass(frozen=True)
class JourneyWorld:
    """The stored papers a journey may quote, and the names a lesson may not use in teaching."""

    papers: Mapping[str, StoredPaper]
    detector: Detector

    def titles(self) -> dict[str, str]:
        return {pid: p.facts.title for pid, p in self.papers.items()}

    def passages(self, plan: JourneyPlan, lesson_id: str) -> list[PassageFacts]:
        return choose_passages(plan, lesson_id, {k: p.passages for k, p in self.papers.items()})

    def check(self, plan: JourneyPlan, lesson: JourneyLesson) -> list[Fault]:
        passages = {ref(p): p for p in self.passages(plan, lesson.id)}
        return lesson_faults(plan, lesson, passages=passages, detector=self.detector)


def open_world(session: Session, plan: JourneyPlan, paper_ids: Sequence[str]) -> JourneyWorld:
    """`paper_ids`: other papers of the topic, beside the founding ones and those whose passages
    the plan names."""
    named = {int(r[1:]) for x in plan.lessons for r in x.passages}
    found = {
        passage_id: paper_id
        for passage_id, paper_id in session.execute(
            select(Passage.id, Source.paper_id)
            .join(Source, Source.id == Passage.source_id)
            .where(Passage.id.in_(named))
        )
        if paper_id is not None
    }
    if named - set(found):
        raise ValueError(f"passages are not stored: {sorted(named - set(found))}")
    papers = load_papers(session, {*plan.founding_papers, *paper_ids, *found.values()})
    missing = sorted(set(plan.founding_papers) - set(papers))
    if missing:
        raise ValueError(f"founding papers are not stored: {', '.join(missing)}")
    scope = VerifyScope(
        scope="topic",
        papers={pid: p.facts for pid, p in papers.items()},
        passages={},
        # A journey teaches its own ideas, so their names are teaching and not a paper's method.
        exempt_names=(plan.title, plan.topic, *(n for c in plan.concepts for n in c.names)),
    )
    return JourneyWorld(papers, Detector(build_name_lists(scope, papers, ())))


@dataclass
class JourneyRun:
    plan: JourneyPlan  # with the lessons that had to be split
    outcomes: dict[str, Outcome] = field(default_factory=dict)


async def write_journey(
    plan: JourneyPlan,
    world: JourneyWorld,
    author: Author,
    *,
    only: Sequence[str] | None = None,
    done: Callable[[str, Outcome], None] | None = None,
) -> JourneyRun:
    """Write the plan's lessons in order (`only`: some of them). A lesson cut off at the length
    limit is split and both halves are written. Sends requests: the caller holds the budget."""
    faults = plan_faults(plan)
    if faults:
        raise ValueError("; ".join(f"{f.where}: {f.message}" for f in faults))
    run = JourneyRun(plan)
    waiting = [x.id for x in plan.lessons if only is None or x.id in only]
    while waiting:
        lesson_id = waiting.pop(0)
        now = run.plan

        def check(lesson: JourneyLesson, plan: JourneyPlan = now) -> list[Fault]:
            return world.check(plan, lesson)

        brief = lesson_brief(now, lesson_id, world.passages(now, lesson_id), world.titles())
        outcome = await author.write(now, lesson_id, brief, check)
        if outcome.state == "too_long":
            split = split_lesson(now, lesson_id)
            if split is not None:
                at = next(i for i, x in enumerate(now.lessons) if x.id == lesson_id)
                run.plan = split
                waiting[:0] = [x.id for x in split.lessons[at : at + 2]]
                continue
        run.outcomes[lesson_id] = outcome
        if done is not None:
            done(lesson_id, outcome)
    return run
