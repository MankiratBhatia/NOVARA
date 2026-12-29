"""course format 3, its two claim labels and bibliographic records

Learning step V2-4a, E1 (`docs/PHASE_8_LEARNING_V2_4A_PLAN.md`, section 3; decision E-2, approved
by the owner on 2026-12-16). Every existing row keeps its values.

- `courses.format` also allows 3 (`contract_v2`), with no primer, as format 2.
- `lesson_claims.label` also allows `rule_of_thumb` and `practice`.
- `bibliographic_records` (new, empty): works not on arXiv that a lesson may credit
  (`contract_v2` section 8.4, sources policy P-4).

Both changed tables are rebuilt on SQLite. `claim_support` rows point at `lesson_claims` with
ON DELETE CASCADE, so this revision relies on `env.py` switching foreign keys off.

The downgrade refuses while a format 3 course, a claim with a new label or a bibliographic record
exists: the previous schema cannot hold them.

Revision ID: 0009
Revises: 0008
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_LABELS = ("teaching", "research", "metadata", "example", "computed", "gap", "about")
_NEW_LABELS = (*_OLD_LABELS, "rule_of_thumb", "practice")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _rebuild(formats: str, without_primer: str, labels: tuple[str, ...]) -> None:
    with op.batch_alter_table("courses", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_courses_primer_matches_format"), type_="check")
        batch_op.drop_constraint(op.f("ck_courses_format_known"), type_="check")
        batch_op.create_check_constraint(op.f("ck_courses_format_known"), f"format IN ({formats})")
        batch_op.create_check_constraint(
            op.f("ck_courses_primer_matches_format"),
            "(format = 1 AND primer_sha256 IS NOT NULL AND primer_reviewed IS NOT NULL)"
            f" OR ({without_primer} AND primer_sha256 IS NULL AND primer_reviewed IS NULL)",
        )
    with op.batch_alter_table("lesson_claims", schema=None) as batch_op:
        batch_op.drop_constraint(op.f("ck_lesson_claims_claim_label"), type_="check")
        batch_op.create_check_constraint(op.f("ck_lesson_claims_claim_label"), _in("label", labels))


def upgrade() -> None:
    _rebuild("1, 2, 3", "format IN (2, 3)", _NEW_LABELS)
    op.create_table(
        "bibliographic_records",
        sa.Column("record_id", sa.String(), nullable=False),
        sa.Column(
            "source",
            sa.Enum(
                "openalex",
                name="bibliographic_source",
                native_enum=False,
                create_constraint=False,  # declared once, by name, below
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("work_id", sa.String(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("authors", sa.JSON(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("venue", sa.Text(), nullable=True),
        sa.Column("abstract", sa.Text(), nullable=True),
        sa.Column("fetched_on", sa.Date(), nullable=False),
        sa.Column("record_sha256", sa.String(), nullable=False),
        sa.CheckConstraint(
            "source IN ('openalex')", name=op.f("ck_bibliographic_records_bibliographic_source")
        ),
        sa.CheckConstraint(
            "record_id = source || ':' || work_id",
            name=op.f("ck_bibliographic_records_id_matches_work"),
        ),
        sa.PrimaryKeyConstraint("record_id", name=op.f("pk_bibliographic_records")),
    )


def _count(sql: str) -> int:
    return int(op.get_bind().execute(sa.text(sql)).scalar_one())


def downgrade() -> None:
    held = {
        "format 3 course(s)": _count("SELECT COUNT(*) FROM courses WHERE format = 3"),
        "claim(s) labelled `rule_of_thumb` or `practice`": _count(
            "SELECT COUNT(*) FROM lesson_claims WHERE label IN ('rule_of_thumb', 'practice')"
        ),
        "`bibliographic_records` row(s)": _count("SELECT COUNT(*) FROM bibliographic_records"),
    }
    found = [f"{n} {what}" for what, n in held.items() if n]
    if found:
        raise RuntimeError(
            "refusing to downgrade 0009: the database holds " + ", ".join(found) + "; "
            "the previous schema cannot hold them. Nothing has been changed."
        )
    op.drop_table("bibliographic_records")
    _rebuild("1, 2", "format = 2", _OLD_LABELS)
