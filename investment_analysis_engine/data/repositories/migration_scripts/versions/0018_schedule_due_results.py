"""Record the result of each schedule's latest due time.

Revision ID: 0018_schedule_due_results
Revises: 0017_watchlist_entry_ids

A scheduled refresh that does not run left only a log line. Three new columns keep the facts: ``last_due_at`` (the
latest due instant the scheduler dealt with), ``last_due_result`` (``started``, ``skipped_late`` or ``not_started``)
and ``last_refresh_id`` (the refresh a ``started`` due instant began). Every stored schedule keeps its days, time and
progress and gets three empty columns, which stay empty until its next due instant.

SQLite cannot add a column inside the stored table definition, which the readiness check compares exactly, so this
revision recreates ``schedules`` in both directions and keeps every row. Nothing references ``schedules``, so no other
table is affected. Downgrade drops the three columns and their facts.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0018_schedule_due_results"
down_revision: str = "0017_watchlist_entry_ids"
branch_labels: str | None = None
depends_on: str | None = None

_COLUMNS = ("watchlist_id", "days", "local_time", "time_zone", "last_handled_at", "schema_version")
_UTC_PATTERN = (
    "length({column}) = 27 AND {column} GLOB "
    "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
    "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime({column}) IS NOT NULL"
)


def _create_schedules(*, with_due_results: bool) -> None:
    """Create ``schedules`` with or without the three due-result columns."""
    op.create_table(
        "schedules",
        sa.Column("watchlist_id", sa.TEXT(), nullable=False),
        sa.Column("days", sa.TEXT(), nullable=False),
        sa.Column("local_time", sa.TEXT(), nullable=False),
        sa.Column("time_zone", sa.TEXT(), nullable=False),
        sa.Column("last_handled_at", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        *(
            (
                sa.Column("last_due_at", sa.TEXT(), nullable=True),
                sa.Column("last_due_result", sa.TEXT(), nullable=True),
                sa.Column("last_refresh_id", sa.TEXT(), nullable=True),
            )
            if with_due_results
            else ()
        ),
        sa.PrimaryKeyConstraint("watchlist_id", name="pk_schedules"),
        sa.ForeignKeyConstraint(
            ["watchlist_id"], ["watchlists.watchlist_id"], ondelete="CASCADE", name="fk_schedules_watchlist_id"
        ),
        sa.CheckConstraint("length(trim(days)) > 0", name="ck_schedules_days_nonempty"),
        sa.CheckConstraint(
            "length(local_time) = 5 AND local_time GLOB '[0-2][0-9]:[0-5][0-9]' AND time(local_time) IS NOT NULL",
            name="ck_schedules_local_time_hhmm",
        ),
        sa.CheckConstraint("length(trim(time_zone)) > 0", name="ck_schedules_time_zone_nonempty"),
        sa.CheckConstraint(_UTC_PATTERN.format(column="last_handled_at"), name="ck_schedules_last_handled_at_utc"),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1", name="ck_schedules_schema_version_range"
        ),
        *(
            (
                sa.CheckConstraint(
                    f"last_due_at IS NULL OR ({_UTC_PATTERN.format(column='last_due_at')})",
                    name="ck_schedules_last_due_at_utc",
                ),
                sa.CheckConstraint(
                    "last_due_result IS NULL OR last_due_result IN ('started', 'skipped_late', 'not_started')",
                    name="ck_schedules_last_due_result_enum",
                ),
                sa.CheckConstraint(
                    "(last_due_at IS NULL) = (last_due_result IS NULL)", name="ck_schedules_last_due_pair"
                ),
                sa.CheckConstraint(
                    "last_refresh_id IS NULL OR last_due_result = 'started'", name="ck_schedules_last_refresh_started"
                ),
                sa.CheckConstraint(
                    "last_refresh_id IS NULL OR length(last_refresh_id) = 36",
                    name="ck_schedules_last_refresh_id_uuid",
                ),
            )
            if with_due_results
            else ()
        ),
    )


def _replace_schedules(*, with_due_results: bool) -> None:
    """Rebuild ``schedules`` with or without the due-result columns, keeping every row.

    The rows wait in a plain backup table while the table is dropped and created again under its own name: SQLite
    rewrites the stored definition of a renamed table, and the readiness check compares that definition text exactly.
    """
    columns = ", ".join(_COLUMNS)
    op.execute(f"CREATE TABLE schedules_backup AS SELECT {columns} FROM schedules")  # noqa: S608
    op.drop_table("schedules")
    _create_schedules(with_due_results=with_due_results)
    op.execute(f"INSERT INTO schedules ({columns}) SELECT {columns} FROM schedules_backup")  # noqa: S608
    op.drop_table("schedules_backup")


def upgrade() -> None:
    """Rebuild ``schedules`` with the three empty due-result columns."""
    _replace_schedules(with_due_results=True)


def downgrade() -> None:
    """Rebuild ``schedules`` without the due-result columns."""
    _replace_schedules(with_due_results=False)
