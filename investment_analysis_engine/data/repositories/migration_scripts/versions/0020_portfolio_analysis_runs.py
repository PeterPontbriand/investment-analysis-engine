"""Create the portfolio_analysis_runs table: one stored record of each portfolio analysis the user chose to keep.

Revision ID: 0020_portfolio_analysis_runs
Revises: 0019_exchange_rate_spans

One row for each saved portfolio analysis: its identity, the strategy that ran it, its outcome, when it completed, the
currency it was measured in, the five versions of what it stored, and the envelope (the request, the selection and the
evidence), compressed in the form the ``analysis_runs`` envelope uses. The table has no ticker: a portfolio analysis
has many. This revision adds one table and changes no existing data. Nothing references the table, and it holds no data
any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0020_portfolio_analysis_runs"
down_revision: str = "0019_exchange_rate_spans"
branch_labels: str | None = None
depends_on: str | None = None

_VERSION_FIELDS = (
    "run_schema_version",
    "config_schema_version",
    "method_version",
    "result_schema_version",
    "evidence_codec_version",
)


def upgrade() -> None:
    """Create portfolio_analysis_runs and its completion index."""
    op.create_table(
        "portfolio_analysis_runs",
        sa.Column("portfolio_analysis_id", sa.TEXT(), nullable=False),
        sa.Column("analysis_id", sa.TEXT(), nullable=False),
        sa.Column("method_id", sa.TEXT(), nullable=False),
        sa.Column("outcome", sa.TEXT(), nullable=False),
        sa.Column("completed_at", sa.TEXT(), nullable=False),
        sa.Column("return_currency", sa.TEXT(), nullable=False),
        sa.Column("run_schema_version", sa.INTEGER(), nullable=False),
        sa.Column("config_schema_version", sa.INTEGER(), nullable=False),
        sa.Column("method_version", sa.INTEGER(), nullable=False),
        sa.Column("result_schema_version", sa.INTEGER(), nullable=False),
        sa.Column("evidence_codec_version", sa.INTEGER(), nullable=False),
        sa.Column("envelope_json", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("portfolio_analysis_id", name="pk_portfolio_analysis_runs"),
        sa.CheckConstraint(
            "length(trim(portfolio_analysis_id)) > 0",
            name="ck_portfolio_analysis_runs_portfolio_analysis_id_nonempty",
        ),
        sa.CheckConstraint("length(trim(analysis_id)) > 0", name="ck_portfolio_analysis_runs_analysis_id_nonempty"),
        sa.CheckConstraint("length(trim(method_id)) > 0", name="ck_portfolio_analysis_runs_method_id_nonempty"),
        sa.CheckConstraint(
            "outcome IN ('completed', 'unavailable', 'not_applicable', 'failed')",
            name="ck_portfolio_analysis_runs_outcome_enum",
        ),
        sa.CheckConstraint(
            "length(completed_at) = 27 AND completed_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
            "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(completed_at) IS NOT NULL",
            name="ck_portfolio_analysis_runs_completed_at_utc",
        ),
        sa.CheckConstraint("return_currency IN ('USD', 'CAD')", name="ck_portfolio_analysis_runs_return_currency_enum"),
        *(
            sa.CheckConstraint(
                f"typeof({field}) = 'integer' AND {field} >= 1", name=f"ck_portfolio_analysis_runs_{field}_range"
            )
            for field in _VERSION_FIELDS
        ),
        sa.CheckConstraint(
            "json_valid(envelope_json) AND json_type(envelope_json) = 'object'",
            name="ck_portfolio_analysis_runs_envelope_json_object",
        ),
    )
    op.create_index(
        "ix_portfolio_analysis_runs_completed_at",
        "portfolio_analysis_runs",
        ["completed_at", "portfolio_analysis_id"],
    )


def downgrade() -> None:
    """Drop portfolio_analysis_runs."""
    op.drop_index("ix_portfolio_analysis_runs_completed_at", table_name="portfolio_analysis_runs")
    op.drop_table("portfolio_analysis_runs")
