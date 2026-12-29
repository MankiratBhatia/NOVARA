"""Learning step V2-4a, E1 (`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`, section 3): migration 0009 over
filled databases, its refusals, the new constraints, and the repositories."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.storage.db import make_engine
from app.storage.models import (
    COURSE_FORMAT_A4,
    COURSE_FORMAT_B0,
    COURSE_FORMAT_V2,
    Base,
    BibliographicRecord,
    ClaimLabel,
    Course,
    LessonClaim,
    LessonScope,
    SupportMethod,
)
from app.storage.repositories import (
    BibliographicFields,
    BibliographicRecordConflict,
    BibliographicRecordRepository,
    ClaimRecord,
    CourseRepository,
    LessonRecord,
    LessonRepository,
    SupportRecord,
    TopicRepository,
)

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
BUILT = datetime(2026, 12, 29, tzinfo=UTC)
FETCHED = date(2026, 12, 29)
WORK = BibliographicFields(
    work_id="W123",
    title="A made-up résumé of ranking",
    authors=("Ada Example", "Bo Sample"),
    year=1994,
    venue="Journal of Examples",
    abstract="It introduces MadeUpRank.",
)


@pytest.fixture(params=["settings", "explicit"])
def cfg(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    """Both ways the URL reaches Alembic: `make migrate`, and a caller that passes it."""
    url = f"sqlite:///{tmp_path / 'v2.db'}"
    config = Config(str(ALEMBIC_INI))
    if request.param == "explicit":
        config.set_main_option("sqlalchemy.url", url)
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'never.db'}")
    else:
        monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    return config


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    made = make_engine(f"sqlite:///{tmp_path / 'v2.db'}")
    yield made
    made.dispose()


@pytest.fixture
def session(db_engine: Engine) -> Iterator[Session]:
    with Session(db_engine) as s:
        yield s


# ------------------------------------------------------------------------ migration
FILLED = (
    "INSERT INTO topics (id, slug, raw_query, expanded_queries, first_seen_at, build_count)"
    " VALUES (1, 'rag', 'rag', '[]', '2026-12-01 00:00:00', 0)",
    "INSERT INTO landscapes (id, topic_id, version, status, is_current, coverage, timeline,"
    " open_problems, generated_at) VALUES (7, 1, 1, 'complete', 1, '{}', '[]', '[]',"
    " '2026-12-02 00:00:00')",
    "INSERT INTO sources (id, kind, url, version_label, licence, title, text, sha256,"
    " parser_version, fetched_at) VALUES (1, 'wikipedia', 'u', '1', 'l', 't', 'Text.', 'h', 'p',"
    " '2026-12-02 00:00:00')",
    "INSERT INTO passages (id, source_id, idx, section_path, kind, text, char_start, char_end)"
    " VALUES (5, 1, 0, '1', 'paragraph', 'Text.', 0, 5)",
    "INSERT INTO courses (id, topic_id, landscape_id, format, version, is_current, primer_sha256,"
    " primer_reviewed, inputs, document, built_at) VALUES"
    " (1, 1, 7, 1, 1, 1, 'abc', 0, '{\"k\": 1}', '{\"d\": 2}', '2026-12-03 00:00:00')",
    "INSERT INTO courses (id, topic_id, format, version, is_current, inputs, document, built_at)"
    " VALUES (2, 1, 2, 1, 0, '{}', '{\"d\": 3}', '2026-12-12 00:00:00'),"
    " (3, 1, 2, 2, 1, '{}', '{\"d\": 4}', '2026-12-13 00:00:00')",
    "INSERT INTO lessons (id, key, version, scope, writer, inputs, document, sha256,"
    " verification_log, built_at) VALUES (1, 'library/x', 1, 'library', 'w', '{}', '{}', 'f',"
    " '[]', '2026-12-12 00:00:00')",
    "INSERT INTO lesson_claims (id, lesson_id, block_id, idx, label, text) VALUES"
    " (1, 1, 'b1', 0, 'teaching', 'One.'), (2, 1, 'b2', 0, 'computed', 'Two.')",
    "INSERT INTO claim_support (id, claim_id, passage_id, method, score) VALUES"
    " (1, 2, NULL, 'computed', 0.5), (2, 1, 5, 'span', NULL)",
    "INSERT INTO lesson_reviews (id, lesson_id, lesson_version, reviewer, reviewed_at, verdict)"
    " VALUES (1, 1, 1, 'owner', '2026-12-15 00:00:00', 'approved')",
)
TABLES = ("topics", "courses", "lessons", "lesson_claims", "claim_support", "lesson_reviews")
FORMAT_3_COURSE = (
    "INSERT INTO courses (topic_id, format, version, is_current, inputs, document, built_at)"
    " VALUES (1, 3, 1, 1, '{}', '{}', '2026-12-29 00:00:00')"
)


def _claim(label: str) -> str:
    return (
        "INSERT INTO lesson_claims (lesson_id, block_id, idx, label, text)"
        f" VALUES (1, 'new', 0, '{label}', 'A sentence.')"
    )


def _record(record_id: str = "openalex:W1", source: str = "openalex", work_id: str = "W1") -> str:
    return (
        "INSERT INTO bibliographic_records (record_id, source, work_id, title, authors, year,"
        f" fetched_on, record_sha256) VALUES ('{record_id}', '{source}', '{work_id}', 'T', '[]',"
        " 1994, '2026-12-29', 'h')"
    )


def _run(engine: Engine, *statements: str) -> None:
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _rows(engine: Engine) -> dict[str, list[tuple[object, ...]]]:
    with engine.connect() as conn:
        return {
            t: [tuple(r) for r in conn.execute(text(f"SELECT * FROM {t} ORDER BY id"))]
            for t in TABLES
        }


def _schema(engine: Engine) -> dict[str, str]:
    with engine.connect() as conn:
        return {
            str(name): " ".join(str(sql).split())
            for name, sql in conn.execute(text("SELECT name, sql FROM sqlite_master"))
        }


def _records(engine: Engine) -> list[tuple[object, ...]]:
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(text("SELECT * FROM bibliographic_records"))]


def _version(engine: Engine) -> object:
    with engine.connect() as conn:
        return conn.scalar(text("SELECT version_num FROM alembic_version"))


def _parts(sql: str) -> list[str]:
    """The columns and each constraint, in one order: a rebuild may list constraints in another,
    and quotes the table's name."""
    return sorted(part.strip(" ,)") for part in sql.replace('"', "").split("CONSTRAINT "))


