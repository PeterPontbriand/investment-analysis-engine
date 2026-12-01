"""Create the sec_identity table: the SEC identity the user declared through the engine, one row at most.

Revision ID: 0009_sec_identity
Revises: 0008_workspace_state

The row holds the identity text exactly as the user declared it and the instant it was set. No row means no stored
identity, and the engine then reads the ``SEC_USER_AGENT`` environment variable and the settings folder's ``.env``
file, in that order. The table lives in the user's own database and nowhere else; the sample workspace's files never
hold a row. Nothing references this table, and it holds no data any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0009_sec_identity"
down_revision: str = "0008_workspace_state"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create sec_identity."""
    op.create_table(
        "sec_identity",
        sa.Column("singleton", sa.INTEGER(), nullable=False),
        sa.Column("identity", sa.TEXT(), nullable=False),
        sa.Column("set_at", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("singleton", name="pk_sec_identity"),
        sa.CheckConstraint("singleton = 1", name="ck_sec_identity_singleton_one"),
        sa.CheckConstraint("length(identity) > 0", name="ck_sec_identity_not_empty"),
    )


def downgrade() -> None:
    """Drop sec_identity; no earlier revision's data depends on it."""
    op.drop_table("sec_identity")
