"""Write a topic's course with a model: from its stored map and papers to a journey on the site.

February release, step N3. `build_journey` needs the topic's current landscape and the full text
of some of its papers (`app.pipeline.topic_course` provides both for a new topic).

1. **Read.** The planning sheet (`app.learn.journey.sheet`): shared basics, founding papers, the
   map's themes and ideas, and passages. `JourneyNotReady` is raised here, before any job or
   request: no map, too few readable papers, or a hand-written course that would hide this one.
2. **Reuse.** A course built from the same inputs is kept: no job, no request.
3. **Write**, under one job of kind `journey` with its own budget (`JOURNEY_MAX_*`): the plan,
   then the lessons, `JOURNEY_LESSONS_AT_ONCE` together, each reviewed once and corrected at
   most twice (`app.learn.journey.author`). Every accepted reply is kept on disk, so a build
   that stops halfway pays only for the rest next time. `watch` is shown the course as it grows
   (`Draft`).
4. **Choose what may be shown** (`publishable`). A lesson that failed its checks is held back, and
   so is a later one that relies on an idea only a held-back lesson teaches. Too few left:
   `JourneyFailed`, and an earlier course stays as it was.
5. **Publish.** The files are written beside the final place, read back and checked against the
   stored papers exactly as the website does, then moved into place as the job completes. A course
   that lacks lessons because a request could not be sent (the budget, the provider) is published
   and marked unfinished, so building it again writes the rest.

No table holds a journey, so no migration was needed. The review only suggests: the program's
checks alone hold a lesson back, and no score is in the build's record.

Layering: pipeline.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import shutil
import time
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import structlog
import yaml
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.topic import expand_topic
from app.learn.journey.author import MAX_TOKENS, Author, Event, Outcome
from app.learn.journey.brief import SheetInputs, planning_message
from app.learn.journey.models import (
    ID,
    JOURNEY_VERSION,
    Concept,
    JourneyLesson,
    JourneyPlan,
    Paper,
)
from app.learn.journey.sheet import Candidate, choose_founding, choose_passages
from app.learn.journey.view import JourneyLessonDTO, journey_view, lesson_view
from app.llm.ledger import BudgetPolicy
from app.llm.pricing import worst_case_usd
from app.llm.prompts.registry import (
    JOURNEY_LESSON_V3,
    JOURNEY_PLAN_V3,
    JOURNEY_REVIEW_V1,
    JOURNEY_REVISE_V4,
    load_prompt,
)
from app.llm.remembered import RememberedReplies, write_text
from app.llm.types import LLMConfigError
from app.ml.embedder import Embedder
from app.pipeline.course_inputs import StoredPaper, load_papers
from app.pipeline.extract import ClientFactory
from app.pipeline.foundations import FoundationsError, map_paper_ids
from app.pipeline.journey import (
    JourneyRun,
    JourneyWorld,
    built_root,
    open_world,
    publishable,
    serve_journey,
    write_journey,
    written_root,
)
from app.pipeline.landscape import LandscapeError, load_landscape
from app.pipeline.llm_ledger import DatabaseLedger
from app.storage.models import JobStage, JobStatus
from app.storage.repositories import (
    JOB_KIND_JOURNEY,
    JOB_KIND_KEY,
    JobRepository,
    LLMCallRepository,
    TopicFoundationRepository,
    TopicRepository,
)

log = structlog.get_logger(__name__)

MIN_PAPERS = 4  # with stored full text: fewer cannot support a course
MIN_SHARE = 0.5  # of the planned lessons; a course that is mostly gaps is not shown
SHEET_CONCEPTS = 30
PURPOSES = frozenset(
    f"{purpose}{suffix}"
    for purpose in ("journey_plan", "journey_lesson", "journey_review", "journey_revise")
    for suffix in ("", "_repair")
)
# What `make rank`, `extract`, `graph` and `landscape` read from a topic's latest finished job.
_CARRIED = ("search", "rank", "extract", "graph")
RECORD = "build.json"  # beside the plan; not served

Progress = Callable[[float, str], None]
LessonState = Literal["waiting", "writing", "written", "ready", "left_out"]


@dataclass(frozen=True)
class DraftLesson:
    """`written` passed its checks, but a lesson it relies on is not finished yet."""

    id: str
    title: str
    state: LessonState


@dataclass(frozen=True)
class Draft:
    """A course while it is written. A `ready` lesson has passed the checks that the website
    makes, so it can be read already; the course itself is published at the end or not at all."""

    title: str
    lessons: tuple[DraftLesson, ...]
    readable: Mapping[str, JourneyLessonDTO]


Watch = Callable[[Draft], None]


class JourneyNotReady(Exception):
    """Something the course needs is missing. Raised before any job or request."""


class JourneyFailed(Exception):
    """The model's plan or lessons were not good enough to show. Nothing was published."""


