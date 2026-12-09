"""Create the refresh_records table: one stored record of each refresh that saves its runs.

Revision ID: 0013_refresh_records
Revises: 0012_remove_telemetry

One row for each refresh: its watchlist when it ran, its origin, where it is (queued, running or how it ended), when it
was queued, started and ended, and how many entries it held, stopped on an unexpected problem and never started. The
saved runs stay in ``analysis_runs``. A refresh from before this revision has no row, and nothing is backfilled: the
engine cannot know afterwards how many entries such a refresh held. Nothing references this table, and it holds no data
any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0013_refresh_records"
down_revision: str = "0012_remove_telemetry"
branch_labels: str | None = None
depends_on: str | None = None

_STATES = "'queued', 'running', 'completed', 'stopped', 'failed', 'interrupted'"
_ENDED = "'completed', 'stopped', 'failed', 'interrupted'"


def _utc(column: str) -> str:
    """Return the check that a timestamp column is empty or a fixed-width UTC instant."""
    return (
        f"{column} IS NULL OR (length({column}) = 27 AND {column} GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        f"[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime({column}) IS NOT NULL)"
    )


def upgrade() -> None:
    """Create refresh_records and its watchlist index."""
    op.create_table(
        "refresh_records",
        sa.Column("refresh_id", sa.TEXT(), nullable=False),
        sa.Column("watchlist_id", sa.TEXT(), nullable=True),
        sa.Column("watchlist_name", sa.TEXT(), nullable=True),
        sa.Column("origin", sa.TEXT(), nullable=False),
        sa.Column("state", sa.TEXT(), nullable=False),
        sa.Column("queued_at", sa.TEXT(), nullable=False),
        sa.Column("started_at", sa.TEXT(), nullable=True),
        sa.Column("ended_at", sa.TEXT(), nullable=True),
        sa.Column("entry_count", sa.INTEGER(), nullable=False),
        sa.Column("unexpected_problem_count", sa.INTEGER(), nullable=True),
        sa.Column("not_started_count", sa.INTEGER(), nullable=True),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.PrimaryKeyConstraint("refresh_id", name="pk_refresh_records"),
        sa.CheckConstraint("length(trim(refresh_id)) > 0", name="ck_refresh_records_refresh_id_nonempty"),
        sa.CheckConstraint("length(trim(origin)) > 0", name="ck_refresh_records_origin_nonempty"),
        sa.CheckConstraint(f"state IN ({_STATES})", name="ck_refresh_records_state_enum"),
        sa.CheckConstraint(
            "(watchlist_id IS NULL) = (watchlist_name IS NULL)", name="ck_refresh_records_watchlist_pair"
        ),
        sa.CheckConstraint(_utc("queued_at"), name="ck_refresh_records_queued_at_utc"),
        sa.CheckConstraint(_utc("started_at"), name="ck_refresh_records_started_at_utc"),
        sa.CheckConstraint(_utc("ended_at"), name="ck_refresh_records_ended_at_utc"),
        sa.CheckConstraint(
            "typeof(entry_count) = 'integer' AND entry_count >= 1", name="ck_refresh_records_entry_count_range"
        ),
        sa.CheckConstraint(f"(ended_at IS NOT NULL) = (state IN ({_ENDED}))", name="ck_refresh_records_ended_at_state"),
        sa.CheckConstraint(
            "(state != 'queued' OR started_at IS NULL) AND "
            "(state NOT IN ('running', 'completed') OR started_at IS NOT NULL)",
            name="ck_refresh_records_started_at_state",
        ),
        sa.CheckConstraint(
            "(ended_at IS NOT NULL OR (unexpected_problem_count IS NULL AND not_started_count IS NULL)) AND "
            "(ended_at IS NULL OR state IN ('failed', 'interrupted') OR "
            "(unexpected_problem_count IS NOT NULL AND not_started_count IS NOT NULL))",
            name="ck_refresh_records_counts_state",
        ),
        sa.CheckConstraint(
            "(unexpected_problem_count IS NULL OR (typeof(unexpected_problem_count) = 'integer' "
            "AND unexpected_problem_count BETWEEN 0 AND entry_count)) AND "
            "(not_started_count IS NULL OR (typeof(not_started_count) = 'integer' "
            "AND not_started_count BETWEEN 0 AND entry_count))",
            name="ck_refresh_records_counts_range",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_refresh_records_schema_version_range",
        ),
    )
    op.create_index("ix_refresh_records_watchlist", "refresh_records", ["watchlist_id"])


def downgrade() -> None:
    """Drop refresh_records and its index; no earlier revision's data depends on it."""
    op.drop_index("ix_refresh_records_watchlist", table_name="refresh_records")
    op.drop_table("refresh_records")
