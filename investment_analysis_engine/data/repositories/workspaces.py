"""Where the engine works: the user's own workspace or the sample workspace, and the files that hold the sample.

The user's database records which workspace is active in its ``workspace_state`` table; no row means the user's own
workspace. The sample itself is a bundled file, prepared once by a maintainer and shipped unchanged inside the package
(``sample_data/sample.sqlite3``, described by ``sample_data/sample.json``); the engine never opens it in place and
never writes to it. The sample workspace's one file beside the user's database is a working copy that opening the
sample makes fresh from the bundled file and that leaving discards. The engine alone decides where the files are;
nothing here returns a path to a caller outside this package.

Every operation that opens a database for an analysis, a watchlist or a run asks :func:`workspace_database` or
:func:`workspace_settings`, so a switch made by any process shows at the next operation.
"""

import contextlib
import hashlib
import json
import os
import sqlite3
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import ClassVar, Final
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.engine import URL, make_url

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.readiness import upgrade_database
from investment_analysis_engine.data.repositories.schema import workspace_state
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

BUNDLE_DIRECTORY: Final = PACKAGE_ROOT / "sample_data"
"""The package folder that holds the bundled sample and its description."""

BUNDLE_DATABASE_NAME: Final = "sample.sqlite3"
"""The bundled sample's file name in :data:`BUNDLE_DIRECTORY`."""

BUNDLE_DESCRIPTION_NAME: Final = "sample.json"
"""The file in :data:`BUNDLE_DIRECTORY` that describes the bundled sample."""

WORKING_SUFFIX: Final = ".sample-working.sqlite3"
"""Appended to the user's database file name (without its extension) to name the sample's working copy."""

COPY_MARKER: Final = ".sample-copy-"
"""Between the user's database file name and a unique suffix, it names a working copy being made."""

MAX_BUNDLE_BYTES: Final = 5_000_000
"""The largest bundled sample the engine accepts; a larger file counts as damaged."""

_SIDECARS: Final = ("-wal", "-shm", "-journal", ".readiness.lock")
"""The files SQLite and the readiness check keep beside a database file."""


class WorkspaceKind(StrEnum):
    """The two workspaces; the values are the ones the API and the stored record use."""

    USER = "user"
    SAMPLE = "sample"


class SampleUnavailableError(ValueError):
    """The bundled sample is missing or damaged, or the working copy is missing while the sample is active."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SAMPLE_UNAVAILABLE


@dataclass(frozen=True)
class SampleFiles:
    """The sample workspace's working copy, beside the user's database."""

    working: Path
    directory: Path
    stem: str


@dataclass(frozen=True)
class BundledSample:
    """The bundled sample as shipped.

    Attributes:
        available: Whether the file is present, within the size limit and equal to the checksum its description
            records.
        definition_version: The version of the sample definition it was prepared from; ``None`` when not available.
        built_on: The date it was prepared; ``None`` when not available.
        engine_version: The engine version that prepared it; ``None`` when not available.
    """

    available: bool
    definition_version: int | None
    built_on: date | None
    engine_version: str | None


def database_file(settings: ProjectSettings) -> Path | None:
    """Return the user's database file, or None for a private memory database."""
    database = make_url(settings.database_url).database
    return None if database in (None, "", ":memory:") else Path(database)


def sample_files(settings: ProjectSettings) -> SampleFiles | None:
    """Return the sample's files for the settings' database, or None when the database is private memory."""
    path = database_file(settings)
    if path is None:
        return None
    stem = path.stem
    directory = path.parent
    return SampleFiles(working=directory / f"{stem}{WORKING_SUFFIX}", directory=directory, stem=stem)


def _url_of(path: Path) -> str:
    return URL.create("sqlite", database=path.as_posix()).render_as_string()


def read_only_connection(path: Path, timeout_seconds: float) -> sqlite3.Connection:
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=timeout_seconds)


def active_workspace(settings: ProjectSettings) -> WorkspaceKind:
    """Return the workspace the settings' database says is active, reading it without creating or changing anything.

    A database that does not exist, or that has no ``workspace_state`` table (one not yet upgraded to the revision
    that adds it), is the user's own workspace. A storage problem (busy, unreadable or invalid file) is raised, never
    read as the user's own workspace, so work meant for the sample is never written to the user's database.

    Raises:
        DatabaseError: If the user's database cannot be read because of a storage problem.
    """
    path = database_file(settings)
    if path is None or not path.is_file():
        return WorkspaceKind.USER
    try:
        connection = read_only_connection(path, settings.database_busy_timeout_ms / 1_000)
        try:
            row = connection.execute("SELECT active FROM workspace_state WHERE singleton = 1").fetchone()
        finally:
            connection.close()
    except sqlite3.Error as exc:
        reason = storage_reason(exc)
        if reason is not None:
            raise DatabaseError(reason, path) from exc
        return WorkspaceKind.USER
    return WorkspaceKind.SAMPLE if row == (WorkspaceKind.SAMPLE.value,) else WorkspaceKind.USER


def workspace_settings(settings: ProjectSettings) -> ProjectSettings:
    """Return the settings that point at the active workspace's database.

    Raises:
        SampleUnavailableError: If the sample workspace is active and its working copy is missing.
    """
    if active_workspace(settings) is WorkspaceKind.USER:
        return settings
    files = sample_files(settings)
    if files is None or not files.working.is_file():
        raise SampleUnavailableError(
            "The sample workspace is active but its working copy is missing. Switch back to your own workspace."
        )
    return settings.model_copy(update={"database_url": _url_of(files.working)})


