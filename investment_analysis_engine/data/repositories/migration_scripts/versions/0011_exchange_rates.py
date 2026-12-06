"""Create the exchange_rates table: the daily exchange rates a currency conversion has read.

Revision ID: 0011_exchange_rates
Revises: 0010_listing_links

One row for each series and rate date: the rate, and when this application read it. A published rate never changes, so
a row is kept as it is and never read again. Nothing references this table, and it holds no data any earlier revision
needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0011_exchange_rates"
down_revision: str = "0010_listing_links"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create exchange_rates."""
    op.create_table(
        "exchange_rates",
        sa.Column("rate_id", sa.INTEGER(), nullable=False),
        sa.Column("series", sa.TEXT(), nullable=False),
        sa.Column("rate_date", sa.TEXT(), nullable=False),
        sa.Column("value", sa.REAL(), nullable=False),
        sa.Column("fetched_at", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.PrimaryKeyConstraint("rate_id", name="pk_exchange_rates"),
        sa.UniqueConstraint("series", "rate_date", name="uq_exchange_rates_1"),
        sa.CheckConstraint("length(trim(series)) > 0", name="ck_exchange_rates_series_nonempty"),
        sa.CheckConstraint(
            (
                "length(rate_date) = 10 AND rate_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
                "AND date(rate_date) = rate_date"
            ),
            name="ck_exchange_rates_rate_date_iso",
        ),
        sa.CheckConstraint("typeof(value) = 'real' AND value > 0", name="ck_exchange_rates_value_positive"),
        sa.CheckConstraint(
            (
                "length(fetched_at) = 27 AND fetched_at GLOB "
                "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
                "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(fetched_at) IS NOT NULL"
            ),
            name="ck_exchange_rates_fetched_at_utc",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_exchange_rates_schema_version_range",
        ),
    )


def downgrade() -> None:
    """Drop exchange_rates; no earlier revision's data depends on it."""
    op.drop_table("exchange_rates")
