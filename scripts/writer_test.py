"""Can a stronger model write a course's lessons? Two lessons, one writer (step N3-sonnet).

    HF_HUB_OFFLINE=1 python -m scripts.writer_test              the plan; sends nothing
    HF_HUB_OFFLINE=1 python -m scripts.writer_test --rehearse   stored replies replayed, free
    HF_HUB_OFFLINE=1 python -m scripts.writer_test --yes        SPENDS MONEY

The lessons are two of the "diffusion models" plan that claude-haiku-5-5 wrote on 2026-12-31: the
first, whose Haiku version the owner judged too weak, and a harder one on how the method works.
The plan and the passages are those Haiku had; the lesson prompt is newer (`journey_lesson_v3`).
Each lesson is written, reviewed by the cheap reviewer, corrected once and reviewed again by the
code a real course uses.

`data/app.db` is opened read-only. Every request passes the release's spending cap, and accepted
replies are kept, so running it again asks only for what is missing. It writes to
`data/release/writer-test/` (`rehearsal/` below it for `--rehearse`): `lessons.html` to read, and
`result.json` with the faults, scores, costs and times. A lesson on that page is not published.

`--yes` needs the owner's approval, ANTHROPIC_API_KEY and USD_TO_INR.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session  # noqa: E402

from app.config import Settings  # noqa: E402
from app.learn.journey.author import Author, Outcome, PlanReply  # noqa: E402
from app.learn.journey.brief import lesson_brief  # noqa: E402
from app.learn.journey.checks import plan_faults  # noqa: E402
from app.learn.journey.models import JourneyPlan  # noqa: E402
from app.learn.journey.view import NOTICE  # noqa: E402
from app.llm.client import LLMClient  # noqa: E402
from app.llm.ledger import BudgetPolicy, InMemoryLedger  # noqa: E402
from app.llm.pricing import FIXTURE_PREFIX, cost_usd  # noqa: E402
from app.llm.providers import Provider, make_provider  # noqa: E402
from app.llm.remembered import RememberedReplies, write_text  # noqa: E402
from app.llm.spend_cap import STEP_CAPS_USD, CappedProvider, SpendCap  # noqa: E402
from app.llm.types import LLMError, LLMRequest, ProviderReply, TokenUsage  # noqa: E402
from app.logging_conf import configure_logging  # noqa: E402
from app.ml.embedder import get_embedder  # noqa: E402
from app.pipeline.journey import built_root, open_world  # noqa: E402
from app.pipeline.journey_build import JourneyNotReady, _read  # noqa: E402
from app.storage.db import make_engine  # noqa: E402
from scripts import journey as reading  # noqa: E402
from scripts.lesson_test import cap_path, main_folder  # noqa: E402
from scripts.topic_course import live_settings  # noqa: E402

STEP = "N3-sonnet"
WRITER = "claude-sonnet-5-6"
REVIEWER = "claude-haiku-5-5"
TOPIC = "diffusion models"
LESSONS = ("what-generative-models-do", "generating-from-noise")
MAX_REQUESTS = 16
# Haiku's accepted replies in `data/journeys/.replies/`, by the start of their names.
PLAN_REPLY = "bf8642d08c16"
REPLAYED = {
    "journey_lesson": "cb647217c59c",
    "journey_review": "11aea0c3",
    "journey_revise": "ca60e9bc",
}


def stored_reply(settings: Settings, start: str) -> str:
    found = sorted((built_root(settings) / ".replies").glob(f"{start}*.json"))
    if len(found) != 1:
        raise JourneyNotReady(f"the stored reply {start} is missing")
    return found[0].read_text(encoding="utf-8")


class Replay:
    """Answers with Haiku's stored replies, at a known cost of 0: it shows only that the test's
    parts work. A replayed lesson does not fit the second brief, so that one is held back."""

    name = "replay"

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def ledger_model(self, model: str) -> str:
        return f"{FIXTURE_PREFIX}{model}"

    async def send(self, request: LLMRequest) -> ProviderReply:
        text = stored_reply(self._settings, REPLAYED[request.purpose.removesuffix("_repair")])
        return ProviderReply(text=text, stop_reason="end_turn", usage=TokenUsage(1, 1))


class Timed:
    """The provider, with the time and the tokens of each request it answered."""

    def __init__(self, inner: Provider) -> None:
        self._inner = inner
        self.name = inner.name
        self.requests: list[dict[str, Any]] = []

    def ledger_model(self, model: str) -> str:
        return self._inner.ledger_model(model)

    async def send(self, request: LLMRequest) -> ProviderReply:
        started = time.monotonic()
        row: dict[str, Any] = {
            "purpose": request.purpose,
            "lesson": request.fixture_key,
            "model": self.ledger_model(request.model),
        }
        self.requests.append(row)
        try:
            reply = await self._inner.send(request)
        except BaseException as exc:
            row["error"] = type(exc).__name__
            raise
        finally:
            row["seconds"] = round(time.monotonic() - started, 1)
        row |= {
            "input_tokens": reply.usage.input_tokens,
            "output_tokens": reply.usage.output_tokens,
            "usd": cost_usd(row["model"], reply.usage),
            "stop": reply.stop_reason,
        }
        print(f"  {row['purpose']}: {row['seconds']} s, ${row['usd']:.4f}", flush=True)
        return reply


def result_of(lesson_id: str, outcome: Outcome) -> dict[str, Any]:
    review = outcome.review
    return {
        "lesson": lesson_id,
        "state": outcome.state,
        "corrected": outcome.corrected,
        "faults": [
            {"where": f.where, "rule": f.rule, "severity": f.severity, "message": f.message}
            for f in outcome.faults
        ],
        "scores": {s.criterion: s.score for s in review.scores} if review else {},
        "events": [f"{e.call}: {e.kind} ({e.detail})" for e in outcome.events],
        "document": outcome.lesson.model_dump(mode="json") if outcome.lesson else None,
    }


async def run(provider: Provider, settings: Settings, folder: Path) -> list[dict[str, Any]]:
    if settings.usd_to_inr is None:
        raise JourneyNotReady("USD_TO_INR is not set")
    timed = Timed(provider)
    policy = BudgetPolicy(
        MAX_REQUESTS, STEP_CAPS_USD[STEP] * settings.usd_to_inr, settings.usd_to_inr
    )
    client = RememberedReplies(
        LLMClient(timed, InMemoryLedger(policy), concurrency=1), folder / "replies"
    )
    author = Author(client, model=WRITER, reviewer=REVIEWER, effort=settings.journey_effort)
    database = Path(settings.database_url.removeprefix("sqlite:///"))
    engine = make_engine(f"sqlite:///file:{database}?mode=ro&uri=true")
    results: list[dict[str, Any]] = []
    lessons = []
    try:
        with Session(engine) as session:
            ready = _read(session, TOPIC, settings, get_embedder())
            reply = PlanReply.model_validate_json(stored_reply(settings, PLAN_REPLY))
            plan = JourneyPlan(
                topic=ready.slug,
                writer=REVIEWER,
                founding_papers=list(ready.sheet.founding),
                **{name: getattr(reply, name) for name in PlanReply.model_fields},
            )
            if plan_faults(plan):
                raise JourneyNotReady("the stored plan no longer passes the checks")
            world = open_world(session, plan, list(ready.papers))
            for lesson_id in LESSONS:
                print(lesson_id, flush=True)
                brief = lesson_brief(
                    plan, lesson_id, world.passages(plan, lesson_id), world.titles()
                )
                outcome = await author.write(
                    plan, lesson_id, brief, lambda lesson: world.check(plan, lesson)
                )
                results.append(result_of(lesson_id, outcome))
                print(f"  -> {outcome.state}", flush=True)
                if outcome.lesson is not None:
                    lessons.append(outcome.lesson)
                # Written after each lesson: a stop halfway loses nothing.
                document = {"writer": author.identity, "lessons": results, "sent": timed.requests}
                write_text(folder / "result.json", json.dumps(document, indent=1))
            titles = world.titles()
    finally:
        engine.dispose()
        close = getattr(provider, "aclose", None)
        if close is not None:
            await close()
    states = {r["lesson"]: r["state"] for r in results}
    page = reading.page(plan, lessons, titles)
    for lesson in lessons:
        passed = states[lesson.id] == "ready"
        note = (
            "It passed the program's checks and the automatic review."
            if passed
            else "Held back: the checks or the automatic review found a serious fault."
        )
        mark = f'<article id="{lesson.id}">'
        page = page.replace(mark, f'{mark}<p class="ui"><strong>{note}</strong></p>')
    heading = f"A test of {author.identity} as a course writer. Nothing here is published."
    page = page.replace(escape(NOTICE), escape(heading))
    write_text(folder / "lessons.html", page)
    return results


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging("ERROR")
    parser = argparse.ArgumentParser(description="Two lessons by a stronger writer")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help="stored replies, free")
    mode.add_argument("--yes", action="store_true", help="real requests: SPENDS MONEY")
    args = parser.parse_args(argv)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    main_dir = main_folder()
    settings, cap = live_settings(main_dir), SpendCap(cap_path(main_dir))
    folder = main_dir / "data" / "release" / "writer-test"
    before = cap.spent()
    try:
        if args.rehearse:
            folder = folder / "rehearsal"
            print("REHEARSAL: stored replies, nothing is sent")
            asyncio.run(run(Replay(settings), settings, folder))
        elif args.yes:
            slow = settings.model_copy(
                update={"llm_request_timeout_seconds": settings.journey_timeout_seconds}
            )
            provider = CappedProvider(make_provider(slow), cap, STEP)
            asyncio.run(run(provider, settings, folder))
        else:
            print(f"{WRITER} writes {', '.join(LESSONS)}; {REVIEWER} reviews them")
            print(f"spending: ${cap.left(STEP):.4f} left of ${STEP_CAPS_USD[STEP]:.2f}")
            print("nothing was sent; --yes spends money")
            return 0
    except (JourneyNotReady, LLMError) as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        print(f"counted against the release cap by this run: ${cap.spent() - before:.4f}")
    print(f"wrote {folder / 'lessons.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
