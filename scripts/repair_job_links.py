"""Restore job links that migrations `0005` and `0008` cleared, from backups of the same database.

Run from the repo root with the backend venv active:

    python -m scripts.repair_job_links --backup data/app.db.backup-A --backup data/app.db.backup-B

Without `--yes` it only prints what it would restore, job by job; the database is opened
read-only. With `--yes` it restores everything in one transaction. Take a backup of the database
first, and stop the API and the worker: the rows are read before the write lock is taken.

Both migrations rebuilt `jobs` with foreign keys on, which cleared `landscapes.job_id` and
`llm_calls.job_id` (`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`, section 2). A link is restored only
when all of these hold:

- it is empty now: no existing link is ever changed;
- a backup has the same row: the same id and the same identifying fields (a landscape's topic,
  version and time; a request's purpose, model, prompt version, attempt and time);
- the job it names still exists, with the same topic as in the backup (and, for a landscape, the
  landscape's own topic).

Two backups that name different jobs for one row stop the repair, and nothing is written. The
backups are always opened read-only. No model request, no network.

One-off: the updates are written here, not in a repository, so that no repository gains a way to
set a link the pipeline never needs to set. It writes no `jobs` row.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import Connection, Engine, create_engine, select, update  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.storage.db import make_engine, resolve_database_url  # noqa: E402
from app.storage.models import Job, Landscape, LLMCall, Topic  # noqa: E402

# Per table: the columns that say two rows are the same row. All exist since `0004`.
IDENTITY: dict[str, tuple[Any, tuple[Any, ...]]] = {
    "landscapes": (Landscape, (Landscape.topic_id, Landscape.version, Landscape.generated_at)),
    "llm_calls": (
        LLMCall,
        (
            LLMCall.purpose,
            LLMCall.model,
            LLMCall.prompt_version,
            LLMCall.attempt,
            LLMCall.created_at,
        ),
    ),
}


class RepairError(RuntimeError):
    """The repair stopped; nothing was written."""


@dataclass
class RepairPlan:
    """Table name -> row id -> the job to restore, and the empty links left as they are."""

    links: dict[str, dict[int, UUID]] = field(default_factory=dict)
    unmatched: dict[str, int] = field(default_factory=dict)
    landscapes: dict[int, str] = field(default_factory=dict)  # id -> "slug vN", for the report
    job_slugs: dict[UUID, str] = field(default_factory=dict)  # the job's topic, for the report

    @property
    def total(self) -> int:
        return sum(len(rows) for rows in self.links.values())


def _checked(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_file():
        raise RepairError(f"{path} is not a file")
    if any(c in str(resolved) for c in "?#%"):  # they would change what the URL names
        raise RepairError(f"{path}: the path may not contain ?, # or %")
    return resolved


def _read_only(path: Path) -> Engine:
    return create_engine(f"sqlite:///file:{_checked(path)}?mode=ro&uri=true")


def _job_topics(conn: Connection) -> dict[UUID, int]:
    return {row[0]: row[1] for row in conn.execute(select(Job.id, Job.topic_id))}


def plan_repair(target: Connection, backups: Sequence[Connection]) -> RepairPlan:
    """What can be restored in `target`. Reads only."""
    plan = RepairPlan()
    jobs_now = _job_topics(target)
    jobs_then = [_job_topics(backup) for backup in backups]
    for table, (model, identity) in IDENTITY.items():
        empty: dict[int, tuple[Any, ...]] = {
            row[0]: tuple(row[1:])
            for row in target.execute(select(model.id, *identity).where(model.job_id.is_(None)))
        }
        found: dict[int, UUID] = {}
        for backup, topics in zip(backups, jobs_then, strict=True):
            linked = select(model.id, model.job_id, *identity).where(model.job_id.is_not(None))
            for row in backup.execute(linked):
                row_id, job_id, fields = int(row[0]), UUID(str(row[1])), tuple(row[2:])
                if empty.get(row_id) != fields:
                    continue
                topic = jobs_now.get(job_id)
                if topic is None or topic != topics.get(job_id):
                    continue
                if table == "landscapes" and topic != fields[0]:
                    continue
                if found.setdefault(row_id, job_id) != job_id:
                    raise RepairError(f"the backups disagree about the job of {table} {row_id}")
        plan.links[table] = dict(sorted(found.items()))
        plan.unmatched[table] = len(empty) - len(found)
    names = target.execute(
        select(Landscape.id, Topic.slug, Landscape.version)
        .join(Topic, Topic.id == Landscape.topic_id)
        .order_by(Topic.slug, Landscape.version)
    )
    plan.landscapes = {i: f"{slug} v{v}" for i, slug, v in names if i in plan.links["landscapes"]}
    used = {job_id for rows in plan.links.values() for job_id in rows.values()}
    slugs = target.execute(select(Job.id, Topic.slug).join(Topic, Topic.id == Job.topic_id))
    plan.job_slugs = {job_id: slug for job_id, slug in slugs if job_id in used}
    return plan


def apply_repair(target: Connection, plan: RepairPlan) -> None:
    """Write the links of `plan`; the caller owns the transaction."""
    for table, rows in plan.links.items():
        model = IDENTITY[table][0]
        for row_id, job_id in rows.items():
            done = target.execute(
                update(model)
                .where(model.id == row_id, model.job_id.is_(None))
                .values(job_id=job_id)
            )
            if done.rowcount != 1:
                raise RepairError(f"{table} {row_id} changed during the repair")


def render(plan: RepairPlan, *, applied: bool) -> str:
    verb = "restored" if applied else "would restore"
    lines = []
    for table, rows in plan.links.items():
        jobs = len(set(rows.values()))
        lines.append(
            f"{table}: {verb} {len(rows)} link(s) to {jobs} job(s); "
            f"{plan.unmatched[table]} empty link(s) with no match left as they are"
        )
    if plan.landscapes:
        lines.append("landscapes: " + ", ".join(plan.landscapes.values()))
    for job_id, slug in sorted(plan.job_slugs.items(), key=lambda item: (item[1], str(item[0]))):
        maps = [plan.landscapes[i] for i, job in plan.links["landscapes"].items() if job == job_id]
        calls = [i for i, job in plan.links["llm_calls"].items() if job == job_id]
        parts = [f"landscape {name}" for name in maps]
        if calls:
            parts.append(f"{len(calls)} request(s), ids {min(calls)} to {max(calls)}")
        lines.append(f"  job {str(job_id)[:8]} ({slug}): " + "; ".join(parts))
    if not applied:
        lines.append("dry run: nothing was written. Add --yes to apply.")
    return "\n".join(lines)


def run(database: Path, backups: Sequence[Path], *, apply: bool) -> RepairPlan:
    resolved = _checked(database)
    if any(b.resolve() == resolved for b in backups):
        raise RepairError("a backup is the database itself")
    sources: list[Engine] = []
    opened: list[Connection] = []
    target = make_engine(f"sqlite:///{resolved}") if apply else _read_only(database)
    try:
        for path in backups:
            sources.append(_read_only(path))
            opened.append(sources[-1].connect())
        with target.begin() as conn:
            plan = plan_repair(conn, opened)
            if apply:
                apply_repair(conn, plan)
                left = plan_repair(conn, opened)
                if left.total:
                    raise RepairError("links are still missing after the repair")
        return plan
    finally:
        for source_conn in opened:
            source_conn.close()
        for engine in (target, *sources):
            engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--backup", action="append", type=Path, required=True)
    parser.add_argument("--database", type=Path, help="default: the DATABASE_URL file")
    parser.add_argument("--yes", action="store_true", help="write the links")
    args = parser.parse_args(argv)
    database = args.database
    if database is None:
        url = make_url(resolve_database_url(get_settings().database_url))
        if url.get_backend_name() != "sqlite" or not url.database:
            print("error: the database is not an SQLite file", file=sys.stderr)
            return 1
        database = Path(url.database)
    print(f"database: {database}", flush=True)
    try:
        plan = run(database, args.backup, apply=args.yes)
    except RepairError as exc:
        print(f"error: {exc}; nothing was written", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"error: {type(exc).__name__}; nothing was written", file=sys.stderr)
        return 1
    print(render(plan, applied=args.yes))
    return 0


if __name__ == "__main__":
    sys.exit(main())