@dataclass
class JourneyReport:
    slug: str
    title: str
    folder: Path
    reused: bool
    lessons: dict[str, str]  # lesson id -> shown | held_back | needs_held_back | failed | too_long
    reasons: dict[str, list[str]] = field(default_factory=dict)
    events: list[str] = field(default_factory=list)
    requests: int = 0
    replies_reused: int = 0
    cost_usd: float = 0.0
    job_id: UUID | None = None
    seconds: float = 0.0
    unfinished: bool = False  # lessons are missing because a request could not be sent

    @property
    def shown(self) -> int:
        return sum(state == "shown" for state in self.lessons.values())


# ------------------------------------------------------------------------------- reading
def load_basics(settings: Settings) -> list[Concept]:
    path = settings.data_dir / "curriculum" / "basics.yaml"
    try:
        return [Concept.model_validate(c) for c in yaml.safe_load(path.read_text("utf-8"))]
    except (OSError, ValueError, TypeError, yaml.YAMLError) as exc:
        raise JourneyNotReady(f"{path} cannot be read") from exc


def topic_names(topic_text: str) -> tuple[str, list[str]]:
    """The topic's title for a reader, and the forms of its name that papers use."""
    topic = expand_topic(topic_text)
    if topic.acronym is None:
        return topic.display, list(dict.fromkeys([topic.display, *topic.phrases]))
    long = next((p for p in topic.phrases if p.casefold() != topic.acronym), topic.display)
    return f"{long} ({topic.acronym.upper()})", list(topic.phrases)


def _closeness(name: str, embedder: Embedder) -> Callable[[Sequence[Candidate]], list[float]]:
    def score(candidates: Sequence[Candidate]) -> list[float]:
        vectors = embedder.encode([name, *(f"{c.title}. {c.abstract}" for c in candidates)])
        return [float(v @ vectors[0]) for v in vectors[1:]]

    return score


def founding_papers(
    session: Session, topic_text: str, embedder: Embedder, usable: Collection[str] | None = None
) -> list[Candidate]:
    """The topic's founding papers among its stored foundations; without any, among its map's
    papers. `usable` limits the choice (to papers whose full text is stored)."""
    slug = expand_topic(topic_text).slug
    topic = TopicRepository(session).get_by_slug(slug)
    if topic is None:
        raise JourneyNotReady(f"topic {slug!r} is not stored")
    try:
        on_map = map_paper_ids(session, topic)
    except FoundationsError as exc:
        raise JourneyNotReady(str(exc)) from exc
    cited = [f.paper_id for f in TopicFoundationRepository(session).for_topic(topic.id)]
    papers = load_papers(session, {*on_map, *(pid for pid in cited if pid)})

    def candidates(ids: Sequence[str | None]) -> list[Candidate]:
        return [
            Candidate(
                pid,
                papers[pid].facts.title,
                papers[pid].facts.abstract or "",
                papers[pid].metadata.published_on,
                rank,
            )
            for rank, pid in enumerate(ids, 1)
            if pid in papers and (usable is None or pid in usable)
        ]

    title, names = topic_names(topic_text)
    return choose_founding(
        names, candidates(cited) or candidates(on_map), _closeness(title, embedder)
    )


@dataclass(frozen=True)
class _Ready:
    slug: str
    topic_id: int
    sheet: SheetInputs
    papers: Mapping[str, StoredPaper]  # those with stored full text


