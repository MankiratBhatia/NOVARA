"""The beginner's courses over HTTP: what is served, and what is held back.

The committed Transformers journey is served from a temporary folder over a migrated temporary
database. Its stored passages hold exactly the quotes the lessons use, under the passage ids the
lessons name, so the real checks run. No network, no model, never `data/app.db`.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.learn.journey.models import Calculation, Formula, Paper, SymbolMeaning
from app.learn.journey.view import MathNode, block_view, math, readable, shown_number
from app.main import create_app
from app.pipeline.journey import load_lessons, load_plan
from app.storage.models import Passage, PassageKind, Source, SourceKind
from app.storage.repositories import PaperRepository
from tests.factories import make_dto

JOURNEYS = Path(__file__).resolve().parents[2] / "data" / "curriculum" / "journeys"
TOPIC = "transformers"
FOUNDING = "1706.03762"
QUOTING = "how-a-word-finds-words"  # its quote is from passage 16753


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    root = tmp_path / "data" / "curriculum" / "journeys"
    shutil.copytree(JOURNEYS / TOPIC, root / TOPIC)
    return root


def store(session: Session, root: Path) -> None:
    """One paper with every passage the plan names; a passage holds its lessons' quotes."""
    plan = load_plan(root, TOPIC)
    texts: dict[int, list[str]] = {
        int(name[1:]): [] for lesson in plan.lessons for name in lesson.passages
    }
    for lesson in load_lessons(root, plan).values():
        for block in lesson.blocks:
            if isinstance(block, Paper):
                texts.setdefault(int(block.source[1:]), []).append(block.quote)
    paper = make_dto(1, id=FOUNDING, title="Attention Is All You Need")
    PaperRepository(session).upsert_many([paper])
    source = Source(
        kind=SourceKind.ARXIV_HTML,
        paper_id=FOUNDING,
        url=f"https://arxiv.org/html/{FOUNDING}",
        version_label="v1",
        licence="test",
        title=paper.title,
        text="",
        sha256="0" * 64,
        parser_version="test",
        fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    parts, at = [], 0
    for idx, (passage_id, quotes) in enumerate(sorted(texts.items())):
        text = " ".join(quotes) or f"Passage number {idx} of the paper."
        source.passages.append(
            Passage(
                id=passage_id,
                idx=idx,
                section_path="1 Introduction",
                kind=PassageKind.PARAGRAPH,
                text=text,
                char_start=at,
                char_end=at + len(text),
            )
        )
        parts.append(text)
        at += len(text) + 2
    source.text = "\n\n".join(parts)
    session.add(source)
    session.commit()


@pytest.fixture
def api(db_engine: Engine, folder: Path) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=db_engine.url.render_as_string(hide_password=False),
        data_dir=folder.parents[1],
    )
    with TestClient(create_app(settings)) as client:
        yield client


def lesson(api: TestClient, lesson_id: str) -> dict[str, Any]:
    response = api.get(f"/api/journeys/{TOPIC}/lessons/{lesson_id}")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def problem(response: Any, code: str) -> None:
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == code


def test_the_course_is_served_in_order_with_its_checked_quotes(
    db_session: Session, folder: Path, api: TestClient
) -> None:
    store(db_session, folder)
    plan = load_plan(folder, TOPIC)

    assert api.get("/api/journeys").json() == [
        {"slug": TOPIC, "title": "Transformers", "lessons": 10}
    ]
    outline = api.get(f"/api/journeys/{TOPIC}").json()
    assert [x["id"] for x in outline["lessons"]] == [x.id for x in plan.lessons]
    assert [x["number"] for x in outline["lessons"]] == list(range(1, 11))
    assert "Written by an AI" in outline["notice"]
    assert {b["label"] for b in outline["basics"]} == {
        c.label for c in plan.concepts if c.basics is not None
    }

    written = load_lessons(folder, plan)
    for planned in plan.lessons:
        body = lesson(api, planned.id)
        source = written[planned.id]
        assert [b["id"] for b in body["blocks"]] == [b.id for b in source.blocks]
        assert [t["meaning"] for t in body["terms"]] == [t.meaning for t in source.terms]
        for sent, block in zip(body["blocks"], source.blocks, strict=True):
            if isinstance(block, Paper):
                assert sent["quote"] == block.quote
                assert (sent["paper_id"], sent["title"], sent["year"]) == (
                    FOUNDING,
                    "Attention Is All You Need",
                    2024,
                )


