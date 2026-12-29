"""V2-4a E5: the format 3 stage on a migrated database. No model, no network (the made-up boats
course of `tests/learn_v2_course.py`)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, select, text, update
from sqlalchemy.orm import Session

from app.learn.assemble import VOLATILE
from app.learn.format3.assemble import canonical_bytes, lesson_hash, version_hash, with_review
from app.learn.format3.files import Unreadable
from app.learn.format3.models import Implements
from app.learn.format3.reading import reading_copy
from app.llm.types import LLMRequest
from app.pipeline import course3_build as stage
from app.pipeline import course_build
from app.pipeline.course3_build import MAX_FILE_BYTES, DataReader, load_course3, write_reading_copy
from app.pipeline.course_build import build_course
from app.storage.models import (
    ClaimSupport,
    Course,
    Job,
    JobStatus,
    Lesson,
    LessonClaim,
    LessonReview,
    LLMCall,
    Paper,
    ReviewVerdict,
    SupportMethod,
    Topic,
)
from app.storage.repositories import JobAbandoned, LessonRepository
from tests import learn_v2_course as course
from tests import learn_v2_world as world
from tests.learn_a4_model import Answer, Scripted, check_reply, count_items, fatal, transport
from tests.learn_v2_lesson import OTHER, REFERENCE, code, complexity, prose, research, row
from tests.learn_v2_world import LESSON, LESSON_FILE, PAPER, RECORD, SHARED, SHARED_FILE
from tests.test_course_build import (
    _add_landscape,
    _cli,
    embedder,
    footprint,
    settings_for,
)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    world.write(folder, course.contents())
    return folder


@pytest.fixture
def stored(db_session: Session) -> Session:
    course.seed(db_session)
    return db_session


def edit(data: Path, path: str, change: Any) -> None:
    file = data / path
    content = json.loads(file.read_text("utf-8"))
    change(content)
    file.write_text(json.dumps(content), "utf-8")


def outputs(data: Path) -> list[str]:
    folder = data / "out"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


# ----------------------------------------------------------------------------- the stage
def test_a_course_is_built_stored_and_reloaded_byte_for_byte(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    report = course.run(stored, db_engine, data)

    assert not report.reused and report.version == 1 and report.requests == {}
    assert report.lessons_stored == [SHARED, LESSON] and report.lessons_reused == []
    assert report.reference_papers == [OTHER] and report.records_missing == []
    assert footprint(stored)[0] == 1 and footprint(stored)[-2:] == (0, 0)  # no job, no request
    lesson = report.lessons[LESSON]
    written = [b["id"] for b in course.every_kind()["blocks"]]
    assert [b.id for b in lesson.blocks] == written  # nothing was dropped
    assert {e.rule for e in report.verification_log} == {"support_consulted"}
    kinds = {b.kind for b in lesson.blocks}
    assert len(kinds) == 26

    stored.expire_all()
    again = load_course3(stored, world.TOPIC)
    assert again is not None
    assert canonical_bytes(again.document, again.lessons) == canonical_bytes(
        report.document, report.lessons
    )
    doc = report.document
    assert doc.format == 3 and doc.contract_version == "contract_v2"
    assert [r.record_id for r in doc.records] == [RECORD]
    assert [(t.term, t.home, t.block, t.sentence) for t in doc.glossary] == [
        ("yarn", SHARED, None, None),
        ("bight", LESSON, "b1", 0),
    ]
    assert [s.symbol for s in doc.notation] == ["n", "r"]
    assert outputs(data) == ["boats.course3.json"]
    out = json.loads((data / "out" / "boats.course3.json").read_text("utf-8"))
    assert out["course"]["version_hash"] == doc.version_hash
    assert out["lessons"][LESSON] == lesson.model_dump(mode="json")


def _named(value: Any, path: tuple[Any, ...] = ()) -> set[tuple[Any, ...]]:
    """Every place below `value` where a key has a volatile name."""
    if isinstance(value, dict):
        here = {(*path, k) for k in value if k in VOLATILE}
        return here.union(*(_named(v, (*path, k)) for k, v in value.items()))
    if isinstance(value, list):
        return set().union(*(_named(v, (*path, i)) for i, v in enumerate(value)))
    return set()


def test_the_hash_leaves_out_volatile_fields_only_at_their_own_places(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    """DR-22: a name the writer chose is content, whatever it is."""
    report = course.run(stored, db_engine, data)
    doc, lessons = report.document, report.lessons
    whole = {
        "course": doc.model_dump(mode="json"),
        "lessons": {k: d.model_dump(mode="json") for k, d in lessons.items()},
    }
    left_out = {("course", "version_hash")}
    for key in lessons:
        left_out |= {("course", "lessons", key, "review"), ("lessons", key, "review")}
        left_out.add(("lessons", key, "footer", "review_state"))
    assert _named(whole) == left_out
    assert _named(json.loads(canonical_bytes(doc, lessons))) == set()

    # A recorded review, or another stored hash, changes nothing.
    reviewed = {k: with_review(d, 7) for k, d in lessons.items()}
    entries = {k: s.model_copy(update={"review": 7}) for k, s in doc.lessons.items()}
    other = doc.model_copy(update={"lessons": entries, "version_hash": "x"})
    assert version_hash(other, reviewed) == doc.version_hash

    # The same names, chosen by a writer, are in the hash, and so is what they hold.
    lesson = lessons[LESSON]
    at = next(i for i, b in enumerate(lesson.blocks) if b.kind == "code" and b.implements)
    code = lesson.blocks[at]
    assert code.kind == "code"
    declared = Implements(none="A helper of the lesson")
    changed = Implements(none="Another helper of it")
    seen = {lesson_hash(lesson)}
    for name in sorted(VOLATILE):
        for value in (declared, changed):
            block = code.model_copy(update={"implements": {**code.implements, name: value}})
            blocks = [*lesson.blocks[:at], block, *lesson.blocks[at + 1 :]]
            seen.add(lesson_hash(lesson.model_copy(update={"blocks": blocks})))
    assert len(seen) == 1 + 2 * len(VOLATILE)
    at = next(i for i, b in enumerate(lesson.blocks) if b.kind == "example")
    example = lesson.blocks[at]
    assert example.kind == "example"
    first = example.records[0]
    for name in sorted(VOLATILE):
        record = first.model_copy(update={"inputs": {**first.inputs, name: 1}})
        block = example.model_copy(update={"records": [record, *example.records[1:]]})
        blocks = [*lesson.blocks[:at], block, *lesson.blocks[at + 1 :]]
        seen.add(lesson_hash(lesson.model_copy(update={"blocks": blocks})))
    assert len(seen) == 1 + 3 * len(VOLATILE)


def test_every_shown_sentence_has_its_claim_row(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    report = course.run(stored, db_engine, data)
    row = LessonRepository(stored).latest(LESSON)
    assert row is not None
    claims = stored.scalars(select(LessonClaim).where(LessonClaim.lesson_id == row.id)).all()
    shown = {
        (b.id, i): (b.label, s.text)
        for b in report.lessons[LESSON].blocks
        for i, s in enumerate(b.sentences)
    }
    assert {(c.block_id, c.idx): (c.label.value, c.text) for c in claims} == shown
    by_claim = {(c.block_id, c.idx): c.id for c in claims}

    def supports(block: str) -> list[tuple[SupportMethod, int | None]]:
        rows = stored.scalars(
            select(ClaimSupport).where(ClaimSupport.claim_id == by_claim[block, 0])
        )
        return [(r.method, r.passage_id) for r in rows]

    assert supports("f1") == [(SupportMethod.SPAN, 1)]
    assert supports("h4") == [(SupportMethod.SPAN, None)]  # from the abstract
    assert supports("x1") == supports("x7") == [(SupportMethod.COMPUTED, None)]
    assert supports("v9") == [(SupportMethod.METADATA, None)]
    for block in ("x6", "b1", "q1", "n1", "r1", "d1", "t1"):
        if (block, 0) in by_claim:
            assert supports(block) == [], block


def test_an_unchanged_build_reuses_the_course(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    first = course.run(stored, db_engine, data)
    before = footprint(stored)
    again = course.run(stored, db_engine, data)
    assert again.reused and again.course_id == first.course_id
    assert again.lessons_stored == [] and again.lessons_reused == [SHARED, LESSON]
    assert again.verification_log == first.verification_log
    assert footprint(stored) == before


def test_a_change_builds_only_what_it_touches(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    course.run(stored, db_engine, data)
    edit(data, LESSON_FILE, lambda f: f["blocks"][2]["sentences"].append("Pull it tight."))
    second = course.run(stored, db_engine, data)
    assert second.version == 2 and second.lessons_stored == [LESSON]
    assert second.lessons_reused == [SHARED]
    assert second.lessons[LESSON].version == 2 and second.lessons[SHARED].version == 1

    # The course's own notation is no input of a library lesson; the library's is one of both.
    path = "courses/boats/notation_v2.yaml"
    edit(data, path, lambda f: f["symbols"][0].update(meaning="rope width"))
    assert course.run(stored, db_engine, data).lessons_stored == [LESSON]
    path = "curriculum/notation_v2.yaml"
    edit(data, path, lambda f: f["symbols"][0].update(meaning="full turns"))
    assert course.run(stored, db_engine, data).lessons_stored == [SHARED, LESSON]
    # A new paper on the map changes the topic lesson, never the library's.
    topic = stored.scalars(select(Topic)).one()
    _add_landscape(stored, topic, [PAPER], version=2)
    stored.commit()
    assert course.run(stored, db_engine, data).lessons_stored == [LESSON]


def test_a_library_lesson_is_the_same_in_every_course(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    course.run(stored, db_engine, data)
    other = Topic(slug="ships", raw_query="ships", expanded_queries=["ships"])
    stored.add(other)
    stored.flush()
    _add_landscape(stored, other, [OTHER])
    stored.commit()
    outline = {"topic": "ships", "parts": {"p02": [SHARED]}, "lessons": {}}
    world.write(data, {"courses/ships/outline_v2.yaml": outline})
    report = build_course(
        "ships",
        stored,
        settings=settings_for(db_engine, data),
        client_factory=None,
        embedder=embedder(),
        now=course.NOW,
        contract="contract_v2",
    )
    assert report.lessons_stored == [] and report.lessons_reused == [SHARED]


def test_a_needed_library_lesson_may_be_unlisted(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    edit(data, world.COURSE_OUTLINE, lambda f: f["parts"].pop("p01"))
    report = course.run(stored, db_engine, data)
    assert list(report.lessons) == [LESSON] and report.lessons_stored == [LESSON]
    assert report.document.coverage.shared == 0
    assert LessonRepository(stored).latest(SHARED) is None


def test_an_entry_with_no_file_is_an_unwritten_lesson(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    (data / LESSON_FILE).unlink()
    (data / SHARED_FILE).unlink()
    report = course.run(stored, db_engine, data)
    for key in (SHARED, LESSON):
        lesson = report.lessons[key]
        assert not lesson.written and not lesson.needs_review and lesson.completeness == []
        assert [s.text for b in lesson.blocks for s in b.sentences] == [
            "This lesson has not been written yet."
        ]
        assert len(lesson.header.objectives) == 6
    assert report.lessons[SHARED].concept_ids == ["ropes"]
    assert report.document.coverage.unwritten == 2 and report.document.coverage.writers == []
    assert course.run(stored, db_engine, data).reused
    # Each is reused by its own key too, when only something else of the course changed.
    before = report.lessons[LESSON].version
    topic = stored.scalars(select(Topic)).one()
    _add_landscape(stored, topic, [PAPER], version=2)
    stored.commit()
    again = course.run(stored, db_engine, data)
    assert not again.reused and again.lessons_reused == [SHARED, LESSON]
    assert again.lessons[LESSON].version == before


def test_a_key_reads_back_as_it_was_written(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A key is compared with its stored JSON: a tuple in it would never be found again."""
    (data / SHARED_FILE).unlink()
    keys: list[Any] = []
    for name in ("course_inputs", "_lesson_inputs"):
        made = getattr(stage, name)

        def spy(*args: Any, made: Any = made) -> Any:
            keys.append(made(*args))
            return keys[-1]

        monkeypatch.setattr(stage, name, spy)
    course.run(stored, db_engine, data)
    assert len(keys) == 3
    assert all(json.loads(json.dumps(key)) == key for key in keys)


