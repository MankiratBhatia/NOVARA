"""A new topic, from its name to a course on the site: `make topic-course TOPIC="..."` (step N3).

    python -m scripts.topic_course "<topic>"              the plan; sends nothing, writes nothing
    python -m scripts.topic_course --rehearse             recorded data, free, internet blocked
    python -m scripts.topic_course "<topic>" --yes        SPENDS MONEY and writes to data/app.db

`--yes` needs the owner's approval, ANTHROPIC_API_KEY and USD_TO_INR. Every request passes the
release's spending cap (`app.llm.spend_cap`, step N3 unless `--step` names another). The database
is backed up first. Run it again after a stop: what was stored or paid for is reused. `--fresh`
writes the course again and pays again.

`--rehearse` runs the real code from the bare name "hyperspectral image fusion" in a scratch
folder under `data/release/topic-course/`: the arXiv search and the readings of its papers are
those recorded in `data/eval/runs/pilot-3`, and citations, full texts and licences are the cached
responses of December 2026. The course's words come from a STAND-IN that teaches nothing: a
rehearsal shows that the parts work together, never that a model writes good lessons.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
import sqlite3
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session  # noqa: E402

from app.config import Settings  # noqa: E402
from app.core.topic import TopicError, expand_topic  # noqa: E402
from app.learn.journey.wire import compact  # noqa: E402
from app.llm.pricing import FIXTURE_PREFIX, UnknownModelPrice  # noqa: E402
from app.llm.providers import Provider, make_provider  # noqa: E402
from app.llm.spend_cap import STEP_CAPS_USD, CappedProvider, SpendCap  # noqa: E402
from app.llm.types import LLMError, LLMRequest, ProviderReply, TokenUsage  # noqa: E402
from app.logging_conf import configure_logging  # noqa: E402
from app.ml.embedder import get_embedder  # noqa: E402
from app.pipeline.extract import client_factory  # noqa: E402
from app.pipeline.journey import built_root  # noqa: E402
from app.pipeline.journey_build import JourneyFailed, JourneyNotReady  # noqa: E402
from app.pipeline.topic_course import (  # noqa: E402
    TopicCourseReport,
    build_topic_course,
    has_map,
)
from app.sources.http import _NOT_FOUND_PREFIX  # noqa: E402
from app.storage.db import make_engine, make_session_factory  # noqa: E402
from app.storage.repositories import ActiveJobExists  # noqa: E402
from scripts.e2e_fixture_check import (  # noqa: E402
    REFUSAL,
    E2EError,
    RefusingProxy,
    migrate,
)
from scripts.lesson_test import cap_path, copy_database, main_folder  # noqa: E402

REHEARSED = "hyperspectral image fusion"
RECORDED = Path("data") / "eval" / "runs" / "pilot-3"
CACHES = ("arxiv", "arxiv_html", "oaipmh", "openalex")
REHEARSED_PAPERS = 6  # full texts read: embedding all 15 takes over a minute
FOREVER = 36_500  # days: a recorded response never expires in a rehearsal


# ------------------------------------------------------------------- the stand-in (free)
class StandIn:
    """Answers a course's requests from the request alone. Its plan and lessons satisfy every
    program check and teach nothing. The second lesson is wrong at first, so that a correction
    happens too. Its identity is `fixture/<model>`, at a known cost of 0."""

    name = "stand-in"
    IDEAS = ("starting point", "joining step", "checking step", "reading plan")

    def __init__(self) -> None:
        self.sent: list[LLMRequest] = []

    def ledger_model(self, model: str) -> str:
        return f"{FIXTURE_PREFIX}{model}"

    async def send(self, request: LLMRequest) -> ProviderReply:
        self.sent.append(request)
        reply = {
            "journey_plan": self._plan,
            "journey_lesson": self._lesson,
            "journey_review": self._review,
            "journey_revise": self._revise,
        }[request.purpose](request.user)
        return ProviderReply(text=json.dumps(reply), stop_reason="end_turn", usage=TokenUsage(1, 1))

    def _plan(self, sheet: str) -> dict[str, Any]:
        ids = [idea.replace(" ", "-") for idea in self.IDEAS]
        named = re.findall(r"^\[(p\d+)\]", sheet, re.MULTILINE)
        lessons = [
            {
                "id": f"lesson-{n}",
                "level": level,
                "title": f"Rehearsal lesson on the {self.IDEAS[n]}",
                "outcome": f"Explain the {self.IDEAS[n]}.",
                "teaches": [ids[n]],
                "uses": ids[n - 1 : n] if n else [],
                "components": [f"part-{n}"] if level == 2 else [],
                "visual": None,
                "numbers": None,
                "math": "none",
                "passages": named[:3] if level == 3 else [],
            }
            for n, level in enumerate((1, 2, 2, 3))
        ]
        return {
            "title": "Rehearsal course",
            "running_example": {
                "situation": "A person sorts two boxes of photographs.",
                "input": "Two boxes.",
                "result": "One box.",
                "why_unambiguous": "Two boxes become one box.",
            },
            "concepts": [
                {
                    "id": ids[n],
                    "label": idea,
                    "also": [],
                    "meaning": f"Rehearsal meaning number {n + 1} in everyday words.",
                    "needs": ids[n - 1 : n] if n else [],
                    "basics": None,
                }
                for n, idea in enumerate(self.IDEAS)
            ],
            "components": [
                {"id": f"part-{n}", "label": self.IDEAS[n], "concept": ids[n], "phase": "use"}
                for n in (1, 2)
            ],
            "lessons": lessons,
        }

    def _lesson(self, brief: str) -> dict[str, Any]:
        idea = self._idea(brief)
        n = self.IDEAS.index(idea)
        opening = [f"The {idea} is what this rehearsal text is about."]
        if n == 1:
            opening.append(f"Later comes the {self.IDEAS[2]}.")  # a fault: not taught yet
        blocks: list[dict[str, Any]] = [self._prose("opening", opening)]
        if n in (1, 2):
            blocks.append(
                {
                    "id": "the-part",
                    "layer": "core",
                    "kind": "part",
                    "component": f"part-{n}",
                    "phase": "use",
                    "receives": "Two boxes.",
                    "does": "It puts them side by side.",
                    "passes_on": "One box.",
                    "purpose": "So that one box is left.",
                    "without": "There would still be two boxes.",
                }
            )
        kinds = ["apply", "scenario", "apply"]
        passage = re.search(r"^\[(p\d+)\] from .+\n(.+)$", brief, re.MULTILINE)
        if n == 3 and passage:
            sentence = re.split(r"(?<=[.!?])\s", passage[2])[0]
            blocks.append(
                {
                    "id": "from-a-paper",
                    "layer": "core",
                    "kind": "paper",
                    "source": passage[1],
                    "quote": sentence,
                    "says": ["The passage states its subject."],
                    "plain": ["This is where an explanation would stand."],
                    "matters": "A reader meets real paper text here.",
                    "connects": "It follows the lesson before it.",
                    "limits": None,
                }
            )
            kinds[0] = "read_the_paper"
        blocks += [
            {
                "id": f"question-{i}",
                "layer": "core",
                "kind": "exercise",
                "type": kind,
                "question": "How many boxes are left?",
                "hint": "Look at the result.",
                "answer": "One box is left.",
                "why": "The two boxes became one.",
            }
            for i, kind in enumerate(kinds)
        ]
        term = {"concept": idea.replace(" ", "-"), "meaning": opening[0], "block": "opening"}
        written = [compact(b) for b in blocks]
        return {"title": f"Rehearsal lesson on the {idea}", "blocks": written, "terms": [term]}

    def _idea(self, brief: str) -> str:
        now = brief.split("TEACH NOW", 1)[1].split("NOT YET", 1)[0]
        return next(idea for idea in self.IDEAS if f": {idea}." in now)

    @staticmethod
    def _prose(block_id: str, sentences: list[str]) -> dict[str, Any]:
        base = {"id": block_id, "layer": "core", "kind": "prose", "role": "explanation"}
        return base | {"heading": None, "sentences": sentences}

    @staticmethod
    def _review(user: str) -> dict[str, Any]:
        from app.learn.journey.author import CRITERIA

        lesson = user.split("THE LESSON", 1)[1]
        exercises = re.findall(r'"id": "(question-\d)"', lesson)
        return {
            "exercises": [
                {
                    "block": e,
                    "answerable": True,
                    "answer_right": True,
                    "needs_use": True,
                    "note": "",
                }
                for e in exercises
            ],
            "scores": [{"criterion": c, "score": 4, "reason": "rehearsal"} for c in CRITERIA],
            "faults": [],
        }

    def _revise(self, user: str) -> dict[str, Any]:
        idea = self._idea(user)
        text = [f"The {idea} is what this rehearsal text is about."]
        term = {"concept": idea.replace(" ", "-"), "meaning": text[0], "block": "opening"}
        return {
            "title": f"Rehearsal lesson on the {idea}",
            "blocks": [compact(self._prose("opening", text))],
            "terms": [term],
            "removed": [],
        }


# ------------------------------------------------------------------------------- output
def show(share: float, text: str) -> None:
    print(f"[{share:4.0%}] {text}", flush=True)


def render(report: TopicCourseReport) -> str:
    course = report.course
    lines = [
        f"\n{course.title}: {course.shown} of {len(course.lessons)} lessons can be shown"
        + (" (unchanged: nothing was sent)" if course.reused else ""),
        "founding papers: " + "; ".join(report.founding),
        f"papers with full text: {report.full_texts}",
    ]
    for lesson_id, state in course.lessons.items():
        lines.append(f"  {state:<16} {lesson_id}")
        lines += [f"      {reason}" for reason in course.reasons.get(lesson_id, [])]
    lines += [f"  note: {event}" for event in course.events]
    lines.append(
        f"course requests: {course.requests}, stored replies reused: {course.replies_reused}, "
        f"cost ${course.cost_usd:.4f}, {course.seconds:.0f} s"
    )
    return "\n".join(lines)


async def _run(
    topic: str,
    settings: Settings,
    map_provider: Provider,
    course_provider: Provider,
    *,
    fresh: bool,
    now: datetime | None = None,
) -> TopicCourseReport:
    engine = make_engine(settings.database_url)
    try:
        with make_session_factory(engine)() as session:
            return await build_topic_course(
                topic,
                session,
                settings=settings,
                make_map_client=client_factory(map_provider, settings),
                make_course_client=client_factory(course_provider, settings),
                embedder=get_embedder(),
                fresh=fresh,
                now=now,
                progress=show,
            )
    finally:
        for provider in (map_provider, course_provider):
            close = getattr(provider, "aclose", None)
            if close is not None:
                await close()
        engine.dispose()


# ----------------------------------------------------------------------------- rehearsal
def recorded_settings(main: Path, folder: Path) -> Settings:
    """A scratch world holding the recordings (module docstring). `data/app.db` is not opened."""
    source = main / RECORDED
    if not (source / "arxiv_cache" / "arxiv").is_dir() or not (source / "replies").is_dir():
        raise E2EError(f"{source} has no recorded searches or replies")
    for name in CACHES:
        shutil.copytree(main / "data" / "cache" / name, folder / "cache" / name)
    shutil.copytree(
        source / "arxiv_cache" / "arxiv", folder / "cache" / "arxiv", dirs_exist_ok=True
    )
    # "This paper has no HTML version" is remembered for a week only: renew it in the copy.
    for path in (folder / "cache" / "arxiv_html").rglob("*.html"):
        with path.open(encoding="utf-8") as handle:
            missing = handle.read(len(_NOT_FOUND_PREFIX)) == _NOT_FOUND_PREFIX
        if missing:
            path.write_text(f"{_NOT_FOUND_PREFIX}{time.time():.0f}", encoding="utf-8")
    shutil.copytree(source / "replies", folder / "replies")
    slug = expand_topic(REHEARSED).slug
    for version in ("label_v1", "overview_v1"):
        (folder / "replies" / version).mkdir(exist_ok=True)
        text = json.dumps({"responses": [REFUSAL, REFUSAL]})
        (folder / "replies" / version / f"{slug}.json").write_text(text, encoding="utf-8")
    basics = folder / "data" / "curriculum" / "basics.yaml"
    basics.parent.mkdir(parents=True)
    shutil.copy(ROOT / "data" / "curriculum" / "basics.yaml", basics)
    recorded = json.loads((source / "record.json").read_text(encoding="utf-8"))["settings"]
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=f"sqlite:///{folder / 'app.db'}",
        data_dir=folder / "data",
        cache_dir=folder / "cache",
        cache_ttl_days=FOREVER,
        fulltext_cache_ttl_days=FOREVER,
        openalex_cache_ttl_days=FOREVER,
        use_llm_fixtures=True,
        llm_fixtures_dir=folder / "replies",
        usd_to_inr=90.0,
        log_level="ERROR",
        journey_max_papers=REHEARSED_PAPERS,
        **{k: recorded[k] for k in ("max_candidates", "top_k", "mmr_lambda")},
    )


def recorded_clock(source: Path) -> datetime:
    """When the recorded run ranked the topic: the same day selects the same papers."""
    with sqlite3.connect(f"file:{source / 'eval.db'}?mode=ro", uri=True) as recorded:
        row = recorded.execute(
            "SELECT MAX(j.started_at) FROM jobs j JOIN topics t ON t.id = j.topic_id "
            "WHERE t.slug = ? AND j.status = 'complete'",
            (expand_topic(REHEARSED).slug,),
        ).fetchone()
    if row[0] is None:
        raise E2EError(f"{source} has no finished run of {REHEARSED!r}")
    return datetime.fromisoformat(row[0]).replace(tzinfo=UTC)


def rehearse(main: Path) -> int:
    from fastapi.testclient import TestClient

    from app.main import create_app

    configure_logging("ERROR")  # importing the app sets its own level
    folder = (
        main / "data" / "release" / "topic-course" / f"rehearsal-{datetime.now():%Y%m%d-%H%M%S}"
    )
    folder.mkdir(parents=True)
    print(f"REHEARSAL on recorded data, internet blocked: {folder}")
    settings = recorded_settings(main, folder)
    clock = recorded_clock(main / RECORDED)
    slug = expand_topic(REHEARSED).slug
    failures: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(f"  {'ok  ' if ok else 'FAIL'} {what}")
        if not ok:
            failures.append(what)

    def run(author: StandIn) -> TopicCourseReport:
        reader = make_provider(settings)  # one per event loop
        return asyncio.run(_run(REHEARSED, settings, reader, author, fresh=False, now=clock))

    with RefusingProxy() as proxy:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
            for key in (name, name.lower()):
                os.environ[key] = f"http://127.0.0.1:{proxy.port}"
        os.environ["NO_PROXY"] = os.environ["no_proxy"] = ""
        migrate({**os.environ, "DATABASE_URL": settings.database_url})
        first, second = StandIn(), StandIn()
        report = asyncio.run(
            _run(REHEARSED, settings, make_provider(settings), first, fresh=False, now=clock)
        )
        print(render(report))
        print("\nthe same command again:")
        again = asyncio.run(
            _run(REHEARSED, settings, make_provider(settings), second, fresh=False, now=clock)
        )
        print("\nchecks:")
        check(not report.map_reused, "the map was built from the bare name")
        oldest = "A convex formulation for hyperspectral image superresolution"
        found = report.founding[0].casefold().startswith(oldest.casefold())
        check(found, "the oldest widely cited paper on the topic is read first")
        check(report.course.shown == 4, "every stand-in lesson passed the checks")
        revised = [r.purpose for r in first.sent].count("journey_revise")
        check(revised == 1, "the faulty lesson was corrected once")
        check(again.course.reused and not second.sent, "a second run sends nothing")
        with TestClient(create_app(settings)) as api:
            listed = [x["slug"] for x in api.get("/api/journeys").json()]
            check(listed == [slug], "the website lists the course")
            body = api.get(f"/api/journeys/{slug}").json()
            check(len(body["lessons"]) == 4, "the website serves its four lessons")
            last = body["lessons"][-1]["id"]
            page = api.get(f"/api/journeys/{slug}/lessons/{last}").json()
            quoted = any(b["kind"] == "paper" for b in page["blocks"])
            check(quoted, "a lesson shows a word-for-word quote of a stored paper")
        check(proxy.connections == 0, f"no internet request ({proxy.connections} attempted)")
    sizes = [(r.purpose, r.size_bytes()) for r in first.sent]
    print(f"largest course request: {max(size for _, size in sizes)} bytes; {len(sizes)} requests")
    shutil.rmtree(folder / "cache")  # a copy of the recordings, over 60 MB
    print("REHEARSAL " + ("passed" if not failures else f"FAILED: {', '.join(failures)}"))
    return 1 if failures else 0


# ----------------------------------------------------------------------------------- live
def live_settings(main: Path) -> Settings:
    """The owner's key and database. The committed curriculum is this checkout's; finished
    courses go beside the database, so they outlive a git worktree."""
    return Settings(
        _env_file=main / ".env",  # type: ignore[call-arg]
        database_url=f"sqlite:///{main / 'data' / 'app.db'}",
        data_dir=ROOT / "data",
        journeys_dir=main / "data" / "journeys",
        cache_dir=main / "data" / "cache",
        use_llm_fixtures=False,
    )


def show_plan(topic: str, settings: Settings, cap: SpendCap, step: str) -> None:
    slug = expand_topic(topic).slug
    database = Path(settings.database_url.removeprefix("sqlite:///"))
    engine = make_engine(f"sqlite:///file:{database}?mode=ro&uri=true")
    try:
        with Session(engine) as session:
            stored = has_map(session, topic)
    finally:
        engine.dispose()
    print(f"topic {topic!r} ({slug})")
    print("map: " + ("stored, not built again" if stored else "to be built (paid paper reading)"))
    print(f"course: written by {settings.journey_writer_model}, ", end="")
    print(f"reviewed by {settings.journey_reviewer_model}")
    print(f"writes to {database} (backed up first) and {built_root(settings) / slug}")
    print(f"spending: step {step} has ${cap.left(step):.4f} left of ${STEP_CAPS_USD[step]:.2f}")
    ready = bool(settings.anthropic_api_key.get_secret_value()) and settings.usd_to_inr is not None
    print(f"API key and USD_TO_INR: {'set' if ready else 'MISSING'}")


def back_up(database: Path, slug: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y-%m-%d-%H%M%S")
    copy = database.with_name(f"{database.name}.backup-{stamp}-pre-{slug}")
    copy_database(database, copy)
    with sqlite3.connect(f"file:{copy}?mode=ro", uri=True) as check:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise E2EError(f"the backup {copy} is damaged; nothing was changed")
    return copy


def build(topic: str, settings: Settings, cap: SpendCap, step: str, *, fresh: bool) -> int:
    before = cap.spent()
    # A provider that cannot be built (no key) stops here, before the backup.
    slow = settings.model_copy(
        update={"llm_request_timeout_seconds": settings.journey_timeout_seconds}
    )
    readers = CappedProvider(make_provider(settings), cap, step)
    writers = CappedProvider(make_provider(slow), cap, step)
    database = Path(settings.database_url.removeprefix("sqlite:///"))
    print(f"backup: {back_up(database, expand_topic(topic).slug)}")
    try:
        print(render(asyncio.run(_run(topic, settings, readers, writers, fresh=fresh))))
    finally:
        print(f"counted against the release cap by this run: ${cap.spent() - before:.4f}")
    return 0


def main(argv: list[str] | None = None) -> int:
    configure_logging("ERROR")
    parser = argparse.ArgumentParser(description="A new topic, from its name to a course")
    parser.add_argument("topic", nargs="?")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help="recorded data, free")
    mode.add_argument("--yes", action="store_true", help="real requests: SPENDS MONEY")
    parser.add_argument("--fresh", action="store_true", help="write again, and pay again")
    parser.add_argument("--step", default="N3", choices=sorted(STEP_CAPS_USD))
    args = parser.parse_args(argv)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    main_dir = main_folder()
    try:
        if args.rehearse:
            return rehearse(main_dir)
        if not args.topic:
            parser.error("name a topic, or use --rehearse")
        settings, cap = live_settings(main_dir), SpendCap(cap_path(main_dir))
        if not args.yes:
            show_plan(args.topic, settings, cap, args.step)
            print("nothing was sent or written; --yes spends money")
            return 0
        return build(args.topic, settings, cap, args.step, fresh=args.fresh)
    except (
        ActiveJobExists,
        E2EError,
        JourneyFailed,
        JourneyNotReady,
        LLMError,
        TopicError,
        UnknownModelPrice,
    ) as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
