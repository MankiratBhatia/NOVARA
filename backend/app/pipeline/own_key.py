"""One course built with a visitor's own Anthropic key: what they choose, what they are told.

`docs/RELEASE_PLAN_FEBRUARY.md`, section 6. `run_own_key_build` runs `build_topic_course` with
clients made from the visitor's key alone:

- the owner's key is blanked in the settings the build runs with, and recorded replies are off, so
  neither can stand in for the visitor's key;
- the visitor's maximum covers every request of the build (`app.llm.allowance`);
- the key is held by the provider objects only, which are closed at the end. It is never written
  to the database, a file or a log, and is cut out of every error.

A build that fails ends with one `BuildProblem`, told in a fixed sentence; an exception's own text
is never shown. The queue and the thread are `app.worker.course_builds`.

Layering: pipeline.
"""

from __future__ import annotations

import enum
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

import httpx
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.config import Settings
from app.ingestion.arxiv_client import ArxivError
from app.llm.allowance import Allowance, KeyProvider, OwnKeyProvider
from app.llm.providers.anthropic import AnthropicProvider
from app.llm.types import ProviderError, TransportExhausted
from app.ml.embedder import Embedder
from app.pipeline.errors import NoPapersFound
from app.pipeline.extract import client_factory
from app.pipeline.journey_build import (
    Draft,
    JourneyFailed,
    JourneyNotReady,
    PublishedCourse,
)
from app.pipeline.landscape import InsufficientCoverage
from app.pipeline.rank import RankError
from app.pipeline.topic_course import (
    COURSE,
    FOUNDING,
    FULL_TEXT,
    Network,
    TopicCourseReport,
    build_topic_course,
)
from app.sources.http import SourceError
from app.storage.repositories import ActiveJobExists

# An Anthropic key that may write text. An Admin key manages an organisation and is refused.
_KEY = re.compile(r"sk-ant-(?!admin)[A-Za-z0-9_-]{16,300}")
MAX_USD = 10.0
MINUTES = (15, 30)  # a new topic, from its name to ten lessons


@dataclass(frozen=True)
class WriterModel:
    """A model that a visitor may choose, weakest first in `MODELS`. The estimate is for a new
    topic with ten lessons: the measured cost of a map, a plan and two lessons, scaled up
    (`docs/TEACHING_METHOD_V2.md`, section 11). `min_usd` lets at least the plan and the first
    lesson be written."""

    id: str
    name: str
    note: str
    low_usd: float
    high_usd: float
    default_usd: float
    min_usd: float


MODELS = (
    WriterModel(
        id="claude-haiku-5-5",
        name="Claude Haiku 5.5",
        note="Cheapest. In our own test its lessons were too weak to teach a beginner well.",
        low_usd=0.15,
        high_usd=0.50,
        default_usd=0.75,
        min_usd=0.25,
    ),
    WriterModel(
        id="claude-sonnet-5-6",
        name="Claude Sonnet 5.6",
        note="Recommended. In our own test its lessons were good enough to learn from.",
        low_usd=2.00,
        high_usd=3.00,
        default_usd=4.00,
        min_usd=1.50,
    ),
)


def usable_key(key: str) -> bool:
    """Whether the text has the form of a key that can write text. Only this form is ever sent."""
    return _KEY.fullmatch(key) is not None


def writer_model(model_id: str) -> WriterModel | None:
    return next((m for m in MODELS if m.id == model_id), None)


def may_build(published: PublishedCourse | None, model: WriterModel, start_over: bool) -> bool:
    """Whether a visitor may build the course of a topic. What readers already have is replaced
    only by a stronger model's course, or by the same course with its missing lessons."""
    if published is None:
        return True
    order = [m.id for m in MODELS]
    if published.writer not in order:  # hand-written, or by a model no visitor can choose
        return False
    gain = order.index(model.id) - order.index(published.writer)
    return gain > 0 or (gain == 0 and published.unfinished and not start_over)


