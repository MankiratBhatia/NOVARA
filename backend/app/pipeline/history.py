"""What a landscape's Timeline adds to the document (read-only).

Two things the document does not hold, for the papers of one stored version:

- **The works these papers cite most.** Which works is decided by the topic's stored
  foundations (`app.pipeline.foundations`, rule `foundations_v2`). Who cites them is worked out
  again here from the stored reference lists of *this version's* papers, because the stored
  count was taken on the map of the day the foundations were built. The match is the rule's own:
  the same OpenAlex id, the same arXiv id, or, for a reference without an arXiv id, the same
  title key with close years. A work that is itself on the map, or that fewer than
  `MIN_CITING` of its papers cite, is left out. Reference lists are incomplete, so every count
  is a minimum; `papers_with_references` names the papers whose list is known at all.
- **What each paper says it is about.** The problem it takes on and what it says is new, from
  the insight the landscape was built on, each with the whole sentence it was read from. A
  claim whose sentence cannot be shown is dropped, never shown without it. A paper that
  states nothing new has its first contribution instead, and `field` says which it is.

Writes nothing, fetches nothing and changes no stored rule: the timeline of the document
(`app.landscape.timeline`) is untouched.

Layering: pipeline.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.graph.dto import LinkSentenceDTO
from app.ingestion.text_clean import title_key
from app.landscape.dto import LandscapeDTO
from app.pipeline.foundations import as_utc
from app.pipeline.link_evidence import sentence_around
from app.sources.citations import years_close
from app.storage.models import Insight, InsightStatus, Job, Paper, PaperReference, TopicFoundation
from app.storage.repositories import (
    PaperReferenceRepository,
    PaperRepository,
    TopicFoundationRepository,
    TopicRepository,
    insight_source_hash,
)

MIN_CITING = 2

ClaimField = Literal["problem", "novelty_claim", "contribution"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CitedWorkDTO(_Frozen):
    """A work outside the map that several of its papers cite."""

    id: str = Field(description="OpenAlex work id.")
    arxiv_id: str | None = Field(description="Set when NOVARA holds the work's abstract.")
    title: str
    published_at: datetime | None = Field(description="arXiv's date; null when not on arXiv.")
    year: int | None
    cited_by: list[str] = Field(description="Papers of this map whose known list has it, by rank.")


class ClaimDTO(_Frozen):
    field: ClaimField
    text: str = Field(description="The statement as extracted, in the model's words.")
    sentences: list[LinkSentenceDTO] = Field(
        min_length=1, description="The paper's own sentences it was read from."
    )


class PaperClaimsDTO(_Frozen):
    paper_id: str
    problem: ClaimDTO | None
    new: ClaimDTO | None


class HistoryDTO(_Frozen):
    slug: str
    version: int
    papers_with_references: list[str] = Field(
        description="Papers of this map whose reference list is known, by rank."
    )
    cited_works: list[CitedWorkDTO] = Field(description="Most cited by these papers first.")
    claims: list[PaperClaimsDTO] = Field(description="One entry per paper of the map, by rank.")


def _cites(reference: PaperReference, work: TopicFoundation, key: str) -> bool:
    if reference.cited_openalex_id == work.openalex_id:
        return True
    if reference.cited_arxiv_id is not None:
        return reference.cited_arxiv_id == work.paper_id
    return (
        key != ""
        and title_key(reference.cited_title or "") == key
        and years_close(reference.cited_year, work.year)
    )


def _cited_works(
    session: Session, doc: LandscapeDTO, order: list[str]
) -> tuple[list[str], list[CitedWorkDTO]]:
    topic = TopicRepository(session).get_by_slug(doc.slug)
    references = PaperReferenceRepository(session).for_papers(order)
    known = {r.citing_paper_id for r in references}
    with_lists = [p for p in order if p in known]
    if topic is None:
        return with_lists, []
    works = TopicFoundationRepository(session).for_topic(topic.id)
    stored = {
        p.id: p
        for p in PaperRepository(session).get_by_ids([w.paper_id for w in works if w.paper_id])
    }
    on_map = set(order)
    map_titles = {title_key(p.title) for p in doc.papers}
    ranked: list[tuple[int, CitedWorkDTO]] = []
    for work in works:
        key = title_key(work.title)
        if work.paper_id in on_map or key in map_titles:
            continue
        citing = {r.citing_paper_id for r in references if _cites(r, work, key)}
        if len(citing) < MIN_CITING:
            continue
        paper = stored.get(work.paper_id) if work.paper_id is not None else None
        published = as_utc(paper.published_at) if paper is not None else None
        ranked.append(
            (
                work.rank,
                CitedWorkDTO(
                    id=work.openalex_id,
                    arxiv_id=paper.id if paper is not None else None,
                    title=paper.title if paper is not None else work.title,
                    published_at=published,
                    year=published.year if published is not None else work.year,
                    cited_by=[p for p in order if p in citing],
                ),
            )
        )
    ranked.sort(key=lambda item: (-len(item[1].cited_by), item[0]))
    return with_lists, [work for _, work in ranked]


def _claim(row: Insight, paper: Paper, field: ClaimField, name: str, text: str) -> ClaimDTO | None:
    sentences: dict[tuple[str, int, int], LinkSentenceDTO] = {}
    for span in sorted(row.spans, key=lambda s: (s.source.value, s.char_start, s.id)):
        if span.field != name:
            continue
        shown = sentence_around(span, paper)
        if shown is not None:
            sentences.setdefault((shown.source, shown.char_start, shown.char_end), shown)
    if not text.strip() or not sentences:
        return None
    return ClaimDTO(field=field, text=text, sentences=list(sentences.values()))


def _new(row: Insight, paper: Paper) -> ClaimDTO | None:
    if row.novelty_claim is not None:
        claim = _claim(row, paper, "novelty_claim", "novelty_claim", row.novelty_claim)
        if claim is not None:
            return claim
    for index, text in enumerate(row.contributions):
        claim = _claim(row, paper, "contribution", f"contributions[{index}]", text)
        if claim is not None:
            return claim
    return None


def _claims(session: Session, doc: LandscapeDTO, order: list[str]) -> list[PaperClaimsDTO]:
    job = session.get(Job, UUID(doc.job_id)) if doc.job_id is not None else None
    extract = job.checkpoint.get("extract") if job is not None else None
    ids = extract.get("insight_ids", []) if isinstance(extract, dict) else []
    usable = {p.paper_id for p in doc.papers if p.usable}
    papers = {p.id: p for p in PaperRepository(session).get_by_ids(order)}
    rows = {
        row.paper_id: row
        for row in session.scalars(
            select(Insight).where(Insight.id.in_(ids)).options(selectinload(Insight.spans))
        )
        if row.paper_id in usable and row.status is InsightStatus.OK
    }
    out: list[PaperClaimsDTO] = []
    for paper_id in order:
        row, paper = rows.get(paper_id), papers.get(paper_id)
        problem = new = None
        # Offsets of an insight read from an older text no longer point into this one.
        if (
            row is not None
            and paper is not None
            and row.source_hash == insight_source_hash(paper.title, paper.abstract)
        ):
            if row.problem is not None:
                problem = _claim(row, paper, "problem", "problem", row.problem)
            new = _new(row, paper)
        out.append(PaperClaimsDTO(paper_id=paper_id, problem=problem, new=new))
    return out


def landscape_history(session: Session, doc: LandscapeDTO) -> HistoryDTO:
    order = [p.paper_id for p in sorted(doc.papers, key=lambda p: p.rank)]
    with_lists, works = _cited_works(session, doc, order)
    return HistoryDTO(
        slug=doc.slug,
        version=doc.version,
        papers_with_references=with_lists,
        cited_works=works,
        claims=_claims(session, doc, order),
    )
