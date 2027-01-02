"""What the Timeline adds to a landscape (`GET /api/landscapes/{slug}/history`), on a landscape
built by the real stages. Reference lists and foundations are stored by hand: OpenAlex is never
asked."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, select
from sqlalchemy.orm import Session

from app.storage.models import Insight, Job, Topic
from app.storage.repositories import (
    FoundationRecord,
    PaperExternalRepository,
    PaperReferenceRepository,
    PaperRepository,
    ReferenceRecord,
    TopicFoundationRepository,
)
from tests.factories import make_dto
from tests.test_api import NOT_FOUND, api, assert_problem, build, fresh_structlog

__all__ = ["api", "fresh_structlog"]

URL = "/api/landscapes/rag/history"
OUTSIDE = "2009.00077"


def ref(
    wid: str, title: str | None, year: int | None = 2020, arxiv: str | None = None
) -> ReferenceRecord:
    return ReferenceRecord(wid, arxiv, None, title, year)


def found(
    rank: int, wid: str, title: str, paper: str | None = None, count: int = 9
) -> FoundationRecord:
    return FoundationRecord(wid, paper, title, 2020, count, rank)


def seed(engine: Engine, ids: list[str], on_map_title: str) -> None:
    """Papers 1 to 4 have a reference list. The stored counts (9) are wrong on purpose."""
    with Session(engine) as session:
        PaperRepository(session).upsert_many(
            [make_dto(77, title="The First Retrieval Work").model_copy(update={"id": OUTSIDE})]
        )
        lists = PaperReferenceRepository(session)
        lists.replace(ids[0], [ref("W1", "The first retrieval work", arxiv=OUTSIDE)])
        # The published copy, with no arXiv id: the same title, a year apart.
        lists.replace(ids[1], [ref("W9", "The First Retrieval Work.", 2021), ref("W2", "BM25")])
        # The same title far apart in time is another work.
        lists.replace(
            ids[2], [ref("W8", "The first retrieval work", 2001), ref("W2", "BM25"), ref("W4", "x")]
        )
        lists.replace(ids[3], [ref("W2", "BM25"), ref("W3", on_map_title), ref("W5", None)])
        lists.replace(ids[4], [ref("W3", on_map_title)])
        topic = session.scalar(select(Topic).where(Topic.slug == "rag"))
        assert topic is not None
        TopicFoundationRepository(session).replace(
            topic.id,
            [
                found(1, "W1", "The first retrieval work", OUTSIDE),
                found(2, "W2", "BM25"),
                found(3, "W3", on_map_title, ids[0]),
                found(4, "W4", "Cited once"),
            ],
            rule_version="foundations_v2",
            built_at=datetime(2026, 12, 6, tzinfo=UTC),
        )
        session.commit()


async def test_cited_works_are_counted_over_the_papers_of_the_version_shown(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)
    doc = api.get("/api/landscapes/rag").json()
    papers = sorted(doc["papers"], key=lambda p: p["rank"])
    ids = [p["paper_id"] for p in papers]
    empty = api.get(URL).json()
    assert (empty["slug"], empty["version"]) == ("rag", 1)
    assert empty["papers_with_references"] == [] and empty["cited_works"] == []
    assert empty["map_citations"] == []

    seed(db_engine, ids, papers[0]["title"])
    body = api.get(URL).json()
    assert body["papers_with_references"] == ids[:5]
    # Most cited first; a work on the map (W3) and one cited by a single paper (W4) are left out.
    bm25, first = body["cited_works"]
    assert (bm25["id"], bm25["cited_by"]) == ("W2", ids[1:4])
    assert (bm25["arxiv_id"], bm25["published_at"], bm25["year"]) == (None, None, 2020)
    assert (first["id"], first["cited_by"], first["arxiv_id"]) == ("W1", ids[:2], OUTSIDE)
    detail = api.get(f"/api/papers/{OUTSIDE}").json()["paper"]
    assert (first["title"], first["year"]) == ("The First Retrieval Work", detail["year"])
    assert first["published_at"] == detail["published_at"]


async def test_papers_of_the_map_that_cite_each_other_are_found_by_the_same_match(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)
    doc = api.get("/api/landscapes/rag").json()
    papers = sorted(doc["papers"], key=lambda p: p["rank"])
    ids = [p["paper_id"] for p in papers]
    title, year = papers[0]["title"], papers[0]["year"]
    with Session(db_engine) as session:
        lists = PaperReferenceRepository(session)
        # Itself, and twice the same paper: by its arXiv id, and a published copy by its title.
        lists.replace(ids[0], [ref("W1", title, year, ids[0]), ref("W2", "x", year, ids[1])])
        lists.replace(ids[1], [ref("W1", title, year, ids[0]), ref("W3", f"{title}.", year)])
        lists.replace(ids[2], [ref("W3", title.upper(), year + 1)])
        # Another arXiv id beats an equal title, and so do years far apart.
        lists.replace(ids[3], [ref("W4", title, year, "1901.00001"), ref("W5", title, year - 9)])
        # OpenAlex's own id for the paper.
        PaperExternalRepository(session).record_openalex(
            ids[5],
            openalex_id="W77",
            cited_by_count=3,
            fetched_at=datetime(2026, 12, 6, tzinfo=UTC),
        )
        lists.replace(ids[4], [ref("W77", None, None)])
        session.commit()
    found = api.get(URL).json()["map_citations"]
    assert found == [
        {"citing": ids[a], "cited": ids[b]} for a, b in ((0, 1), (1, 0), (2, 0), (4, 5))
    ]


async def test_every_claim_comes_with_the_papers_own_sentence(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)
    doc = api.get("/api/landscapes/rag").json()
    claims = api.get(URL).json()["claims"]
    ranked = sorted(doc["papers"], key=lambda p: p["rank"])
    assert [c["paper_id"] for c in claims] == [p["paper_id"] for p in ranked]
    shown = [(c["paper_id"], c[k]) for c in claims for k in ("problem", "new") if c[k]]
    assert shown
    for paper_id, claim in shown:
        paper = api.get(f"/api/papers/{paper_id}").json()["paper"]
        assert claim["text"] and claim["sentences"]
        for s in claim["sentences"]:
            assert paper[s["source"]][s["char_start"] : s["char_end"]] == s["text"]


def _rewrite(engine: Engine, paper_id: str, **fields: Any) -> None:
    with Session(engine) as session:
        [row] = session.scalars(select(Insight).where(Insight.paper_id == paper_id))
        for name, value in fields.items():
            setattr(row, name, value)
        session.commit()


async def test_a_claim_without_its_sentence_is_dropped(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)

    def of(paper_id: str) -> dict[str, Any]:
        return next(c for c in api.get(URL).json()["claims"] if c["paper_id"] == paper_id)

    paper_id = next(c for c in api.get(URL).json()["claims"] if c["new"])["paper_id"]
    with Session(db_engine) as session:
        [row] = session.scalars(select(Insight).where(Insight.paper_id == paper_id))
        quoted = next(s for s in row.spans if s.field == "contributions[0]")
        row.novelty_claim = "Nothing in the paper says this"
        for span in row.spans:
            if span.field == "novelty_claim":
                span.field = "other"
        expected = (row.contributions[0], quoted.quote)
        session.commit()
    # An unsupported novelty claim gives way to the first contribution, named as what it is.
    new = of(paper_id)["new"]
    assert (new["field"], new["text"]) == ("contribution", expected[0])
    assert expected[1] in new["sentences"][0]["text"]

    _rewrite(db_engine, paper_id, source_hash="older text")
    assert (of(paper_id)["problem"], of(paper_id)["new"]) == (None, None)


async def test_only_the_insight_the_map_was_built_on_is_read(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)
    paper_id = next(c for c in api.get(URL).json()["claims"] if c["new"])["paper_id"]
    with Session(db_engine) as session:
        [job] = session.scalars(select(Job))
        extract = job.checkpoint["extract"]
        row = session.scalar(select(Insight).where(Insight.paper_id == paper_id))
        assert row is not None
        kept = [i for i in extract["insight_ids"] if i != row.id]
        job.checkpoint = {**job.checkpoint, "extract": {**extract, "insight_ids": kept}}
        session.commit()
    after = next(c for c in api.get(URL).json()["claims"] if c["paper_id"] == paper_id)
    assert (after["problem"], after["new"]) == (None, None)


async def test_history_is_read_only_and_typed(
    api: TestClient, db_engine: Engine, tmp_path: Path
) -> None:
    await build(api, db_engine, tmp_path)
    writes: list[str] = []

    @event.listens_for(db_engine, "before_cursor_execute")
    def watch(conn: Any, cursor: Any, statement: str, *args: Any) -> None:
        if statement.lstrip().split(" ")[0].upper() in {"INSERT", "UPDATE", "DELETE"}:
            writes.append(statement)

    assert api.get(URL).status_code == 200
    assert api.get(f"{URL}?version=1").json() == api.get(URL).json()
    assert writes == []
    assert_problem(api.get(f"{URL}?version=9"), 404, NOT_FOUND)
    assert_problem(api.get(f"{URL}?version=0"), 422, "INVALID_REQUEST")
    assert_problem(api.get("/api/landscapes/none/history"), 404, NOT_FOUND)
