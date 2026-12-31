"""A visitor's build from form to course, on recorded data: free, internet blocked (step N6).

    python -m scripts.own_key_rehearsal                                    the rehearsal
    python -m scripts.own_key_rehearsal frontend/fixtures/api/own-key      and keep the answers

The real website code runs in this process over a scratch folder and database under
`data/release/own-key/` (never `data/app.db`). The searches, readings, citations and full texts
are the recorded ones of `scripts/topic_course.py`; the lessons are its STAND-IN's, which teach
nothing. The stand-in calls itself by the real models' names, so the costs shown are made up. The
key is an example, and nothing could be sent with it: outbound traffic goes to a listener that
refuses it.

A rehearsal shows that the parts work together. It is never evidence that a real key works or
that a model writes good lessons. The kept answers are what the frontend's tests replay.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.topic import expand_topic  # noqa: E402
from app.llm.providers.fixtures import FixtureProvider  # noqa: E402
from app.llm.types import LLMRequest, ProviderError, ProviderReply, TokenUsage  # noqa: E402
from app.logging_conf import configure_logging  # noqa: E402
from app.main import create_app  # noqa: E402
from app.worker.course_builds import ACTIVE, CourseBuilds  # noqa: E402
from scripts.e2e_fixture_check import RefusingProxy, migrate  # noqa: E402
from scripts.lesson_test import main_folder  # noqa: E402
from scripts.topic_course import (  # noqa: E402
    RECORDED,
    REHEARSED,
    StandIn,
    recorded_clock,
    recorded_settings,
)

KEY = "sk-ant-example-not-a-real-key"
MODEL = "claude-sonnet-5-6"
BASE = "/api/course-builds"
SOURCE = (
    "FIXTURE-ONLY: recorded by scripts/own_key_rehearsal.py (recorded papers, a stand-in instead "
    "of a model, an example key, internet blocked, zero spend; the costs shown are made up)"
)
KEPT_HEADERS = ("retry-after", "location")


class Rehearsed(StandIn):
    """Recorded readings of the papers, and the stand-in for the course. A lesson, or the check
    of the key, takes until the rehearsal lets it go on."""

    def __init__(self, replies: Path) -> None:
        super().__init__()
        self._replies = replies
        self._reader: FixtureProvider | None = None
        self.held: set[str] = {"check"}
        self.rejects = False
        self.weak = False

    def client(self, key: str, timeout_seconds: float) -> Rehearsed:
        assert key == KEY
        return self

    def ledger_model(self, model: str) -> str:
        return model

    async def aclose(self) -> None: ...

    async def _hold(self, name: str) -> None:
        while any(name.endswith(x) for x in self.held):
            await asyncio.sleep(0.02)

    async def check(self, model: str) -> None:
        await self._hold("check")
        if self.rejects:
            raise ProviderError("client_error", "no", retryable=False, http_status=401)

    async def send(self, request: LLMRequest) -> ProviderReply:
        if not request.purpose.startswith("journey"):
            self._reader = self._reader or FixtureProvider(self._replies)
            return await self._reader.send(request)
        await self._hold(str(request.fixture_key))
        reply = await super().send(request)
        text = reply.text
        if self.weak and request.purpose in ("journey_lesson", "journey_revise"):
            text = text.replace("rehearsal text is about", "rehearsal text of 1.4 is about")
        return ProviderReply(text, reply.stop_reason, TokenUsage(9_000, 6_000))


class Answers:
    """Keeps the site's answers, one file each, when a folder is given."""

    def __init__(self, folder: Path | None) -> None:
        self._folder = folder
        self.failures: list[str] = []

    def check(self, ok: bool, what: str) -> None:
        print(f"  {'ok  ' if ok else 'FAIL'} {what}", flush=True)
        if not ok:
            self.failures.append(what)

    def keep(self, name: str, response: httpx.Response, status: int, body: Any = None) -> Any:
        self.check(response.status_code == status, f"{name}: HTTP {status}")
        self.check(body is None or KEY not in response.text, f"{name}: the key is not repeated")
        if self._folder is not None:
            request: dict[str, Any] = {
                "method": response.request.method,
                "path": response.request.url.raw_path.decode(),
            }
            if body is not None:
                request["body"] = body
            document = {
                "name": f"own-key-{name}",
                "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                "source": SOURCE,
                "request": request,
                "status": response.status_code,
                "content_type": response.headers.get("content-type", "").split(";")[0],
                "headers": {k: response.headers[k] for k in KEPT_HEADERS if k in response.headers},
                "body": response.json() if response.content else None,
            }
            path = self._folder / f"{name}.json"
            path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        return response.json() if response.content else None


def order(topic: str = REHEARSED, **changes: Any) -> dict[str, Any]:
    body = {"topic": topic, "api_key": KEY, "model": MODEL, "max_usd": 4}
    return {**body, "public_ok": True, "start_over": False, **changes}


