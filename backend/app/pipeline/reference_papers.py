"""Library reference papers: by-id metadata, licence and full text (learning step V2-4b).

`make reference-papers` (`scripts/reference_papers.py`). The papers are the entries of
`data/curriculum/reference_papers.yaml` (`contract_v2` 8.5, policy P-3): papers a shared library
lesson cites that no topic's map brings in, at most 30, outside every topic's 60-paper cap.

Three modes, each doing no more than it says:

- **plan** (`plan_reference_papers`): reads the database, sends nothing, writes nothing.
- **look** (`fetch_reference_papers(store=False)`), the dry run: asks arXiv for the record of
  every entry, reviewed, stored or not, so the owner can compare arXiv's own title and authors
  with the list. It writes no database row; responses, full text included, are kept in the
  response cache, so the run that follows repeats few requests.
- **store** (`store=True`): `reviewed: true` entries only.

Order of work: read the stored rows and end the transaction; load the embedder when there may be
text to store, so a missing model stops the run before any request or write; one `id_list` query
(when storing, only for papers not stored); then one paper at a time: insert it (never update a
stored one), fetch its HTML at the stored version and its licence, embed, and write, by the steps
`make fulltext` uses. A paper with no arXiv HTML stays abstract-only, and its licence is recorded.

- **Refusals:** a 403 or 429 from the HTML or licence host stops both for the run. The API client
  keeps its Phase 1 ladder (a 429 waits 30, 60 and 120 s); when the lookup fails for any reason,
  nothing more is asked of any arXiv host.
- **A failure is one paper's outcome,** a refused database write included; what was stored before
  it stays, and the report says so.
- **Re-runs:** a paper that holds the full text of its stored version sends nothing. An
  abstract-only one is asked for again once the 7-day "no HTML" marker expires, because arXiv is
  still adding HTML versions.
- **No model request:** this module never imports the model client, and the request ledger is
  counted before and after. The count covers the whole database, so a worker sending requests
  meanwhile also fails the run.
- An allow-list for Teaching is a different file (P-2): nothing here touches it.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

import structlog
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.ingestion.arxiv_client import ArxivClient, ArxivError, ArxivHTTPError
from app.ingestion.models import PaperDTO
from app.learn.format3.files import ReferencePaper
from app.ml.embedder import Embedder, get_embedder
from app.pipeline.fulltext import (
    FetchedDocument,
    FulltextError,
    FulltextTarget,
    arxiv_clients,
    embed_passages,
    fetch_document,
    store_document,
)
from app.sources.arxiv_html import PARSER_VERSION, ArxivHtmlClient
from app.sources.http import ARXIV_GROUP, HostStopped, SourceError, SourceRefused
from app.sources.oaipmh import OaiPmhClient
from app.storage.models import utcnow
from app.storage.repositories import (
    LLMCallRepository,
    PaperExternalRepository,
    PaperRepository,
    SourceRepository,
)

log = structlog.get_logger(__name__)

# What a paper may end as with nothing left to do; anything else is tried again next run.
# `duplicate`: another run stored the same document meanwhile.
COMPLETE = frozenset({"held", "stored", "duplicate", "no_html"})


@dataclass(frozen=True)
class _Stored:
    title: str
    authors: tuple[str, ...]
    version: int | None
    licence: str | None
    full_text: bool  # of `version`, at the current parser version


@dataclass(frozen=True)
class PlanLine:
    arxiv_id: str
    reason: str
    reviewed: bool
    stored_title: str | None
    full_text: bool


@dataclass(frozen=True)
class ReferencePlan:
    lines: tuple[PlanLine, ...]

    def requests(self, *, store: bool) -> int:
        """At most this many without retries or redirects: one metadata query, then HTML and
        licence for each paper."""
        wanted = [x for x in self.lines if x.reviewed or not store]
        metadata = any(x.stored_title is None or not store for x in wanted)
        return int(metadata) + 2 * sum(not x.full_text for x in wanted)


@dataclass
class ReferenceLine:
    arxiv_id: str
    reviewed: bool
    # held | stored | available (look: HTML found) | no_html | not_reviewed | not_found |
    # no_version | a failed status of `make fulltext` (refused, unavailable, invalid, failed,
    # unparseable, duplicate)
    status: str
    title: str | None = None
    authors: tuple[str, ...] = ()
    version: int | None = None
    licence: str | None = None
    passages: int = 0
    in_database: bool = False  # before the run
    paper_inserted: bool = False
    detail: str = ""


@dataclass
class ReferenceReport:
    store: bool
    lines: list[ReferenceLine] = field(default_factory=list)
    requests: dict[str, int] = field(default_factory=dict)
    cache_hits: dict[str, int] = field(default_factory=dict)
    refused_hosts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    model_requests: int = 0  # new rows in the request ledger during the run: always 0
    seconds: float = 0.0

    @property
    def ok(self) -> bool:
        """Every paper asked for is complete, and no model request was recorded."""
        done = COMPLETE | {"not_reviewed"} | (set() if self.store else {"available"})
        return self.model_requests == 0 and all(x.status in done for x in self.lines)


def _read(session: Session, ids: Sequence[str]) -> dict[str, _Stored]:
    """What is stored of `ids`; ends the read transaction."""
    papers = PaperRepository(session).get_by_ids(ids)
    stamps = SourceRepository(session).stamps_for_papers(ids)
    externals = PaperExternalRepository(session).get_many(ids)
    found = {
        p.id: _Stored(
            title=p.title,
            authors=tuple(a.author.name for a in p.authors),
            version=p.latest_version,
            licence=externals[p.id].arxiv_licence if p.id in externals else None,
            full_text=any(
                s.version_label == f"v{p.latest_version}" and s.parser_version == PARSER_VERSION
                for s in stamps.get(p.id, [])
            ),
        )
        for p in papers
    }
    session.rollback()
    return found


def plan_reference_papers(session: Session, papers: Sequence[ReferencePaper]) -> ReferencePlan:
    """What a run would do. No request, no write."""
    stored = _read(session, [p.arxiv_id for p in papers])
    return ReferencePlan(
        tuple(
            PlanLine(
                p.arxiv_id,
                p.reason,
                p.reviewed,
                stored[p.arxiv_id].title if p.arxiv_id in stored else None,
                p.arxiv_id in stored and stored[p.arxiv_id].full_text,
            )
            for p in papers
        )
    )


async def fetch_reference_papers(
    session: Session,
    papers: Sequence[ReferencePaper],
    *,
    store: bool,
    settings: Settings | None = None,
    arxiv: ArxivClient | None = None,
    html_client: ArxivHtmlClient | None = None,
    licence_client: OaiPmhClient | None = None,
    embedder: Embedder | None = None,
    now: datetime | None = None,
) -> ReferenceReport:
    """Look every paper up on arXiv and, with `store`, keep the reviewed ones."""
    started = time.monotonic()
    settings = settings or get_settings()
    stamp = now or utcnow()
    report = ReferenceReport(store=store)
    stored = _read(session, [p.arxiv_id for p in papers])
    requests_before = LLMCallRepository(session).count()
    session.rollback()

    wanted = [p for p in papers if p.reviewed or not store]
    if store and any(p.reviewed and not _held(stored.get(p.arxiv_id)) for p in papers):
        embedder = embedder or get_embedder()
        _check(embedder)
    html, licences, own = arxiv_clients(settings, html_client, licence_client)
    ax = arxiv or ArxivClient.from_settings(settings)
    try:
        asked = [p for p in wanted if p.arxiv_id not in stored or not store]
        found = await _metadata(ax, html, asked, report)
        for paper in papers:
            pid = paper.arxiv_id
            known, dto = stored.get(pid), found.get(pid)
            line = _line(paper, known, dto)
            report.lines.append(line)
            if store and not paper.reviewed:
                line.status = "not_reviewed"
                continue
            if _held(known):
                line.status = "held"
                continue
            if report.warnings:  # the lookup failed: arXiv is asked nothing more this run
                line.status, line.detail = "failed", "not asked: the arXiv lookup failed"
                continue
            if known is None and dto is None:
                line.status, line.detail = "not_found", "arXiv returned no usable record"
                continue
            if line.version is None:
                line.status, line.detail = "no_version", "no version to fetch"
                continue
            try:
                await _paper(session, html, licences, line, dto, embedder if store else None, stamp)
            except OperationalError:  # for example another process holds the write lock
                session.rollback()
                line.status, line.detail = "failed", "the database refused the write"
    finally:
        report.requests = {
            "arxiv_api": ax.requests_made,
            "arxiv_html": html.requests_made,
            "oaipmh": licences.requests_made,
        }
        report.cache_hits = {
            "arxiv_api": ax.cache_hits,
            "arxiv_html": html.cache_hits,
            "oaipmh": licences.cache_hits,
        }
        report.refused_hosts = sorted(html.gate.stopped)
        if own:
            await html.aclose()
            await licences.aclose()
        if arxiv is None:
            await ax.aclose()
    report.model_requests = LLMCallRepository(session).count() - requests_before
    session.rollback()
    report.seconds = time.monotonic() - started
    log.info(
        "reference_papers_done",
        store=store,
        papers=len(report.lines),
        complete=sum(x.status in COMPLETE for x in report.lines),
        requests=report.requests,
    )
    return report


def _held(known: _Stored | None) -> bool:
    return known is not None and known.full_text


def _check(embedder: Embedder) -> None:
    """Load the model now: a missing one must stop the run before a paper is stored."""
    try:
        embedder.encode(["check"])
    except OSError as exc:
        raise FulltextError(
            f"the embedding model {embedder.model_name!r} could not be loaded; it must be "
            "cached locally. Nothing was asked or stored"
        ) from exc


def _line(paper: ReferencePaper, known: _Stored | None, dto: PaperDTO | None) -> ReferenceLine:
    """What arXiv says now, else what is stored. A stored paper's own version is the one used."""
    line = ReferenceLine(paper.arxiv_id, paper.reviewed, "failed", in_database=known is not None)
    if known is not None:
        line.title, line.authors, line.version = known.title, known.authors, known.version
        line.licence = known.licence
    if dto is not None:
        line.title, line.authors = dto.title, tuple(a.name for a in dto.authors)
        if known is None:
            line.version = dto.version
    return line


