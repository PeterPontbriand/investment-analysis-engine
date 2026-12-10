"""Drop the sec_identity table and add the personal_use_data mark: the SEC identity now belongs to the user.

Revision ID: 0014_users
Revises: 0013_refresh_records

The engine's users live in its service store, in the settings folder, and the SEC identity is the name and email of the
user who owns the database. The upgrade operation copies a stored identity into that user before it runs this
revision, so the upgrade drops the table and its row. ``ian db upgrade`` makes a backup of the database first, which
keeps the row.

``personal_use_data`` holds one row once the database has stored data from a provider whose terms allow personal use
only, with the time the mark was set; nothing clears it. This revision sets the mark when the database already holds
such data: a cached input, cached prices, company details, an instrument profile or a saved run from Yahoo Finance
(``yfinance``), the one such provider when this revision was written.

The downgrade drops the mark and creates sec_identity again, empty; the moved identity is not restored.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import json
from collections.abc import Iterator
from typing import Any

import sqlalchemy as sa
from alembic import op

revision: str = "0014_users"
down_revision: str = "0013_refresh_records"
branch_labels: str | None = None
depends_on: str | None = None

_PERSONAL_USE_PROVIDER = "yfinance"

_COLUMN_CHECKS = (
    "SELECT 1 FROM resolved_input_cache WHERE provider_id = :provider OR input_provider_id = :provider LIMIT 1",
    "SELECT 1 FROM market_data_cache_entries "
    "WHERE request_provider_id = :provider OR context_provider_id = :provider LIMIT 1",
    "SELECT 1 FROM company_about WHERE provider_id = :provider LIMIT 1",
)

_JSON_SOURCES = (
    "SELECT evidence_json FROM instrument_profiles WHERE evidence_json LIKE :pattern",
    "SELECT envelope_json FROM analysis_runs WHERE envelope_json LIKE :pattern",
)


def _provider_ids(value: Any) -> Iterator[str]:
    """Yield every string held under a key named ``provider_id`` or ending in ``_provider_id``, at any depth."""
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and (key == "provider_id" or key.endswith("_provider_id")):
                yield item
            else:
                yield from _provider_ids(item)
    elif isinstance(value, list):
        for item in value:
            yield from _provider_ids(item)


def _holds_personal_use_data(connection: sa.Connection) -> bool:
    for statement in _COLUMN_CHECKS:
        if connection.execute(sa.text(statement), {"provider": _PERSONAL_USE_PROVIDER}).first() is not None:
            return True
    pattern = f'%"{_PERSONAL_USE_PROVIDER}"%'
    for statement in _JSON_SOURCES:
        for (text,) in connection.execute(sa.text(statement), {"pattern": pattern}):
            if _PERSONAL_USE_PROVIDER in _provider_ids(json.loads(text)):
                return True
    return False


def upgrade() -> None:
    """Drop sec_identity, create personal_use_data, and set the mark for data already stored."""
    op.drop_table("sec_identity")
    op.create_table(
        "personal_use_data",
        sa.Column("singleton", sa.INTEGER(), nullable=False),
        sa.Column("marked_at", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("singleton", name="pk_personal_use_data"),
        sa.CheckConstraint("singleton = 1", name="ck_personal_use_data_singleton_one"),
        sa.CheckConstraint(
            (
                "length(marked_at) = 27 AND marked_at GLOB "
                "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
                "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(marked_at) IS NOT NULL"
            ),
            name="ck_personal_use_data_marked_at_utc",
        ),
    )
    connection = op.get_bind()
    if _holds_personal_use_data(connection):
        connection.execute(
            sa.text(
                "INSERT INTO personal_use_data (singleton, marked_at) "
                "VALUES (1, strftime('%Y-%m-%dT%H:%M:%S', 'now') || '.000000Z')"
            )
        )


def downgrade() -> None:
    """Drop personal_use_data and create sec_identity again, empty."""
    op.drop_table("personal_use_data")
    op.create_table(
        "sec_identity",
        sa.Column("singleton", sa.INTEGER(), nullable=False),
        sa.Column("identity", sa.TEXT(), nullable=False),
        sa.Column("set_at", sa.TEXT(), nullable=False),
        sa.PrimaryKeyConstraint("singleton", name="pk_sec_identity"),
        sa.CheckConstraint("singleton = 1", name="ck_sec_identity_singleton_one"),
        sa.CheckConstraint("length(identity) > 0", name="ck_sec_identity_not_empty"),
    )