def workspace_database(settings: ProjectSettings) -> SQLiteDatabase:
    """Return a lazy database over the active workspace; the caller checks its readiness and closes it."""
    return SQLiteDatabase(workspace_settings(settings))


def set_active_workspace(database: SQLiteDatabase, kind: WorkspaceKind) -> None:
    """Record the active workspace in the user's own database, which the caller has checked for readiness."""
    with database.transaction() as connection:
        connection.execute(sa.delete(workspace_state))
        connection.execute(sa.insert(workspace_state).values(singleton=1, active=kind.value))


def bundled_sample_path(directory: Path | None = None) -> Path:
    """Return the bundled sample's file, in ``directory`` or the package's own folder; it may not exist."""
    return (BUNDLE_DIRECTORY if directory is None else directory) / BUNDLE_DATABASE_NAME


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65_536), b""):
            digest.update(block)
    return digest.hexdigest()


def bundled_sample(directory: Path | None = None) -> BundledSample:
    """Read the bundled sample's description and check the file against it; nothing is created or changed.

    Args:
        directory: The folder that holds the bundle; the package's own by default.
    """
    absent = BundledSample(available=False, definition_version=None, built_on=None, engine_version=None)
    database = bundled_sample_path(directory)
    try:
        description = json.loads(
            ((BUNDLE_DIRECTORY if directory is None else directory) / BUNDLE_DESCRIPTION_NAME).read_text(
                encoding="utf-8"
            )
        )
        version = description["definition_version"]
        built_on = date.fromisoformat(description["built_on"])
        engine_version = description["engine_version"]
        checksum = description["sha256"]
        if (
            not isinstance(version, int)
            or isinstance(version, bool)
            or not isinstance(engine_version, str)
            or not isinstance(checksum, str)
            or not database.is_file()
            or database.stat().st_size > MAX_BUNDLE_BYTES
            or _sha256_of(database) != checksum
        ):
            return absent
    except (OSError, ValueError, KeyError, TypeError):
        return absent
    return BundledSample(available=True, definition_version=version, built_on=built_on, engine_version=engine_version)


def _remove_database_files(path: Path) -> None:
    """Remove a database file and the files SQLite keeps beside it; one that is absent is skipped."""
    for candidate in (path, *(path.with_name(path.name + suffix) for suffix in _SIDECARS)):
        with contextlib.suppress(FileNotFoundError):
            candidate.unlink()


def _remove_database_files_except_lock(path: Path) -> None:
    for candidate in (path, *(path.with_name(path.name + suffix) for suffix in _SIDECARS[:-1])):
        with contextlib.suppress(FileNotFoundError):
            candidate.unlink()


def make_working_copy(settings: ProjectSettings) -> None:
    """Replace the working copy with a fresh, ready copy of the bundled sample.

    The copy is made with SQLite's online backup into a temporary file, brought to the current schema, and moved into
    place, so the working copy is either the old one or the new one and never a partial one.

    Raises:
        SampleUnavailableError: If the bundled sample is missing or damaged, or the settings' database is private
            memory, which has no place to keep a working copy.
        DatabaseError: If the copy cannot be made ready.
    """
    files = sample_files(settings)
    if files is None or not bundled_sample().available:
        raise SampleUnavailableError("This engine installation lacks its sample. Reinstall the engine.")
    staging = files.directory / f"{files.stem}{COPY_MARKER}{uuid4().hex}.sqlite3"
    try:
        # The bundled file may sit in a folder the user cannot write to, so it is read as immutable.
        source = sqlite3.connect(bundled_sample_path().as_uri() + "?mode=ro&immutable=1", uri=True)
        try:
            destination = sqlite3.connect(staging)
            try:
                source.backup(destination)
            finally:
                destination.close()
        finally:
            source.close()
        database = SQLiteDatabase(settings.model_copy(update={"database_url": _url_of(staging)}))
        try:
            upgrade_database(database)
        finally:
            database.close()
        for suffix in _SIDECARS[:-1]:
            with contextlib.suppress(FileNotFoundError):
                staging.with_name(staging.name + suffix).unlink()
        _remove_database_files_except_lock(files.working)
        os.replace(staging, files.working)
    finally:
        _remove_database_files(staging)


def discard_working_copy(settings: ProjectSettings) -> None:
    """Remove the sample's working copy, and every change made in it.

    A file that cannot be removed now (held open by another program, for example) is left, and the next opening of
    the sample replaces it; it is never read while the user's own workspace is active.
    """
    files = sample_files(settings)
    if files is not None:
        with contextlib.suppress(OSError):
            _remove_database_files(files.working)


__all__ = [
    "BUNDLE_DATABASE_NAME",
    "BUNDLE_DESCRIPTION_NAME",
    "BUNDLE_DIRECTORY",
    "COPY_MARKER",
    "MAX_BUNDLE_BYTES",
    "WORKING_SUFFIX",
    "BundledSample",
    "SampleFiles",
    "SampleUnavailableError",
    "WorkspaceKind",
    "active_workspace",
    "bundled_sample",
    "bundled_sample_path",
    "discard_working_copy",
    "make_working_copy",
    "sample_files",
    "set_active_workspace",
    "workspace_database",
    "workspace_settings",
]
