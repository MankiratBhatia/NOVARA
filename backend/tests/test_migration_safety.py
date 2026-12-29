"""Migrations on SQLite keep every row and link, and are all or nothing (step E0 of
`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`).

SQLite rebuilds a table to change a constraint. With foreign keys on, dropping the old table
fires the `ON DELETE` rules of every row that points at it: migrations `0005` and `0008`
silently cleared `llm_calls.job_id` and `landscapes.job_id` that way. `migrations/env.py` now
switches foreign keys off while migrations run, checks them before the commit, and runs
everything in one transaction.

Every test runs both ways the URL can reach Alembic: from the settings (`make migrate`) and
passed in by the caller (tests, the evaluation runner).
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.storage import db
from app.storage.db import make_engine
from tests.test_storage_schema import make_insight, make_paper

BACKEND = Path(__file__).resolve().parents[1]
MIGRATIONS = BACKEND / "app" / "storage" / "migrations"
JOB = "a" * 32
PROBE_PARENT = "0008"


@pytest.fixture(params=["settings", "explicit"])
def cfg(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Config:
    """An Alembic config on a copy of the migrations, so a test can add its own revision."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    scripts = tmp_path / "migrations"
    shutil.copytree(MIGRATIONS, scripts, ignore=shutil.ignore_patterns("__pycache__"))
    config = Config()
    config.set_main_option("script_location", str(scripts))
    if request.param == "explicit":
        config.set_main_option("sqlalchemy.url", url)
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'never.db'}")
    else:
        monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    return config


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    return make_engine(f"sqlite:///{tmp_path / 'm.db'}")


def _add_revision(cfg: Config, body: str) -> None:
    """A revision `probe` after `0008` whose upgrade is `body`."""
    location = cfg.get_main_option("script_location")
    assert location is not None
    lines = "\n".join(f"    {line}" for line in body.strip().splitlines())
    (Path(location) / "versions" / "probe.py").write_text(
        "import sqlalchemy as sa\n"
        "from alembic import op\n\n"
        f"revision = 'probe'\ndown_revision = '{PROBE_PARENT}'\n"
        "branch_labels = None\ndepends_on = None\n\n\n"
        f"def upgrade():\n{lines}\n\n\ndef downgrade():\n    pass\n",
        encoding="utf-8",
    )


def _run(engine: Engine, *statements: str) -> None:
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _all(engine: Engine, sql: str) -> list[tuple[object, ...]]:
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(sql))]


def _schema(engine: Engine) -> list[tuple[object, ...]]:
    return _all(engine, "SELECT type, name, sql FROM sqlite_master ORDER BY type, name")


TOPIC = (
    "INSERT INTO topics (id, slug, raw_query, expanded_queries, first_seen_at, build_count)"
    " VALUES (1, 'rag', 'rag', '[]', '2026-11-01 00:00:00', 0)"
)


def _job_with_children_at_0004(engine: Engine) -> None:
    _run(
        engine,
        TOPIC,
        "INSERT INTO jobs (id, topic_id, status, stage, progress, stage_detail, checkpoint,"
        f" cost_inr) VALUES ('{JOB}', 1, 'complete', 'done', 1, '{{}}', '{{}}', 0)",
        "INSERT INTO landscapes (id, topic_id, job_id, version, status, is_current, coverage,"
        " timeline, open_problems, generated_at) VALUES"
        f" (1, 1, '{JOB}', 1, 'complete', 1, '{{}}', '[]', '[]', '2026-11-01 00:00:00')",
        "INSERT INTO llm_calls (id, job_id, purpose, model, prompt_version, attempt, cached,"
        f" status, created_at) VALUES (1, '{JOB}', 'extract', 'm', 'v', 1, 0, 'ok',"
        " '2026-11-01 00:00:00')",
    )