async def _paper(
    session: Session,
    html: ArxivHtmlClient,
    licences: OaiPmhClient,
    line: ReferenceLine,
    dto: PaperDTO | None,
    embedder: Embedder | None,
    stamp: datetime,
) -> None:
    """One paper, its outcome written to `line`. With an embedder it is stored, else only looked
    at. No transaction is open while fetching or embedding."""
    store = embedder is not None
    if store and not line.in_database:
        assert dto is not None
        if not _insert(session, dto, line):
            return
    assert line.version is not None
    target = FulltextTarget(line.arxiv_id, line.version)
    outcome = await fetch_document(html, licences, target, line.title or "")
    if isinstance(outcome, FetchedDocument):
        line.licence = outcome.licence
        line.passages = len(outcome.document.passages)
        if embedder is None:
            line.status = "available"
            return
        (vectors,) = embed_passages(embedder, [outcome.document])
        outcome = store_document(session, outcome, vectors, embedder.model_name, stamp)
    line.status, line.detail = outcome.status, outcome.detail
    if outcome.status == "no_html":
        await _abstract_only(session, licences, line, store=store, stamp=stamp)


async def _metadata(
    ax: ArxivClient,
    html: ArxivHtmlClient,
    papers: Sequence[ReferencePaper],
    report: ReferenceReport,
) -> dict[str, PaperDTO]:
    """arXiv's record of each paper. A failure is a warning, after which nothing is asked."""
    if not papers:
        return {}
    try:
        return {p.id: p for p in await ax.fetch_ids([p.arxiv_id for p in papers])}
    except ArxivError as exc:
        if isinstance(exc, ArxivHTTPError) and exc.status_code in (403, 429):
            html.gate.refuse(ARXIV_GROUP, exc.status_code)
        report.warnings.append(f"arXiv id lookup failed: {exc}")
        return {}


