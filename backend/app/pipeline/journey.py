"""Journeys (teaching method v2) against stored papers: read-only on the database.

A journey lives in files, `<root>/<topic>/plan.yaml` and `<root>/<topic>/lessons/<id>.yaml`,
whether a development session or a model wrote it, so it needs no table and no migration. The
same checks run on both. Stored passages give each lesson its quotes; founding papers come first.
Hand-written journeys are committed under `written_root`; a model's (`app.pipeline.journey_build`)
go to `built_root`, which is not. A topic that has both shows the hand-written one.

`JourneyShelf` is what the API reads: a journey is checked against the stored papers before any of
it is served, and a lesson with a serious fault is held back.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import structlog
import yaml
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import Settings
from app.learn.journey.author import Author, Event, Outcome, split_lesson
from app.learn.journey.brief import choose_passages, lesson_brief, ref
from app.learn.journey.checks import Fault, lesson_faults, plan_faults
from app.learn.journey.models import ID, JourneyLesson, JourneyPlan
from app.learn.journey.view import (
    JourneyDTO,
    JourneyLessonDTO,
    SourcePaper,
    journey_view,
    lesson_view,
)
from app.learn.verify import Detector, PassageFacts, VerifyScope, build_name_lists
from app.pipeline.course_inputs import StoredPaper, load_papers
from app.storage.models import Passage, Source

log = structlog.get_logger(__name__)


def written_root(settings: Settings) -> Path:
    return settings.data_dir / "curriculum" / "journeys"


def built_root(settings: Settings) -> Path:
    return settings.journeys_dir or settings.data_dir / "journeys"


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

    def sources(self) -> dict[str, SourcePaper]:
        """The paper of every passage, by the name a research block uses for the passage."""
        return {
            ref(passage): SourcePaper(
                pid,
                paper.facts.title,
                None if (day := paper.metadata.published_on) is None else day.year,
            )
            for pid, paper in self.papers.items()
            for passage in paper.passages
        }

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


def publishable(plan: JourneyPlan, ready: Collection[str]) -> list[str]:
    """The ready lessons whose earlier ideas are all taught by lessons that are shown."""
    taught = {c.id for c in plan.concepts if c.basics is not None}
    out: list[str] = []
    for lesson in plan.lessons:
        needs = {n for c in lesson.teaches for n in plan.concept(c).needs} - set(lesson.teaches)
        if lesson.id in ready and (needs | set(lesson.uses)) <= taught:
            out.append(lesson.id)
            taught.update(lesson.teaches)
    return out


def _next(plan: JourneyPlan, waiting: Sequence[str], ready: Collection[str]) -> str:
    """The first waiting lesson whose earlier ideas are all taught already; without one, the
    first waiting lesson, though a lesson it relies on is still being written."""
    settled = (x for x in waiting if x in publishable(plan, {*ready, x}))
    return next(settled, waiting[0])


async def write_journey(
    plan: JourneyPlan,
    world: JourneyWorld,
    author: Author,
    *,
    only: Sequence[str] | None = None,
    at_once: int = 1,
    started: Callable[[JourneyPlan, str], None] | None = None,
    done: Callable[[str, Outcome], None] | None = None,
) -> JourneyRun:
    """Write the plan's lessons (`only`: some of them), at most `at_once` together. The first is
    written alone: no course can come of one whose first lesson is held back. A lesson cut off at
    the length limit is split and both halves are written. In a whole journey a lesson that relies
    on one that was held back is not written: it could not be shown. `started` and `done` are told
    of each lesson; an error from either, or from a lesson, stops the others. Sends requests: the
    caller holds the budget."""
    faults = plan_faults(plan)
    if faults:
        raise ValueError("; ".join(f"{f.where}: {f.message}" for f in faults))
    run = JourneyRun(plan)
    waiting = [x.id for x in plan.lessons if only is None or x.id in only]
    active: dict[asyncio.Task[Outcome], str] = {}

    def finish(lesson_id: str, outcome: Outcome) -> None:
        run.outcomes[lesson_id] = outcome
        if done is not None:
            done(lesson_id, outcome)

    def skip_hopeless(ready: set[str]) -> None:
        possible = publishable(run.plan, {*ready, *active.values(), *waiting})
        for lesson_id in [x for x in waiting if x not in possible]:
            waiting.remove(lesson_id)
            missing = Event("lesson", "skipped", "relies on a lesson that was held back")
            finish(lesson_id, Outcome("not_written", events=[missing]))

    def write(lesson_id: str) -> asyncio.Task[Outcome]:
        now = run.plan
        brief = lesson_brief(now, lesson_id, world.passages(now, lesson_id), world.titles())
        return asyncio.create_task(
            author.write(now, lesson_id, brief, lambda lesson: world.check(now, lesson))
        )

    try:
        while waiting or active:
            ready = {k for k, o in run.outcomes.items() if o.shown}
            if only is None:
                skip_hopeless(ready)
            while waiting and len(active) < (at_once if run.outcomes else 1):
                lesson_id = _next(run.plan, waiting, ready)
                waiting.remove(lesson_id)
                active[write(lesson_id)] = lesson_id
                if started is not None:
                    started(run.plan, lesson_id)
            if not active:
                continue
            finished, _ = await asyncio.wait(active, return_when=asyncio.FIRST_COMPLETED)
            for task in finished:
                lesson_id, outcome = active.pop(task), task.result()
                split = split_lesson(run.plan, lesson_id) if outcome.state == "too_long" else None
                if split is None:
                    finish(lesson_id, outcome)
                    continue
                at = next(i for i, x in enumerate(run.plan.lessons) if x.id == lesson_id)
                run.plan = split
                waiting[:0] = [x.id for x in split.lessons[at : at + 2]]
    finally:
        for task in active:
            task.cancel()
        await asyncio.gather(*active, return_exceptions=True)
    return run


# ------------------------------------------------------------------------------ serving
@dataclass(frozen=True)
class ServedJourney:
    outline: JourneyDTO
    lessons: Mapping[str, JourneyLessonDTO]


def serve_journey(session: Session, root: Path, topic: str) -> ServedJourney:
    """The journey's lessons that pass every check against the stored papers. Raises when the
    plan or a file cannot be read, or when its papers are not stored: nothing is served then."""
    plan = load_plan(root, topic)
    faults = plan_faults(plan)
    if plan.topic != topic or faults:
        raise ValueError(f"the plan of {topic} has faults")
    world = open_world(session, plan, [])
    ready: dict[str, JourneyLesson] = {}
    for lesson_id, lesson in load_lessons(root, plan).items():
        serious = [f.rule for f in world.check(plan, lesson) if f.severity == "serious"]
        if serious:
            log.warning("journey_lesson_held_back", topic=topic, lesson=lesson_id, rules=serious)
        else:
            ready[lesson_id] = lesson
    if not ready:
        raise ValueError(f"no lesson of {topic} is ready")
    outline = journey_view(plan, ready)
    sources = world.sources()
    return ServedJourney(
        outline, {x.id: lesson_view(plan, ready[x.id], x, sources) for x in outline.lessons}
    )


class JourneyShelf:
    """The journeys of some folders, each checked on first use and kept until its files change.
    A topic in two folders is read from the first.

    The check takes seconds and stored passages do not change, so it is not repeated per request.
    A journey that could not be served is not remembered: its papers may be stored later.
    """

    def __init__(self, *roots: Path) -> None:
        self._roots = roots
        self._kept: dict[str, tuple[object, ServedJourney]] = {}
        self._lock = threading.Lock()

    def _found(self) -> dict[str, Path]:
        """Each topic's root. A folder being built has a name no topic can have."""
        found: dict[str, Path] = {}
        for root in self._roots:
            for plan in root.glob("*/plan.yaml") if root.is_dir() else ():
                if ID.match(plan.parent.name):
                    found.setdefault(plan.parent.name, root)
        return found

    def topics(self) -> list[str]:
        return sorted(self._found())

    def get(self, session: Session, topic: str) -> ServedJourney | None:
        # Only a folder that was found is read, so a requested name never becomes a path.
        root = self._found().get(topic)
        if root is None:
            return None
        with self._lock:
            files = sorted((root / topic).rglob("*.yaml"))
            state = tuple((str(f), f.stat().st_mtime_ns, f.stat().st_size) for f in files)
            kept = self._kept.get(topic)
            if kept is not None and kept[0] == state:
                return kept[1]
            try:
                served = serve_journey(session, root, topic)
            except (ValueError, KeyError, yaml.YAMLError, OSError) as exc:
                # `ValueError` covers Pydantic's errors and the calculator's.
                log.warning("journey_unavailable", topic=topic, error_type=type(exc).__name__)
                return None
            self._kept[topic] = (state, served)
            return served

    def warm(self, sessions: Callable[[], Session]) -> threading.Thread:
        """Check every journey on a thread of its own, so that no reader waits for it."""

        def run() -> None:
            try:
                with sessions() as session:
                    for topic in self.topics():
                        self.get(session, topic)
            except SQLAlchemyError as exc:  # no database yet: the first request tries again
                log.warning("journeys_not_warmed", error_type=type(exc).__name__)

        thread = threading.Thread(target=run, name="journeys", daemon=True)
        thread.start()
        return thread