def _read(session: Session, topic_text: str, settings: Settings, embedder: Embedder) -> _Ready:
    slug = expand_topic(topic_text).slug
    if not ID.match(slug):
        raise JourneyNotReady(f"the topic's name is too long for a course ({slug!r})")
    if (written_root(settings) / slug / "plan.yaml").exists():
        raise JourneyNotReady(f"{slug!r} has a hand-written course, which is the one shown")
    topic = TopicRepository(session).get_by_slug(slug)
    if topic is None:
        raise JourneyNotReady(f"topic {slug!r} is not stored; build its map first")
    try:
        landscape = load_landscape(topic_text, session)
        ids = map_paper_ids(session, topic)
    except (LandscapeError, FoundationsError) as exc:
        raise JourneyNotReady(str(exc)) from exc
    ids += [
        f.paper_id for f in TopicFoundationRepository(session).for_topic(topic.id) if f.paper_id
    ]
    papers = {pid: p for pid, p in load_papers(session, ids).items() if p.passages}
    if len(papers) < MIN_PAPERS:
        raise JourneyNotReady(
            f"only {len(papers)} papers of {slug!r} have stored full text; "
            f"a course needs {MIN_PAPERS}"
        )
    founding = founding_papers(session, topic_text, embedder, papers)
    title, names = topic_names(topic_text)
    concepts = sorted(
        (n for n in landscape.graph.nodes if n.type == "concept"),
        key=lambda n: (-(n.mention_count or 0), n.label),
    )
    sheet = SheetInputs(
        topic=slug,
        title=title,
        basics=load_basics(settings),
        founding={c.paper_id: c.title for c in founding},
        themes=[t.title for t in landscape.themes],
        concepts=[n.label for n in concepts[:SHEET_CONCEPTS]],
        passages=choose_passages(
            min(names, key=len),
            [c.paper_id for c in founding],
            {pid: p.passages for pid, p in papers.items()},
        ),
    )
    return _Ready(slug, topic.id, sheet, papers)


# ------------------------------------------------------------------------------ choosing
def _enough(plan: JourneyPlan, shown: Sequence[str]) -> str | None:
    """Why the lessons left do not make a course, or None."""
    if plan.lessons[0].id not in shown:
        return "the first lesson was held back"
    if not any(plan.lesson(x).level == 2 for x in shown):
        return "no lesson on how it works was good enough"
    if len(shown) < MIN_SHARE * len(plan.lessons):
        return f"only {len(shown)} of {len(plan.lessons)} lessons were good enough"
    return None


def _with_sources(plan: JourneyPlan, lessons: Mapping[str, JourneyLesson]) -> JourneyPlan:
    """The plan naming every passage its lessons quote: the website loads the papers it names."""
    planned = []
    for x in plan.lessons:
        blocks = lessons[x.id].blocks if x.id in lessons else []
        quoted = [b.source for b in blocks if isinstance(b, Paper)]
        planned.append(
            x.model_copy(update={"passages": list(dict.fromkeys([*x.passages, *quoted]))})
        )
    return plan.model_copy(update={"lessons": planned})


def _unfinished(plan: JourneyPlan, outcomes: Mapping[str, Outcome], shown: Sequence[str]) -> bool:
    """Whether a lesson is missing for want of a request, not for want of quality."""
    missing = [outcomes[x.id] for x in plan.lessons if x.id not in shown]
    return any(e.kind == "not_sent" for outcome in missing for e in outcome.events)


