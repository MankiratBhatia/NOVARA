"""A new topic, from its name to a course on the site (February release, step N3).

The steps that `make ingest` ... `make fulltext` run one by one, then the course
(`app.pipeline.journey_build`):

| Step | Network | Model |
|---|---|---|
| map: search, rank, extract, graph, landscape; skipped when the topic has a map | arXiv | yes |
| founding papers: who the map's papers cite | OpenAlex, arXiv | no |
| full text of at most `JOURNEY_MAX_PAPERS` papers, the founding ones first | arXiv | no |
| course: plan, write, review, correct, publish | no | yes |

Each step keeps what it stored, so a run that stops is continued by running it again: stored
insights, documents and accepted replies are never fetched or paid for twice. The caller chooses
both model clients, and with them the spending limits: nothing here reads a key.

Layering: pipeline.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

import structlog
from sqlalchemy.orm import Session

from app.config import Settings
from app.core.topic import expand_topic
from app.ingestion.arxiv_client import ArxivClient
from app.ml.embedder import Embedder
from app.pipeline.extract import ClientFactory, extract_topic
from app.pipeline.foundations import build_foundations, map_paper_ids
from app.pipeline.fulltext import build_fulltext
from app.pipeline.graph import build_topic_graph
from app.pipeline.ingest import ingest_topic
from app.pipeline.journey_build import JourneyReport, Watch, build_journey, founding_papers
from app.pipeline.landscape import build_landscape
from app.sources.arxiv_html import ArxivHtmlClient
from app.sources.oaipmh import OaiPmhClient
from app.sources.openalex import OpenAlexClient
from app.storage.models import LandscapeStatus
from app.storage.repositories import LandscapeRepository, TopicRepository

log = structlog.get_logger(__name__)

# The share of the whole build that is done when a step begins.
MAP, FOUNDING, FULL_TEXT, COURSE = 0.0, 0.25, 0.3, 0.4

Progress = Callable[[float, str], None]


@dataclass(frozen=True)
class Network:
    """The clients of the free sources; None builds each from the settings."""

    arxiv: Callable[[], ArxivClient] | None = None
    openalex: OpenAlexClient | None = None
    html: ArxivHtmlClient | None = None
    licences: OaiPmhClient | None = None


@dataclass(frozen=True)
class TopicCourseReport:
    slug: str
    map_reused: bool
    founding: list[str]  # titles, in the order the course uses them
    full_texts: int
    course: JourneyReport


def has_map(session: Session, topic_text: str) -> bool:
    topic = TopicRepository(session).get_by_slug(expand_topic(topic_text).slug)
    if topic is None:
        return False
    current = LandscapeRepository(session).current_for_topic(topic.id)
    return current is not None and current.status is LandscapeStatus.COMPLETE


async def _build_map(
    topic_text: str,
    session: Session,
    settings: Settings,
    make_client: ClientFactory,
    embedder: Embedder,
    network: Network,
    progress: Progress,
    now: datetime | None,
) -> None:
    progress(MAP, "searching arXiv")
    arxiv = network.arxiv() if network.arxiv else ArxivClient.from_settings(settings)
    try:
        await ingest_topic(topic_text, session, client=arxiv)
    finally:
        await arxiv.aclose()
    progress(0.05, "reading the selected papers")
    await extract_topic(
        topic_text, session, settings=settings, make_client=make_client, embedder=embedder, now=now
    )
    progress(0.2, "building the map")
    build_topic_graph(topic_text, session, settings=settings, embedder=embedder)
    await build_landscape(
        topic_text, session, settings=settings, make_client=make_client, embedder=embedder
    )


async def _read_papers(
    topic_text: str,
    session: Session,
    settings: Settings,
    embedder: Embedder,
    network: Network,
) -> int:
    """Store full text until enough papers have one: many older papers have no HTML version."""
    topic = TopicRepository(session).get_by_slug(expand_topic(topic_text).slug)
    assert topic is not None  # it has a map
    founding = [c.paper_id for c in founding_papers(session, topic_text, embedder)]
    waiting = list(dict.fromkeys([*founding, *map_paper_ids(session, topic)]))
    session.rollback()
    held = 0
    while waiting and held < settings.journey_max_papers:
        batch = waiting[: settings.journey_max_papers - held]
        waiting = waiting[len(batch) :]
        report = await build_fulltext(
            topic_text,
            session,
            settings=settings,
            html_client=network.html,
            licence_client=network.licences,
            embedder=embedder,
            paper_ids=batch,
        )
        held += sum(report.count(s) for s in ("stored", "skipped", "duplicate"))
        if report.refused_hosts:  # arXiv asked us to stop: go on with what there is
            log.warning("full_text_stopped", topic=topic.slug, held=held)
            break
    return held


async def build_topic_course(
    topic_text: str,
    session: Session,
    *,
    settings: Settings,
    make_map_client: ClientFactory,
    make_course_client: ClientFactory,
    embedder: Embedder,
    network: Network | None = None,
    fresh: bool = False,
    now: datetime | None = None,
    progress: Progress = lambda share, text: None,
    watch: Watch = lambda draft: None,
) -> TopicCourseReport:
    """Run every step (module docstring). `progress` gets the share done, from 0 to 1, and what
    is happening, and `watch` the course as its lessons are written. A step's own error is raised
    as it is, with what came before it kept. `now` is the ranking clock of a new map (a replay of
    a recorded run passes that run's)."""
    network = network or Network()
    stored = has_map(session, topic_text)
    session.rollback()
    if not stored:
        await _build_map(
            topic_text, session, settings, make_map_client, embedder, network, progress, now
        )
    progress(FOUNDING, "the map is stored" if stored else "the map is ready")
    progress(FOUNDING, "finding the founding papers")
    arxiv = network.arxiv() if network.arxiv else None
    try:
        await build_foundations(
            topic_text, session, settings=settings, openalex=network.openalex, arxiv=arxiv
        )
    finally:
        if arxiv is not None:
            await arxiv.aclose()
    progress(FULL_TEXT, "reading the papers' full text")
    held = await _read_papers(topic_text, session, settings, embedder, network)
    progress(COURSE, f"{held} papers have full text")
    course = await build_journey(
        topic_text,
        session,
        settings=settings,
        make_client=make_course_client,
        embedder=embedder,
        fresh=fresh,
        progress=lambda share, text: progress(COURSE + (1 - COURSE) * share, text),
        watch=watch,
    )
    founding = [c.title for c in founding_papers(session, topic_text, embedder)]
    session.rollback()
    progress(1.0, "the course is ready")
    return TopicCourseReport(course.slug, stored, founding, held, course)
