"""The sentence behind each stored link (read-only), on a real graph build."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import structlog
from sqlalchemy.orm import Session

from app.graph.dto import GraphEvidenceDTO, LinkEvidenceDTO
from app.pipeline.graph_view import load_topic_graph
from app.pipeline.link_evidence import link_evidence
from app.storage.models import ConceptAlias, EvidenceSource, Insight, InsightStatus, Paper
from app.storage.repositories import PaperRepository, SpanRecord, TopicRepository
from tests.factories import make_dto
from tests.test_graph_pipeline import (
    PIDS,
    concept,
    content,
    extract_job,
    run,
    save,
    settings,
    snapshot,
)

FIRST = "Long documents are slow to search."
SECOND = "SparseRAG pairs BM25 with a reader for QA, and improves on DPR."
THIRD = "It is tested on MS MARCO."
ABSTRACT = f"{FIRST} {SECOND} {THIRD}"


@pytest.fixture(autouse=True)
def fresh_structlog() -> None:
    structlog.reset_defaults()


def quote(field: str, text: str, abstract: str = ABSTRACT) -> SpanRecord:
    at = abstract.index(text)
    return SpanRecord(field, text, EvidenceSource.ABSTRACT, at, at + len(text), 1.0)


def seed(session: Session, *, second: str = "We study BM25 for QA.", **fields: Any) -> None:
    """Paper 1 (every kind of link) and paper 2 (shares BM25 and question answering), whose
    title is what paper 1 builds on."""
    papers = [
        make_dto(1, abstract=ABSTRACT),
        make_dto(2, title="Dense Passage Retrieval", abstract=second),
    ]
    PaperRepository(session).upsert_many(papers)
    TopicRepository(session).get_or_create("rag", "RAG", [])
    session.commit()
    one = {
        "method_name": "SparseRAG",
        "techniques": ["BM25"],
        "tasks": ["QA"],
        "datasets": ["MS MARCO"],
        "builds_on": ["Dense Passage Retrieval"],
        "spans": [
            quote("method_name", "SparseRAG"),
            quote("techniques[0]", "pairs BM25 with a reader"),
            quote("tasks[0]", "for QA"),
            quote("datasets[0]", "tested on MS MARCO"),
            quote("builds_on[0]", "improves on DPR"),
        ],
        **fields,
    }
    two = content(
        method_name="Dense Passage Retrieval",
        techniques=["BM25"],
        tasks=["question answering"],
        spans=[
            SpanRecord("method_name", "Dense Passage", EvidenceSource.TITLE, 0, 13, 1.0),
            quote("techniques[0]", "BM25", second),
        ],
    )
    ids = [save(session, PIDS[0], content(**one)), save(session, PIDS[1], two)]
    extract_job(session, ids, "none")
    run(session)


def evidence(session: Session, aliases: Path | None = None) -> GraphEvidenceDTO:
    graph = load_topic_graph("rag", session, settings=settings())
    return link_evidence(session, graph, aliases or settings().concept_aliases_path)


def link(found: GraphEvidenceDTO, paper: int, target: str, relation: str) -> LinkEvidenceDTO:
    source = f"paper:{PIDS[paper - 1]}"
    [one] = [
        e for e in found.links if (e.source, e.target, e.relation) == (source, target, relation)
    ]
    return one


def node(session: Session, norm: str) -> str:
    return f"concept:{concept(session, norm).id}"


def test_each_link_gives_the_whole_sentence_around_its_quote(db_session: Session) -> None:
    seed(db_session)
    before = snapshot(db_session)
    found = evidence(db_session)
    assert snapshot(db_session) == before  # read-only

    graph = load_topic_graph("rag", db_session, settings=settings())
    stored = [(e.source, e.target, e.relation) for e in graph.edges if not e.derived]
    assert [(e.source, e.target, e.relation) for e in found.links] == stored

    bm25 = link(found, 1, node(db_session, "bm25"), "USES")
    [sentence] = bm25.sentences
    assert sentence.text == SECOND and sentence.source == "abstract"
    assert ABSTRACT[sentence.char_start : sentence.char_end] == SECOND
    quoted = ABSTRACT[sentence.quote_start : sentence.quote_end]
    assert quoted == "pairs BM25 with a reader"


def test_a_merged_name_still_finds_its_sentence(db_session: Session) -> None:
    seed(db_session)
    qa = link(evidence(db_session), 1, node(db_session, "question answering"), "ADDRESSES")
    assert qa.read_as == ["QA"]  # the alias file, not likeness, says this is the concept
    assert [s.text for s in qa.sentences] == [SECOND]


def test_a_link_between_papers_has_its_sentence(db_session: Session) -> None:
    seed(db_session)
    between = [e for e in evidence(db_session).links if e.target.startswith("paper:")]
    [one] = between
    assert (one.source, one.target) == (f"paper:{PIDS[0]}", f"paper:{PIDS[1]}")
    assert one.read_as == ["Dense Passage Retrieval"]
    assert [s.text for s in one.sentences] == [SECOND]


def test_a_quote_from_the_title_shows_the_title(db_session: Session) -> None:
    seed(db_session)
    found = evidence(db_session)
    intro = link(found, 2, node(db_session, "dense passage retrieval"), "INTRODUCES")
    assert [(s.source, s.text) for s in intro.sentences] == [("title", "Dense Passage Retrieval")]


def test_a_quote_across_two_sentences_shows_both(db_session: Session) -> None:
    across = "for QA, and improves on DPR. It is tested"
    seed(db_session, spans=[quote("tasks[0]", across)])
    qa = link(evidence(db_session), 1, node(db_session, "question answering"), "ADDRESSES")
    assert [s.text for s in qa.sentences] == [f"{SECOND} {THIRD}"]


def test_a_field_without_a_quote_gives_no_sentence(db_session: Session) -> None:
    seed(db_session)
    qa = link(evidence(db_session), 2, node(db_session, "question answering"), "ADDRESSES")
    assert qa.read_as == ["question answering"] and qa.sentences == []


def test_changed_paper_text_or_an_unusable_insight_gives_no_sentence(db_session: Session) -> None:
    seed(db_session)
    bm25 = node(db_session, "bm25")
    paper = db_session.get(Paper, PIDS[0])
    assert paper is not None
    paper.abstract = f"New. {ABSTRACT}"
    row = db_session.query(Insight).filter_by(paper_id=PIDS[1]).one()
    row.status = InsightStatus.UNUSABLE
    db_session.flush()
    found = evidence(db_session)
    for n in (1, 2):
        assert link(found, n, bm25, "USES").sentences == []
        assert link(found, n, bm25, "USES").read_as == []


def test_a_link_no_rule_gives_any_more_says_so(db_session: Session, tmp_path: Path) -> None:
    seed(db_session)
    db_session.query(ConceptAlias).delete()
    empty = tmp_path / "aliases.yaml"
    empty.write_text("version: 1\nconcepts: {}\n", encoding="utf-8")
    found = evidence(db_session, empty)
    qa = link(found, 1, node(db_session, "question answering"), "ADDRESSES")
    assert qa.read_as == [] and qa.sentences == []  # never matched by likeness
    assert link(found, 1, node(db_session, "bm25"), "USES").sentences
