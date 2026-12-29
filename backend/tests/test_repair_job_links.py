"""`scripts/repair_job_links.py`: restores only empty links, only from the same row of a backup,
and writes nothing without `--yes` or when anything is wrong."""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest
from scripts.repair_job_links import main
from sqlalchemy import Engine, text

from app.storage.db import make_engine

J1, J2 = "1" * 32, "2" * 32


def _run(engine: Engine, *statements: str) -> None:
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))


def _job(job_id: str, topic: int) -> str:
    return (
        "INSERT INTO jobs (id, topic_id, status, stage, progress, stage_detail, checkpoint,"
        f" created_at, attempts, cost_inr) VALUES ('{job_id}', {topic}, 'complete', 'done', 1,"
        " '{}', '{}', '2026-11-01 00:00:00', 0, 0)"
    )


def _landscape(row: int, topic: int, job: str) -> str:
    return (
        "INSERT INTO landscapes (id, topic_id, job_id, version, status, is_current, coverage,"
        f" timeline, open_problems, generated_at) VALUES ({row}, {topic}, '{job}', 1, 'complete',"
        " 1, '{}', '[]', '[]', '2026-11-01 00:00:00')"
    )


def _call(row: int, job: str) -> str:
    return (
        "INSERT INTO llm_calls (id, job_id, purpose, model, prompt_version, attempt, cached,"
        f" status, created_at) VALUES ({row}, '{job}', 'extract', 'm', 'v', 1, 0, 'ok',"
        f" '2026-11-01 00:00:0{row}')"
    )


@pytest.fixture
def files(db_engine: Engine, tmp_path: Path) -> tuple[Path, Path]:
    """(database with every link cleared, backup with every link)."""
    topics = [
        "INSERT INTO topics (id, slug, raw_query, expanded_queries, first_seen_at, build_count)"
        f" VALUES ({i}, '{slug}', '{slug}', '[]', '2026-11-01 00:00:00', 0)"
        for i, slug in ((1, "rag"), (2, "transformers"))
    ]
    rows = [_job(J1, 1), _job(J2, 2), _landscape(1, 1, J1), _landscape(2, 2, J2)]
    _run(db_engine, *topics, *rows, _call(1, J1), _call(2, J2))
    database = Path(str(db_engine.url.database))
    backup = tmp_path / "backup.db"
    shutil.copyfile(database, backup)
    _run(db_engine, "UPDATE landscapes SET job_id = NULL", "UPDATE llm_calls SET job_id = NULL")
    db_engine.dispose()
    return database, backup


def _links(path: Path, table: str) -> list[str | None]:
    engine = make_engine(f"sqlite:///{path}")
    with engine.connect() as conn:
        found = [r[0] for r in conn.execute(text(f"SELECT job_id FROM {table} ORDER BY id"))]
    engine.dispose()
    return found


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _main(database: Path, *backups: Path, yes: bool = False) -> int:
    args = ["--database", str(database)]
    for backup in backups:
        args += ["--backup", str(backup)]
    return main([*args, "--yes"] if yes else args)


def _edit(path: Path, *statements: str) -> None:
    engine = make_engine(f"sqlite:///{path}")
    _run(engine, *statements)
    engine.dispose()


