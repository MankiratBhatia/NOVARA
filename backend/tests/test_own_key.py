"""A course built with a visitor's own key: what is spent, what is told, and that the key stays
nowhere.

The world is `test_journey_build`'s: a topic with a map on a migrated temporary database. The model
is the rehearsal's stand-in, under the real models' names so that every request has a price. No
network, no real model, no real key, never `data/app.db`.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from scripts.topic_course import StandIn
from sqlalchemy.orm import Session

from app.config import Settings
from app.ingestion.arxiv_client import ArxivError
from app.llm.allowance import HIDDEN, Allowance, OwnKeyProvider
from app.llm.pricing import worst_case_usd
from app.llm.providers.anthropic import AnthropicProvider
from app.llm.types import BudgetExhausted, LLMRequest, ProviderError, ProviderReply, TokenUsage
from app.logging_conf import configure_logging
from app.main import create_app
from app.pipeline import own_key, topic_course
from app.pipeline.journey_build import PublishedCourse, published_course
from app.pipeline.own_key import MODELS, PROBLEMS, BuildProblem, may_build, usable_key
from app.storage.models import JobStatus
from app.worker.course_builds import ACTIVE, CourseBuilds
from tests.test_journey_build import SLUG, TOPIC, jobs
from tests.test_journey_build import settings as settings  # noqa: F401  (fixtures)
from tests.test_journey_build import world as world  # noqa: F401
from tests.test_sources_pipeline import embedder

HAIKU, SONNET = MODELS
VISITOR_KEY = "sk-ant-api03-" + "v" * 40
OWNER_KEY = "sk-ant-api03-" + "o" * 40


def rejected(status: int, *, retryable: bool = False, text: str = "no") -> ProviderError:
    kind = "server_error" if retryable else "client_error"
    return ProviderError(kind, text, retryable=retryable, http_status=status)


class Anthropic(StandIn):
    """The provider's side: which keys called, and what it answers. One for every client made."""

    name = "anthropic"

    def __init__(self) -> None:
        super().__init__()
        self.keys: list[str] = []
        self.closed = 0
        self.at_once = 0
        self.most_at_once = 0
        self.on_check: Callable[[], None] = lambda: None
        self.on_send: Callable[[LLMRequest], None] = lambda request: None
        self.held: set[str] = set()  # lessons whose text does not arrive while they are here
        self.usage = TokenUsage(1000, 1000)

    def client(self, key: str, timeout_seconds: float) -> Anthropic:
        self.keys.append(key)
        return self

    def ledger_model(self, model: str) -> str:
        return model

    async def check(self, model: str) -> None:
        self.on_check()

    async def aclose(self) -> None:
        self.closed += 1

    async def send(self, request: LLMRequest) -> ProviderReply:
        self.on_send(request)
        self.at_once += 1
        self.most_at_once = max(self.most_at_once, self.at_once)
        try:
            await asyncio.sleep(0.005)
            while any(str(request.fixture_key).endswith(x) for x in self.held):
                await asyncio.sleep(0.005)
            reply = await super().send(request)
        finally:
            self.at_once -= 1
        return ProviderReply(reply.text, reply.stop_reason, self.usage)


# ------------------------------------------------------------------------- the allowance
def ask(size: int = 100, max_tokens: int = 1000) -> LLMRequest:
    return LLMRequest("journey_lesson", "v", SONNET.id, "", "x" * size, {}, max_tokens, "low")


class Scripted:
    """Answers with what the test gives it, each when the test lets it."""

    name = "anthropic"

    def __init__(self, *answers: TokenUsage | Exception) -> None:
        self.answers = list(answers)
        self.gate = asyncio.Event()
        self.sent = 0

    def ledger_model(self, model: str) -> str:
        return model

    async def check(self, model: str) -> None:
        raise rejected(401, text=f"bad key {VISITOR_KEY}")

    async def aclose(self) -> None: ...

    async def send(self, request: LLMRequest) -> ProviderReply:
        self.sent += 1
        answer = self.answers.pop(0)
        await self.gate.wait()
        if isinstance(answer, Exception):
            raise answer
        return ProviderReply("{}", "end_turn", answer)