def _changed(old: dict[str, str], new: dict[str, str]) -> dict[str, set[str]]:
    """Table or index -> the names of the constraints whose text differs."""
    changed: dict[str, set[str]] = {}
    for name in old:
        differing = set(_parts(old[name])) ^ set(_parts(new[name]))
        if differing:
            changed[name] = {part.split(" ")[0] for part in differing}
    return changed


def test_upgrade_and_downgrade_keep_every_row(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, "0008")
    _run(engine, *FILLED)
    before, schema = _rows(engine), _schema(engine)

    command.upgrade(cfg, "0009")
    assert _rows(engine) == before
    upgraded = _schema(engine)
    assert set(upgraded) - set(schema) == {
        "bibliographic_records",
        "sqlite_autoindex_bibliographic_records_1",
    }
    # The rebuilds keep every column, index and other constraint.
    assert _changed(schema, upgraded) == {
        "courses": {"ck_courses_format_known", "ck_courses_primer_matches_format"},
        "lesson_claims": {"ck_lesson_claims_claim_label"},
    }
    assert "WHERE is_current" in upgraded["uq_courses_current_topic"]
    assert "ck_courses_format_known CHECK (format IN (1, 2, 3))" in upgraded["courses"]

    command.downgrade(cfg, "0008")
    assert _rows(engine) == before
    downgraded = _schema(engine)
    assert set(downgraded) == set(schema) and _changed(schema, downgraded) == {}
    with pytest.raises(IntegrityError, match="ck_courses_format_known"):
        _run(engine, FORMAT_3_COURSE)
    with pytest.raises(IntegrityError, match="ck_lesson_claims_claim_label"):
        _run(engine, _claim("practice"))

    command.upgrade(cfg, "0009")
    assert _rows(engine) == before
    assert _changed(upgraded, _schema(engine)) == {}
    with engine.connect() as conn:
        assert list(conn.execute(text("PRAGMA foreign_key_check"))) == []