# ------------------------------------------------------------------------------ problems
class BuildProblem(enum.StrEnum):
    """Why a visitor's build ended without a course."""

    KEY_REJECTED = "KEY_REJECTED"
    MODEL_NOT_ALLOWED = "MODEL_NOT_ALLOWED"
    ACCOUNT_LIMIT = "ACCOUNT_LIMIT"
    PROVIDER_UNREACHABLE = "PROVIDER_UNREACHABLE"
    MAXIMUM_REACHED = "MAXIMUM_REACHED"
    TOO_FEW_PAPERS = "TOO_FEW_PAPERS"
    SOURCES_UNREACHABLE = "SOURCES_UNREACHABLE"
    NOT_GOOD_ENOUGH = "NOT_GOOD_ENOUGH"
    TOPIC_IN_USE = "TOPIC_IN_USE"
    BUILD_FAILED = "BUILD_FAILED"


_CONTINUES = "Start again with the same topic: what was already written is kept and not paid twice."

# Title and fixed sentence of each problem.
PROBLEMS: dict[BuildProblem, tuple[str, str]] = {
    BuildProblem.KEY_REJECTED: (
        "Anthropic did not accept the key",
        "Check that you copied the whole key, that it is still active, and that it belongs to "
        "one workspace.",
    ),
    BuildProblem.MODEL_NOT_ALLOWED: (
        "The key cannot use this model",
        "Your Anthropic account or the key's workspace does not allow the model you chose.",
    ),
    BuildProblem.ACCOUNT_LIMIT: (
        "Anthropic stopped the build",
        "Your Anthropic account has no credit left or has reached a spending limit set there. "
        + _CONTINUES,
    ),
    BuildProblem.PROVIDER_UNREACHABLE: (
        "Anthropic could not be reached",
        "Anthropic did not answer, even after several tries. " + _CONTINUES,
    ),
    BuildProblem.MAXIMUM_REACHED: (
        "Your maximum was reached",
        "The build stopped before a request that could have gone over your maximum, and too few "
        "lessons were finished for a course. Start again with the same topic and a new maximum: "
        "what was already written is kept and not paid twice.",
    ),
    BuildProblem.TOO_FEW_PAPERS: (
        "Not enough papers",
        "arXiv has too few readable papers on this topic for a course. Try a wider topic or "
        "another wording.",
    ),
    BuildProblem.SOURCES_UNREACHABLE: (
        "The papers could not be fetched",
        "arXiv or OpenAlex did not answer. " + _CONTINUES,
    ),
    BuildProblem.NOT_GOOD_ENOUGH: (
        "The lessons were not good enough",
        "Too many lessons failed the program's checks, so no course was published. You can have "
        "it written again from the start, which costs the full amount again.",
    ),
    BuildProblem.TOPIC_IN_USE: (
        "The topic is in use",
        "Something else is being built for this topic. Try again when it has finished.",
    ),
    BuildProblem.BUILD_FAILED: (
        "The build failed",
        "Something went wrong on our side. " + _CONTINUES,
    ),
}


def provider_problem(error: ProviderError) -> BuildProblem:
    """What a rejection says about the key or the account. The provider's text is not read: only
    the status is documented (https://platform.claude.com/docs/en/api/errors)."""
    status = error.http_status
    if status == 401:
        return BuildProblem.KEY_REJECTED
    if status in (403, 404):
        return BuildProblem.MODEL_NOT_ALLOWED
    if status in (400, 402, 429):  # 400 also means a spending limit set on the account
        return BuildProblem.ACCOUNT_LIMIT
    return BuildProblem.PROVIDER_UNREACHABLE


def check_problem(error: Exception) -> BuildProblem:
    """The same for the free question that comes first, which spends nothing: there, 400 means a
    key that belongs to no single workspace."""
    if not isinstance(error, ProviderError):
        return BuildProblem.BUILD_FAILED
    if error.http_status == 400:
        return BuildProblem.KEY_REJECTED
    if error.http_status == 429:
        return BuildProblem.PROVIDER_UNREACHABLE
    return provider_problem(error)


def _build_problem(
    error: Exception, allowance: Allowance, *providers: OwnKeyProvider
) -> BuildProblem:
    for provider in providers:
        if provider.trouble is not None:
            return provider_problem(provider.trouble)
    if isinstance(error, ActiveJobExists):
        return BuildProblem.TOPIC_IN_USE
    if allowance.refused:
        return BuildProblem.MAXIMUM_REACHED
    silent = any(p.silent for p in providers)  # the author reports it as a failed lesson
    if isinstance(error, TransportExhausted) or (isinstance(error, JourneyFailed) and silent):
        return BuildProblem.PROVIDER_UNREACHABLE
    if isinstance(error, JourneyNotReady | NoPapersFound | InsufficientCoverage | RankError):
        return BuildProblem.TOO_FEW_PAPERS
    if isinstance(error, ArxivError | SourceError | httpx.HTTPError):
        return BuildProblem.SOURCES_UNREACHABLE
    if isinstance(error, JourneyFailed):
        return BuildProblem.NOT_GOOD_ENOUGH
    return BuildProblem.BUILD_FAILED


