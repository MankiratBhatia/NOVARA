"""The five-lesson guide (`app.learn.guide`), its stored drafts and its build. No model request."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.learn.guide import (
    GUIDE_IDS,
    MAX_PASSAGES,
    PER_PAPER,
    Guide,
    is_guide_key,
    pick_passages,
    queries,
)
from app.learn.retrieve import Candidate
from app.pipeline.course_build import CourseBuildReport, build_course
from app.pipeline.draft_store import FileDraftStore
from tests.learn_a4_model import Scripted, block, invalid, lesson_reply
from tests.test_course_build import NOW, embedder
from tests.test_course_build_model import (  # noqa: F401  (fixtures)
    by_purpose,
    data,
    settings_for,
    stored,
)

LONG = "a sentence about how the method works in practice, long enough to be a real passage. "


def passage(n: int, paper: str, text: str = LONG) -> Candidate:
    return Candidate(paper_id=paper, text=text, passage_id=n, source_id=1)


# ---------------------------------------------------------------------------------- shape
def test_the_guide_is_five_lessons_in_order() -> None:
    entries = Guide().entries("rag", "retrieval augmented generation")
    assert list(entries) == [f"rag/{i}" for i in GUIDE_IDS] and len(entries) == 5
    outline = Guide().outline("rag")
    assert [k for keys in outline.parts.values() for k in keys] == list(entries)
    assert all(is_guide_key(k) for k in entries) and not is_guide_key("rag/overview")


@pytest.mark.parametrize("name", ["transformers", "x" * 200, "two\nlines"])
def test_names_fit_one_line_and_the_briefs_limits(name: str) -> None:
    for entry in Guide().entries("t", name).values():
        assert len(entry.aim) <= 300 and len(entry.title) <= 120
        assert "{t}" not in entry.aim + entry.title and "\n" not in entry.aim + entry.title
        assert all("{t}" not in q and "\n" not in q for q in queries(entry.key, name))


def test_a_lesson_is_the_same_whichever_others_are_built() -> None:
    one = Guide((GUIDE_IDS[2],))
    key = f"rag/{GUIDE_IDS[2]}"
    assert one.entries("rag", "RAG")[key] == Guide().entries("rag", "RAG")[key]
    assert one.sha256 != Guide().sha256


@pytest.mark.parametrize("lessons", [(), ("nope",), (GUIDE_IDS[0], GUIDE_IDS[0])])
def test_a_guide_needs_known_distinct_lessons(lessons: tuple[str, ...]) -> None:
    with pytest.raises(ValueError):
        Guide(lessons)


# ------------------------------------------------------------------------------- passages
def test_passages_are_taken_from_each_query_in_turn() -> None:
    a = [passage(n, f"a{n}") for n in range(3)]
    b = [passage(10 + n, f"b{n}") for n in range(3)]
    assert pick_passages([a, b])[:4] == [a[0], b[0], a[1], b[1]]


def test_passages_are_bounded_spread_and_never_repeated() -> None:
    same = [passage(n, "one") for n in range(9)]
    many = [passage(100 + n, f"p{n}") for n in range(30)]
    picked = pick_passages([same, same, many])
    assert len(picked) == MAX_PASSAGES == len({c.passage_id for c in picked})
    assert sum(c.paper_id == "one" for c in picked) == PER_PAPER


def test_headings_and_reference_entries_are_skipped() -> None:
    good = passage(3, "p")
    found = [passage(1, "p", "Fig. 3"), passage(2, "p", "[93] X. Xu et al., " + LONG), good]
    assert pick_passages([found]) == [good]
    assert pick_passages([[], []]) == []


# ---------------------------------------------------------------------------------- build
def writer(request: Any) -> dict[str, Any]:
    return lesson_reply("A lesson", block("prose", sentences=["This is a plain sentence."]))


def build(
    session: Session, engine: Engine, folder: Path, provider: Scripted, guide: Guide, drafts: Path
) -> CourseBuildReport:
    return build_course(
        "rag",
        session,
        settings=settings_for(engine, folder),
        client_factory=lambda _: provider,
        embedder=embedder(),
        now=NOW,
        guide=guide,
        draft_store=FileDraftStore(drafts),
    )


def lessons_asked(provider: Scripted) -> int:
    return sum(r.purpose == "lesson" for r in provider.requests)


def test_a_guide_is_built_and_no_lesson_is_paid_for_twice(
    stored: Session,  # noqa: F811
    db_engine: Engine,
    data: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    drafts = tmp_path / "drafts"
    first = by_purpose(lesson=writer)
    report = build(stored, db_engine, data, first, Guide(GUIDE_IDS[:1]), drafts)
    assert {r.prompt_version for r in first.requests} == {"guide_lesson_v1", "check_v1"}
    assert list(report.lessons) == [f"rag/{GUIDE_IDS[0]}"] and lessons_asked(first) == 1
    assert report.outline_source == "guide" and report.unwritten == []

    second = by_purpose(lesson=writer)
    report = build(stored, db_engine, data, second, Guide(), drafts)
    assert list(report.lessons) == [f"rag/{i}" for i in GUIDE_IDS]
    assert lessons_asked(second) == 4  # the first lesson came from the store
    assert any(GUIDE_IDS[0] in e and "reused" in e for e in report.events)

    third = by_purpose(lesson=writer)
    assert build(stored, db_engine, data, third, Guide(), drafts).reused
    assert third.requests == []


def test_an_unusable_reply_is_not_stored(
    stored: Session,  # noqa: F811
    db_engine: Engine,
    data: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    drafts = tmp_path / "drafts"
    provider = by_purpose(lesson=lambda _: invalid())
    report = build(stored, db_engine, data, provider, Guide(GUIDE_IDS[:1]), drafts)
    assert report.written == [] and not list(drafts.glob("*.json"))


def test_a_damaged_draft_is_asked_for_again(
    stored: Session,  # noqa: F811
    db_engine: Engine,
    data: Path,  # noqa: F811
    tmp_path: Path,
) -> None:
    drafts = tmp_path / "drafts"
    build(stored, db_engine, data, by_purpose(lesson=writer), Guide(GUIDE_IDS[:1]), drafts)
    (path,) = drafts.glob("*.json")
    path.write_text("{")
    again = by_purpose(lesson=writer)
    build(stored, db_engine, data, again, Guide(GUIDE_IDS[:2]), drafts)
    assert lessons_asked(again) == 2


def test_a_draft_key_must_be_a_hash(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        FileDraftStore(tmp_path).get("../../etc/passwd")