def test_a_dry_run_reports_and_writes_nothing(
    files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    database, backup = files
    before = _sha(database), _sha(backup)
    assert _main(database, backup) == 0
    out = capsys.readouterr().out
    assert "landscapes: would restore 2 link(s) to 2 job(s); 0 empty" in out
    assert "llm_calls: would restore 2 link(s)" in out
    assert "landscapes: rag v1, transformers v1" in out and "nothing was written" in out
    assert "  job 11111111 (rag): landscape rag v1; 1 request(s), ids 1 to 1\n" in out
    assert "  job 22222222 (transformers): landscape transformers v1; 1 request(s), ids 2" in out
    assert (_sha(database), _sha(backup)) == before


def test_yes_restores_every_link_and_a_second_run_finds_none(
    files: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    database, backup = files
    before = _sha(backup)
    assert _main(database, backup, yes=True) == 0
    assert _links(database, "landscapes") == [J1, J2] == _links(database, "llm_calls")
    assert _sha(backup) == before
    capsys.readouterr()
    assert _main(database, backup, yes=True) == 0
    assert "landscapes: restored 0 link(s)" in capsys.readouterr().out


def test_a_link_that_is_set_is_never_changed(files: tuple[Path, Path]) -> None:
    database, backup = files
    _edit(database, f"UPDATE llm_calls SET job_id = '{J2}' WHERE id = 1")
    assert _main(database, backup, yes=True) == 0
    assert _links(database, "llm_calls") == [J2, J2]


@pytest.mark.parametrize(
    ("change", "table"),
    [
        ("UPDATE landscapes SET version = 7 WHERE id = 1", "landscapes"),
        ("UPDATE landscapes SET generated_at = '2026-11-02 00:00:00' WHERE id = 1", "landscapes"),
        ("UPDATE llm_calls SET model = 'other' WHERE id = 1", "llm_calls"),
        ("UPDATE llm_calls SET created_at = '2026-11-02 00:00:00' WHERE id = 1", "llm_calls"),
    ],
)
def test_a_row_that_is_not_the_same_row_keeps_its_empty_link(
    files: tuple[Path, Path], capsys: pytest.CaptureFixture[str], change: str, table: str
) -> None:
    database, backup = files
    _edit(database, change)
    assert _main(database, backup, yes=True) == 0
    assert _links(database, table) == [None, J2]
    assert f"{table}: restored 1 link(s) to 1 job(s); 1 empty" in capsys.readouterr().out


@pytest.mark.parametrize(
    "change",
    [f"DELETE FROM jobs WHERE id = '{J1}'", f"UPDATE jobs SET topic_id = 2 WHERE id = '{J1}'"],
)
def test_a_job_that_is_gone_or_another_topics_is_not_linked(
    files: tuple[Path, Path], change: str
) -> None:
    database, backup = files
    _edit(database, change)
    assert _main(database, backup, yes=True) == 0
    assert _links(database, "landscapes") == [None, J2] == _links(database, "llm_calls")


def test_backups_that_disagree_stop_the_repair(
    files: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database, backup = files
    other = tmp_path / "other.db"
    shutil.copyfile(backup, other)
    _edit(other, f"UPDATE llm_calls SET job_id = '{J2}' WHERE id = 1")
    before = _sha(database)
    assert _main(database, backup, other, yes=True) == 1
    assert "disagree about the job of llm_calls 1" in capsys.readouterr().err
    assert _sha(database) == before


@pytest.mark.parametrize("table", ["landscapes", "llm_calls"])
def test_a_failure_after_the_first_write_undoes_everything(
    files: tuple[Path, Path], capsys: pytest.CaptureFixture[str], table: str
) -> None:
    """The second row of `table` cannot be written; the rows written before it are undone."""
    database, backup = files
    _edit(
        database,
        f"CREATE TRIGGER stop BEFORE UPDATE ON {table} WHEN OLD.id = 2"
        " BEGIN SELECT RAISE(ABORT, 'stopped'); END",
    )
    assert _main(database, backup, yes=True) == 1
    assert "nothing was written" in capsys.readouterr().err
    assert _links(database, "landscapes") == [None, None] == _links(database, "llm_calls")


def test_two_backups_together_restore_what_neither_has_alone(
    files: tuple[Path, Path], tmp_path: Path
) -> None:
    database, backup = files
    other = tmp_path / "other.db"
    shutil.copyfile(backup, other)
    _edit(backup, "UPDATE llm_calls SET job_id = NULL WHERE id = 1")
    _edit(other, "UPDATE llm_calls SET job_id = NULL WHERE id = 2")
    assert _main(database, backup, other, yes=True) == 0
    assert _links(database, "llm_calls") == [J1, J2]


def test_wrong_files_are_refused(
    files: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database, backup = files
    not_a_database = tmp_path / "notes.txt"
    not_a_database.write_text("not a database", encoding="utf-8")
    missing = tmp_path / "missing.db"
    before = _sha(database)
    assert _main(database, missing, yes=True) == 1
    assert _main(database, database, yes=True) == 1
    assert _main(database, not_a_database, yes=True) == 1
    assert _main(missing, backup, yes=True) == 1
    odd = tmp_path / "app.db?mode=memory"
    shutil.copyfile(database, odd)
    assert _main(odd, backup, yes=True) == 1
    assert capsys.readouterr().err.count("nothing was written") == 5
    assert _sha(database) == before and not missing.exists()
