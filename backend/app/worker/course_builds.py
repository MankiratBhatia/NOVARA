"""Visitors' course builds, one at a time, on a thread of their own (`OWN_KEY_BUILDS`).

`docs/RELEASE_PLAN_FEBRUARY.md`, section 6; one build is `app.pipeline.own_key`. `CourseBuilds`
is what the API talks to:

- `submit` takes an order, checks its key with the provider (free) and gives it a place in the
  queue. One build runs at a time, because they share the database and the polite pace towards
  arXiv; `OWN_KEY_MAX_WAITING` more may wait;
- `get` tells how a build is going, and `draft_lesson` gives a lesson that is ready before the
  course is published;
- `cancel` stops a build for whoever holds its cancel token.

Everything about a build is in memory only, its key above all: the key is dropped the moment the
build ends, and a restart forgets every build. What a stopped build had stored or paid for stays,
as with any build of a course, and starting again goes on from there.

One event loop lives as long as the process: the pace towards arXiv is kept by a lock of that
loop. Rank and graph steps block it, never the API's.

Layering: worker.
"""

from __future__ import annotations

import asyncio
import contextlib
import hmac
import itertools
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

import structlog
from sqlalchemy.orm import Session

from app.config import Settings
from app.learn.journey.view import JourneyLessonDTO
from app.ml.embedder import Embedder, get_embedder
from app.pipeline.own_key import (
    BuildProblem,
    Order,
    OwnKeyBuildFailed,
    Progress,
    ProviderFactory,
    anthropic_provider,
    check_key,
    run_own_key_build,
)
from app.pipeline.topic_course import Network

log = structlog.get_logger(__name__)

KEPT = 100  # builds remembered; the oldest finished one is forgotten first

State = Literal["checking_key", "waiting", "running", "complete", "failed", "cancelled"]
ACTIVE: frozenset[State] = frozenset({"checking_key", "waiting", "running"})


class QueueFull(Exception):
    """As many builds are waiting as may wait."""


class TopicInUse(Exception):
    """A build of this topic is already under way here."""


@dataclass(frozen=True)
class Build:
    """How a build is going. Without the key and the cancel token."""

    id: UUID
    topic: str
    slug: str
    model: str
    max_usd: float
    state: State
    created_at: datetime
    ahead: int = 0  # builds before it, while it waits
    progress: Progress | None = None
    unfinished: bool = False  # published, with lessons missing that can still be written
    problem: BuildProblem | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class _Ticket:
    build: Build
    order: Order | None = field(repr=False)  # None once the build has ended: the key is gone
    token: str = field(repr=False)
    place: int
    task: asyncio.Task[None] | None = None


