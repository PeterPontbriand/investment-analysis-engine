"""Backups of the user's database: consistent copies the engine makes and keeps in its own storage.

A backup is a SQLite file made with SQLite's online backup, so it is consistent while the engine runs, and a small JSON
description beside it. Both live in a ``backups`` folder beside the user's database file, in one subfolder named from
the database file's name, so a second user database would have a folder of its own. A backup is named by an identifier
made from the time it was taken and never by a path: nothing here returns a path to a caller outside this package.

Backups the engine makes by itself, before an upgrade or a restore, are pruned to the newest few; a backup the user
asks for is kept until the user deletes it. Only the user's own database is backed up: the sample workspace is
prepared again whenever it is opened.
"""

import contextlib
import json
import os
import re
import shutil
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import ClassVar, Final

from sqlalchemy.engine import URL

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.database_errors import (
    DatabaseError,
    DatabaseReason,
    storage_reason,
)
from investment_analysis_engine.data.repositories.failover import read_failover_counter
from investment_analysis_engine.data.repositories.readiness import DatabaseState, inspect_database
from investment_analysis_engine.data.repositories.readiness_lock import readiness_lock
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import (
    COPY_MARKER,
    database_file,
    read_only_connection,
    working_copies,
)

BACKUPS_FOLDER: Final = "backups"
"""The folder, beside the user's database file, that holds one subfolder of backups per database file."""

KEEP_AUTOMATIC: Final = 5
"""How many of the backups made before an upgrade or a restore are kept; older ones are deleted after a new one
succeeds."""

KEEP_SCHEDULED: Final = 24
"""How many of the backups an Engine host makes after its data changes are kept."""

_ID_PATTERN: Final = re.compile(r"bk-\d{8}T\d{6}Z(?:-[1-9]\d*)?")
_DATABASE_SUFFIX: Final = ".sqlite3"
_DESCRIPTION_SUFFIX: Final = ".json"
_PARTIAL_SUFFIX: Final = ".partial"
_SIDE_FILES: Final = ("-wal", "-shm", "-journal")
"""The files SQLite keeps beside a database file; the readiness lock's own file is left where it is."""


class BackupKind(StrEnum):
    """Why a backup was made; the values are the ones the API uses."""

    MANUAL = "manual"
    BEFORE_UPGRADE = "before_upgrade"
    BEFORE_RESTORE = "before_restore"
    AUTOMATIC = "automatic"


_AUTOMATIC_KINDS: Final = frozenset({BackupKind.BEFORE_UPGRADE, BackupKind.BEFORE_RESTORE})


class BackupNotFoundError(LookupError):
    """No backup has the identifier asked for."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.BACKUP_NOT_FOUND


class BackupIncompatibleError(ValueError):
    """The backup cannot be restored by this engine, because it was made by a newer one or is damaged."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.BACKUP_INCOMPATIBLE


