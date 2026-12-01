"""Create the workspace_state table: which workspace the engine works in, one row at most.

Revision ID: 0008_workspace_state
Revises: 0007_company_about

The row says whether the engine works on the user's own workspace or on the sample workspace. No row means the
user's own workspace, so a database that never switched holds no row. The table lives in the user's database and
nowhere else; the sample workspace's own file never holds a row. Nothing references this table, and it holds no data
any earlier revision needs, so the downgrade drops it.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0008_workspace_state"
down_revision: str = "0007_company_about"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Create workspace_state."""
    op.create_table(
        "workspace_state",
        sa.Column("singleton", sa.INTEGER(), nullable=False),
        sa.Column("active", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("singleton", name="pk_workspace_state"),
        sa.CheckConstraint("singleton = 1", name="ck_workspace_state_singleton_one"),
        sa.CheckConstraint("active IN ('user', 'sample')", name="ck_workspace_state_active_known"),
    )


def downgrade() -> None:
    """Drop workspace_state; no earlier revision's data depends on it."""
    op.drop_table("workspace_state")