WORST = worst_case_usd(SONNET.id, ask().size_bytes(), 1000)
CHEAP = TokenUsage(10, 10)  # $0.00012


async def test_a_request_waits_while_the_maximum_may_still_allow_it() -> None:
    allowance = Allowance(WORST * 1.5)
    inner = Scripted(CHEAP, CHEAP)
    provider = OwnKeyProvider(inner, VISITOR_KEY, allowance)
    both = [asyncio.create_task(provider.send(ask())) for _ in range(2)]
    await asyncio.sleep(0.01)
    assert inner.sent == 1  # the second could pass the maximum if the first cost its worst
    inner.gate.set()
    await asyncio.gather(*both)
    assert allowance.spent_usd == pytest.approx(0.00024) and not allowance.refused


async def test_the_maximum_is_never_passed() -> None:
    allowance = Allowance(WORST * 1.5)
    inner = Scripted(rejected(529, retryable=True), CHEAP)
    inner.gate.set()
    provider = OwnKeyProvider(inner, VISITOR_KEY, allowance)
    with pytest.raises(ProviderError):
        await provider.send(ask())
    assert allowance.spent_usd == pytest.approx(WORST)  # no answer: it may have cost that much
    with pytest.raises(BudgetExhausted):
        await provider.send(ask())
    assert inner.sent == 1 and allowance.refused and provider.silent


async def test_a_rejected_request_costs_nothing_and_a_cancelled_one_may() -> None:
    allowance = Allowance(1.0)
    inner = Scripted(rejected(402), CHEAP)
    inner.gate.set()
    provider = OwnKeyProvider(inner, VISITOR_KEY, allowance)
    with pytest.raises(ProviderError):
        await provider.send(ask())
    assert allowance.spent_usd == 0 and provider.trouble is not None
    inner.gate.clear()
    task = asyncio.create_task(provider.send(ask()))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert allowance.spent_usd == pytest.approx(WORST)


async def test_the_key_is_cut_out_of_every_error() -> None:
    inner = Scripted(
        rejected(400, text=f"key {VISITOR_KEY} is odd"), ValueError(f"header {VISITOR_KEY!r}")
    )
    inner.gate.set()
    provider = OwnKeyProvider(inner, VISITOR_KEY, Allowance(1.0))
    for attempt in (provider.send(ask()), provider.send(ask()), provider.check(SONNET.id)):
        with pytest.raises(Exception, match="removed") as caught:
            await attempt
        assert HIDDEN in str(caught.value) and VISITOR_KEY not in str(caught.value)
        assert caught.value.__cause__ is None and caught.value.__suppress_context__