def visit(site: TestClient, model: Rehearsed, answers: Answers, *, limit: int) -> None:
    keep, check = answers.keep, answers.check

    def until(url: str, when: Callable[[dict[str, Any]], bool], seconds: float) -> httpx.Response:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            response = site.get(url)
            if when(response.json()):
                return response
            time.sleep(0.05)
        raise TimeoutError(f"{url} after {seconds:.0f} s: {response.text}")

    def ended(status: dict[str, Any]) -> bool:
        return status["state"] not in ACTIVE

    def state(name: str) -> Callable[[dict[str, Any]], bool]:
        return lambda status: status["state"] == name

    options = keep("options", site.get(f"{BASE}/options"), 200)
    check(options["available"] and options["ahead"] == 0, "building is available")
    body = order(api_key="not-a-key")
    keep("refused-key", site.post(BASE, json=body), 422, {**body})
    plain = {"Origin": "http://novara.example"}
    keep("refused-insecure", site.post(BASE, json=order(), headers=plain), 403, order())

    first = keep("accepted", site.post(BASE, json=order()), 202, order())
    url = first["status_url"]
    keep("checking-key", until(url, state("checking_key"), 5), 200)
    model.held, model.weak = set(), True
    keep("running-map", until(url, lambda s: s["step"] == "map", 30), 200)

    second = keep("accepted-second", site.post(BASE, json=order("model merging")), 202)
    waiting = keep("waiting", until(second["status_url"], state("waiting"), 60), 200)
    check(waiting["ahead"] == 1, "the second build is next in the queue")
    keep("cancel-forbidden", site.delete(second["status_url"]), 403)
    mine = {"X-Cancel-Token": second["cancel_token"]}
    keep("cancel-accepted", site.delete(second["status_url"], headers=mine), 204)
    keep("cancelled", until(second["status_url"], state("cancelled"), 60), 200)

    failed = keep("failed-weak", until(url, ended, 240), 200)
    check(failed["error"]["code"] == "NOT_GOOD_ENOUGH", "a weak first lesson ends the build")
    model.held, model.weak = {"lesson-1"}, False
    again = order(start_over=True)
    first = keep("accepted-again", site.post(BASE, json=again), 202, again)
    url = first["status_url"]

    def reading(status: dict[str, Any]) -> bool:
        return [x["state"] for x in status["lessons"]] == ["ready", "writing", "written", "written"]

    status = keep("running-lessons", until(url, reading, 240), 200)
    check(0 < status["spent_usd"] < 4, f"it says what is spent (made up: ${status['spent_usd']})")
    keep("draft-lesson", site.get(f"{url}/lessons/{status['lessons'][0]['id']}"), 200)
    check(site.get("/api/journeys").json() == [], "nothing is public yet")
    model.held = set()
    done = keep("complete", until(url, ended, 60), 200)
    check(done["state"] == "complete" and len(done["lessons"]) == 4, "the course is complete")
    published = keep("published", site.get("/api/journeys"), 200)
    check([x["slug"] for x in published] == [first["slug"]], "the website lists the course")
    keep("cancel-ended", site.delete(url, headers={"X-Cancel-Token": first["cancel_token"]}), 409)
    keep("refused-exists", site.post(BASE, json=order()), 409, order())

    model.rejects = True
    wrong = site.post(BASE, json=order("model merging")).json()
    rejected = keep("failed-key", until(wrong["status_url"], ended, 10), 200)
    check(rejected["error"]["code"] == "KEY_REJECTED", "a key that does not work is told at once")
    for _ in range(limit - 4):
        asked = site.post(BASE, json=order("model merging")).json()
        until(asked["status_url"], ended, 10)
    body = order("model merging")
    keep("refused-rate-limited", site.post(BASE, json=body), 429, body)
    keep("not-found", site.get(f"{BASE}/00000000-0000-4000-8000-000000000000"), 404)


def rehearse(main: Path, out: Path | None) -> int:
    configure_logging("ERROR")
    folder = main / "data" / "release" / "own-key" / f"rehearsal-{datetime.now():%Y%m%d-%H%M%S}"
    folder.mkdir(parents=True)
    print(f"REHEARSAL on recorded data, internet blocked: {folder}")
    settings = recorded_settings(main, folder).model_copy(update={"own_key_builds": True})
    clock = recorded_clock(main / RECORDED)
    answers = Answers(out)
    model = Rehearsed(settings.llm_fixtures_dir)
    with RefusingProxy() as proxy:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            for variable in (name, name.lower()):
                os.environ[variable] = f"http://127.0.0.1:{proxy.port}"
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = ""
        migrate({**os.environ, "DATABASE_URL": settings.database_url})
        off = create_app(settings.model_copy(update={"own_key_builds": False}))
        with TestClient(off, base_url="http://localhost") as site:
            answers.keep("options-off", site.get(f"{BASE}/options"), 200)
            answers.keep("refused-off", site.post(BASE, json=order()), 503, order())
        app = create_app(settings)
        app.state.course_builds = CourseBuilds(
            settings, app.state.sessions, make_provider=model.client, clock=lambda: clock
        )
        with TestClient(app, base_url="http://localhost") as site:
            visit(site, model, answers, limit=settings.own_key_rate_limit_per_hour)
        answers.check(proxy.connections == 0, f"no internet request ({proxy.connections} tried)")
    shutil.rmtree(folder / "cache")  # a copy of the recordings, over 60 MB
    holding = [p for p in folder.rglob("*") if p.is_file() and KEY.encode() in p.read_bytes()]
    answers.check(not holding, "the key is in no file and not in the database")
    slug = expand_topic(REHEARSED).slug
    answers.check((settings.data_dir / "journeys" / slug / "plan.yaml").is_file(), "course stored")
    print("REHEARSAL " + ("passed" if not answers.failures else f"FAILED: {answers.failures}"))
    return 1 if answers.failures else 0


def main(argv: list[str]) -> int:
    if len(argv) > 1 or argv[:1] == ["--help"]:
        print(__doc__)
        return 2
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    out = Path(argv[0]).resolve() if argv else None
    if out is not None:
        # Every *.json in it is replaced, so no other folder is accepted.
        if out.parts[-3:] != ("fixtures", "api", "own-key"):
            print(f"refused: the folder must end in fixtures/api/own-key, not {out}")
            return 2
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("*.json"):
            old.unlink()
    return rehearse(main_folder(), out)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
