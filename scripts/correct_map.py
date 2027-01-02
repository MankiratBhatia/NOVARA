"""Rebuild one stored map after `data/topic_papers.yaml` changed its papers.

    python -m scripts.correct_map "<topic>"             the plan; sends nothing, writes nothing
    python -m scripts.correct_map "<topic>" --rehearse  on a copy, with stand-in readings; free
    python -m scripts.correct_map "<topic>" --yes       SPENDS MONEY and writes to data/app.db

The stored pool is ranked at the clock of its first ranking, so only the papers ruled in or out
(and those that fill a freed place) change. Papers never read before are read by the model: every
request passes the release's spending cap (step N3) and the whole run stops at `RUN_CAP_USD`. The
graph and the map follow without a model (fallback labels, as for every ready-made map). `--yes`
needs the owner's approval; the database is backed up first. Older map versions are kept.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import Settings  # noqa: E402
from app.core.topic import expand_topic  # noqa: E402
from app.llm.prompts.registry import extraction_prompt  # noqa: E402
from app.llm.providers import Provider, make_provider  # noqa: E402
from app.llm.providers.offline import OfflineProvider  # noqa: E402
from app.llm.spend_cap import CappedProvider, SpendCap  # noqa: E402
from app.llm.types import LLMRequest, ProviderReply, TokenUsage  # noqa: E402
from app.logging_conf import configure_logging  # noqa: E402
from app.pipeline.extract import client_factory, extract_topic  # noqa: E402
from app.pipeline.graph import build_topic_graph  # noqa: E402
from app.pipeline.landscape import build_landscape  # noqa: E402
from app.pipeline.rank import rank_topic  # noqa: E402
from app.storage.db import make_engine  # noqa: E402
from app.storage.models import Job, JobStatus  # noqa: E402
from app.storage.repositories import (  # noqa: E402
    InsightKey,
    InsightRepository,
    JobRepository,
    LandscapeRepository,
    TopicRepository,
    insight_source_hash,
)
from scripts.lesson_test import cap_path, copy_database, main_folder  # noqa: E402
from scripts.topic_course import back_up, live_settings  # noqa: E402

STEP = "N3"
RUN_CAP_USD = 0.03


class StandIn:
    """Empty readings under the real model's name, so ONLY for a throwaway copy."""

    name = "stand-in"

    def ledger_model(self, model: str) -> str:
        return model

    async def send(self, request: LLMRequest) -> ProviderReply:
        lists = (
            "contributions",
            "techniques",
            "tasks",
            "datasets",
            "metrics",
            "limitations",
        )
        reply: dict[str, object] = {
            **dict.fromkeys(("problem", "method_name", "method_summary", "novelty_claim")),
            **{name: [] for name in (*lists, "builds_on")},
            "paper_type": "method",
            "confidence": 0.5,
        }
        return ProviderReply(json.dumps(reply), "end_turn", TokenUsage(0, 0))


def first_ranking(session: Session, topic_id: int) -> datetime:
    jobs = session.scalars(
        select(Job)
        .where(Job.topic_id == topic_id, Job.status == JobStatus.COMPLETE)
        .order_by(Job.created_at)
    )
    for job in jobs:
        if "rank" in job.checkpoint and job.started_at:
            return job.started_at.replace(tzinfo=UTC)
    raise SystemExit("this topic was never ranked")


