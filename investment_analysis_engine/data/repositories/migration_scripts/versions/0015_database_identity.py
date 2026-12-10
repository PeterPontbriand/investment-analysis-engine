"""Add the database identity: one row that names this database, which a backup and a restore carry.

Revision ID: 0015_database_identity
Revises: 0014_users

An outside record that points at a saved run needs to say which database the run is in. The identity is a random UUID
that this revision creates once, in one row of ``database_identity``. It lives in the database file, so a backup, a
restore and a moved file keep it, and an erased database that is created again gets a new one. The engine's service
store follows the file: its registry entry takes the identity the file holds.

The downgrade drops the table. The identity is then lost, and the next upgrade creates a new one.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0015_database_identity"
down_revision: str = "0014_users"
branch_labels: str | None = None
depends_on: str | None = None

_RANDOM_UUID = (
    "lower(hex(randomblob(4))) || '-' || lower(hex(randomblob(2))) || '-4' || substr(lower(hex(randomblob(2))), 2)"
    " || '-' || substr('89ab', abs(random()) % 4 + 1, 1) || substr(lower(hex(randomblob(2))), 2)"
    " || '-' || lower(hex(randomblob(6)))"
)
"""SQL that builds a random version 4 UUID in lower-case text, as the engine writes one."""


def upgrade() -> None:
    """Create database_identity and write the database's identity."""
    op.create_table(
        "database_identity",
        sa.Column("singleton", sa.INTEGER(), nullable=False),
        sa.Column("database_id", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("singleton", name="pk_database_identity"),
        sa.CheckConstraint("singleton = 1", name="ck_database_identity_singleton_one"),
        sa.CheckConstraint(
            "length(database_id) = 36 AND database_id GLOB "
            "'[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]-[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-"
            "[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-"
            "[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'",
            name="ck_database_identity_database_id_uuid",
        ),
    )
    op.execute(f"INSERT INTO database_identity (singleton, database_id) VALUES (1, {_RANDOM_UUID})")  # noqa: S608


def downgrade() -> None:
    """Drop database_identity."""
    op.drop_table("database_identity")
