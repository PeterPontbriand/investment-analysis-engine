"""The SEC identity an older user database stores, read once so the upgrade can move it to the engine's user.

Databases before revision ``0014_users`` keep the identity the user declared in one row of the ``sec_identity`` table.
Revision ``0014_users`` drops that table, because the SEC identity is now the name and email of the user who owns the
database. Before it runs that revision, the upgrade operation reads the row here and copies it into the user. The value
is read without creating or changing anything. Nothing here logs, prints or puts the value in an error.
"""

import sqlite3

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.workspaces import database_file, read_only_connection


def read_stored_identity(settings: ProjectSettings) -> str | None:
    """Return the identity an older user database stores, or ``None`` when it stores none.

    A database that does not exist, or that has no ``sec_identity`` table (one older than the revision that added it,
    or one upgraded past the revision that dropped it), stores nothing. A storage problem (busy, unreadable or invalid
    file) is raised, never read as "nothing stored".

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


__all__ = ["read_stored_identity"]
