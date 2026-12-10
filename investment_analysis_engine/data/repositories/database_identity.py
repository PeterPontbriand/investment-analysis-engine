"""The database identity and the facts a client needs to refer to a saved run: its database, how many runs, how large.

The identity is the one row of the ``database_identity`` table, which revision ``0015_database_identity`` writes. It
lives in the database file, so a backup, a restore and a moved file keep it. Every function reads without creating or
changing anything.
"""

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import sqlalchemy as sa

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.schema import database_identity
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import database_file, read_only_connection


@dataclass(frozen=True)
class DatabaseFacts:
    """What the user's database file says about itself.

    Attributes:
        database_id: The database's identity; ``None`` when the file does not exist or has not reached the revision
            that writes it.
        saved_runs: How many saved runs the file holds; ``None`` when the file does not exist or has no run table.
        size_bytes: The size of the database's files; ``None`` when the file does not exist.
    """

    database_id: UUID | None
    saved_runs: int | None
    size_bytes: int | None


_NO_FACTS = DatabaseFacts(database_id=None, saved_runs=None, size_bytes=None)


def _size_of(path: Path) -> int:
    """Return the bytes the database holds on disk: its file and, while it is in use, its write-ahead log."""
    total = path.stat().st_size
    log = path.with_name(path.name + "-wal")
    if log.is_file():
        total += log.stat().st_size
    return total


def _read_table(connection: sqlite3.Connection, statement: str) -> tuple[object, ...] | None:
    """Return the first row of ``statement``, or ``None`` when the table does not exist yet."""
    try:
        return connection.execute(statement).fetchone()  # type: ignore[no-any-return]
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return None
        raise


def read_database_facts(settings: ProjectSettings) -> DatabaseFacts:
    """Return the identity, the number of saved runs and the size of the user's database, reading only.

    A database that does not exist has no facts. A database from before the revision that adds the identity has no
    identity, and one from before the run table has no run count.

    Raises:
        DatabaseError: If the database cannot be read because of a storage problem.
    """
    path = database_file(settings)
    if path is None or not path.is_file():
        return _NO_FACTS
    try:
        size = _size_of(path)
        connection = read_only_connection(path, settings.database_busy_timeout_ms / 1_000)
        try:
            identity = _read_table(connection, "SELECT database_id FROM database_identity WHERE singleton = 1")
            runs = _read_table(connection, "SELECT COUNT(*) FROM analysis_runs")
        finally:
            connection.close()
    except (sqlite3.Error, OSError) as exc:
        reason = storage_reason(exc) if isinstance(exc, sqlite3.Error) else None
        if reason is not None:
            raise DatabaseError(reason, path) from exc
        return _NO_FACTS
    return DatabaseFacts(
        database_id=None if identity is None else UUID(str(identity[0])),
        saved_runs=None if runs is None else int(str(runs[0])),
        size_bytes=size,
    )


def read_open_database_id(database: SQLiteDatabase) -> UUID | None:
    """Return the identity of an open database, or ``None`` when it holds none."""
    with database.read() as connection:
        value = connection.execute(sa.select(database_identity.c.database_id)).scalar_one_or_none()
    return None if value is None else UUID(str(value))


__all__ = ["DatabaseFacts", "read_database_facts", "read_open_database_id"]
