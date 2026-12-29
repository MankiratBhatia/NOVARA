"""Alembic environment. Offline and online runs share the same metadata and URL logic.

**SQLite.** SQLite changes a constraint by rebuilding the table: copy, drop, rename. With
foreign keys on (as the application runs), dropping the old table fires the `ON DELETE` rules
of every row that points at it: links are cleared and cascading children deleted, without an
error. `0005` and `0008` lost links that way (`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`, section 2).
So an online run on SQLite:

1. switches foreign keys off on its own connection, before any transaction (inside one the
   switch does nothing, silently), and refuses to go on unless they are off;
2. runs every requested revision in ONE transaction that takes the write lock first
   (`BEGIN IMMEDIATE`), so a failure leaves the file as it was;
3. checks foreign keys before the commit: more broken links than before the run between any two
   tables fail it, and everything is rolled back. (Counts, not rows: a rebuild may renumber
   rows, so a run that mends one link and breaks another between the same tables would pass.)

**What step 3 cannot see:** a link that was cleared to NULL, or a child row that was deleted.
Neither is a broken link, and both are what `0005` and `0008` did or `ON DELETE CASCADE` would do.
Only step 1 prevents them, so a revision that deletes or clears rows itself must check its own work.

Every online command takes the write lock, `alembic current` and an upgrade with nothing to do
included: while another process is writing, it waits up to the driver's 5 s and then fails.

The connection is closed at the end, so no other connection ever runs with foreign keys off.
"""

from __future__ import annotations

from collections import Counter

from alembic import context
from sqlalchemy import Connection, event

from app.config import get_settings
from app.storage import models
from app.storage.db import make_engine, resolve_database_url

config = context.config
target_metadata = models.Base.metadata


def _url() -> str:
    # A caller (tests, scripts) may set `sqlalchemy.url`; otherwise use the app settings.
    return config.get_main_option("sqlalchemy.url") or resolve_database_url(
        get_settings().database_url
    )


def _prepare_sqlite(connection: Connection) -> None:
    """Foreign keys off, and explicit transactions: the driver opens none before a schema
    statement, so without this a failed migration would keep the tables it had changed."""
    driver = connection.connection.driver_connection
    assert driver is not None
    driver.isolation_level = None  # the driver starts no transaction of its own
    driver.execute("PRAGMA foreign_keys=OFF")
    if driver.execute("PRAGMA foreign_keys").fetchone() != (0,):
        raise RuntimeError("could not switch foreign keys off; nothing has been changed")
    event.listen(connection, "begin", lambda conn: conn.exec_driver_sql("BEGIN IMMEDIATE"))


def _broken_links(connection: Connection) -> Counter[tuple[str, str]]:
    """(child table, parent table) -> rows whose foreign key names no row."""
    rows = connection.exec_driver_sql("PRAGMA foreign_key_check")
    return Counter((str(row[0]), str(row[2])) for row in rows)


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(_url())
    sqlite = engine.dialect.name == "sqlite"
    try:
        with engine.connect() as connection:
            if sqlite:
                _prepare_sqlite(connection)
            # Alembic joins this transaction instead of opening its own, on every database. A
            # revision that needs an `autocommit_block()` would have to change this.
            with connection.begin():
                before = _broken_links(connection) if sqlite else Counter()
                context.configure(
                    connection=connection,
                    target_metadata=target_metadata,
                    render_as_batch=True,
                    compare_type=True,
                )
                with context.begin_transaction():
                    context.run_migrations()
                broken = (_broken_links(connection) - before) if sqlite else Counter()
                if broken:
                    links = ", ".join(f"{c} -> {p} ({n})" for (c, p), n in sorted(broken.items()))
                    raise RuntimeError(
                        f"the migration would leave broken links: {links}. "
                        "Nothing has been changed."
                    )
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