@pytest.mark.parametrize(
    ("seed", "message"),
    [
        (FORMAT_3_COURSE, "1 format 3 course"),
        (_claim("rule_of_thumb"), "1 claim"),
        (_claim("practice"), "1 claim"),
        (_record(), "1 `bibliographic_records` row"),
    ],
)
def test_downgrade_refuses_while_the_previous_schema_cannot_hold_a_row(
    cfg: Config, engine: Engine, seed: str, message: str
) -> None:
    command.upgrade(cfg, "0009")
    _run(engine, *FILLED, seed)
    before, schema, records = _rows(engine), _schema(engine), _records(engine)
    with pytest.raises(RuntimeError, match=f"refusing to downgrade 0009: .*{message}"):
        command.downgrade(cfg, "0008")
    assert (_rows(engine), _schema(engine), _version(engine)) == (before, schema, "0009")
    assert _records(engine) == records


def test_the_models_and_the_migrations_agree_on_every_constraint(
    db_engine: Engine, tmp_path: Path
) -> None:
    """`compare_metadata` does not see CHECK constraints, and this revision is mostly CHECKs."""
    made = make_engine(f"sqlite:///{tmp_path / 'models.db'}")
    Base.metadata.create_all(made)
    migrated, modelled = _schema(db_engine), _schema(made)
    made.dispose()
    for table in ("courses", "lesson_claims", "bibliographic_records"):
        constraints = [
            {" ".join(p.split()) for p in _parts(schema[table]) if p.startswith("ck_")}
            for schema in (migrated, modelled)
        ]
        assert constraints[0] and constraints[0] == constraints[1], table


# ---------------------------------------------------------------------- constraints
@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        (FORMAT_3_COURSE.replace("(1, 3,", "(1, 4,"), "ck_courses_"),
        (
            "INSERT INTO courses (topic_id, format, version, is_current, primer_sha256,"
            " primer_reviewed, inputs, document, built_at) VALUES"
            " (1, 3, 1, 1, 'abc', 0, '{}', '{}', '2026-12-29 00:00:00')",
            "ck_courses_primer_matches_format",
        ),
        (_claim("opinion"), "ck_lesson_claims_claim_label"),
        (
            _record("crossref:W1", "crossref"),
            "ck_bibliographic_records_bibliographic_source",
        ),
        (_record("openalex:W2"), "ck_bibliographic_records_id_matches_work"),
    ],
)
def test_the_new_constraints_refuse(db_engine: Engine, statement: str, constraint: str) -> None:
    _run(db_engine, *FILLED)
    with pytest.raises(IntegrityError, match=constraint):
        _run(db_engine, statement)


# --------------------------------------------------------------------------- courses
def _course(session: Session, topic_id: int, format: int, **primer: object) -> Course:
    repo = CourseRepository(session)
    return repo.create(
        topic_id=topic_id,
        landscape_id=None,
        version=repo.next_version(topic_id, format=format),
        inputs={"format": format},
        document={},
        built_at=BUILT,
        format=format,
        **primer,  # type: ignore[arg-type]
    )


def test_a_format_3_course_sits_beside_the_other_formats(session: Session) -> None:
    topic, _ = TopicRepository(session).get_or_create("rag", "rag")
    session.flush()
    b0 = _course(session, topic.id, COURSE_FORMAT_B0, primer_sha256="abc", primer_reviewed=False)
    a4 = _course(session, topic.id, COURSE_FORMAT_A4)
    first = _course(session, topic.id, COURSE_FORMAT_V2)
    second = _course(session, topic.id, COURSE_FORMAT_V2)
    session.commit()

    repo = CourseRepository(session)
    assert (first.version, second.version, a4.version) == (1, 2, 1)
    assert not first.is_current
    for row in (b0, a4, second):
        assert repo.current_for_topic(topic.id, format=row.format) is row
        assert repo.all_current(format=row.format) == [row]


@pytest.mark.parametrize("primer", [{"primer_sha256": "abc"}, {"primer_reviewed": False}])
def test_a_format_3_course_has_no_primer(session: Session, primer: dict[str, object]) -> None:
    topic, _ = TopicRepository(session).get_or_create("rag", "rag")
    session.flush()
    with pytest.raises(ValueError, match="format 3 course has no primer"):
        _course(session, topic.id, COURSE_FORMAT_V2, **primer)
    with pytest.raises(ValueError, match="unknown course format 4"):
        _course(session, topic.id, 4)


# --------------------------------------------------------------------------- lessons
def _lesson(contract: str) -> LessonRecord:
    return LessonRecord(
        key="library/embeddings",
        scope=LessonScope.LIBRARY,
        topic_id=None,
        writer="development session",
        inputs={"versions": {"contract": contract}, "file_sha256": "a"},
        document={"contract": contract},
        sha256="f" * 64,
        verification_log=[],
        built_at=BUILT,
    )