def _lesson_with_support_at_0008(engine: Engine) -> None:
    _run(
        engine,
        TOPIC,
        "INSERT INTO lessons (id, key, version, scope, writer, inputs, document, sha256,"
        " verification_log, built_at) VALUES (1, 'library/x', 1, 'library', 'w', '{}', '{}', 'f',"
        " '[]', '2026-12-07 00:00:00')",
        "INSERT INTO lesson_claims (id, lesson_id, block_id, idx, label, text)"
        " VALUES (1, 1, 'b1', 0, 'example', 'A sentence.')",
        "INSERT INTO claim_support (id, claim_id, method) VALUES (1, 1, 'computed')",
    )


REBUILD_CLAIMS = """
with op.batch_alter_table("lesson_claims", schema=None) as batch_op:
    batch_op.drop_constraint(op.f("ck_lesson_claims_idx_non_negative"), type_="check")
    batch_op.create_check_constraint(op.f("ck_lesson_claims_idx_non_negative"), "idx >= -1")
"""


def test_upgrading_jobs_keeps_the_links_to_them(cfg: Config, engine: Engine) -> None:
    """`0005` and `0008` rebuild `jobs`: the two losses found in `data/app.db`."""
    command.upgrade(cfg, "0004")
    _job_with_children_at_0004(engine)
    command.upgrade(cfg, "head")
    assert _all(engine, "SELECT job_id FROM landscapes") == [(JOB,)]
    assert _all(engine, "SELECT job_id FROM llm_calls") == [(JOB,)]
    assert _all(engine, "PRAGMA foreign_key_check") == []


def test_downgrading_jobs_keeps_the_links_to_them(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, "0004")
    _job_with_children_at_0004(engine)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0004")
    assert _all(engine, "SELECT job_id FROM landscapes") == [(JOB,)]
    assert _all(engine, "SELECT job_id FROM llm_calls") == [(JOB,)]


def test_downgrading_insights_keeps_their_spans_and_edges(cfg: Config, engine: Engine) -> None:
    """The `0003` downgrade rebuilds `insights`, which two tables point at."""
    command.upgrade(cfg, "head")
    with Session(engine) as session:
        session.add(make_paper())
        session.flush()
        insight = make_insight("2005.11401")
        session.add(insight)
        session.flush()
        row_id = insight.id
        session.commit()
    _run(
        engine,
        "INSERT INTO evidence_spans (insight_id, field, source, quote, char_start, char_end,"
        " match_score)"
        f" VALUES ({row_id}, 'problem', 'abstract', 'A', 0, 1, 1)",
        "INSERT INTO graph_edges (src_type, src_id, dst_type, dst_id, relation, weight, insight_id,"
        " created_at)"
        f" VALUES ('paper', '2005.11401', 'concept', '1', 'USES', 1, {row_id},"
        " '2026-11-01 00:00:00')",
    )
    command.downgrade(cfg, "0002")
    assert _all(engine, "SELECT insight_id FROM evidence_spans") == [(row_id,)]
    assert _all(engine, "SELECT insight_id FROM graph_edges") == [(row_id,)]


def test_rebuilding_a_parent_keeps_its_cascading_children(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, PROBE_PARENT)
    _lesson_with_support_at_0008(engine)
    _add_revision(cfg, REBUILD_CLAIMS)
    command.upgrade(cfg, "probe")
    assert _all(engine, "SELECT id, claim_id FROM claim_support") == [(1, 1)]
    assert "idx >= -1" in str(_all(engine, "SELECT sql FROM sqlite_master"))


def test_a_migration_that_fails_halfway_changes_nothing(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, PROBE_PARENT)
    _lesson_with_support_at_0008(engine)
    before = _schema(engine)
    _add_revision(
        cfg,
        'op.create_table("half", sa.Column("id", sa.Integer(), primary_key=True))\n'
        "op.execute(\"UPDATE lessons SET writer = 'changed'\")\n"
        + REBUILD_CLAIMS.strip()
        + '\nraise RuntimeError("stopped halfway")',
    )
    with pytest.raises(RuntimeError, match="stopped halfway"):
        command.upgrade(cfg, "probe")
    assert _schema(engine) == before
    assert _all(engine, "SELECT writer FROM lessons") == [("w",)]
    assert _all(engine, "SELECT id FROM claim_support") == [(1,)]
    assert _all(engine, "SELECT version_num FROM alembic_version") == [(PROBE_PARENT,)]