class _Drafting:
    """Shows `watch` the course each time a lesson starts or ends."""

    def __init__(self, plan: JourneyPlan, world: JourneyWorld, watch: Watch) -> None:
        self._plan = plan
        self._sources = world.sources()
        self._watch = watch
        self._writing: set[str] = set()
        self._outcomes: dict[str, Outcome] = {}
        self._show()

    def started(self, plan: JourneyPlan, lesson_id: str) -> None:
        self._plan = plan  # a lesson may have been split
        self._writing.add(lesson_id)
        self._show()

    def done(self, lesson_id: str, outcome: Outcome) -> None:
        self._outcomes[lesson_id] = outcome
        self._show()

    def _show(self) -> None:
        plan, ended = self._plan, self._outcomes
        good = {k: o.lesson for k, o in ended.items() if o.shown and o.lesson is not None}
        ready = publishable(plan, good)
        over = all(x.id in ended for x in plan.lessons)

        def state(lesson_id: str) -> LessonState:
            if lesson_id in ready:
                return "ready"
            if lesson_id in ended:
                return "written" if lesson_id in good and not over else "left_out"
            return "writing" if lesson_id in self._writing else "waiting"

        self._watch(
            Draft(
                plan.title,
                tuple(DraftLesson(x.id, x.title, state(x.id)) for x in plan.lessons),
                {
                    x.id: lesson_view(plan, good[x.id], x, self._sources)
                    for x in journey_view(plan, ready).lessons
                },
            )
        )


# ------------------------------------------------------------------------------- storing
def _yaml(document: Any) -> str:
    return yaml.safe_dump(
        document.model_dump(mode="json", exclude_none=True),
        sort_keys=False,
        allow_unicode=True,
        width=100,
    )


def _stage(root: Path, plan: JourneyPlan, lessons: Mapping[str, JourneyLesson]) -> Path:
    """Write the course under a folder no topic can be named after."""
    staging = root / f".building-{plan.topic}"
    shutil.rmtree(staging, ignore_errors=True)
    folder = staging / plan.topic
    write_text(folder / "plan.yaml", _yaml(plan))
    for lesson_id, lesson in lessons.items():
        write_text(folder / "lessons" / f"{lesson_id}.yaml", _yaml(lesson))
    return staging


class _Swap:
    """Moves a staged course into place, and back again if the job cannot be completed."""

    def __init__(self, staging: Path, target: Path) -> None:
        self._staging, self._target = staging, target
        self._old = staging / ".old"

    def __enter__(self) -> _Swap:
        if self._target.exists():
            self._target.rename(self._old)
        try:
            (self._staging / self._target.name).rename(self._target)
        except BaseException:
            self._put_back()
            raise
        return self

    def _put_back(self) -> None:
        if self._old.exists():
            self._old.rename(self._target)

    def __exit__(self, kind: object, *_: object) -> None:
        if kind is not None:
            shutil.rmtree(self._target, ignore_errors=True)
            self._put_back()
        shutil.rmtree(self._staging, ignore_errors=True)


# ------------------------------------------------------------------------------ building
def _inputs(ready: _Ready, author: Author, settings: Settings) -> str:
    prompts = (JOURNEY_PLAN_V3, JOURNEY_LESSON_V3, JOURNEY_REVIEW_V1, JOURNEY_REVISE_V4)
    identity = [
        JOURNEY_VERSION,
        planning_message(ready.sheet),
        sorted((pid, p.fingerprint) for pid, p in ready.papers.items()),
        author.identity,
        author.reviewer_identity,
        settings.journey_effort,
        MAX_TOKENS,
        [load_prompt(p).sha256 for p in prompts],
    ]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode("utf-8")).hexdigest()


