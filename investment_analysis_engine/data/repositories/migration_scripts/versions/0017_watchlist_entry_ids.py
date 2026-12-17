"""Give every watchlist entry a stable ID.

Revision ID: 0017_watchlist_entry_ids
Revises: 0016_schedules

An entry was addressed only by its position, which changes when an earlier entry is removed. Two clients of one engine
could therefore remove the wrong entry. The new ``entry_id`` column holds a random UUID that an entry keeps for its
whole life. Upgrade gives each stored entry a new ID; positions, tickers and selections stay as they are.

SQLite cannot add a column inside the stored table definition, which the readiness check compares exactly, so this
revision recreates ``watchlist_entries`` in both directions and keeps every row. Nothing references
``watchlist_entries``, so no other table is affected. Downgrade drops the IDs.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision: str = "0017_watchlist_entry_ids"
down_revision: str = "0016_schedules"
branch_labels: str | None = None
depends_on: str | None = None

_COLUMNS = ("watchlist_id", "position", "ticker", "method_id", "config_schema_version", "selection_json")


def _create_entries(*, with_entry_id: bool) -> None:
    """Create ``watchlist_entries`` with or without the ``entry_id`` column."""
    op.create_table(
        "watchlist_entries",
        sa.Column("watchlist_id", sa.TEXT(), nullable=False),
        sa.Column("position", sa.INTEGER(), nullable=False),
        sa.Column("ticker", sa.TEXT(), nullable=False),
        sa.Column("method_id", sa.TEXT(), nullable=False),
        sa.Column("config_schema_version", sa.INTEGER(), nullable=False),
        sa.Column("selection_json", sa.TEXT(), nullable=False),
        *((sa.Column("entry_id", sa.TEXT(), nullable=False),) if with_entry_id else ()),
        sa.PrimaryKeyConstraint("watchlist_id", "position", name="pk_watchlist_entries"),
        *((sa.UniqueConstraint("entry_id", name="uq_watchlist_entries_entry_id"),) if with_entry_id else ()),
        sa.ForeignKeyConstraint(
            ["watchlist_id"], ["watchlists.watchlist_id"], ondelete="CASCADE", name="fk_watchlist_entries_watchlist_id"
        ),
        sa.CheckConstraint("length(trim(watchlist_id)) > 0", name="ck_watchlist_entries_watchlist_id_nonempty"),
        sa.CheckConstraint("length(trim(ticker)) > 0", name="ck_watchlist_entries_ticker_nonempty"),
        sa.CheckConstraint("length(trim(method_id)) > 0", name="ck_watchlist_entries_method_id_nonempty"),
        sa.CheckConstraint(
            "typeof(position) = 'integer' AND position >= 0", name="ck_watchlist_entries_position_range"
        ),
        sa.CheckConstraint(
            "typeof(config_schema_version) = 'integer' AND config_schema_version >= 1",
            name="ck_watchlist_entries_config_schema_version_range",
        ),
        sa.CheckConstraint(
            "json_valid(selection_json) AND json_type(selection_json) = 'object'",
            name="ck_watchlist_entries_selection_json_object",
        ),
        *(
            (sa.CheckConstraint("length(entry_id) = 36", name="ck_watchlist_entries_entry_id_uuid"),)
            if with_entry_id
            else ()
        ),
    )


def _replace_entries(*, with_entry_id: bool) -> None:
    """Rebuild ``watchlist_entries`` with or without ``entry_id``, keeping every row.

    The rows wait in a plain backup table while the table is dropped and created again under its own name: SQLite
    rewrites the stored definition of a renamed table, and the readiness check compares that definition text exactly.
    """
    columns = ", ".join(_COLUMNS)
    op.execute(f"CREATE TABLE watchlist_entries_backup AS SELECT {columns} FROM watchlist_entries")  # noqa: S608
    op.drop_table("watchlist_entries")
    _create_entries(with_entry_id=with_entry_id)
    if with_entry_id:
        connection = op.get_bind()
        rows = connection.execute(
            sa.text(f"SELECT {columns} FROM watchlist_entries_backup ORDER BY watchlist_id, position")  # noqa: S608
        ).mappings()
        values = [{**row, "entry_id": str(uuid4())} for row in rows]
        if values:
            connection.execute(
                sa.text(
                    f"INSERT INTO watchlist_entries ({columns}, entry_id) "  # noqa: S608
                    f"VALUES ({', '.join(':' + name for name in _COLUMNS)}, :entry_id)"
                ),
                values,
            )
    else:
        op.execute(f"INSERT INTO watchlist_entries ({columns}) SELECT {columns} FROM watchlist_entries_backup")  # noqa: S608
    op.drop_table("watchlist_entries_backup")


def upgrade() -> None:
    """Rebuild ``watchlist_entries`` with a new random ID for every stored entry."""
    _replace_entries(with_entry_id=True)


def downgrade() -> None:
    """Rebuild ``watchlist_entries`` without the IDs."""
    _replace_entries(with_entry_id=False)