def test_several_migrations_are_one_unit(cfg: Config, engine: Engine) -> None:
    """A later failure also undoes the revisions applied before it in the same command."""
    command.upgrade(cfg, "0004")
    _job_with_children_at_0004(engine)
    _add_revision(cfg, 'raise RuntimeError("stopped at the last one")')
    with pytest.raises(RuntimeError, match="stopped at the last one"):
        command.upgrade(cfg, "probe")
    assert _all(engine, "SELECT version_num FROM alembic_version") == [("0004",)]
    assert _all(engine, "SELECT job_id FROM landscapes") == [(JOB,)]


def test_a_migration_that_breaks_a_link_is_refused(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, PROBE_PARENT)
    _lesson_with_support_at_0008(engine)
    _add_revision(cfg, 'op.execute("DELETE FROM lesson_claims")')
    with pytest.raises(RuntimeError, match=r"claim_support -> lesson_claims \(1\)"):
        command.upgrade(cfg, "probe")
    assert _all(engine, "SELECT id FROM lesson_claims") == [(1,)]
    assert _all(engine, "SELECT version_num FROM alembic_version") == [(PROBE_PARENT,)]


def test_a_link_already_broken_does_not_block_a_migration(cfg: Config, engine: Engine) -> None:
    command.upgrade(cfg, PROBE_PARENT)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.execute(text("INSERT INTO claim_support (id, claim_id, method) VALUES (1, 9, 'span')"))
        conn.commit()
    engine.dispose()
    _add_revision(cfg, REBUILD_CLAIMS)
    command.upgrade(cfg, "probe")
    assert _all(engine, "SELECT version_num FROM alembic_version") == [("probe",)]


def test_foreign_keys_that_stay_on_stop_the_migration(
    cfg: Config, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SQLite ignores the switch without an error in some states. Going on would clear links, and
    the check before the commit cannot see a cleared link."""
    command.upgrade(cfg, "0004")
    _job_with_children_at_0004(engine)

    def ignore_the_switch(action: int, name: str | None, value: str | None, *_: object) -> int:
        off = (action, name, value) == (sqlite3.SQLITE_PRAGMA, "foreign_keys", "OFF")
        return sqlite3.SQLITE_IGNORE if off else sqlite3.SQLITE_OK

    def stubborn_engine(url: str) -> Engine:
        made = make_engine(url)
        event.listen(made, "connect", lambda conn, _: conn.set_authorizer(ignore_the_switch))
        return made

    monkeypatch.setattr(db, "make_engine", stubborn_engine)  # env.py imports it on every run
    with pytest.raises(RuntimeError, match="could not switch foreign keys off"):
        command.upgrade(cfg, "head")
    assert _all(engine, "SELECT version_num FROM alembic_version") == [("0004",)]
    assert _all(engine, "SELECT job_id FROM landscapes") == [(JOB,)]


def test_the_application_still_enforces_foreign_keys_afterwards(
    cfg: Config, engine: Engine
) -> None:
    command.upgrade(cfg, "head")
    with pytest.raises(IntegrityError):
        _run(engine, "INSERT INTO claim_support (id, claim_id, method) VALUES (1, 9, 'span')")


def test_a_database_in_use_by_a_writer_is_refused_not_damaged(cfg: Config, engine: Engine) -> None:
    """The write lock is taken before anything is read, so a migration never interleaves."""
    command.upgrade(cfg, "0004")
    _job_with_children_at_0004(engine)
    with engine.connect() as writer:
        writer.execute(text("UPDATE topics SET build_count = 1"))  # an open write transaction
        with pytest.raises(OperationalError, match="locked"):
            command.upgrade(cfg, "head")
        writer.rollback()
    assert _all(engine, "SELECT version_num FROM alembic_version") == [("0004",)]
    assert _all(engine, "SELECT job_id FROM landscapes") == [(JOB,)]
