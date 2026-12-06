"""Create the listing_links table: the link of each Canadian ticker to the US listing of its share class.

Revision ID: 0010_listing_links
Revises: 0009_sec_identity

A row is either a link (the SEC filer's CIK, the share-class FIGI and the US ticker the link was made through) or the
stored answer that no link could be made, with the reason. Each row says when it was resolved; a row whose ticker later
resolves differently is marked superseded and kept. The repository keeps one current row per ticker (as it does for
instrument profiles), because a partial unique index is not one the schema check accepts.
Nothing references this table, and it holds no data any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0010_listing_links"
down_revision: str = "0009_sec_identity"
branch_labels: str | None = None
depends_on: str | None = None

_UTC = (
    "length({0}) = 27 AND {0} GLOB "
    "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
    "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime({0}) IS NOT NULL"
)


def upgrade() -> None:
    """Create listing_links and its ticker index."""
    op.create_table(
        "listing_links",
        sa.Column("link_id", sa.INTEGER(), nullable=False),
        sa.Column("ticker", sa.TEXT(), nullable=False),
        sa.Column("outcome", sa.TEXT(), nullable=False),
        sa.Column("cik", sa.TEXT(), nullable=True),
        sa.Column("share_class_figi", sa.TEXT(), nullable=True),
        sa.Column("us_ticker", sa.TEXT(), nullable=True),
        sa.Column("resolved_at", sa.TEXT(), nullable=False),
        sa.Column("superseded_at", sa.TEXT(), nullable=True),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.PrimaryKeyConstraint("link_id", name="pk_listing_links"),
        sa.CheckConstraint(
            "length(trim(ticker)) > 0 AND ticker = upper(ticker)",
            name="ck_listing_links_ticker_upper_nonempty",
        ),
        sa.CheckConstraint(
            (
                "outcome IN ('linked', 'ticker_not_found', 'share_class_ambiguous', 'no_us_listing', "
                "'us_listing_ambiguous', 'not_in_sec_list', 'sec_filer_ambiguous')"
            ),
            name="ck_listing_links_outcome_known",
        ),
        sa.CheckConstraint("(outcome = 'linked') = (cik IS NOT NULL)", name="ck_listing_links_cik_when_linked"),
        sa.CheckConstraint(
            "outcome != 'linked' OR (share_class_figi IS NOT NULL AND us_ticker IS NOT NULL)",
            name="ck_listing_links_linked_holds_figi_and_us_ticker",
        ),
        sa.CheckConstraint(_UTC.format("resolved_at"), name="ck_listing_links_resolved_at_utc"),
        sa.CheckConstraint(
            "superseded_at IS NULL OR (" + _UTC.format("superseded_at") + ")",
            name="ck_listing_links_superseded_at_utc",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_listing_links_schema_version_range",
        ),
    )
    op.create_index("ix_listing_links_ticker", "listing_links", ["ticker"])


def downgrade() -> None:
    """Drop listing_links; no earlier revision's data depends on it."""
    op.drop_index("ix_listing_links_ticker", table_name="listing_links")
    op.drop_table("listing_links")
