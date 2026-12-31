"""Library reference papers by id: `make reference-papers [ARGS=--look | ARGS=--yes]` (V2-4b).

Run from the repo root with the backend venv active. The list is
`data/curriculum/reference_papers.yaml`, reviewed by the owner (`docs/SOURCES_POLICY.md`, P-3).

- Without an option it prints the plan: no request, no write.
- `--look` is the dry run. **It uses the network** (free, no model request): arXiv's own title and
  authors for every entry, and the licence and whether HTML full text exists for every paper whose
  text is not stored. It writes no database row; responses go to the disk cache.
- `--yes` **uses the network and writes** the `reviewed: true` entries to the database: papers,
  full text, passages with local vectors, licences. Take a backup of the database first.

One request every 3 s through the shared arXiv limiter. The command never migrates the database.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy.exc import OperationalError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.learn.format3.files import CourseFileError, read_reference_papers  # noqa: E402
from app.pipeline.course3_build import DataReader  # noqa: E402
from app.pipeline.fulltext import FulltextError  # noqa: E402
from app.pipeline.reference_papers import (  # noqa: E402
    ReferencePlan,
    ReferenceReport,
    fetch_reference_papers,
    plan_reference_papers,
)
from app.storage.db import make_engine  # noqa: E402

NO_MODEL = "model requests 0, spend INR 0"


def _shown(text: str) -> str:
    """Fetched text on one terminal line, with no control character."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def render_plan(plan: ReferencePlan, database: str) -> str:
    lines = [
        f"library reference papers: {len(plan.lines)} on the list, "
        f"{sum(x.reviewed for x in plan.lines)} reviewed  ({NO_MODEL})",
        f"database: {database}",
    ]
    for x in plan.lines:
        state = "full text stored" if x.full_text else "stored" if x.stored_title else "not stored"
        lines.append(
            f"  {x.arxiv_id:<12} {'reviewed' if x.reviewed else 'NOT REVIEWED':<13} {state:<17}"
            f" {_shown(x.reason)}"
        )
    lines += [
        f"--look: at most {plan.requests(store=False)} arXiv requests, no database row",
        f"--yes:  at most {plan.requests(store=True)} arXiv requests, reviewed papers "
        "stored (back up the database first)",
        "(without retries, and fewer when responses are cached)",
        "nothing was sent or written",
    ]
    return "\n".join(lines)


def render(r: ReferenceReport) -> str:
    lines = [
        "library reference papers: " + ("stored" if r.store else "dry run, no database row written")
    ]
    for x in r.lines:
        version = f"v{x.version}" if x.version else ""
        lines += [
            "",
            f"{x.arxiv_id}{version}  {x.status}"
            + ("" if x.reviewed else "  (not reviewed)")
            + ("  (paper already in the database)" if x.in_database else "")
            + ("  (paper stored now)" if x.paper_inserted else "")
            + (f"  {_shown(x.detail)}" if x.detail else ""),
        ]
        if x.title is None:
            continue
        lines += [
            f"  title:   {_shown(x.title)}",
            f"  authors: {_shown(', '.join(x.authors)) or '-'}",
            f"  licence: {_shown(x.licence or '-')}",
        ]
        if x.status in ("available", "stored"):
            lines.append(f"  text:    arXiv HTML, {x.passages} passages")
        elif x.status == "held":
            lines.append("  text:    already stored, nothing asked")
        elif x.status == "no_html":
            lines.append("  text:    no arXiv HTML: abstract only")
    lines += [
        "",
        "requests: "
        + ", ".join(
            f"{host} {n} (cache hits {r.cache_hits.get(host, 0)})" for host, n in r.requests.items()
        ),
    ]
    if r.refused_hosts:
        lines.append(f"STOPPED for this run: {', '.join(r.refused_hosts)}")
    lines += [f"warning: {_shown(w)}" for w in r.warnings]
    if r.model_requests:
        lines.append(
            f"ERROR: the model request ledger grew by {r.model_requests} during the run "
            "(this command sends none: is a worker running?)"
        )
    else:
        lines.append(NO_MODEL)
    if not r.ok:
        lines.append("INCOMPLETE: failed, refused and unavailable papers are tried again on the next run")
    lines.append(f"{r.seconds:.1f}s")
    return "\n".join(lines)


async def main(*, look: bool, yes: bool) -> int:
    settings = get_settings()
    try:
        papers = read_reference_papers(DataReader(settings.data_dir))
    except CourseFileError as exc:
        print(f"error ({type(exc).__name__}): {exc}", file=sys.stderr)
        return 1
    if not papers:
        print("the list is empty: data/curriculum/reference_papers.yaml")
        return 0
    engine = make_engine()
    file = engine.url.database
    if engine.dialect.name == "sqlite" and file and not Path(file).exists():
        # Opening it would create an empty one.
        print(f"error: no database at {file}", file=sys.stderr)
        return 1
    with Session(engine) as session:
        try:
            if not (look or yes):
                database = engine.url.render_as_string(hide_password=True)
                print(render_plan(plan_reference_papers(session, papers), database))
                return 0
            report = await fetch_reference_papers(session, papers, store=yes)
        except FulltextError as exc:
            print(f"error ({type(exc).__name__}): {exc}", file=sys.stderr)
            return 1
        except OperationalError:
            print("error: the database cannot be read; is it migrated?", file=sys.stderr)
            return 1
    print(render(report))
    return 0 if report.ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Fetch the reviewed library reference papers.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--look", action="store_true", help="dry run: ask arXiv, no database row")
    mode.add_argument("--yes", action="store_true", help="fetch and store the reviewed papers")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(look=args.look, yes=args.yes)))
