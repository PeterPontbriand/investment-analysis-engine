"""The personal-use mark: whether a database has ever stored data whose terms allow personal use only.

The mark is one row of the ``personal_use_data`` table, with the time it was set. Each repository that stores provider
data sets it in the same transaction as the write, when a provider of the data is personal use only
(:mod:`investment_analysis_engine.data.license_classes`). Nothing clears it. The mark lives in the database file, so a
backup and a restore carry it. A future feature that shares a database between users refuses a marked one.
"""

import sqlite3
from collections.abc import Iterable, Iterator
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.license_classes import is_personal_use_only
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.schema import personal_use_data
from investment_analysis_engine.data.repositories.workspaces import database_file, read_only_connection


def provider_ids_in(value: Any) -> Iterator[str]:
    """Yield every string held under a key named ``provider_id`` or ending in ``_provider_id``, at any depth.

    It reads a stored JSON document, such as an instrument profile's evidence or a saved run's envelope, without
    knowing its shape.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, str) and (key == "provider_id" or key.endswith("_provider_id")):
                yield item
            else:
                yield from provider_ids_in(item)
    elif isinstance(value, list):
        for item in value:
            yield from provider_ids_in(item)


def mark_personal_use_data(connection: Connection, provider_ids: Iterable[str]) -> None:
    """Set the mark in the caller's transaction when any of ``provider_ids`` is personal use only.

    A mark already set keeps its time.
    """
    if not any(is_personal_use_only(provider_id) for provider_id in provider_ids):
        return
    if connection.execute(sa.select(personal_use_data.c.singleton)).first() is not None:
        return
    stamp = utc_now().isoformat(timespec="microseconds").replace("+00:00", "Z")
    connection.execute(sa.insert(personal_use_data).values(singleton=1, marked_at=stamp))


def personal_use_data_stored(settings: ProjectSettings) -> bool:
    """Return whether the user's database carries the mark, reading it without creating or changing anything.

    A database that does not exist, or that has no ``personal_use_data`` table (one not yet upgraded to the revision
    that adds it), carries no mark.

    Raises:
        DatabaseError: If the user's database cannot be read because of a storage problem.
    """
    path = database_file(settings)
    if path is None or not path.is_file():
        return False
    try:
        connection = read_only_connection(path, settings.database_busy_timeout_ms / 1_000)
        try:
            row = connection.execute("SELECT singleton FROM personal_use_data WHERE singleton = 1").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        reason = storage_reason(exc)
        if reason is not None:
            raise DatabaseError(reason, path) from exc
        return False
    return row is not None


__all__ = ["mark_personal_use_data", "personal_use_data_stored", "provider_ids_in"]
