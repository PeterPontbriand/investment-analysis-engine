"""Scoped SQLite connections with verified pragmas and explicit transactions."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool, StaticPool

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.database_errors import (
    DatabaseError,
    DatabaseReason,
    is_read_only_error,
    storage_reason,
)

_WRITE_OPTION = "sqlite_begin_immediate"
"""The execution option that makes a scope's transaction begin by taking the write lock."""


def _begin(connection: Connection) -> None:
    """Begin a scope's transaction: immediate for a write scope, deferred for a read scope."""
    immediate = connection.get_execution_options().get(_WRITE_OPTION, False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")


class SQLiteDatabase:
    """Own a SQLite engine and bounded connection scopes.

    File-backed operations use independent connections, closed at scope exit.
    In-memory databases retain one connection for sequential test use only;
    overlapping scopes are rejected. Call close after all scopes have exited.
    Callers must not commit, roll back, or change connection policy themselves.

    A storage error raised while a connection opens or inside a scope (busy or locked, read-only or permission
    denied, not a database or corrupt, an I/O error, full or can't-open) leaves the scope as a :class:`DatabaseError`
    chained from the driver's error. A read-only error inside a ``read()`` scope is a caller's write and is left
    unchanged. Any other error, such as a constraint violation, leaves it unchanged.

    Every scope begins its own transaction explicitly. A ``transaction()`` scope begins with ``BEGIN IMMEDIATE``, so it
    takes the write lock before its first statement and waits up to the busy timeout while another writer holds it. A
    write transaction that began deferred would read first and then fail at once, without waiting, when another
    connection committed in between. A ``read()`` scope begins deferred and never blocks writers (write-ahead log).
    """

    def __init__(self, settings: ProjectSettings) -> None:
        """Build a lazy engine from validated settings without creating tables."""
        url = make_url(settings.database_url)
        self._database = url.database or ":memory:"
        self._memory = self._database == ":memory:"
        self._timeout_ms = settings.database_busy_timeout_ms
        self._lock = Lock()
        self._active = 0
        self._closed = False
        self._engine = create_engine(url, creator=self._connect, poolclass=StaticPool if self._memory else NullPool)
        event.listen(self._engine, "begin", _begin)

    @property
    def database_path(self) -> Path | None:
        """Return the resolved file target, or None for this instance's memory store."""
        return None if self._memory else Path(self._database)

    @property
    def busy_timeout_ms(self) -> int:
        """Return the configured bounded storage wait in milliseconds."""
        return self._timeout_ms

    def _connect(self) -> sqlite3.Connection:
        if not self._memory:
            try:
                Path(self._database).parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise DatabaseError(storage_reason(exc) or DatabaseReason.IO_ERROR, self.database_path) from exc
        connection = sqlite3.connect(
            self._database, timeout=self._timeout_ms / 1_000, autocommit=True, check_same_thread=False
        )
        try:
            cursor = connection.cursor()
            try:
                cursor.execute(f"PRAGMA busy_timeout = {self._timeout_ms}")
                cursor.execute("PRAGMA foreign_keys = ON")
                expected_mode = "memory" if self._memory else "wal"
                cursor.execute("PRAGMA journal_mode" if self._memory else "PRAGMA journal_mode = WAL")
                if cursor.fetchone() != (expected_mode,):
                    raise RuntimeError("SQLite journal mode could not be established.")
                cursor.execute("PRAGMA foreign_keys")
                if cursor.fetchone() != (1,):
                    raise RuntimeError("SQLite foreign-key enforcement could not be established.")
                cursor.execute("PRAGMA busy_timeout")
                if cursor.fetchone() != (self._timeout_ms,):
                    raise RuntimeError("SQLite busy timeout could not be established.")
            finally:
                cursor.close()
            # The driver never begins a transaction itself: the engine's begin listener emits BEGIN for every scope,
            # SELECT and DDL included, and the driver's commit and rollback end the transaction that is open.
            connection.autocommit = sqlite3.LEGACY_TRANSACTION_CONTROL
            connection.isolation_level = None
        except BaseException:
            connection.close()
            raise
        return connection

    @contextmanager
    def _storage_errors(self, *, query_only: bool = False) -> Iterator[None]:
        """Re-raise a storage error as a :class:`DatabaseError`; any other error passes through unchanged.

        In a query-only scope a read-only error is a caller's write, a defect and not a permission problem, so it
        passes through unchanged.
        """
        try:
            yield
        except (sqlite3.Error, SQLAlchemyError) as exc:
            reason = storage_reason(exc)
            if reason is None or (query_only and is_read_only_error(exc)):
                raise
            raise DatabaseError(reason, self.database_path) from exc

    @contextmanager
    def _connection(self, *, query_only: bool = False) -> Iterator[Connection]:
        with self._lock:
            if self._closed:
                raise RuntimeError("SQLiteDatabase is closed.")
            if self._memory and self._active:
                raise RuntimeError("In-memory SQLite supports only sequential connection scopes.")
            self._active += 1
        try:
            with self._storage_errors(query_only=query_only), self._engine.connect() as connection:
                yield connection
        finally:
            with self._lock:
                self._active -= 1

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        """Take the write lock, commit on success, roll back on failure, and release the connection."""
        with self._connection() as connection:
            connection.execution_options(**{_WRITE_OPTION: True})
            with connection.begin():
                yield connection

    @contextmanager
    def read(self) -> Iterator[Connection]:
        """Provide a query-only consistent snapshot, rolled back at scope exit."""
        with self._connection(query_only=True) as connection:
            connection.exec_driver_sql("PRAGMA query_only = ON")
            try:
                yield connection
            finally:
                connection.rollback()
                # StaticPool retains its connection for subsequent memory writes.
                if self._memory:
                    connection.exec_driver_sql("PRAGMA query_only = OFF")

    def close(self) -> None:
        """Dispose idle resources once; reject disposal while scopes are active."""
        with self._lock:
            if self._active:
                raise RuntimeError("Cannot close SQLiteDatabase while connection scopes are active.")
            if not self._closed:
                self._engine.dispose()
                self._closed = True