def test_two_formats_share_a_lesson_key_and_never_pick_up_each_others_lesson(
    session: Session,
) -> None:
    """Plan 3.5: one version sequence; the re-run key and the exact version keep them apart."""
    repo = LessonRepository(session)
    old = repo.create(_lesson("contract_v1"), [])
    new = repo.create(_lesson("contract_v2"), [])
    session.commit()
    assert (old.version, new.version) == (1, 2)
    assert repo.find_by_inputs(old.key, _lesson("contract_v1").inputs) is old
    assert repo.find_by_inputs(old.key, _lesson("contract_v2").inputs) is new
    assert repo.get(old.key, 1) is old and repo.get(old.key, 2) is new


def test_claims_with_the_new_labels_are_stored(session: Session) -> None:
    computed = (SupportRecord(method=SupportMethod.COMPUTED),)
    LessonRepository(session).create(
        _lesson("contract_v2"),
        [
            ClaimRecord("b1", 0, ClaimLabel.RULE_OF_THUMB, "Start small."),
            ClaimRecord("b2", 0, ClaimLabel.PRACTICE, "Work it out.", computed),
        ],
    )
    session.commit()
    session.expire_all()
    rows = list(session.scalars(select(LessonClaim).order_by(LessonClaim.id)))
    assert [r.label for r in rows] == [ClaimLabel.RULE_OF_THUMB, ClaimLabel.PRACTICE]
    assert [len(r.supports) for r in rows] == [0, 1]


# ------------------------------------------------------------- bibliographic records
def test_a_record_is_stored_and_read_back_with_its_hash(session: Session) -> None:
    repo = BibliographicRecordRepository(session)
    repo.store(WORK, fetched_on=FETCHED)
    bare = replace(WORK, work_id="W9", venue=None, abstract=None)
    repo.store(bare, fetched_on=FETCHED)
    session.commit()
    session.expire_all()

    found = repo.get_many(["openalex:W123", "openalex:W9", "openalex:W404"])
    assert sorted(found) == ["openalex:W123", "openalex:W9"]
    row = found["openalex:W123"]
    assert row.authors == ["Ada Example", "Bo Sample"] and row.fetched_on == FETCHED
    assert found["openalex:W9"].venue is None and found["openalex:W9"].abstract is None
    # Written out here, so a change to the canonical form is seen.
    canonical = (
        '{"abstract":"It introduces MadeUpRank.","authors":["Ada Example","Bo Sample"],'
        '"record_id":"openalex:W123","source":"openalex","title":"A made-up résumé of ranking",'
        '"venue":"Journal of Examples","work_id":"W123","year":1994}'
    )
    assert row.record_sha256 == hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def test_storing_the_same_record_again_keeps_the_first(session: Session) -> None:
    repo = BibliographicRecordRepository(session)
    first = repo.store(WORK, fetched_on=FETCHED)
    session.commit()
    assert repo.store(WORK, fetched_on=date(2027, 1, 5)) is first
    assert first.fetched_on == FETCHED


@pytest.mark.parametrize(
    "change",
    [
        {"title": "Another"},
        {"authors": ("Bo Sample", "Ada Example")},
        {"year": 1995},
        {"venue": None},
        {"abstract": None},
    ],
)
def test_a_stored_record_is_never_overwritten(session: Session, change: dict[str, object]) -> None:
    repo = BibliographicRecordRepository(session)
    repo.store(WORK, fetched_on=FETCHED)
    session.commit()
    with pytest.raises(BibliographicRecordConflict, match="openalex:W123"):
        repo.store(replace(WORK, **change), fetched_on=FETCHED)  # type: ignore[arg-type]
    session.expire_all()
    assert session.scalars(select(BibliographicRecord)).one().record_sha256 == WORK.sha256


@pytest.mark.parametrize("work_id", ["", "W", "123", "w123", "W12a", "W123\n", "W١٢٣", " W123"])
def test_a_malformed_work_id_is_refused(session: Session, work_id: str) -> None:
    with pytest.raises(ValueError, match="not an OpenAlex work id"):
        BibliographicRecordRepository(session).store(
            replace(WORK, work_id=work_id), fetched_on=FETCHED
        )
    assert session.scalars(select(BibliographicRecord)).all() == []
