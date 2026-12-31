"""Does the automatic reviewer know a good lesson when it reads one (step N3)?

    HF_HUB_OFFLINE=1 python -m scripts.reviewer_check              the plan; sends nothing
    HF_HUB_OFFLINE=1 python -m scripts.reviewer_check --rehearse   canned replies, free
    HF_HUB_OFFLINE=1 python -m scripts.reviewer_check --yes        SPENDS MONEY, about $0.02

Every lesson a model wrote was held back, and the reviewer had never read one known to be good.
Here it reads transformers lesson 3, which the owner read and approved, three times: a model's
opinion changes from one reading to the next. The brief, prompt and model are those of a real
course.

On 2026-12-31 it asked for serious corrections in every reading, so its review became a
suggestion (`app.learn.journey.author`). It is now also shown a calculation's results, which
those readings did not have. One lesson can show that a reviewer errs, never that it is right.

`data/app.db` is opened read-only. Writes `data/release/reviewer-check/result.json`
(`rehearsal/` below it for `--rehearse`). `--yes` needs the owner's approval.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session  # noqa: E402

from app.config import Settings  # noqa: E402
from app.learn.journey.author import CRITERIA, Author, suggestions  # noqa: E402
from app.learn.journey.brief import lesson_brief  # noqa: E402
from app.llm.client import LLMClient  # noqa: E402
from app.llm.ledger import BudgetPolicy, InMemoryLedger  # noqa: E402
from app.llm.pricing import FIXTURE_PREFIX  # noqa: E402
from app.llm.providers import Provider, make_provider  # noqa: E402
from app.llm.remembered import write_text  # noqa: E402
from app.llm.spend_cap import CappedProvider, SpendCap  # noqa: E402
from app.llm.types import LLMError, LLMRequest, ProviderReply, TokenUsage  # noqa: E402
from app.logging_conf import configure_logging  # noqa: E402
from app.pipeline.journey import load_lessons, load_plan, open_world  # noqa: E402
from app.storage.db import make_engine  # noqa: E402
from scripts.journey import JOURNEYS  # noqa: E402
from scripts.lesson_test import cap_path, main_folder  # noqa: E402
from scripts.topic_course import live_settings  # noqa: E402

STEP = "N3"
TOPIC, LESSON = "transformers", "how-a-word-finds-words"
READINGS = 3
LIMIT_USD = 0.05


class Canned:
    """Full marks for anything: a rehearsal shows only that the parts work together."""

    name = "canned"

    def __init__(self, exercises: Sequence[str]) -> None:
        self._exercises = exercises

    def ledger_model(self, model: str) -> str:
        return f"{FIXTURE_PREFIX}{model}"

    async def send(self, request: LLMRequest) -> ProviderReply:
        tried = {"answerable": True, "answer_right": True, "needs_use": True, "note": ""}
        reply = {
            "exercises": [{"block": e, **tried} for e in self._exercises],
            "scores": [{"criterion": c, "score": 4, "reason": "canned"} for c in CRITERIA],
            "faults": [],
        }
        return ProviderReply(text=json.dumps(reply), stop_reason="end_turn", usage=TokenUsage(1, 1))


async def run(provider: Provider | None, settings: Settings, folder: Path) -> None:
    """`provider` None: the canned one."""
    if settings.usd_to_inr is None:
        raise ValueError("USD_TO_INR is not set")
    plan = load_plan(JOURNEYS, TOPIC)
    lesson = load_lessons(JOURNEYS, plan)[LESSON]
    database = Path(settings.database_url.removeprefix("sqlite:///"))
    engine = make_engine(f"sqlite:///file:{database}?mode=ro&uri=true")
    with Session(engine) as session:
        world = open_world(session, plan, [])
        program = [f.rule for f in world.check(plan, lesson) if f.severity == "serious"]
        brief = lesson_brief(plan, LESSON, world.passages(plan, LESSON), world.titles())
    engine.dispose()
    sender = provider or Canned([b.id for b in lesson.blocks if b.kind == "exercise"])
    policy = BudgetPolicy(2 * READINGS, LIMIT_USD * settings.usd_to_inr, settings.usd_to_inr)
    ledger = InMemoryLedger(policy)
    model = settings.journey_reviewer_model
    author = Author(
        LLMClient(sender, ledger, concurrency=1),
        model=model,
        reviewer=model,
        effort=settings.journey_effort,
    )
    readings: list[dict[str, Any]] = []
    try:
        for n in range(1, READINGS + 1):
            review = await author.review(brief, lesson, f"check{n}:{TOPIC}/{LESSON}")
            if review is None:
                print(f"reading {n}: no usable reply")
                continue
            faults = suggestions(lesson, review)
            serious = [f for f in faults if f.severity == "serious"]
            scores = {s.criterion: s.score for s in review.scores}
            print(f"reading {n}: {'asks for corrections' if serious else 'content'} {scores}")
            for fault in serious:
                print(f"  {fault.where} ({fault.rule}): {fault.message[:300]}")
            readings.append(
                {"content": not serious, "review": review.model_dump(mode="json")},
            )
            document = {
                "reviewer": author.reviewer_identity,
                "lesson": f"{TOPIC}/{LESSON}",
                "program_faults": program,
                "readings": readings,
            }
            write_text(folder / "result.json", json.dumps(document, indent=1))
    finally:
        close = getattr(sender, "aclose", None)
        if close is not None:
            await close()
    passed = sum(r["content"] for r in readings)
    print(f"program faults: {program or 'none'}; content in {passed} of {len(readings)} readings")
    print(f"cost ${ledger.spent().committed_usd:.4f}")


def main(argv: Sequence[str] | None = None) -> int:
    configure_logging("ERROR")
    parser = argparse.ArgumentParser(description="The reviewer reads an approved lesson")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help="canned replies, free")
    mode.add_argument("--yes", action="store_true", help="real requests: SPENDS MONEY")
    args = parser.parse_args(argv)
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    main_dir = main_folder()
    settings, cap = live_settings(main_dir), SpendCap(cap_path(main_dir))
    folder = main_dir / "data" / "release" / "reviewer-check"
    try:
        if args.rehearse:
            print("REHEARSAL: canned replies, nothing is sent")
            asyncio.run(run(None, settings, folder / "rehearsal"))
        elif args.yes:
            slow = settings.model_copy(
                update={"llm_request_timeout_seconds": settings.journey_timeout_seconds}
            )
            asyncio.run(run(CappedProvider(make_provider(slow), cap, STEP), settings, folder))
        else:
            print(f"{settings.journey_reviewer_model} reads {TOPIC}/{LESSON} {READINGS} times")
            print(f"at most ${LIMIT_USD:.2f}; step {STEP} has ${cap.left(STEP):.4f} left")
            print("nothing was sent; --yes spends money")
    except (LLMError, ValueError) as exc:
        print(f"stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
