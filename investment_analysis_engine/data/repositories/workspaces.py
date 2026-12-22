"""The sample workspaces' files, and the sample the engine ships.

A sample workspace's database is a working copy of the bundled sample, which a maintainer prepares once and ships
unchanged inside the package (``sample_data/sample.sqlite3``, described by ``sample_data/sample.json``). The engine
never opens the bundled file in place and never writes to it. Each sample workspace has its own working copy beside the
user's database, named by the workspace's ID; creating the workspace makes it fresh from the bundled file and
deleting the workspace discards it. Which workspaces exist is recorded in the service store, not here. The engine alone
decides where the files are; nothing here returns a path to a caller outside this package.

Every operation that opens a database for an analysis, a watchlist or a run asks :func:`workspace_database` or
:func:`workspace_settings` with the workspace its request named.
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
from uuid import UUID, uuid4

from sqlalchemy.engine import URL, make_url

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready, upgrade_database
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

BUNDLE_DIRECTORY: Final = PACKAGE_ROOT / "sample_data"
"""The package folder that holds the bundled sample and its description."""

BUNDLE_DATABASE_NAME: Final = "sample.sqlite3"
"""The bundled sample's file name in :data:`BUNDLE_DIRECTORY`."""

BUNDLE_DESCRIPTION_NAME: Final = "sample.json"
"""The file in :data:`BUNDLE_DIRECTORY` that describes the bundled sample."""

WORKING_INFIX: Final = ".sample-"
"""Between the user's database file name (without its extension) and a sample workspace's ID, in a copy's name."""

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


def working_copy_path(settings: ProjectSettings, workspace_id: UUID) -> Path | None:
    """Return the file of a sample workspace's working copy, or None when the database is private memory."""
    path = database_file(settings)
    if path is None:
        return None
    return path.parent / f"{path.stem}{WORKING_INFIX}{workspace_id}.sqlite3"


def working_copies(settings: ProjectSettings) -> tuple[Path, ...]:
    """Return every working copy file and every copy being made that sits beside the user's database."""
    path = database_file(settings)
    if path is None or not path.parent.is_dir():
        return ()
    found = {*path.parent.glob(f"{path.stem}{WORKING_INFIX}*.sqlite3"), *path.parent.glob(f"{path.stem}{COPY_MARKER}*")}
    return tuple(sorted(candidate for candidate in found if not candidate.name.endswith(_SIDECARS)))


def _url_of(path: Path) -> str:
    return URL.create("sqlite", database=path.as_posix()).render_as_string()


def read_only_connection(path: Path, timeout_seconds: float) -> sqlite3.Connection:
    """Open ``path`` read-only, waiting at most ``timeout_seconds`` for a lock."""
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=timeout_seconds)


def workspace_settings(settings: ProjectSettings, sample_workspace: UUID | None) -> ProjectSettings:
    """Return the settings that point at a workspace's database.

    Args:
        settings: The settings that name the user's own database.
        sample_workspace: The ID of the sample workspace the request uses, or ``None`` for the user's own database.

    Raises:
        SampleUnavailableError: If the sample workspace's working copy is missing.
    """
    if sample_workspace is None:
        return settings
    copy = working_copy_path(settings, sample_workspace)
    if copy is None or not copy.is_file():
        raise SampleUnavailableError("The sample workspace's working copy is missing. Delete the workspace.")
    return settings.model_copy(update={"database_url": _url_of(copy)})


def workspace_database(settings: ProjectSettings, sample_workspace: UUID | None) -> SQLiteDatabase:
    """Return a lazy database over a workspace; the caller checks its readiness and closes it."""
    return SQLiteDatabase(workspace_settings(settings, sample_workspace))


OLDER_COPY_MESSAGE: Final = (
    "This sample workspace's copy cannot be opened or brought up to date. Delete the workspace and create it again."
)
"""The message when a sample workspace's working copy cannot be checked or upgraded."""


def bring_working_copy_current(settings: ProjectSettings, workspace_id: UUID) -> None:
    """Bring a sample workspace's working copy to the current revision when an older engine made it.

    The copy is disposable: deleting the workspace discards it, and a fresh one is one command away. So the upgrade
    makes no backup first. A copy that is already current costs one readiness check, which each process remembers.
    A missing copy is left for :func:`workspace_settings` to report.

    Raises:
        SampleUnavailableError: If the copy cannot be read, does not match the engine's schema, or its upgrade fails.
    """
    copy = working_copy_path(settings, workspace_id)
    if copy is None or not copy.is_file():
        return
    database = SQLiteDatabase(settings.model_copy(update={"database_url": _url_of(copy)}))
    try:
        try:
            ensure_database_ready(database)
        except DatabaseError as exc:
            if exc.reason is not DatabaseReason.UPGRADE_REQUIRED:
                raise
            upgrade_database(database)
    except DatabaseError as exc:
        raise SampleUnavailableError(OLDER_COPY_MESSAGE) from exc
    finally:
        database.close()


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


def make_working_copy(settings: ProjectSettings, workspace_id: UUID) -> None:
    """Replace a sample workspace's working copy with a fresh, ready copy of the bundled sample.

    The copy is made with SQLite's online backup into a temporary file, brought to the current schema, and moved into
    place, so the working copy is either the old one or the new one and never a partial one.

    Raises:
        SampleUnavailableError: If the bundled sample is missing or damaged, or the settings' database is private
            memory, which has no place to keep a working copy.
        DatabaseError: If the copy cannot be made ready.
    """
    target = working_copy_path(settings, workspace_id)
    if target is None or not bundled_sample().available:
        raise SampleUnavailableError("This engine installation lacks its sample. Reinstall the engine.")
    stem = target.name.removesuffix(f"{WORKING_INFIX}{workspace_id}.sqlite3")
    staging = target.parent / f"{stem}{COPY_MARKER}{uuid4().hex}.sqlite3"
    target.parent.mkdir(parents=True, exist_ok=True)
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
        _remove_database_files_except_lock(target)
        os.replace(staging, target)
    finally:
        _remove_database_files(staging)


def discard_working_copy(settings: ProjectSettings, workspace_id: UUID) -> None:
    """Remove a sample workspace's working copy, and every change made in it.

    A file that cannot be removed now (held open by another program, for example) is left; the workspace is gone from
    the service store, so nothing reads it.
    """
    target = working_copy_path(settings, workspace_id)
    if target is not None:
        with contextlib.suppress(OSError):
            _remove_database_files(target)


def discard_all_working_copies(settings: ProjectSettings) -> None:
    """Remove every sample workspace's working copy and any copy being made; a file that cannot be removed is left."""
    for copy in working_copies(settings):
        with contextlib.suppress(OSError):
            _remove_database_files(copy)


__all__ = [
    "BUNDLE_DATABASE_NAME",
    "BUNDLE_DESCRIPTION_NAME",
    "BUNDLE_DIRECTORY",
    "COPY_MARKER",
    "MAX_BUNDLE_BYTES",
    "WORKING_INFIX",
    "OLDER_COPY_MESSAGE",
    "BundledSample",
    "SampleUnavailableError",
    "WorkspaceKind",
    "bring_working_copy_current",
    "bundled_sample",
    "bundled_sample_path",
    "discard_all_working_copies",
    "discard_working_copy",
    "make_working_copy",
    "read_only_connection",
    "working_copies",
    "working_copy_path",
    "workspace_database",
    "workspace_settings",
]
