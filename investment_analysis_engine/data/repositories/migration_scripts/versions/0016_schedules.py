"""Create the schedules table: when the engine refreshes a watchlist on its own.

Revision ID: 0016_schedules
Revises: 0015_database_identity

One row for each watchlist that has a schedule: the days of the week, the local time and the named time zone of the
refresh, and ``last_handled_at``, the latest due instant that the engine's scheduler has dealt with. The row is deleted
with its watchlist. No existing row changes, and no watchlist has a schedule until a user sets one. The downgrade
drops the table: the schedules are lost, and the watchlists and saved runs are not touched.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0016_schedules"
down_revision: str = "0015_database_identity"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create schedules."""
    op.create_table(
        "schedules",
        sa.Column("watchlist_id", sa.TEXT(), nullable=False),
        sa.Column("days", sa.TEXT(), nullable=False),
        sa.Column("local_time", sa.TEXT(), nullable=False),
        sa.Column("time_zone", sa.TEXT(), nullable=False),
        sa.Column("last_handled_at", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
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
        sa.CheckConstraint(
            "length(last_handled_at) = 27 AND last_handled_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
            "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(last_handled_at) IS NOT NULL",
            name="ck_schedules_last_handled_at_utc",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1", name="ck_schedules_schema_version_range"
        ),
    )


def downgrade() -> None:
    """Drop schedules; the watchlists and the saved runs do not depend on it."""
    op.drop_table("schedules")