def _insert(session: Session, dto: PaperDTO, line: ReferenceLine) -> bool:
    """Store a new paper in its own transaction; a stored paper is never updated."""
    repository = PaperRepository(session)
    try:
        result = repository.insert_missing([dto])
        session.commit()
    except IntegrityError:
        session.rollback()
        line.status, line.detail = "failed", "the paper could not be stored"
        return False
    if result.failed:
        line.status, line.detail = "failed", "the paper could not be stored"
        return False
    line.paper_inserted = bool(result.inserted)
    if result.skipped:  # another run stored it meanwhile: its version is the one that counts
        (row,) = repository.get_by_ids([dto.id])
        line.version = row.latest_version
        session.rollback()
        if line.version is None:
            line.status, line.detail = "no_version", "no version to fetch"
            return False
    return True


async def _abstract_only(
    session: Session, licences: OaiPmhClient, line: ReferenceLine, *, store: bool, stamp: datetime
) -> None:
    """The licence of a paper with no HTML: `make fulltext` asks for one only with HTML."""
    if line.licence is not None:
        return
    try:
        line.licence = await licences.paper_licence(line.arxiv_id)
    except SourceError as exc:
        if isinstance(exc, HostStopped):  # as `fetch_document` names it
            line.status = "refused" if isinstance(exc, SourceRefused) else "unavailable"
        else:
            line.status = "failed"
        line.detail = f"no arXiv HTML; licence: {exc}"
        return
    if store:
        try:
            PaperExternalRepository(session).record_licence(
                line.arxiv_id, line.licence, fetched_at=stamp
            )
            session.commit()
        except IntegrityError:
            session.rollback()
            line.status, line.detail = "failed", "the licence could not be stored"
