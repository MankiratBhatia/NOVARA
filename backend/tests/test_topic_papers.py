"""Papers ruled in or out of a topic by hand (`data/topic_papers.yaml`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from app.core.topic_papers import TopicPapers, topic_papers
from app.ml.embedder import Embedder
from app.pipeline import rank as rank_module
from app.pipeline.rank import rank_topic
from app.ranking.ranker import PINNED_REASON, Ranker
from app.storage.models import PaperRole
from app.storage.repositories import PaperRepository
from tests.factories import make_dto
from tests.test_rank_pipeline import CONFIG, MODEL, FakeBackend, seed_topic
from tests.test_ranker import NOW, QUERY, cand, ids, unit


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "topic_papers.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_committed_file_corrects_transformers_and_nothing_else() -> None:
    ruled = topic_papers("transformers")
    assert ruled.include == ("1706.03762",)
    assert {"0908.2901", "2408.04040"} <= ruled.exclude
    assert topic_papers("rag") == TopicPapers()


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("t:\n  include: [1706.03762]\n", "quotes"),
        ('t:\n  include: ["1"]\n  exclude: ["1"]\n', "both"),
        ('t:\n  only: ["1"]\n', "unknown keys"),
    ],
)
def test_a_faulty_file_is_refused(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        topic_papers("t", write(tmp_path, text))


def test_a_pinned_paper_comes_first_and_the_rest_keep_the_rules() -> None:
    pool = [cand(1, unit(1, 0, 0)), cand(2, unit(0.9, 0.4, 0)), cand(3, unit(0, 0, 1))]
    ranker = Ranker(CONFIG)
    plain = ranker.rank(["q"], QUERY[None, :], pool, now=NOW, k=2)
    assert "2401.00003" not in ids(plain)
    result = ranker.rank(
        ["q"], QUERY[None, :], pool, now=NOW, k=2, pinned=["2401.00003", "9999.00001"]
    )
    assert ids(result) == ["2401.00003", "2401.00001"]
    assert result.papers[0].role is PaperRole.SEMINAL
    assert result.papers[0].breakdown.foundation == PINNED_REASON


def test_ranking_a_topic_applies_its_entry(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    PaperRepository(db_session).upsert_many([make_dto(50)])  # stored, but not in the pool
    seed_topic(db_session, "dpo", 3)
    ruled = TopicPapers(("2401.00050", "9999.00001"), frozenset({"2401.00002"}))
    monkeypatch.setattr(rank_module, "topic_papers", lambda slug: ruled)
    report = rank_topic(
        "dpo", db_session, embedder=Embedder(MODEL, backend=FakeBackend()), config=CONFIG
    )
    chosen = [p.paper_id for p in report.result.papers]
    assert chosen[0] == "2401.00050"
    assert set(chosen) == {"2401.00050", "2401.00001", "2401.00003"}