class BackupFailedError(RuntimeError):
    """A backup could not be made or verified, so nothing was changed."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.DATABASE_BACKUP_FAILED


@dataclass(frozen=True)
class BackupRecord:
    """One backup, as its description records it.

    Attributes:
        id: The identifier, made from the time the backup was taken.
        created_at: When the backup was taken, in UTC.
        kind: Why it was made.
        engine_version: The version of the engine that made it.
        revision: The revision of the database schema the backup holds; ``None`` when it holds none yet.
        size_bytes: The size of the backup in bytes.
        database_id: The identity of the database the backup holds; ``None`` when the description does not record it.
        failover_counter: The failover counter of the computer when the backup was made.
        final: Whether it is the last backup an Engine host made when the user stopped it, for a planned move.
    """

    id: str
    created_at: datetime
    kind: BackupKind
    engine_version: str
    revision: str | None
    size_bytes: int
    database_id: str | None = None
    failover_counter: int = 0
    final: bool = False


def _database_path(settings: ProjectSettings) -> Path:
    path = database_file(settings)
    if path is None:
        raise BackupFailedError("The data is kept in memory only, so there is nothing to back up.")
    return path


def _folder(path: Path) -> Path:
    return path.parent / BACKUPS_FOLDER / path.stem


def backup_folder(settings: ProjectSettings) -> Path | None:
    """Return the folder that holds the backups of the user's database, or ``None`` for a private memory database.

    The folder may not exist yet. It is for the other modules of this package, which keep their own files beside the
    backups; nothing outside the package gets a path.
    """
    path = database_file(settings)
    return None if path is None else _folder(path)


def _remove_side_files(path: Path) -> None:
    """Remove the files SQLite keeps beside ``path``; one that is absent is skipped."""
    for suffix in _SIDE_FILES:
        with contextlib.suppress(FileNotFoundError):
            path.with_name(path.name + suffix).unlink()


def _revision_of(connection: sqlite3.Connection) -> str | None:
    try:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.OperationalError:
        return None
    return None if row is None else str(row[0])


def _stamp(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def _new_id(folder: Path, moment: datetime) -> str:
    base = f"bk-{_stamp(moment)}"
    candidate, number = base, 1
    while (folder / f"{candidate}{_DESCRIPTION_SUFFIX}").exists() or (
        folder / f"{candidate}{_DATABASE_SUFFIX}"
    ).exists():
        number += 1
        candidate = f"{base}-{number}"
    return candidate


def _read_record(folder: Path, backup_id: str) -> BackupRecord:
    """Read one backup's description; a missing, unreadable or inconsistent one is not found."""
    if _ID_PATTERN.fullmatch(backup_id) is None:
        raise BackupNotFoundError("There is no backup with that identifier.")
    description = folder / f"{backup_id}{_DESCRIPTION_SUFFIX}"
    database = folder / f"{backup_id}{_DATABASE_SUFFIX}"
    try:
        data = json.loads(description.read_text(encoding="utf-8"))
        revision = data["revision"]
        record = BackupRecord(
            id=backup_id,
            created_at=datetime.fromisoformat(data["created_at"]),
            kind=BackupKind(data["kind"]),
            engine_version=str(data["engine_version"]),
            revision=None if revision is None else str(revision),
            size_bytes=database.stat().st_size,
            database_id=None if data.get("database_id") is None else str(data["database_id"]),
            failover_counter=int(data.get("failover_counter", 0)),
            final=bool(data.get("final", False)),
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BackupNotFoundError("There is no backup with that identifier.") from exc
    return record


def list_backups(settings: ProjectSettings) -> tuple[BackupRecord, ...]:
    """Return the backups of the user's database, newest first; a folder that does not exist holds none."""
    path = database_file(settings)
    if path is None:
        return ()
    folder = _folder(path)
    records: list[BackupRecord] = []
    try:
        descriptions = sorted(folder.glob(f"bk-*{_DESCRIPTION_SUFFIX}"))
    except OSError:
        return ()
    for description in descriptions:
        with contextlib.suppress(BackupNotFoundError):
            records.append(_read_record(folder, description.stem))
    return tuple(sorted(records, key=lambda item: item.id, reverse=True))


def _prune_automatic(folder: Path, settings: ProjectSettings) -> None:
    automatic = [item for item in list_backups(settings) if item.kind in _AUTOMATIC_KINDS]
    for old in automatic[KEEP_AUTOMATIC:]:
        _delete_files(folder, old.id)
    scheduled = [item for item in list_backups(settings) if item.kind is BackupKind.AUTOMATIC]
    for old in scheduled[KEEP_SCHEDULED:]:
        _delete_files(folder, old.id)


def _delete_files(folder: Path, backup_id: str) -> None:
    for suffix in (_DESCRIPTION_SUFFIX, _DATABASE_SUFFIX):
        with contextlib.suppress(OSError):
            (folder / f"{backup_id}{suffix}").unlink()


def identity_of_file(path: Path) -> str | None:
    """Return the identity a database file holds, or ``None`` when it holds none or cannot be read."""
    try:
        connection = read_only_connection(path, 5.0)
        try:
            row = connection.execute("SELECT database_id FROM database_identity WHERE singleton = 1").fetchone()
        finally:
            connection.close()
    except (sqlite3.Error, OSError):
        return None
    return None if row is None else str(row[0])


def create_backup(
    settings: ProjectSettings, kind: BackupKind, engine_version: str, *, final: bool = False
) -> BackupRecord:
    """Make a consistent backup of the user's database, verify it and record it.

    The copy is made with SQLite's online backup while other connections keep working. It is kept only when it opens
    and passes SQLite's integrity check; the engine's own backups are then pruned to the newest few.

    Args:
        settings: The settings whose database is backed up.
        kind: Why the backup is made.
        engine_version: The version of the running engine, recorded with the backup.
        final: Whether it is the last backup of an Engine host that the user stops.

    Raises:
        BackupFailedError: If there is no database to back up, or the copy could not be made or did not verify; no
            backup is kept then.
    """
    path = _database_path(settings)
    if not path.is_file():
        raise BackupFailedError("There is no database to back up yet.")
    folder = _folder(path)
    moment = utc_now()
    partial = folder / f"{uuid.uuid4().hex}{_PARTIAL_SUFFIX}"
    final_path: Path | None = None
    description: Path | None = None
    try:
        folder.mkdir(parents=True, exist_ok=True)
        backup_id = _new_id(folder, moment)
        final_path = folder / f"{backup_id}{_DATABASE_SUFFIX}"
        description = folder / f"{backup_id}{_DESCRIPTION_SUFFIX}"
        source = sqlite3.connect(path, timeout=settings.database_busy_timeout_ms / 1_000)
        try:
            copy = sqlite3.connect(partial)
            try:
                source.backup(copy)
                verdict = copy.execute("PRAGMA integrity_check").fetchall()
                revision = _revision_of(copy)
            finally:
                copy.close()
        finally:
            source.close()
        if verdict != [("ok",)]:
            raise BackupFailedError("The backup did not pass its check, so it was not kept.")
        os.replace(partial, final_path)
        data = {
            "created_at": moment.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "kind": kind.value,
            "engine_version": engine_version,
            "revision": revision,
            "database_id": identity_of_file(final_path),
            "failover_counter": read_failover_counter(settings),
            "final": final,
        }
        pending = description.with_name(description.name + _PARTIAL_SUFFIX)
        pending.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        os.replace(pending, description)
        record = _read_record(folder, backup_id)
    except BackupFailedError:
        _discard(partial, final_path, description)
        raise
    except (sqlite3.Error, OSError) as exc:
        _discard(partial, final_path, description)
        raise BackupFailedError("The backup could not be made. Check the available storage and try again.") from exc
    if kind in _AUTOMATIC_KINDS or kind is BackupKind.AUTOMATIC:
        _prune_automatic(folder, settings)
    return record


def _discard(*files: Path | None) -> None:
    for file in files:
        if file is not None:
            with contextlib.suppress(OSError):
                file.unlink()
            with contextlib.suppress(OSError):
                file.with_name(file.name + _PARTIAL_SUFFIX).unlink()


def backup_file(settings: ProjectSettings, backup_id: str) -> Path:
    """Return the database file of one of the user's backups, for a caller of this package that sends it.

    Raises:
        BackupNotFoundError: If no backup has that identifier.
    """
    folder = _folder(_database_path(settings))
    _read_record(folder, backup_id)
    return folder / f"{backup_id}{_DATABASE_SUFFIX}"


def delete_backup(settings: ProjectSettings, backup_id: str) -> None:
    """Delete one backup.

    Raises:
        BackupNotFoundError: If no backup has that identifier.
    """
    path = _database_path(settings)
    folder = _folder(path)
    _read_record(folder, backup_id)
    _delete_files(folder, backup_id)


def restore_backup(settings: ProjectSettings, backup_id: str, engine_version: str) -> BackupRecord:
    """Replace the user's database with a backup of it, after making a backup of the data being replaced.

    The backup is copied beside the database and checked first: it must be a database this engine understands (the
    current schema, or an older one that the usual upgrade brings up to date). The data being replaced is backed up as
    a ``before_restore`` backup, then the copy is moved into place, so the database is either the old one or the
    restored one and never a mixture.

    Args:
        settings: The settings whose database is restored.
        backup_id: The backup to restore.
        engine_version: The version of the running engine, recorded with the safety backup.

    Returns:
        The backup that was restored.

    Raises:
        BackupNotFoundError: If no backup has that identifier.
        BackupIncompatibleError: If the backup is damaged or was made by a newer engine.
        BackupFailedError: If the data being replaced could not be backed up; nothing is changed then.
        DatabaseError: If the database is in use by another process and cannot be replaced.
    """
    folder = _folder(_database_path(settings))
    record = _read_record(folder, backup_id)
    restore_file(settings, folder / f"{backup_id}{_DATABASE_SUFFIX}", engine_version)
    return record


def restore_file(settings: ProjectSettings, source: Path, engine_version: str) -> None:
    """Replace the user's database with the database file ``source``, as :func:`restore_backup` does.

    It is for the other modules of this package, which hold backups that another computer made.

    Raises:
        BackupIncompatibleError: If the file is damaged or was made by a newer engine.
        BackupFailedError: If the data being replaced could not be backed up; nothing is changed then.
        DatabaseError: If the database is in use by another process and cannot be replaced.
    """
    path = _database_path(settings)
    staging = path.with_name(f"{path.stem}{COPY_MARKER}restore-{uuid.uuid4().hex}{_DATABASE_SUFFIX}")
    try:
        try:
            shutil.copyfile(source, staging)
            checked = SQLiteDatabase(settings.model_copy(update={"database_url": _url_of(staging)}))
            try:
                state = inspect_database(checked).state
            except DatabaseError as exc:
                raise BackupIncompatibleError("This backup is damaged and cannot be restored.") from exc
            finally:
                checked.close()
            _remove_side_files(staging)
        except OSError as exc:
            raise BackupFailedError("The backup could not be read. Check the available storage.") from exc
        if state not in (DatabaseState.READY, DatabaseState.UPGRADE_REQUIRED):
            raise BackupIncompatibleError(
                "This backup was made by a newer version of the application, or is damaged, and cannot be restored."
            )
        if path.is_file():
            create_backup(settings, BackupKind.BEFORE_RESTORE, engine_version)
        try:
            with readiness_lock(path, settings.database_busy_timeout_ms):
                _remove_side_files(path)
                os.replace(staging, path)
        except (OSError, TimeoutError) as exc:
            reason = storage_reason(exc) or DatabaseReason.BUSY
            raise DatabaseError(reason, path) from exc
    finally:
        _discard(staging)
        _remove_side_files(staging)


def _url_of(path: Path) -> str:
    return URL.create("sqlite", database=path.as_posix()).render_as_string()


def erase_all(settings: ProjectSettings, *, delete_backups: bool = False) -> None:
    """Delete the user's database and the sample workspace's files, and the backups too when asked.

    The backups are kept unless ``delete_backups`` is true; kept, they stay as they are, with their identifiers and
    the usual retention. The settings folder is not touched: it holds settings, not data. A step that fails leaves
    the rest undone, so running the operation again finishes it.

    Args:
        settings: The settings whose database is erased.
        delete_backups: Whether to delete every backup of the database too.

    Raises:
        DatabaseError: If a file cannot be deleted because another process uses it or access is denied.
    """
    path = _database_path(settings)
    try:
        with readiness_lock(path, settings.database_busy_timeout_ms):
            with contextlib.suppress(FileNotFoundError):
                path.unlink()
            _remove_side_files(path)
            for copy in working_copies(settings):
                with contextlib.suppress(FileNotFoundError):
                    copy.unlink()
                _remove_side_files(copy)
            if delete_backups:
                if _folder(path).exists():
                    shutil.rmtree(_folder(path))
                with contextlib.suppress(OSError):
                    (path.parent / BACKUPS_FOLDER).rmdir()
    except (OSError, TimeoutError) as exc:
        raise DatabaseError(storage_reason(exc) or DatabaseReason.IO_ERROR, path) from exc


__all__ = [
    "BACKUPS_FOLDER",
    "KEEP_AUTOMATIC",
    "KEEP_SCHEDULED",
    "BackupFailedError",
    "BackupIncompatibleError",
    "BackupKind",
    "BackupNotFoundError",
    "BackupRecord",
    "backup_file",
    "backup_folder",
    "create_backup",
    "delete_backup",
    "erase_all",
    "list_backups",
    "restore_backup",
]
