"""The SEC identity the user declared through the engine, kept in the user's own database.

The identity is one row of the ``sec_identity`` table of the user's database, which is the database the settings name
and never the sample workspace's files, so switching workspaces never hides or copies it. No row means nothing is
stored, and the engine then falls back to the environment and the settings folder. The identity is read without
creating or changing anything, as the active workspace is. Nothing here logs, prints or puts the value in an error.
"""

import sqlite3

import sqlalchemy as sa

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.schema import sec_identity
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import database_file, read_only_connection


def read_stored_identity(settings: ProjectSettings) -> str | None:
    """Return the identity stored in the user's database, or ``None`` when none is stored.

    A database that does not exist, or that has no ``sec_identity`` table (one not yet upgraded to the revision that
    adds it), stores nothing. A storage problem (busy, unreadable or invalid file) is raised, never read as "nothing
    stored".

    Raises:
        DatabaseError: If the user's database cannot be read because of a storage problem.
    """
    path = database_file(settings)
    if path is None or not path.is_file():
        return None
    try:
        connection = read_only_connection(path, settings.database_busy_timeout_ms / 1_000)
        try:
            row = connection.execute("SELECT identity FROM sec_identity WHERE singleton = 1").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        reason = storage_reason(exc)
        if reason is not None:
            raise DatabaseError(reason, path) from exc
        return None
    return None if row is None else str(row[0])


def store_identity(database: SQLiteDatabase, identity: str) -> None:
    """Store ``identity``, replacing any stored one.

    The caller has validated the identity and checked the database's readiness.
    """
    stamp = utc_now().isoformat(timespec="microseconds").replace("+00:00", "Z")
    with database.transaction() as connection:
        connection.execute(sa.delete(sec_identity))
        connection.execute(sa.insert(sec_identity).values(singleton=1, identity=identity, set_at=stamp))


def clear_identity(database: SQLiteDatabase) -> None:
    """Remove the stored identity; nothing happens when none is stored."""
    with database.transaction() as connection:
        connection.execute(sa.delete(sec_identity))


__all__ = ["clear_identity", "read_stored_identity", "store_identity"]
