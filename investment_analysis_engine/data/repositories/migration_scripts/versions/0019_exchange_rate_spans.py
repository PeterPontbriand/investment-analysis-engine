"""Create the exchange_rate_spans table: the runs of days whose exchange rates have been read.

Revision ID: 0019_exchange_rate_spans
Revises: 0018_schedule_due_results

A gap between two stored rates can be a weekend, a holiday or days nobody asked for, so the stored rates alone cannot
say whether a range of days was read. Each row is one joined run of days of one series, first to last inclusive, and
when its oldest part was read. The table starts empty: a rate stored by an earlier revision is kept, and the days around
it are read again once, the next time a range or a quote needs them. Nothing references this table, so the downgrade
drops it and keeps every stored rate.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0019_exchange_rate_spans"
down_revision: str = "0018_schedule_due_results"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create exchange_rate_spans."""
    op.create_table(
        "exchange_rate_spans",
        sa.Column("span_id", sa.INTEGER(), nullable=False),
        sa.Column("series", sa.TEXT(), nullable=False),
        sa.Column("first_date", sa.TEXT(), nullable=False),
        sa.Column("last_date", sa.TEXT(), nullable=False),
        sa.Column("fetched_at", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.PrimaryKeyConstraint("span_id", name="pk_exchange_rate_spans"),
        sa.UniqueConstraint("series", "first_date", name="uq_exchange_rate_spans_1"),
        sa.CheckConstraint("length(trim(series)) > 0", name="ck_exchange_rate_spans_series_nonempty"),
        sa.CheckConstraint(
            (
                "length(first_date) = 10 AND first_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
                "AND date(first_date) = first_date"
            ),
            name="ck_exchange_rate_spans_first_date_iso",
        ),
        sa.CheckConstraint(
            (
                "length(last_date) = 10 AND last_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
                "AND date(last_date) = last_date"
            ),
            name="ck_exchange_rate_spans_last_date_iso",
        ),
        sa.CheckConstraint("first_date <= last_date", name="ck_exchange_rate_spans_order"),
        sa.CheckConstraint(
            (
                "length(fetched_at) = 27 AND fetched_at GLOB "
                "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
                "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(fetched_at) IS NOT NULL"
            ),
            name="ck_exchange_rate_spans_fetched_at_utc",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_exchange_rate_spans_schema_version_range",
        ),
    )


def downgrade() -> None:
    """Drop exchange_rate_spans; every stored rate stays."""
    op.drop_table("exchange_rate_spans")