def plan(session: Session, topic: str, settings: Settings) -> tuple[datetime, list[str]]:
    """Ranks the pool and prints what would change. Returns the clock and the papers to read."""
    row = TopicRepository(session).get_by_slug(expand_topic(topic).slug)
    latest = JobRepository(session).latest_complete(row.id) if row else None
    if row is None or latest is None or "rank" not in latest.checkpoint:
        raise SystemExit("this topic has no stored map")
    clock = first_ranking(session, row.id)
    ranked = rank_topic(topic, session, now=clock)
    new = [p.paper_id for p in ranked.result.papers]
    old = [str(p["paper_id"]) for p in latest.checkpoint["rank"]["selected"]]
    insights, version = InsightRepository(session), extraction_prompt().version
    to_read = [
        pid
        for pid in new
        if insights.get_reusable(
            InsightKey(pid, version, settings.extraction_model),
            insight_source_hash(ranked.papers[pid].title, ranked.papers[pid].abstract),
        )
        is None
    ]
    print(f"ranked as of {clock:%Y-%m-%d}: {len(new)} papers")
    print("leave: " + (", ".join(p for p in old if p not in new) or "none"))
    for pid in new:
        if pid not in old:
            print(f"join:  {pid} {ranked.papers[pid].title}")
    print(f"to be read by {settings.extraction_model}: {', '.join(to_read) or 'none'}")
    session.commit()
    return clock, to_read


async def rebuild(
    topic: str, session: Session, settings: Settings, reader: Provider, clock: datetime
) -> None:
    read = await extract_topic(
        topic,
        session,
        settings=settings,
        make_client=client_factory(reader, settings),
        now=clock,
    )
    for line in read.rows:
        if line.source != "cached":
            print(f"read: {line.paper_id} {line.source} {line.status} spans={line.spans}")
    # A paper that could not be read for a passing reason must not end up on the map unread.
    if read.count("transport_failed") or read.count("skipped_budget"):
        raise SystemExit("stopped before the map: a paper was not read; run it again")
    build_topic_graph(topic, session, settings=settings)
    await build_landscape(
        topic,
        session,
        settings=settings,
        make_client=client_factory(OfflineProvider(), settings),
    )
    row = TopicRepository(session).get_by_slug(expand_topic(topic).slug)
    current = LandscapeRepository(session).current_for_topic(row.id) if row else None
    print(f"map: version {current.version if current else '?'} is current")


def main() -> int:
    configure_logging("ERROR")
    parser = argparse.ArgumentParser(description="Rebuild a stored map after a correction")
    parser.add_argument("topic")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rehearse", action="store_true", help="on a copy, free")
    mode.add_argument("--yes", action="store_true", help="real requests: SPENDS MONEY")
    args = parser.parse_args()
    if os.environ.get("HF_HUB_OFFLINE") != "1":
        print("refused: set HF_HUB_OFFLINE=1 (the embedding model is never downloaded)")
        return 2
    base = main_folder()
    settings = live_settings(base)
    if settings.usd_to_inr is None:
        raise SystemExit("USD_TO_INR is not set")
    database = base / "data" / "app.db"
    cap = SpendCap(cap_path(base))
    before = cap.spent()
    reader: Provider = StandIn()
    if args.yes:
        reader = CappedProvider(make_provider(settings), cap, STEP)
        print(f"backup: {back_up(database, 'map-' + expand_topic(args.topic).slug)}")
        out = base / "data"
    else:  # the plan also runs on a copy, since ranking stores embeddings
        out = base / "data" / "release" / "correct-map"
        database = out / "app.db"
        database.unlink(missing_ok=True)
        copy_database(base / "data" / "app.db", database)
    settings = settings.model_copy(
        update={
            "database_url": f"sqlite:///{database}",
            "data_dir": out,
            "max_cost_inr_per_job": RUN_CAP_USD * settings.usd_to_inr,
        }
    )
    with Session(make_engine(settings.database_url)) as session:
        clock, _ = plan(session, args.topic, settings)
        if not (args.yes or args.rehearse):
            print(f"step {STEP} has ${cap.left(STEP):.4f} left; this run stops at ${RUN_CAP_USD}")
            print("nothing was sent or written; --yes spends money")
            return 0
        try:
            asyncio.run(rebuild(args.topic, session, settings, reader, clock))
        finally:
            print(f"counted against the release cap by this run: ${cap.spent() - before:.4f}")
    if args.rehearse:
        print(f"REHEARSAL on {database}: stand-in readings, never the real map")
    return 0


if __name__ == "__main__":
    sys.exit(main())