class CourseBuilds:
    def __init__(
        self,
        settings: Settings,
        sessions: Callable[[], Session],
        *,
        make_provider: ProviderFactory = anthropic_provider,
        embedder: Callable[[], Embedder] = get_embedder,
        network: Network | None = None,
        clock: Callable[[], datetime | None] = lambda: None,
    ) -> None:
        """The last four are for tests and rehearsals; `clock` is the ranking clock of a map."""
        self._settings = settings
        self._sessions = sessions
        self._make_provider = make_provider
        self._embedder = embedder
        self._network = network
        self._clock = clock
        self._tickets: dict[UUID, _Ticket] = {}
        self._places = itertools.count()
        self._lock = threading.Lock()  # over `_tickets` and what is in them
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._main, name="course-builds", daemon=True)

    # ------------------------------------------------------------------- from any thread
    def start(self) -> None:
        self._thread.start()

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def stop(self, timeout: float = 30.0) -> None:
        """Stop every build and the thread. A step that blocks is not waited for longer than
        `timeout`; the thread cannot hold the process open."""
        with contextlib.suppress(RuntimeError):  # the loop is closed already
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout)
        if self._thread.is_alive():
            log.warning("course_builds_still_running", timeout=timeout)

    def submit(self, order: Order) -> tuple[Build, str]:
        """The new build and its cancel token. Raises `TopicInUse` or `QueueFull`."""
        with self._lock:
            active = [t for t in self._tickets.values() if t.build.state in ACTIVE]
            if any(t.build.slug == order.slug for t in active):
                raise TopicInUse(order.slug)
            if len(active) > self._settings.own_key_max_waiting:  # one of them has its turn
                raise QueueFull
            build = Build(
                id=uuid4(),
                topic=order.topic,
                slug=order.slug,
                model=order.model.id,
                max_usd=order.max_usd,
                state="checking_key",
                created_at=datetime.now(UTC),
            )
            ticket = _Ticket(build, order, secrets.token_urlsafe(24), next(self._places))
            self._tickets[build.id] = ticket
            self._forget_oldest()
        self._loop.call_soon_threadsafe(self._begin, ticket)
        return build, ticket.token

    def get(self, build_id: UUID) -> Build | None:
        with self._lock:
            ticket = self._tickets.get(build_id)
            if ticket is None:
                return None
            if ticket.build.state != "waiting":
                return ticket.build
            before = [
                t
                for t in self._tickets.values()
                if t.build.state == "running"
                or (t.build.state == "waiting" and t.place < ticket.place)
            ]
            return replace(ticket.build, ahead=len(before))

    def waiting(self) -> int:
        """How many builds a new one would wait for."""
        with self._lock:
            return sum(t.build.state in ACTIVE for t in self._tickets.values())

    def draft_lesson(self, build_id: UUID, lesson_id: str) -> JourneyLessonDTO | None:
        build = self.get(build_id)
        if build is None or build.progress is None or build.progress.draft is None:
            return None
        return build.progress.draft.readable.get(lesson_id)

    def may_cancel(self, build_id: UUID, token: str | None) -> bool:
        with self._lock:
            ticket = self._tickets.get(build_id)
        return (
            ticket is not None
            and token is not None
            and hmac.compare_digest(ticket.token.encode(), token.encode())
        )

    def cancel(self, build_id: UUID) -> bool:
        """Ask the build to stop; it does at its next pause. False when it has ended already."""
        with self._lock:
            ticket = self._tickets.get(build_id)
            if ticket is None or ticket.build.state not in ACTIVE:
                return False
        self._loop.call_soon_threadsafe(self._stop_task, ticket)
        return True

    # -------------------------------------------------------------------- on the thread
    def _main(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._turn = asyncio.Lock()  # first come, first served
        try:
            self._loop.run_forever()
        finally:
            tasks = asyncio.all_tasks(self._loop)
            for task in tasks:
                task.cancel()
            self._loop.run_until_complete(asyncio.gather(*tasks, return_exceptions=True))
            self._loop.run_until_complete(self._loop.shutdown_asyncgens())
            self._loop.close()

    def _begin(self, ticket: _Ticket) -> None:
        ticket.task = self._loop.create_task(self._serve(ticket))
        # A task that is cancelled before its first step never runs, not even its `finally`.
        ticket.task.add_done_callback(lambda _: self._end(ticket, state="cancelled"))

    def _end(self, ticket: _Ticket, **ended: Any) -> None:
        if ticket.order is not None:
            ticket.order = None  # the key goes with it
            self._set(ticket, finished_at=datetime.now(UTC), **ended)

    def _stop_task(self, ticket: _Ticket) -> None:
        if ticket.task is not None:
            ticket.task.cancel()

    def _set(self, ticket: _Ticket, **changes: Any) -> None:
        with self._lock:
            ticket.build = replace(ticket.build, **changes)

    def _forget_oldest(self) -> None:
        ended = [k for k, t in self._tickets.items() if t.build.state not in ACTIVE]
        for build_id in ended[: max(0, len(self._tickets) - KEPT)]:
            del self._tickets[build_id]

    async def _serve(self, ticket: _Ticket) -> None:
        ended: dict[str, Any] = {"state": "failed", "problem": BuildProblem.BUILD_FAILED}
        build_id = str(ticket.build.id)
        try:
            order = ticket.order
            assert order is not None
            await check_key(order, self._make_provider)
            self._set(ticket, state="waiting")
            async with self._turn:
                self._set(ticket, state="running", started_at=datetime.now(UTC))
                log.info("own_key_build_started", build_id=build_id, topic=order.slug)
                ended = await self._run(ticket, order)
        except OwnKeyBuildFailed as failure:
            ended = {"state": "failed", "problem": failure.problem}
            cause = failure.__cause__
            log.warning(
                "own_key_build_failed",
                build_id=build_id,
                problem=failure.problem.value,
                error_type=None if cause is None else type(cause).__name__,
                exc_info=cause if failure.problem is BuildProblem.BUILD_FAILED else None,
            )
        except asyncio.CancelledError:
            ended = {"state": "cancelled"}
            log.info("own_key_build_cancelled", build_id=build_id)
        except Exception as error:
            log.error("own_key_build_error", build_id=build_id, exc_info=error)
        finally:
            self._end(ticket, **ended)

    async def _run(self, ticket: _Ticket, order: Order) -> dict[str, Any]:
        with self._sessions() as session:
            report = await run_own_key_build(
                order,
                session,
                settings=self._settings,
                embedder=self._embedder(),
                make_provider=self._make_provider,
                network=self._network,
                now=self._clock(),
                watch=lambda progress: self._set(ticket, progress=progress),
            )
        log.info("own_key_build_ready", build_id=str(ticket.build.id), topic=order.slug)
        return {"state": "complete", "unfinished": report.course.unfinished}
