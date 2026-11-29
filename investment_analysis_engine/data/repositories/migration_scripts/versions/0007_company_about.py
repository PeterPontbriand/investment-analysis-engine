"""Create the company_about table: the current descriptive details of a company, one row per ticker.

Revision ID: 0007_company_about
Revises: 0006_run_watchlist_columns

The row is the six details Yahoo gives for a ticker (description, website, country, employees, chief executive and
industry), stored as one JSON object beside the time they were checked and the provider that gave them. A lookup
replaces the row whole; no earlier version is kept. The details are not evidence: no analysis, run or strategy reads
them. Nothing references this table, and it holds no data any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0007_company_about"
down_revision: str = "0006_run_watchlist_columns"
branch_labels: str | None = None
depends_on: str | None = None

_UTC = (
    "length({0}) = 27 AND {0} GLOB "
    "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
    "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime({0}) IS NOT NULL"
)


def upgrade() -> None:
    """Create company_about."""
    op.create_table(
        "company_about",
        sa.Column("ticker", sa.TEXT(), nullable=False),
        sa.Column("refreshed_at", sa.TEXT(), nullable=False),
        sa.Column("provider_id", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.Column("details_json", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("ticker", name="pk_company_about"),
        sa.CheckConstraint(
            "length(trim(ticker)) > 0 AND ticker = upper(ticker)",
            name="ck_company_about_ticker_upper_nonempty",
        ),
        sa.CheckConstraint(_UTC.format("refreshed_at"), name="ck_company_about_refreshed_at_utc"),
        sa.CheckConstraint("length(trim(provider_id)) > 0", name="ck_company_about_provider_id_nonempty"),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_company_about_schema_version_range",
        ),
        sa.CheckConstraint(
            "json_valid(details_json) AND json_type(details_json) = 'object'",
            name="ck_company_about_details_json_object",
        ),
    )


def downgrade() -> None:
    """Drop company_about; no earlier revision's data depends on it."""
    op.drop_table("company_about")