def _reusable(target: Path, inputs: str) -> dict[str, Any] | None:
    try:
        record = json.loads((target / RECORD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or record.get("inputs") != inputs:
        return None
    if record.get("unfinished"):
        return None
    return record if (target / "plan.yaml").is_file() else None


@dataclass(frozen=True)
class PublishedCourse:
    writer: str | None  # the model that wrote it; None for a hand-written course
    unfinished: bool = False


def published_course(settings: Settings, slug: str) -> PublishedCourse | None:
    """The course of a topic that readers see now, from its files alone."""
    if (written_root(settings) / slug / "plan.yaml").is_file():
        return PublishedCourse(None)
    folder = built_root(settings) / slug
    if not (folder / "plan.yaml").is_file():
        return None
    try:
        record = json.loads((folder / RECORD).read_text(encoding="utf-8"))
        return PublishedCourse(str(record["writer"]), bool(record.get("unfinished")))
    except (OSError, ValueError, KeyError, TypeError):
        return PublishedCourse(None)


def _reasons(outcome: Outcome) -> list[str]:
    found = [f"{f.where} ({f.rule}): {f.message}" for f in outcome.faults if f.severity != "minor"]
    return found or [f"{e.call}: {e.kind} ({e.detail})" for e in outcome.events]


async def build_journey(
    topic_text: str,
    session: Session,
    *,
    settings: Settings,
    make_client: ClientFactory,
    embedder: Embedder,
    fresh: bool = False,
    progress: Progress = lambda share, text: None,
    watch: Watch = lambda draft: None,
) -> JourneyReport:
    """Build the topic's course, or keep the one built from the same inputs (module docstring).

    `fresh` writes it again even so, and pays for every request again.
    """
    started = time.monotonic()
    try:
        ready = _read(session, topic_text, settings, embedder)
    finally:
        session.rollback()  # end the read; nothing was written
    if settings.usd_to_inr is None:
        raise LLMConfigError("USD_TO_INR is not set; a course's cost cap needs a rate")
    policy = BudgetPolicy(
        settings.journey_max_requests, settings.journey_max_cost_inr, settings.usd_to_inr
    )
    drafts = built_root(settings) / ".replies"

    def author_for(ledger: Any) -> tuple[Author, RememberedReplies]:
        client = RememberedReplies(make_client(ledger), drafts, fresh=fresh)
        author = Author(
            client,
            model=settings.journey_writer_model,
            reviewer=settings.journey_reviewer_model,
            effort=settings.journey_effort,
        )
        return author, client

    probe, _ = author_for(None)  # sends nothing: names the models and refuses an unpriced one
    for identity in (probe.identity, probe.reviewer_identity):
        worst_case_usd(identity, 1, 1)
    inputs = _inputs(ready, probe, settings)
    target = built_root(settings) / ready.slug
    if not fresh and (record := _reusable(target, inputs)) is not None:
        return JourneyReport(
            slug=ready.slug,
            title=str(record["title"]),
            folder=target,
            reused=True,
            lessons=dict(record["lessons"]),
            reasons=dict(record["reasons"]),
            seconds=time.monotonic() - started,
        )

    jobs = JobRepository(session)
    if jobs.fail_stale(topic_id=ready.topic_id):
        session.commit()
    source = jobs.latest_complete(ready.topic_id)
    carried = {
        name: {"source_job_id": str(source.id), **source.checkpoint[name]}
        for name in _CARRIED
        if source is not None and name in source.checkpoint
    }
    job = jobs.create(ready.topic_id, checkpoint={JOB_KIND_KEY: JOB_KIND_JOURNEY, **carried})
    jobs.start(job)
    jobs.enter_stage(job, JobStage.COURSE, progress=0.0)
    session.commit()
    job_id = job.id
    author, client = author_for(DatabaseLedger(session, job, policy, purposes=PURPOSES))
    report = JourneyReport(ready.slug, ready.sheet.title, target, False, {}, job_id=job_id)

    def step(share: float, text: str, **detail: int) -> None:
        current = jobs.ensure_running(job_id)
        jobs.update_progress(current, max(share, current.progress), detail=detail or None)
        session.commit()
        progress(share, text)

    try:
        await _write_and_publish(
            session, ready, author, report, inputs, step, watch, settings.journey_lessons_at_once
        )
    except (asyncio.CancelledError, Exception) as exc:
        session.rollback()
        # A reaped job already has its outcome; recording another would hide `exc`.
        current = jobs.get(job_id)
        if current is not None and current.status is JobStatus.RUNNING:
            if isinstance(exc, asyncio.CancelledError):
                jobs.cancel(jobs.ensure_running(job_id))
            else:
                jobs.fail(jobs.ensure_running(job_id), type(exc).__name__, str(exc))
            session.commit()
        log.warning("journey_failed", topic=ready.slug, job_id=str(job_id), error=str(exc))
        raise
    finally:
        usage = LLMCallRepository(session).usage_for_job(job_id)
        session.rollback()
        report.requests, report.cost_usd = usage.requests, usage.cost_usd
        report.replies_reused = client.reused
        report.seconds = time.monotonic() - started
    log.info("journey_built", topic=ready.slug, job_id=str(job_id), shown=report.shown)
    return report


async def _write_and_publish(
    session: Session,
    ready: _Ready,
    author: Author,
    report: JourneyReport,
    inputs: str,
    step: Callable[..., None],
    watch: Watch,
    at_once: int,
) -> None:
    step(0.0, "planning the course")
    events: list[Event] = []
    plan = await author.plan(
        ready.slug,
        planning_message(ready.sheet),
        list(ready.sheet.founding),
        events,
        given=ready.sheet,
    )
    report.events += [f"{e.call}: {e.kind} ({e.detail})" for e in events]
    if plan is None:
        raise JourneyFailed("the model did not return a usable plan")
    report.title = plan.title
    world: JourneyWorld = open_world(session, plan, list(ready.papers))
    session.rollback()  # no transaction stays open while a model writes

    finished = 0
    drafting = _Drafting(plan, world, watch)

    def done(lesson_id: str, outcome: Outcome) -> None:
        nonlocal finished
        finished += 1
        drafting.done(lesson_id, outcome)
        report.events += [f"{lesson_id}: {e.call} {e.kind} ({e.detail})" for e in outcome.events]
        total = max(len(plan.lessons), finished)
        share = 0.05 + 0.9 * finished / total
        why = "" if outcome.shown else f" ({'; '.join(_reasons(outcome))[:400]})"
        step(share, f"lesson {lesson_id}: {outcome.state}{why}", lessons=finished, planned=total)
        if finished == 1 and not outcome.shown:  # no course can come of it: spend nothing more
            raise JourneyFailed(f"the first lesson was held back{why}")

    step(0.05, f"plan ready: {len(plan.lessons)} lessons", lessons=0, planned=len(plan.lessons))
    run: JourneyRun = await write_journey(
        plan, world, author, at_once=at_once, started=drafting.started, done=done
    )
    good = {k: o.lesson for k, o in run.outcomes.items() if o.shown and o.lesson is not None}
    shown = publishable(run.plan, good)
    for planned in run.plan.lessons:
        outcome = run.outcomes[planned.id]
        if planned.id in shown:
            report.lessons[planned.id] = "shown"
        else:
            report.lessons[planned.id] = outcome.state
            report.reasons[planned.id] = _reasons(outcome)
    if (problem := _enough(run.plan, shown)) is not None:
        raise JourneyFailed(problem)
    report.unfinished = _unfinished(run.plan, run.outcomes, shown)

    lessons = {k: good[k] for k in shown}
    course = _with_sources(run.plan, lessons)
    staging = _stage(report.folder.parent, course, lessons)
    try:
        served = serve_journey(session, staging, ready.slug)  # as the website reads it
        session.rollback()
        if set(served.lessons) != set(shown):
            missing = ", ".join(sorted(set(shown) - set(served.lessons)))
            raise JourneyFailed(f"the website would hold back: {missing}")
        record = {
            "inputs": inputs,
            "title": report.title,
            "written_on": date.today().isoformat(),
            "writer": author.identity,
            "reviewer": author.reviewer_identity,
            "job_id": str(report.job_id),
            "unfinished": report.unfinished,
            "lessons": report.lessons,
            "reasons": report.reasons,
            "events": report.events,
        }
        text = json.dumps(record, indent=1, ensure_ascii=False) + "\n"
        write_text(staging / ready.slug / RECORD, text)
        assert report.job_id is not None
        jobs = JobRepository(session)
        job = jobs.hold(jobs.ensure_running(report.job_id))
        facts = {"shown": len(shown), "planned": len(run.plan.lessons)}
        jobs.update_progress(job, 1.0, detail=facts, checkpoint={"journey": facts})
        jobs.complete(job, cost_inr=LLMCallRepository(session).usage_for_job(job.id).cost_inr)
        with _Swap(staging, report.folder):
            session.commit()
    finally:
        shutil.rmtree(staging, ignore_errors=True)