async def test_the_key_is_checked_without_asking_for_text() -> None:
    seen: list[httpx2.Request] = []

    def answer(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        if len(seen) > 1:
            error = {"type": "authentication_error", "message": "invalid x-api-key"}
            return httpx2.Response(401, json={"type": "error", "error": error})
        body = {"id": SONNET.id, "type": "model", "display_name": "x"}
        return httpx2.Response(200, json={**body, "created_at": "2026-10-01T00:00:00Z"})

    http = httpx2.AsyncClient(transport=httpx2.MockTransport(answer))
    provider = AnthropicProvider(api_key=VISITOR_KEY, timeout_seconds=5, http_client=http)
    await provider.check(SONNET.id)
    assert (seen[0].method, seen[0].url.path) == ("GET", f"/v1/models/{SONNET.id}")
    with pytest.raises(ProviderError) as refused:
        await provider.check(SONNET.id)
    assert own_key.check_problem(refused.value) is BuildProblem.KEY_REJECTED


# ----------------------------------------------------------------------------- the site
@pytest.fixture
def model() -> Anthropic:
    return Anthropic()


@pytest.fixture
def site(
    world: Session,  # noqa: F811
    settings: Settings,  # noqa: F811
    model: Anthropic,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    """The website with builds switched on. The free steps between map and course are left out:
    `scripts/own_key_rehearsal.py` runs them all on recorded data."""

    async def nothing(*_: Any, **__: Any) -> Any:
        return SimpleNamespace(count=lambda status: 0, refused_hosts=[])

    monkeypatch.setattr(topic_course, "build_foundations", nothing)
    monkeypatch.setattr(topic_course, "build_fulltext", nothing)
    mine = settings.model_copy(
        update={"own_key_builds": True, "anthropic_api_key": SecretStr(OWNER_KEY)}
    )
    with TestClient(site_app(mine, model), base_url="https://novara.test") as client:
        yield client


def site_app(settings: Settings, model: Anthropic) -> Any:  # noqa: F811
    app = create_app(settings)
    app.state.course_builds = CourseBuilds(
        settings, app.state.sessions, make_provider=model.client, embedder=embedder
    )
    return app


def order(**changes: Any) -> dict[str, Any]:
    body = {"topic": TOPIC, "api_key": VISITOR_KEY, "model": SONNET.id, "max_usd": 4.0}
    return {**body, "public_ok": True, **changes}


def request(site: TestClient, **changes: Any) -> dict[str, Any]:
    response = site.post("/api/course-builds", json=order(**changes))
    assert response.status_code == 202, response.text
    accepted: dict[str, Any] = response.json()
    assert response.headers["location"] == accepted["status_url"]
    return accepted


def until(
    site: TestClient, build: dict[str, Any], when: Callable[[dict[str, Any]], bool]
) -> dict[str, Any]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status: dict[str, Any] = site.get(build["status_url"]).json()
        if when(status):
            return status
        time.sleep(0.01)
    raise AssertionError(f"still {status}")


def ended(status: dict[str, Any]) -> bool:
    return status["state"] not in ACTIVE


def refused(response: Any, status: int, code: str) -> None:
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert "sk-ant-api" not in response.text


def test_a_visitor_builds_a_course(
    site: TestClient,
    model: Anthropic,
    world: Session,  # noqa: F811
) -> None:
    status = until(site, request(site), ended)
    assert status["state"] == "complete" and not status["unfinished"], status
    assert status["progress"] == 1.0 and [x["state"] for x in status["lessons"]] == ["ready"] * 4
    # Ten requests of 1000 tokens in and out: four of them the reviewer's, at Haiku's price.
    assert status["spent_usd"] == pytest.approx(6 * 0.012 + 4 * 0.0006)
    assert [x["slug"] for x in site.get("/api/journeys").json()] == [SLUG]
    assert {r.model for r in model.sent if r.purpose != "journey_review"} == {SONNET.id}
    assert set(model.keys) == {VISITOR_KEY}, "the owner's key is never used"
    assert model.closed == len(model.keys)
    assert jobs(world)[-1].status is JobStatus.COMPLETE


def test_the_key_is_written_nowhere(
    site: TestClient,
    model: Anthropic,
    world: Session,  # noqa: F811
    settings: Settings,  # noqa: F811
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    configure_logging("DEBUG")

    def fail(sent: LLMRequest) -> None:
        if sent.purpose == "journey_lesson":
            raise rejected(402, text=f"no credit for {VISITOR_KEY}")

    model.on_send = fail
    answers = [until(site, request(site), ended)]
    model.on_send = lambda sent: None
    answers.append(until(site, request(site), ended))
    assert [a["state"] for a in answers] == ["failed", "complete"]
    out = capsys.readouterr()
    with capsys.disabled():  # the site logs once more when it stops
        configure_logging("INFO")
    said = out.out + out.err + caplog.text + str(answers)
    assert "own_key_build_failed" in said and VISITOR_KEY not in said
    files = [p for p in tmp_path.rglob("*") if p.is_file()]
    database = Path(str(settings.database_url).removeprefix("sqlite:///"))
    assert database.is_file()
    for path in [*files, database, *database.parent.glob(f"{database.name}-*")]:
        assert VISITOR_KEY.encode() not in path.read_bytes(), path
    builds: CourseBuilds = site.app.state.course_builds  # type: ignore[attr-defined]
    assert all(t.order is None for t in builds._tickets.values())
    assert VISITOR_KEY not in repr(vars(builds))


def test_a_ready_lesson_can_be_read_before_the_course_is_published(
    site: TestClient, model: Anthropic
) -> None:
    model.held = {f"{SLUG}/lesson-1"}
    build = request(site)

    def others_done(status: dict[str, Any]) -> bool:
        return [x["state"] for x in status["lessons"]] == ["ready", "writing", "written", "written"]

    status = until(site, build, others_done)
    assert status["step"] == "lessons" and status["title"] == "Rehearsal course"
    lesson = site.get(f"{build['status_url']}/lessons/lesson-0")
    assert lesson.status_code == 200 and lesson.json()["lesson"]["number"] == 1
    # It passed its own checks, but builds on a lesson nobody has seen yet.
    refused(site.get(f"{build['status_url']}/lessons/lesson-2"), 404, "LESSON_NOT_FOUND")
    assert site.get("/api/journeys").json() == []
    model.held = set()
    assert until(site, build, ended)["state"] == "complete"
    assert model.most_at_once == 3


def test_builds_wait_for_their_turn(
    site: TestClient,
    model: Anthropic,
    world: Session,  # noqa: F811
) -> None:
    model.held = {SLUG}
    first = request(site)
    until(site, first, lambda s: s["state"] == "running")
    refused(site.post("/api/course-builds", json=order()), 409, "TOPIC_BUSY")
    waiting = [request(site, topic=f"other topic {n}") for n in range(3)]
    for n, build in enumerate(waiting, 1):
        assert until(site, build, lambda s: s["state"] == "waiting")["ahead"] == n
    assert site.get("/api/course-builds/options").json()["ahead"] == 4
    site.app.state.own_key_limit._hits.clear()  # type: ignore[attr-defined]
    refused(site.post("/api/course-builds", json=order(topic="one more")), 503, "QUEUE_FULL")

    # Only the visitor who asked can stop a build, and one that waits makes room for the next.
    url = waiting[0]["status_url"]
    refused(site.delete(url), 403, "CANCEL_FORBIDDEN")
    theirs = {"X-Cancel-Token": waiting[1]["cancel_token"]}
    refused(site.delete(url, headers=theirs), 403, "CANCEL_FORBIDDEN")
    for build in (first, waiting[0]):
        stop = {"X-Cancel-Token": build["cancel_token"]}
        assert site.delete(build["status_url"], headers=stop).status_code == 204
        assert until(site, build, ended)["state"] == "cancelled"
        refused(site.delete(build["status_url"], headers=stop), 409, "BUILD_NOT_ACTIVE")
    course = [j for j in jobs(world) if "job_kind" in j.checkpoint or j.stage.value == "course"]
    assert [j.status for j in course] == [JobStatus.CANCELLED]


def test_a_restart_forgets_builds_and_stops_them_cleanly(
    site: TestClient,
    model: Anthropic,
    world: Session,
    settings: Settings,  # noqa: F811
) -> None:
    model.held = {SLUG}
    build = request(site)
    until(site, build, lambda s: s["state"] == "running" and s["step"] == "plan")
    site.app.state.course_builds.stop()  # type: ignore[attr-defined]
    assert jobs(world)[-1].status is JobStatus.CANCELLED  # so the topic can be built again
    refused(site.get(build["status_url"]), 404, "BUILD_NOT_FOUND")
    refused(site.post("/api/course-builds", json=order()), 503, "OWN_KEY_BUILDS_OFF")


@pytest.mark.parametrize(
    ("status", "problem"),
    [
        (400, "KEY_REJECTED"),
        (401, "KEY_REJECTED"),
        (403, "MODEL_NOT_ALLOWED"),
        (404, "MODEL_NOT_ALLOWED"),
        (402, "ACCOUNT_LIMIT"),
        (529, "PROVIDER_UNREACHABLE"),
    ],
)
def test_a_key_that_does_not_work_is_told_before_anything_starts(
    site: TestClient, model: Anthropic, status: int, problem: str
) -> None:
    def refuse() -> None:
        raise rejected(status, retryable=status == 529, text="provider text")

    model.on_check = refuse
    told = until(site, request(site), ended)
    assert told["state"] == "failed" and told["started_at"] is None and model.sent == []
    title, detail = PROBLEMS[BuildProblem(problem)]
    assert told["error"] == {"code": problem, "title": title, "detail": detail}


def test_an_account_without_credit_ends_the_build(site: TestClient, model: Anthropic) -> None:
    def broke(sent: LLMRequest) -> None:
        if str(sent.fixture_key).endswith("lesson-2"):
            raise rejected(402)

    model.on_send = broke
    told = until(site, request(site), ended)
    assert (told["state"], told["error"]["code"]) == ("failed", "ACCOUNT_LIMIT")


def test_the_maximum_stops_the_build_and_the_rest_is_written_later(
    site: TestClient,
    model: Anthropic,
    settings: Settings,  # noqa: F811
) -> None:
    """Every Sonnet request costs $0.35 here, so $1.50 pays for a plan and the first lessons."""
    model.usage = TokenUsage(0, 35_000)
    told = until(site, request(site, max_usd=1.5), ended)
    assert (told["state"], told["error"]["code"]) == ("failed", "MAXIMUM_REACHED")
    assert told["spent_usd"] <= 1.5
    paid = len(model.sent)

    model.usage = TokenUsage(1000, 1000)
    told = until(site, request(site), ended)
    assert told["state"] == "complete" and not told["unfinished"]
    keys = [(r.purpose, r.fixture_key) for r in model.sent]
    assert keys.count(("journey_plan", f"journey:{SLUG}")) == 1 and len(keys) > paid


def test_a_course_with_a_lesson_missing_can_be_finished(
    site: TestClient,
    model: Anthropic,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:
    monkeypatch.setattr("app.llm.client.BACKOFF_SECONDS", (0.0,) * 4)
    monkeypatch.setattr("app.llm.client.JITTER_SECONDS", 0.0)

    def silent(sent: LLMRequest) -> None:
        if str(sent.fixture_key).endswith("lesson-3"):
            raise rejected(529, retryable=True)

    model.on_send = silent
    told = until(site, request(site, max_usd=10.0), ended)
    assert told["state"] == "complete" and told["unfinished"]
    assert [x["state"] for x in told["lessons"]] == ["ready", "ready", "ready", "left_out"]
    assert published_course(settings, SLUG) == PublishedCourse(SONNET.id, unfinished=True)

    refused(site.post("/api/course-builds", json=order(model=HAIKU.id)), 409, "COURSE_EXISTS")
    refused(site.post("/api/course-builds", json=order(start_over=True)), 409, "COURSE_EXISTS")
    model.on_send = lambda sent: None
    told = until(site, request(site), ended)
    assert told["state"] == "complete" and not told["unfinished"]
    refused(site.post("/api/course-builds", json=order()), 409, "COURSE_EXISTS")


@pytest.mark.parametrize(
    ("error", "problem"),
    [
        (ArxivError("upstream words"), "SOURCES_UNREACHABLE"),
        (KeyError("secret detail"), "BUILD_FAILED"),
    ],
)
def test_other_failures_are_told_in_a_fixed_sentence(
    site: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, problem: str
) -> None:
    async def fail(*_: Any, **__: Any) -> None:
        raise error

    monkeypatch.setattr(topic_course, "build_foundations", fail)
    told = until(site, request(site), ended)
    assert told["error"]["code"] == problem and str(error) not in str(told["error"])


def test_a_key_is_taken_only_over_a_private_connection(site: TestClient) -> None:
    for origin, private in [
        ("http://novara.example", False),
        ("null", False),
        ("http://localhost.evil.example", False),
        ("https://novara.example", True),
        ("http://localhost:5173", True),
        ("http://127.0.0.1:8000", True),
    ]:
        answer = site.post(
            "/api/course-builds", json=order(model="no-such"), headers={"Origin": origin}
        )
        refused(answer, *((422, "INVALID_REQUEST") if private else (403, "INSECURE_CONNECTION")))
    answer = site.post("http://novara.test/api/course-builds", json=order())
    refused(answer, 403, "INSECURE_CONNECTION")


def test_a_request_that_cannot_be_built_is_refused_without_repeating_it(site: TestClient) -> None:
    def post(**changes: Any) -> Any:
        return site.post("/api/course-builds", json=order(**changes))

    refused(post(public_ok=False), 422, "INVALID_REQUEST")
    refused(post(max_usd=0.5), 422, "INVALID_REQUEST")
    refused(post(max_usd=10.5), 422, "INVALID_REQUEST")
    refused(post(max_usd="lots", api_key=VISITOR_KEY), 422, "INVALID_REQUEST")
    refused(post(api_key=VISITOR_KEY * 20), 422, "INVALID_REQUEST")
    refused(post(topic="  "), 422, "INVALID_TOPIC")
    refused(post(topic="a very long topic " * 5), 422, "INVALID_TOPIC")
    refused(post(api_key="hello"), 422, "KEY_NOT_USABLE")


def test_one_address_can_ask_only_so_often(site: TestClient, model: Anthropic) -> None:
    def refuse() -> None:
        raise rejected(401)

    model.on_check = refuse
    for _ in range(5):
        until(site, request(site), ended)
    answer = site.post("/api/course-builds", json=order())
    refused(answer, 429, "RATE_LIMITED")
    assert int(answer.headers["retry-after"]) > 3000


def test_it_is_off_unless_switched_on(settings: Settings) -> None:  # noqa: F811
    with TestClient(create_app(settings), base_url="https://novara.test") as client:
        options = client.get("/api/course-builds/options").json()
        assert not options["available"] and options["reason"]["code"] == "OWN_KEY_BUILDS_OFF"
        refused(client.post("/api/course-builds", json=order()), 503, "OWN_KEY_BUILDS_OFF")
    assert not Settings(_env_file=None).own_key_builds  # type: ignore[call-arg]
    with pytest.raises(ValidationError, match="cannot both be on"):
        Settings(_env_file=None, own_key_builds=True, api_run_worker=True)  # type: ignore[call-arg]


# ------------------------------------------------------------------------- small rules
def test_what_readers_have_is_replaced_only_by_something_better() -> None:
    assert may_build(None, HAIKU, True)
    by_hand = PublishedCourse(None)
    assert not may_build(by_hand, SONNET, False)
    weak, strong = PublishedCourse(HAIKU.id), PublishedCourse(SONNET.id)
    assert may_build(weak, SONNET, False) and not may_build(weak, HAIKU, False)
    assert not may_build(strong, SONNET, False) and not may_build(strong, HAIKU, True)


def test_the_form_of_a_key() -> None:
    assert usable_key(VISITOR_KEY)
    for wrong in ("", "sk-ant-", "sk-ant-admin01-" + "a" * 40, VISITOR_KEY + "\nx", "sk-proj-abc"):
        assert not usable_key(wrong)


def test_request_logs_stay_quiet_at_debug() -> None:
    """They would print whole requests, and a key travels in a header."""
    configure_logging("DEBUG")
    try:
        for name in ("anthropic", "httpx2", "httpcore2", "httpx", "httpcore"):
            assert not logging.getLogger(f"{name}.x").isEnabledFor(logging.DEBUG), name
    finally:
        configure_logging("INFO")
