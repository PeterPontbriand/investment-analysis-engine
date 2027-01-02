"""Create the filing_facts table: the figures read from an annual report that SEC's Company Facts lacks.

Revision ID: 0021_filing_facts
Revises: 0020_portfolio_analysis_runs

One row for each filing read: its accession, the company's CIK, the version of the reading and the figures as a JSON
object. A filing never changes, so a row is read again only under a newer version of the reading. This revision adds
one table and changes no existing data. Nothing references the table, and it holds no data any earlier revision needs,
so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0021_filing_facts"
down_revision: str = "0020_portfolio_analysis_runs"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create filing_facts."""
    op.create_table(
        "filing_facts",
        sa.Column("accession", sa.TEXT(), nullable=False),
        sa.Column("cik", sa.TEXT(), nullable=False),
        sa.Column("reading_version", sa.INTEGER(), nullable=False),
        sa.Column("facts_json", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("accession", name="pk_filing_facts"),
        sa.CheckConstraint("length(trim(accession)) > 0", name="ck_filing_facts_accession_nonempty"),
        sa.CheckConstraint("length(trim(cik)) > 0", name="ck_filing_facts_cik_nonempty"),
        sa.CheckConstraint(
            "typeof(reading_version) = 'integer' AND reading_version >= 1",
            name="ck_filing_facts_reading_version_range",
        ),
        sa.CheckConstraint(
            "json_valid(facts_json) AND json_type(facts_json) = 'object'",
            name="ck_filing_facts_facts_json_object",
        ),
    )


def downgrade() -> None:
    """Drop filing_facts."""
    op.drop_table("filing_facts")
