"""Where the engine works: the user's own workspace or the sample workspace, and the files that hold the sample.

The user's database records which workspace is active in its ``workspace_state`` table; no row means the user's own
workspace. The sample workspace has two files beside the user's database: the pristine sample, which the engine never
works on, and a working copy that opening the sample makes fresh from the pristine one and that leaving discards. The
engine alone decides where the files are; nothing here returns a path to a caller outside this package.

Every operation that opens a database for an analysis, a watchlist or a run asks :func:`workspace_database` or
:func:`workspace_settings`, so a switch made by any process shows at the next operation.
"""

import contextlib
import os
import sqlite3
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import ClassVar, Final
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy.engine import URL, make_url

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, storage_reason
from investment_analysis_engine.data.repositories.readiness import upgrade_database
from investment_analysis_engine.data.repositories.schema import workspace_state
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

PRISTINE_SUFFIX: Final = ".sample.sqlite3"
"""Appended to the user's database file name (without its extension) to name the pristine sample."""

WORKING_SUFFIX: Final = ".sample-working.sqlite3"
"""Appended to the user's database file name (without its extension) to name the sample's working copy."""

BUILD_MARKER: Final = ".sample-build-"
"""Between the user's database file name and a unique suffix, it names a sample being built."""

_STALE_BUILD_SECONDS: Final = 3_600
"""How old an unfinished build's file must be before a new build removes it."""

_SIDECARS: Final = ("-wal", "-shm", "-journal", ".readiness.lock")
"""The files SQLite and the readiness check keep beside a database file."""


class WorkspaceKind(StrEnum):
    """The two workspaces; the values are the ones the API and the stored record use."""

    USER = "user"
    SAMPLE = "sample"


class SampleNotBuiltError(ValueError):
    """The sample workspace has no pristine sample to open, or its working copy is missing while it is active."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SAMPLE_NOT_BUILT


@dataclass(frozen=True)
class SampleFiles:
    """The files of the sample workspace, beside the user's database."""

    pristine: Path
    working: Path
    directory: Path
    stem: str


@dataclass(frozen=True)
class PristineSample:
    """The pristine sample as stored: whether it exists and the version of the definition it was built from."""

    exists: bool
    definition_version: int | None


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
    return SampleFiles(
        pristine=directory / f"{stem}{PRISTINE_SUFFIX}",
        working=directory / f"{stem}{WORKING_SUFFIX}",
        directory=directory,
        stem=stem,
    )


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
        SampleNotBuiltError: If the sample workspace is active and its working copy is missing.
    """
    if active_workspace(settings) is WorkspaceKind.USER:
        return settings
    files = sample_files(settings)
    if files is None or not files.working.is_file():
        raise SampleNotBuiltError(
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


def pristine_sample(settings: ProjectSettings) -> PristineSample:
    """Return whether the pristine sample exists and the definition version it was built from."""
    files = sample_files(settings)
    if files is None or not files.pristine.is_file():
        return PristineSample(exists=False, definition_version=None)
    try:
        connection = read_only_connection(files.pristine, settings.database_busy_timeout_ms / 1_000)
    except sqlite3.Error:
        return PristineSample(exists=True, definition_version=None)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
    except sqlite3.Error:
        return PristineSample(exists=True, definition_version=None)
    finally:
        connection.close()
    return PristineSample(exists=True, definition_version=int(version) or None)


def _remove_database_files(path: Path) -> None:
    """Remove a database file and the files SQLite keeps beside it; one that is absent is skipped."""
    for candidate in (path, *(path.with_name(path.name + suffix) for suffix in _SIDECARS)):
        with contextlib.suppress(FileNotFoundError):
            candidate.unlink()


def settings_for_build(settings: ProjectSettings) -> tuple[ProjectSettings, Path]:
    """Return settings over a new temporary database for a build, and its path.

    Raises:
        ValueError: If the database is private memory, which has no place to keep a sample.
    """
    files = sample_files(settings)
    if files is None:
        raise ValueError("A sample workspace needs a file-backed database.")
    _remove_stale_builds(files)
    path = files.directory / f"{files.stem}{BUILD_MARKER}{uuid4().hex}.sqlite3"
    return settings.model_copy(update={"database_url": _url_of(path)}), path


def _remove_stale_builds(files: SampleFiles) -> None:
    now = utc_now().timestamp()
    for candidate in files.directory.glob(f"{files.stem}{BUILD_MARKER}*.sqlite3"):
        with contextlib.suppress(OSError):
            if now - candidate.stat().st_mtime > _STALE_BUILD_SECONDS:
                _remove_database_files(candidate)


def commit_build(settings: ProjectSettings, built: Path, definition_version: int) -> None:
    """Make a finished build the pristine sample: stamp its definition version and move it into place."""
    files = sample_files(settings)
    assert files is not None  # settings_for_build refused memory
    connection = sqlite3.connect(built)
    try:
        connection.execute(f"PRAGMA user_version = {int(definition_version)}")
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.commit()
    finally:
        connection.close()
    for suffix in _SIDECARS:
        with contextlib.suppress(FileNotFoundError):
            built.with_name(built.name + suffix).unlink()
    _remove_database_files_except_lock(files.pristine)
    os.replace(built, files.pristine)


def _remove_database_files_except_lock(path: Path) -> None:
    for candidate in (path, *(path.with_name(path.name + suffix) for suffix in _SIDECARS[:-1])):
        with contextlib.suppress(FileNotFoundError):
            candidate.unlink()


def discard_build(built: Path) -> None:
    """Remove the files of a build that failed or was not committed."""
    _remove_database_files(built)


def remove_pristine(settings: ProjectSettings) -> None:
    """Remove the pristine sample; the working copy is left alone."""
    files = sample_files(settings)
    if files is not None:
        _remove_database_files(files.pristine)


def make_working_copy(settings: ProjectSettings) -> None:
    """Replace the working copy with a fresh, ready copy of the pristine sample.

    The copy is made with SQLite's online backup into a temporary file, brought to the current schema, and moved into
    place, so the working copy is either the old one or the new one and never a partial one.

    Raises:
        SampleNotBuiltError: If there is no pristine sample.
        DatabaseError: If the copy cannot be made ready.
    """
    files = sample_files(settings)
    if files is None or not files.pristine.is_file():
        raise SampleNotBuiltError("The sample workspace has not been built. Build it first.")
    staging = files.directory / f"{files.stem}{BUILD_MARKER}copy-{uuid4().hex}.sqlite3"
    try:
        source = read_only_connection(files.pristine, settings.database_busy_timeout_ms / 1_000)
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
    "BUILD_MARKER",
    "PRISTINE_SUFFIX",
    "WORKING_SUFFIX",
    "PristineSample",
    "SampleFiles",
    "SampleNotBuiltError",
    "WorkspaceKind",
    "active_workspace",
    "commit_build",
    "discard_build",
    "discard_working_copy",
    "make_working_copy",
    "pristine_sample",
    "remove_pristine",
    "sample_files",
    "set_active_workspace",
    "settings_for_build",
    "workspace_database",
    "workspace_settings",
]