class OwnKeyBuildFailed(Exception):
    def __init__(self, problem: BuildProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


# ----------------------------------------------------------------------------- one build
Step = Literal["map", "founding", "full_text", "plan", "lessons"]


@dataclass(frozen=True)
class Order:
    """What a visitor asked for. `key` prints as asterisks."""

    topic: str
    slug: str
    model: WriterModel
    max_usd: float
    key: SecretStr
    start_over: bool = False


@dataclass(frozen=True)
class Progress:
    step: Step
    share: float  # of the whole build, from 0 to 1
    spent_usd: float
    draft: Draft | None


ProviderFactory = Callable[[str, float], KeyProvider]  # the key, the seconds to wait for a reply


def anthropic_provider(key: str, timeout_seconds: float) -> KeyProvider:
    return AnthropicProvider(api_key=key, timeout_seconds=timeout_seconds)


async def check_key(order: Order, make_provider: ProviderFactory) -> None:
    """Ask Anthropic, for free, whether the key may use the model."""
    key = order.key.get_secret_value()
    provider = OwnKeyProvider(make_provider(key, 30.0), key, Allowance(order.max_usd))
    try:
        await provider.check(order.model.id)
    except Exception as error:
        raise OwnKeyBuildFailed(check_problem(error)) from None
    finally:
        await provider.aclose()


def _step(share: float, draft: Draft | None) -> Step:
    if draft is not None:
        return "lessons"
    if share >= COURSE:
        return "plan"
    if share >= FULL_TEXT:
        return "full_text"
    return "founding" if share >= FOUNDING else "map"


def _settings_for(order: Order, settings: Settings) -> Settings:
    """The settings of this build only: no key of the owner's, no recorded reply."""
    assert settings.usd_to_inr is not None  # `CourseBuilds` takes no order without a rate
    return settings.model_copy(
        update={
            "anthropic_api_key": SecretStr(""),
            "use_llm_fixtures": False,
            "journey_writer_model": order.model.id,
            "journey_lessons_at_once": settings.own_key_lessons_at_once,
            # The allowance is the limit. A job's own budget counts every request under way at
            # its worst case and refuses instead of waiting, so it must leave room for that.
            "journey_max_cost_inr": 3 * order.max_usd * settings.usd_to_inr,
        }
    )


async def run_own_key_build(
    order: Order,
    session: Session,
    *,
    settings: Settings,
    embedder: Embedder,
    make_provider: ProviderFactory = anthropic_provider,
    network: Network | None = None,
    now: datetime | None = None,
    watch: Callable[[Progress], None] = lambda progress: None,
) -> TopicCourseReport:
    """The finished build. Raises `OwnKeyBuildFailed`; what came before the
    failure is kept, as in every build of a course."""
    own = _settings_for(order, settings)
    key = order.key.get_secret_value()
    allowance = Allowance(order.max_usd)
    readers = OwnKeyProvider(make_provider(key, own.llm_request_timeout_seconds), key, allowance)
    writer = OwnKeyProvider(make_provider(key, own.journey_timeout_seconds), key, allowance)
    share, draft = 0.0, None

    def tell() -> None:
        watch(Progress(_step(share, draft), share, allowance.spent_usd, draft))

    def progressed(done: float, _: str) -> None:  # the text is for a terminal, never served
        nonlocal share
        share = max(share, done)
        tell()

    def drafted(course: Draft) -> None:
        nonlocal draft
        draft = course
        tell()

    try:
        report = await build_topic_course(
            order.topic,
            session,
            settings=own,
            make_map_client=client_factory(readers, own),
            make_course_client=client_factory(writer, own),
            embedder=embedder,
            network=network,
            fresh=order.start_over,
            now=now,
            progress=progressed,
            watch=drafted,
        )
    except Exception as error:
        raise OwnKeyBuildFailed(_build_problem(error, allowance, readers, writer)) from error
    finally:
        tell()  # what it cost, however it ended
        await readers.aclose()
        await writer.aclose()
    return report