def test_what_is_shown_does_not_depend_on_the_clock(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    first = course.run(stored, db_engine, data)
    page = reading_copy(first.document, first.lessons)
    assert str(course.NOW.year) not in page
    assert reading_copy(first.document, first.lessons) == page


# --------------------------------------------------------------------- what stops a build
def _breaks(
    session: Session, engine: Engine, data: Path, error: type[Exception], detail: str = ""
) -> None:
    before = footprint(session)
    with pytest.raises(error) as caught:
        course.run(session, engine, data)
    assert detail in getattr(caught.value, "detail", "")
    assert str(data) not in getattr(caught.value, "detail", "")
    assert footprint(session) == before and outputs(data) == []


@pytest.mark.parametrize(
    ("path", "content", "error", "detail"),
    [
        (world.COURSE_OUTLINE, None, course_build.NoOutline, ""),
        (world.COURSE_OUTLINE, "topic: [", course_build.InvalidOutline, "outline_v2.yaml"),
        ("curriculum/concepts.yaml", None, course_build.InvalidLibrary, "concepts.yaml"),
        (LESSON_FILE, "key: 1", course_build.InvalidLessonFile, "knots.yaml"),
        ("curriculum/glossary_v2.yaml", "terms: 1", course_build.InvalidGlossary, "glossary_v2"),
        ("curriculum/credit_records.yaml", "x: 1", course_build.InvalidReferenceList, "credit"),
        ("reference_sources.yaml", "arxiv: 1", course_build.InvalidReferenceList, "reference"),
        ("reference_sources.yaml", "x: 2020-13-01", course_build.InvalidReferenceList, "refer"),
        ("reference_sources.yaml", "[" * 5000, course_build.InvalidReferenceList, "refer"),
        ("reference_sources.yaml", "x: &a 1\ny: *a", course_build.InvalidReferenceList, "alias"),
        (world.LAB + "starter.py", None, course_build.InvalidLessonFile, "starter.py"),
        (LESSON_FILE, "x" * (MAX_FILE_BYTES + 1), course_build.InvalidLessonFile, "larger"),
    ],
)
def test_a_bad_file_stops_the_build_before_anything(
    stored: Session,
    db_engine: Engine,
    data: Path,
    path: str,
    content: str | None,
    error: type[Exception],
    detail: str,
) -> None:
    if content is None:
        (data / path).unlink()
    else:
        (data / path).write_text(content, "utf-8")
    _breaks(stored, db_engine, data, error, detail)


def test_the_rules_that_need_stored_works_stop_it_too(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    symbols = {"symbols": [{"symbol": "r", "meaning": "the GripLoop radius"}]}
    path = "courses/boats/notation_v2.yaml"
    good = (data / path).read_text("utf-8")
    world.write(data, {path: symbols})
    _breaks(stored, db_engine, data, course_build.InvalidGlossary, "notation")
    (data / path).write_text(good, "utf-8")
    # A header string that names a paper's author without a credit (8.3).
    edit(
        data,
        LESSON_FILE,
        lambda f: f["mechanisms"]["m1"]["not_applicable"][0].update(reason="Bo Reed says so"),
    )
    _breaks(stored, db_engine, data, course_build.InvalidLessonFile, "no credit")


def test_a_topic_without_a_map_or_papers_is_not_ready(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    def build(topic: str) -> None:
        build_course(
            topic,
            stored,
            settings=settings_for(db_engine, data),
            client_factory=None,
            embedder=embedder(),
            now=course.NOW,
            contract="contract_v2",
        )

    with pytest.raises(course_build.ReservedTopicSlug):
        build("library")
    with pytest.raises(course_build.NoLandscape):
        build("kites")
    with pytest.raises(ValueError, match="contract"):
        build_course(  # type: ignore[call-overload]
            world.TOPIC,
            stored,
            settings=settings_for(db_engine, data),
            client_factory=None,
            embedder=embedder(),
            now=course.NOW,
            contract="contract_v3",
        )
    empty = Paper(
        id="2101.00009",
        title="Empty",
        abstract="",
        categories=[],
        title_norm="empty",
        published_at=course.NOW,
        updated_at=course.NOW,
    )
    stored.add(empty)
    stored.flush()
    _add_landscape(stored, stored.scalars(select(Topic)).one(), ["2101.00009"], version=2)
    stored.commit()
    _breaks(stored, db_engine, data, course_build.NoCoursePapers)


def test_library_lessons_over_the_quote_cap_stop_the_build(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(stage.VerifiedLesson, "quote_counts", lambda self: {PAPER: 13})
    _breaks(stored, db_engine, data, course_build.LibraryQuoteCap)


def test_only_reviewed_entries_are_used(stored: Session, db_engine: Engine, data: Path) -> None:
    def unreview(name: str) -> Any:
        return lambda f: f[name][0].update(reviewed=False)

    edit(data, "curriculum/credit_records.yaml", unreview("records"))
    report = course.run(stored, db_engine, data)
    assert "credit_unresolved" in {e.rule for e in report.verification_log}
    assert report.document.records == []
    edit(data, "curriculum/reference_papers.yaml", unreview("papers"))
    edit(data, "reference_sources.yaml", unreview("arxiv"))
    assert course.run(stored, db_engine, data).reference_papers == []


# --------------------------------------------------------------------------- all or nothing
def test_a_failure_halfway_stores_nothing(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    course.run(stored, db_engine, data)
    before = footprint(stored)
    kept = (data / "out" / "boats.course3.json").read_bytes()
    edit(data, LESSON_FILE, lambda f: f["blocks"][2]["sentences"].append("Pull it tight."))

    def fail(*args: Any, **more: Any) -> None:
        raise RuntimeError("halfway")

    with monkeypatch.context() as patch:  # the lessons and the course are flushed by then
        patch.setattr(stage, "load_course3_rows", fail)
        # reuse is looked up through the same function, so it is not asked here
        patch.setattr(stage, "_current", lambda *a: None)
        with pytest.raises(RuntimeError, match="halfway"):
            course.run(stored, db_engine, data)
    assert footprint(stored) == before
    assert (data / "out" / "boats.course3.json").read_bytes() == kept
    loaded = load_course3(stored, world.TOPIC)
    assert loaded is not None and loaded.version == 1


@pytest.mark.parametrize(
    "tamper",
    [
        "UPDATE lesson_claims SET text = 'Another.' WHERE id = (SELECT max(id) FROM lesson_claims)",
        "UPDATE lessons SET sha256 = 'x'",
        "UPDATE lessons SET document = json_set(document, '$.title', 'Other') WHERE key LIKE 'b%'",
        "UPDATE courses SET document = json_set(document, '$.coverage.lessons', 9)",
        "UPDATE courses SET document = json_set(document, '$.topic', 1)",
    ],
)
def test_rows_that_disagree_do_not_load(
    stored: Session, db_engine: Engine, data: Path, tamper: str
) -> None:
    course.run(stored, db_engine, data)
    stored.execute(text(tamper))
    stored.commit()
    stored.expire_all()
    with pytest.raises(course_build.CourseReloadMismatch):
        load_course3(stored, world.TOPIC)


def test_a_rule_that_changed_without_a_version_is_drift(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    course.run(stored, db_engine, data)
    # The course's inputs change and the library lesson's do not.
    edit(data, LESSON_FILE, lambda f: f["blocks"][2]["sentences"].append("Pull it tight."))
    monkeypatch.setattr("app.learn.format3.assemble.WORDS_PER_MINUTE", 1)
    before = footprint(stored)
    with pytest.raises(course_build.LessonDrift, match=SHARED):
        course.run(stored, db_engine, data)
    assert footprint(stored) == before


def test_a_review_is_shown_and_is_no_part_of_the_hash(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    first = course.run(stored, db_engine, data)
    row = LessonRepository(stored).latest(LESSON)
    assert row is not None
    stored.add(
        LessonReview(
            lesson_id=row.id,
            lesson_version=row.version,
            reviewer="owner",
            verdict=ReviewVerdict.APPROVED,
            reviewed_at=course.NOW,
        )
    )
    stored.commit()
    again = course.run(stored, db_engine, data)
    assert again.reused and again.document.version_hash == first.document.version_hash
    assert again.lessons[LESSON].review is not None
    assert again.lessons[LESSON].footer.review_state == "reviewed"
    assert again.document.lessons[LESSON].review == again.lessons[LESSON].review
    assert lesson_hash(again.lessons[LESSON]) == row.sha256


# ------------------------------------------------------------------------ the two formats
def test_format_2_is_neither_read_nor_retired(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    course.run(stored, db_engine, data)
    assert course_build.load_course_v2(stored, world.TOPIC) is None
    with pytest.raises(course_build.NoOutline):  # format 2's own files are not there
        build_course(
            world.TOPIC,
            stored,
            settings=settings_for(db_engine, data),
            client_factory=None,
            embedder=embedder(),
            now=course.NOW,
        )
    assert load_course3(stored, world.TOPIC) is not None


# ---------------------------------------------------------------------------- the checker
def _checked(
    session: Session, engine: Engine, data: Path, provider: Scripted, **more: Any
) -> stage.Course3BuildReport:
    base = settings_for(engine, data)
    settings = base.model_copy(update={"usd_to_inr": 90.0, "llm_max_attempts": 1, **more})
    report = build_course(
        world.TOPIC,
        session,
        settings=settings,
        client_factory=lambda _: provider,
        embedder=embedder(),
        now=course.NOW,
        contract="contract_v2",
    )
    assert isinstance(report, stage.Course3BuildReport)
    return report


def _supports(request: LLMRequest) -> Answer:
    """Every sentence is supported by the reference passage, with a quote of it."""
    number = next(
        int(line.split()[1].rstrip(":"))
        for line in request.user.splitlines()
        if REFERENCE in line and line.strip().startswith("PASSAGE")
    )
    return check_reply(
        request.user, verdict="supports", passage_id=number, reference_quote=REFERENCE
    )


def _short_course(data: Path) -> None:
    lesson = world.lesson()
    lesson["blocks"] = [b for b in lesson["blocks"] if b["id"] != "b6"]
    world.write(data, {LESSON_FILE: lesson})


def test_the_checker_runs_in_one_job(stored: Session, db_engine: Engine, data: Path) -> None:
    provider = Scripted(lambda request: check_reply(request.user))
    report = _checked(stored, db_engine, data, provider)
    job = stored.scalars(select(Job)).one()
    assert job.status is JobStatus.COMPLETE and report.job_id == job.id
    calls = stored.scalars(select(LLMCall)).all()
    assert {c.purpose for c in calls} == {"check"}
    assert report.requests == {"check": len(calls)} and len(calls) == len(provider.requests)
    assert report.lessons[LESSON].support_state == "checked"
    assert (
        report.document.coverage.checker
        == "fixture/" + settings_for(db_engine, data).course_checker_model
    )
    # An unchanged run sends nothing and makes no job.
    before = footprint(stored)
    assert _checked(stored, db_engine, data, provider).reused
    assert footprint(stored) == before


def test_a_reused_lesson_hands_on_what_a_new_one_would(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    _short_course(data)
    provider = Scripted(_supports)
    first = _checked(stored, db_engine, data, provider)
    assert first.lessons[SHARED].footer.teaching_referenced == 1
    row = LessonRepository(stored).latest(LESSON)
    assert row is not None
    before = row.inputs
    assert before["quotes_before"] == {OTHER: 1}
    sent = len(provider.requests)
    edit(data, LESSON_FILE, lambda f: f["blocks"][0]["sentences"].append("Pull it."))
    second = _checked(stored, db_engine, data, provider)
    assert second.lessons_reused == [SHARED] and second.lessons_stored == [LESSON]
    assert len(provider.requests) > sent
    latest = LessonRepository(stored).latest(LESSON)
    assert latest is not None
    changed = {k for k in before if latest.inputs[k] != before[k]}
    assert changed == {"file_sha256"}


def test_what_a_document_hands_on_equals_what_its_lesson_does(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, tuple[Any, Any]] = {}
    assembled = stage._assembled

    def spy(plan: Any, verified: Any, version: int) -> Any:
        doc = assembled(plan, verified, version)
        here = (verified.functions(), +verified.quote_counts())
        assert here == (stage._functions(doc), +stage._quote_counts(plan, doc))
        seen[doc.key] = here
        return doc

    monkeypatch.setattr(stage, "_assembled", spy)
    _checked(stored, db_engine, data, Scripted(_supports))
    assert set(seen) == {SHARED, LESSON}
    assert seen[LESSON][0] == {"b2": frozenset({"tie"})} and sum(seen[LESSON][1].values()) > 2


def test_a_checker_that_cannot_be_reached_leaves_sentences_unchecked(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    report = _checked(stored, db_engine, data, Scripted(lambda _: transport()))
    assert report.lessons[LESSON].support_state == "not_checked"
    assert report.document.coverage.checker is None and report.events


def test_a_fatal_provider_error_fails_the_job_and_stores_nothing(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    with pytest.raises(Exception, match="bad request"):
        _checked(stored, db_engine, data, Scripted(lambda _: fatal()))
    assert stored.scalars(select(Job)).one().status is JobStatus.FAILED
    assert stored.scalars(select(Course)).all() == stored.scalars(select(Lesson)).all() == []
    assert outputs(data) == []


def test_the_checker_is_sent_no_belief_and_no_synthesis(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    provider = Scripted(lambda request: check_reply(request.user))
    _checked(stored, db_engine, data, provider)
    sent = "\n".join(r.user for r in provider.requests)
    assert "A bend slides." in sent
    assert "Any bend holds." not in sent and "slipped in another" not in sent
    assert sum(count_items(r.user)[0] for r in provider.requests) == 20


def test_a_reaped_job_keeps_its_outcome_and_nothing_is_stored(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    def reap(request: LLMRequest) -> Answer:
        with Session(db_engine) as other:  # another worker reaps the job during a check
            other.execute(update(Job).values(status=JobStatus.FAILED, error_message="reaped"))
            other.commit()
        return check_reply(request.user)

    with pytest.raises(JobAbandoned):
        _checked(stored, db_engine, data, Scripted(reap))
    stored.expire_all()
    job = stored.scalars(select(Job)).one()
    assert job.status is JobStatus.FAILED and job.error_message == "reaped"
    assert footprint(stored)[:4] == (0, 0, 0, 0) and outputs(data) == []


def test_a_cancelled_build_cancels_its_job(stored: Session, db_engine: Engine, data: Path) -> None:
    class Cancelled(Scripted):
        async def send(self, request: LLMRequest) -> Any:
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        _checked(stored, db_engine, data, Cancelled(lambda _: {}))
    assert stored.scalars(select(Job)).one().status is JobStatus.CANCELLED
    assert footprint(stored)[:4] == (0, 0, 0, 0)


def test_a_failure_after_the_rows_fails_the_job_and_keeps_the_requests(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(session: Session, row: Course) -> None:
        assert footprint(session)[0] == 1  # the rows are written by now
        raise RuntimeError("halfway")

    monkeypatch.setattr(stage, "load_course3_rows", fail)
    with pytest.raises(RuntimeError, match="halfway"):
        _checked(stored, db_engine, data, Scripted(lambda r: check_reply(r.user)))
    assert stored.scalars(select(Job)).one().status is JobStatus.FAILED
    assert footprint(stored)[:4] == (0, 0, 0, 0) and footprint(stored)[-1] > 0


def test_no_job_starts_without_a_price(stored: Session, db_engine: Engine, data: Path) -> None:
    class Unpriced(Scripted):
        def ledger_model(self, model: str) -> str:
            return "nobody/knows"

    with pytest.raises(Exception, match="USD_TO_INR"):
        _checked(stored, db_engine, data, Scripted(lambda _: {}), usd_to_inr=None)
    with pytest.raises(Exception, match="nobody/knows"):
        _checked(stored, db_engine, data, Unpriced(lambda _: {}))
    assert footprint(stored) == (0, 0, 0, 0, 0, 0)


# ------------------------------------------------------------------- from lesson to lesson
YARNS, BENDS = "library/yarns", "library/bends"


def _wider(data: Path, function: str = "tie") -> None:
    """Three library lessons: ropes requires yarns and uses its code; bends stands alone."""

    def concepts(file: dict[str, Any]) -> None:
        plain = file["concepts"][0]
        file["concepts"] += [{**plain, "slug": s, "label": s} for s in ("yarns", "bends")]
        file["concepts"][0] = {**plain, "prerequisites": ["yarns"]}

    edit(data, "curriculum/concepts.yaml", concepts)
    more = {k: world.entry(k.rpartition("/")[2].title()) for k in (YARNS, BENDS)}
    edit(data, "curriculum/outline_v2.yaml", lambda f: f["lessons"].update(more))
    edit(data, world.COURSE_OUTLINE, lambda f: f["parts"].update(p01=[YARNS, SHARED, BENDS]))
    writer = {"writer": "development session"}
    used = complexity(row("r1"), section="under_the_hood")
    used["code_block"] = {"block": f"{YARNS}#a2", "function": function}
    lines = ("def tie(rope):", "    return rope")
    yarns = [prose("a1", "A yarn is spun."), code("a2", *lines)]
    ropes = [prose("a1", "A rope is twisted yarn."), used]
    lessons = {YARNS: yarns, SHARED: ropes, BENDS: [prose("a1", "A bend joins.")]}
    for key, blocks in lessons.items():
        name = key.rpartition("/")[2]
        lesson = {"key": key, "title": name.title(), **writer, "blocks": blocks}
        if key == SHARED:
            lesson["prerequisites"] = [YARNS]
        world.write(data, {f"curriculum/lessons_v2/{name}.yaml": lesson})


def _order(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    check = stage.check_text

    def spy(lesson: Any, *args: Any, **more: Any) -> Any:
        seen.append(lesson.key)
        return check(lesson, *args, **more)

    monkeypatch.setattr(stage, "check_text", spy)
    return seen


def test_library_lessons_go_in_prerequisite_order_and_hand_on_their_code(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wider(data)
    seen = _order(monkeypatch)
    report = course.run(stored, db_engine, data)
    assert seen == [BENDS, YARNS, SHARED, LESSON]
    assert [b.id for b in report.lessons[SHARED].blocks] == ["a1", "c1"]
    row = LessonRepository(stored).latest(SHARED)
    assert row is not None and row.inputs["functions"] == {YARNS: {"a2": ["tie"]}}


def test_code_is_handed_on_by_a_reused_and_by_an_unlisted_lesson(
    stored: Session, db_engine: Engine, data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _wider(data)
    provider = Scripted(lambda request: check_reply(request.user))
    _checked(stored, db_engine, data, provider)
    seen = _order(monkeypatch)
    path = SHARED_FILE
    edit(data, path, lambda f: f["blocks"][0]["sentences"].append("It bends."))
    report = _checked(stored, db_engine, data, provider)
    assert seen == [SHARED] and report.lessons_stored == [SHARED]  # the rest was reused
    assert [b.id for b in report.lessons[SHARED].blocks] == ["a1", "c1"]

    edit(data, world.COURSE_OUTLINE, lambda f: f["parts"].update(p01=[SHARED]))
    edit(data, path, lambda f: f["blocks"][0]["sentences"].append("It holds."))
    report = course.run(stored, db_engine, data)
    assert YARNS not in report.lessons
    assert [b.id for b in report.lessons[SHARED].blocks] == ["a1", "c1"]


def test_a_function_the_prerequisite_does_not_show_drops_what_names_it(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    _wider(data)
    # The prerequisite's code is not closed, so it is dropped, and what rests on it falls.
    edit(data, "curriculum/lessons_v2/yarns.yaml", lambda f: f["blocks"][1].update(
        lines=["def tie(rope):", "    return unknown_name(rope)"]))  # fmt: skip
    report = course.run(stored, db_engine, data)
    assert [b.id for b in report.lessons[YARNS].blocks] == ["a1"]
    assert [b.id for b in report.lessons[SHARED].blocks] == ["a1"]


_QUOTED = ("Loops beat the bare rope on slip.", "A wet rope slips.", "A dry rope holds.")


def _quoting(data: Path, count: int, *, library: bool) -> list[str]:
    """`count` lessons that each show three quotes of one paper, the most a lesson may."""
    names = [f"n{i}" for i in range(count)]
    keys = [f"{'library' if library else world.TOPIC}/{n}" for n in names]
    entries = {k: world.entry(n.title()) for k, n in zip(keys, names, strict=True)}
    outline = "curriculum/outline_v2.yaml" if library else world.COURSE_OUTLINE
    edit(data, outline, lambda f: f["lessons"].update(entries))
    if library:
        plain = json.loads((data / "curriculum/concepts.yaml").read_text("utf-8"))["concepts"][0]
        slugs = [{**plain, "slug": n, "label": n} for n in names]
        edit(data, "curriculum/concepts.yaml",
             lambda f: f.update(concepts=[plain, *slugs]))  # fmt: skip
    edit(data, world.COURSE_OUTLINE, lambda f: f["parts"].update(p01=[SHARED, *keys], p02=[LESSON]))
    folder = "curriculum/lessons_v2" if library else "courses/boats/lessons_v2"
    for key, name in zip(keys, names, strict=True):
        quoted = [research(f"h{i}", text) for i, text in enumerate(_QUOTED)]
        lesson = {
            "key": key,
            "title": name.title(),
            "writer": "development session",
            "blocks": [prose("b1", "A loop holds."), *quoted],
        }
        world.write(data, {f"{folder}/{name}.yaml": lesson})
    return keys


@pytest.mark.parametrize("checked", [False, True])
def test_the_course_cap_runs_across_topic_lessons(
    stored: Session, db_engine: Engine, data: Path, checked: bool
) -> None:
    _short_course(data)
    provider = Scripted(lambda request: check_reply(request.user))

    def build() -> stage.Course3BuildReport:
        if checked:
            return _checked(stored, db_engine, data, provider)
        return course.run(stored, db_engine, data)

    keys = _quoting(data, 4, library=False)
    assert [build().lessons[k].footer.quotes for k in keys] == [3, 3, 3, 3]  # twelve in all
    keys = _quoting(data, 5, library=False)
    report = build()
    assert report.lessons_reused[:5] == [SHARED, *keys[:4]]
    assert [report.lessons[k].footer.quotes for k in keys] == [3, 3, 3, 3, 0]
    assert "quote_cap" in {e.rule for e in report.verification_log if e.lesson_key == keys[-1]}


@pytest.mark.parametrize("checked", [False, True])
def test_library_quotes_over_the_cap_stop_the_build_with_reused_lessons_too(
    stored: Session, db_engine: Engine, data: Path, checked: bool
) -> None:
    _short_course(data)
    provider = Scripted(lambda request: check_reply(request.user))

    def build() -> stage.Course3BuildReport:
        if checked:
            return _checked(stored, db_engine, data, provider)
        return course.run(stored, db_engine, data)

    _quoting(data, 4, library=True)
    build()
    before = footprint(stored)[:4]
    _quoting(data, 5, library=True)
    with pytest.raises(course_build.LibraryQuoteCap):
        build()
    assert footprint(stored)[:4] == before


# ----------------------------------------------------------------------------- the reader
def test_the_reader_follows_no_link_and_leaves_the_folder_never(tmp_path: Path) -> None:
    root = tmp_path / "data"
    (root / "in").mkdir(parents=True)
    (tmp_path / "secret").write_text("secret")
    (root / "in" / "file").write_text("here")
    (root / "in" / "link").symlink_to(tmp_path / "secret")
    (root / "folder").symlink_to(tmp_path)
    os.mkfifo(root / "in" / "pipe")
    reader = DataReader(root)
    assert reader.read("in/file") == b"here"
    assert reader.read("in/none") is None and reader.read("none/file") is None
    for path in ("in/link", "folder/secret", "in", "in/pipe", "../secret", "/etc/hosts", "in//file",
                 "in/file/deeper"):  # fmt: skip
        with pytest.raises(Unreadable) as caught:
            reader.read(path)
        assert str(tmp_path) not in str(caught.value)
    reader.refuse_links("none")
    with pytest.raises(Unreadable, match="holds a link"):
        reader.refuse_links("in")
    linked = tmp_path / "linked"  # the data folder's own path may be a link
    linked.symlink_to(root)
    assert DataReader(linked).read("in/file") == b"here"


def test_a_link_deep_in_a_folder_is_found(tmp_path: Path) -> None:
    (tmp_path / "lab" / "in" / "deep").mkdir(parents=True)
    reader = DataReader(tmp_path)
    reader.refuse_links("lab")
    (tmp_path / "lab" / "in" / "deep" / "link").symlink_to("/etc")
    with pytest.raises(Unreadable, match="holds a link"):
        reader.refuse_links("lab")


def test_the_reader_leaves_no_file_open(tmp_path: Path) -> None:
    (tmp_path / "a" / "b").mkdir(parents=True)
    (tmp_path / "a" / "b" / "link").symlink_to(tmp_path)
    reader = DataReader(tmp_path)
    before = len(os.listdir("/proc/self/fd"))
    for path in ("a/b/none", "a/none/x", "a/b/link", "a/b/link/x", "a/b"):
        for _ in range(3):
            try:
                reader.read(path)
                reader.refuse_links(path)
            except Unreadable:
                pass
    assert len(os.listdir("/proc/self/fd")) == before


def test_any_link_in_a_lab_folder_is_refused(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    (data / world.LAB / "notes.txt").symlink_to("/etc/hosts")
    _breaks(stored, db_engine, data, course_build.InvalidLessonFile, "holds a link")


# ---------------------------------------------------------------------------- the command
def test_the_command_builds_format_3_only_when_asked(
    stored: Session,
    db_engine: Engine,
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    cli = _cli(monkeypatch, db_engine, data, None)
    assert cli.main(world.TOPIC) == 1  # format 2 has no outline here
    assert cli.main(world.TOPIC, "v1", reading=True) == 2
    assert footprint(stored)[0] == 0
    capsys.readouterr()

    assert cli.main(world.TOPIC, "v2") == 0
    assert "format 3 course v1 built" in capsys.readouterr().out
    assert outputs(data) == ["boats.course3.json"]
    assert cli.main(world.TOPIC, "v2", reading=True) == 0
    out = capsys.readouterr().out
    assert "reused" in out and "boats.course3.html" in out
    page = (data / "out" / "boats.course3.html").read_text("utf-8")
    loaded = load_course3(stored, world.TOPIC)
    assert loaded is not None and page == reading_copy(loaded.document, loaded.lessons)


def test_a_reading_copy_needs_a_stored_course(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    with pytest.raises(course_build.CourseBuildError, match="no stored"):
        write_reading_copy(stored, world.TOPIC, settings=settings_for(db_engine, data))
    assert outputs(data) == []


def test_dropped_text_is_stored_only_in_the_log(
    stored: Session, db_engine: Engine, data: Path
) -> None:
    lesson = world.lesson()
    lesson["blocks"].insert(1, prose("z1", "Bo Reed ties a knot.", "A knot holds."))
    world.write(data, {LESSON_FILE: lesson})
    report = course.run(stored, db_engine, data)
    assert ("z1", "research_in_teaching") in {(e.block_id, e.rule) for e in report.verification_log}
    assert "Bo Reed ties" not in report.lessons[LESSON].model_dump_json()
    assert "Bo Reed ties" not in reading_copy(report.document, report.lessons)
    block = next(b for b in report.lessons[LESSON].blocks if b.id == "z1")
    assert [s.text for s in block.sentences] == ["A knot holds."]