def test_a_calculation_comes_with_its_results_as_text(
    db_session: Session, folder: Path, api: TestClient
) -> None:
    store(db_session, folder)
    source = load_lessons(folder, load_plan(folder, TOPIC))[QUOTING]
    shares, blend = (b for b in source.blocks if isinstance(b, Calculation))
    sent = {b["id"]: b for b in lesson(api, QUOTING)["blocks"]}

    bars = sent[shares.id]
    assert [i["shown_result"] for i in bars["items"]] == [
        f"{i['result']:.{shares.decimals}f}" for i in bars["items"]
    ]
    assert sum(i["result"] for i in bars["items"]) == pytest.approx(1)
    mixed = sent[blend.id]
    assert mixed["shares"] is True
    for column, total in enumerate(mixed["total"]["values"]):
        assert total == pytest.approx(
            sum(i["weight"] * i["values"][column] for i in mixed["items"])
        )


def test_a_lesson_whose_quote_is_not_in_its_paper_is_held_back(
    db_session: Session, folder: Path, api: TestClient
) -> None:
    store(db_session, folder)
    assert api.get(f"/api/journeys/{TOPIC}/lessons/{QUOTING}").status_code == 200
    path = folder / TOPIC / "lessons" / f"{QUOTING}.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    block = next(b for b in document["blocks"] if b["kind"] == "paper")
    block["quote"] = "Attention solves every problem in language."
    path.write_text(yaml.safe_dump(document), encoding="utf-8")

    problem(api.get(f"/api/journeys/{TOPIC}/lessons/{QUOTING}"), "LESSON_NOT_FOUND")
    lessons = api.get(f"/api/journeys/{TOPIC}").json()["lessons"]
    assert QUOTING not in {x["id"] for x in lessons}
    assert [x["number"] for x in lessons] == [1, 2, 4, 5, 6, 7, 8, 9, 10]


def test_nothing_is_served_until_the_papers_are_stored(
    db_session: Session, folder: Path, api: TestClient
) -> None:
    assert api.get("/api/journeys").json() == []
    problem(api.get(f"/api/journeys/{TOPIC}"), "JOURNEY_NOT_FOUND")
    store(db_session, folder)
    assert api.get(f"/api/journeys/{TOPIC}").status_code == 200


def test_a_broken_file_hides_the_course_and_not_the_service(
    db_session: Session, folder: Path, api: TestClient
) -> None:
    store(db_session, folder)
    (folder / TOPIC / "plan.yaml").write_text("topic: [", encoding="utf-8")
    assert api.get("/api/journeys").json() == []
    problem(api.get(f"/api/journeys/{TOPIC}"), "JOURNEY_NOT_FOUND")


@pytest.mark.parametrize("slug", ["no-such-topic", "curriculum"])
def test_an_unknown_course_is_a_404(api: TestClient, slug: str) -> None:
    problem(api.get(f"/api/journeys/{slug}"), "JOURNEY_NOT_FOUND")
    problem(api.get(f"/api/journeys/{slug}/lessons/x"), "JOURNEY_NOT_FOUND")


@pytest.mark.parametrize("path", ["..", "UPPER", "a b", "x" * 49])
def test_a_name_that_is_not_a_slug_never_reaches_the_folder(api: TestClient, path: str) -> None:
    assert api.get(f"/api/journeys/{path}").status_code in (404, 422)


# ------------------------------------------------------------------------- small pieces
def test_a_formula_is_a_tree_of_known_elements() -> None:
    from app.learn.format3.expressions import parse_general

    source = "z = sum(i = 1 .. n, w_i * v_i)"
    made = math(parse_general(source), source)
    assert made.source == source and made.tree.tag == "math"

    def texts(node: MathNode) -> str:
        return (node.text or "") + "".join(texts(c) for c in node.children)

    assert texts(made.tree) == "z=∑i=1nwivi"
    with pytest.raises(ValueError):
        MathNode.model_validate({"tag": "script", "text": "x", "children": []})


def test_a_formulas_list_shows_exp_by_its_name() -> None:
    block = Formula(
        id="f",
        layer="core",
        kind="formula",
        question="What does it answer?",
        expression="p = exp(z)",
        symbols=[SymbolMeaning(symbol=s, meaning="Its meaning.") for s in ("p", "z", "exp")],
        sentences=["It grows with z."],
    )
    shown = block_view(block, load_plan(JOURNEYS, "transformers"), {})
    assert [s.symbol.tree.children[0].text for s in shown.symbols] == ["p", "z", "exp"]


def test_numbers_and_quotes_are_shown_plainly() -> None:
    assert [shown_number(v, 2) for v in (2.0, 0.126, -1.5)] == ["2", "0.13", "-1.50"]
    assert readable("values of $d_{k}$, by $2.0$ BLEU .") == "values of d_k, by 2.0 BLEU."
