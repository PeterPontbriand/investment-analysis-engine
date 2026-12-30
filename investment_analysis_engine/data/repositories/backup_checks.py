"""Checks of the user's backups, and the results the engine keeps for them.

A check reads a backup that was made earlier and asks whether it is still sound: it must open, pass SQLite's integrity
check and be a database this engine understands, either at its current schema or at an older one that the usual upgrade
brings up to date. The check works on a temporary copy, so it never changes the backup or leaves a file beside it. Each
result is kept in one small file in the backups folder of the database, replaced as a whole, so a result that is cut off
by a crash is never read.
"""

import contextlib
import json
import logging
import os
import shutil
import sqlite3
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Final

from sqlalchemy.engine import URL

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.backups import backup_folder, list_backups
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.readiness import DatabaseState, inspect_database
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import database_file

logger = logging.getLogger(__name__)

RESULTS_FILE: Final = "check-results.json"
"""The file in the backups folder that holds the latest result of each backup's check."""

_BACKUP_SUFFIX: Final = ".sqlite3"
_PARTIAL_SUFFIX: Final = ".partial"
_STAGING_PREFIX: Final = "backup-check-"
_COPY_NAME: Final = "copy.sqlite3"
_ACCEPTED_STATES: Final = frozenset({DatabaseState.READY, DatabaseState.UPGRADE_REQUIRED})
"""The states of a backup that pass: the current schema, or an older one that the usual upgrade brings up to date."""


class BackupCheckReason(StrEnum):
    """Why a backup failed its check; the values are the ones the API uses."""

    INTEGRITY_FAILED = "integrity_failed"
    UNREADABLE = "unreadable"
    SCHEMA_INCOMPATIBLE = "schema_incompatible"


@dataclass(frozen=True)
class BackupCheckResult:
    """The latest check of one backup.

    Attributes:
        backup_id: The identifier of the backup.
        checked_at: When the check ended, in UTC.
        reason: Why the backup failed; ``None`` when it passed.
    """

    backup_id: str
    checked_at: datetime
    reason: BackupCheckReason | None

    @property
    def passed(self) -> bool:
        """Return whether the backup passed its check."""
        return self.reason is None


def _url_of(path: Path) -> str:
    return URL.create("sqlite", database=path.as_posix()).render_as_string()


def _judge(settings: ProjectSettings, copy: Path) -> BackupCheckReason | None:
    """Return why the copy of a backup fails its check, or ``None`` when it passes."""
    try:
        connection = sqlite3.connect(copy)
        try:
            verdict = connection.execute("PRAGMA integrity_check").fetchall()
        finally:
            connection.close()
    except sqlite3.DatabaseError:
        return BackupCheckReason.INTEGRITY_FAILED
    except sqlite3.Error:
        return BackupCheckReason.UNREADABLE
    if verdict != [("ok",)]:
        return BackupCheckReason.INTEGRITY_FAILED
    database = SQLiteDatabase(settings.model_copy(update={"database_url": _url_of(copy)}))
    try:
        state = inspect_database(database).state
    except DatabaseError:
        return BackupCheckReason.SCHEMA_INCOMPATIBLE
    finally:
        database.close()
    return None if state in _ACCEPTED_STATES else BackupCheckReason.SCHEMA_INCOMPATIBLE


def _check_file(settings: ProjectSettings, source: Path, staging_folder: Path) -> BackupCheckReason | None:
    """Return why the backup file fails its check, or ``None``; the check runs on a copy inside ``staging_folder``."""
    copy = staging_folder / _COPY_NAME
    try:
        shutil.copyfile(source, copy)
    except OSError:
        return BackupCheckReason.UNREADABLE
    return _judge(settings, copy)


def _decode(data: object, existing: frozenset[str]) -> dict[str, BackupCheckResult]:
    results: dict[str, BackupCheckResult] = {}
    if not isinstance(data, dict):
        return results
    for backup_id, entry in data.items():
        if backup_id not in existing or not isinstance(entry, dict):
            continue
        try:
            checked_at = datetime.fromisoformat(str(entry["checked_at"]))
            raw_reason = entry["reason"]
            reason = None if raw_reason is None else BackupCheckReason(str(raw_reason))
        except (KeyError, ValueError):
            continue
        results[backup_id] = BackupCheckResult(backup_id, checked_at, reason)
    return results


def check_file(settings: ProjectSettings, source: Path) -> BackupCheckReason | None:
    """Return why the database file ``source`` fails the check of a backup, or ``None`` when it passes.

    The check runs on a temporary copy beside the user's database, so ``source`` is never opened for writing.
    """
    path = database_file(settings)
    if path is None:
        return BackupCheckReason.UNREADABLE
    try:
        with tempfile.TemporaryDirectory(
            prefix=f"{_STAGING_PREFIX}{uuid.uuid4().hex[:8]}-", dir=path.parent
        ) as staging:
            return _check_file(settings, source, Path(staging))
    except OSError:
        return BackupCheckReason.UNREADABLE


def read_results_file(path: Path, existing: frozenset[str]) -> dict[str, BackupCheckResult]:
    """Return the check results the file ``path`` holds for the backups ``existing``; a damaged file holds none."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return _decode(data, existing)


def write_results_file(folder: Path, results: dict[str, BackupCheckResult]) -> None:
    """Replace the results file of ``folder`` with ``results``, as a whole."""
    _write_results(folder, results)


def read_check_results(settings: ProjectSettings) -> dict[str, BackupCheckResult]:
    """Return the latest check result of each backup that still exists, by backup identifier.

    A results file that is missing, unreadable or damaged counts as holding no results, and so does an entry that
    names a backup that was deleted.
    """
    folder = backup_folder(settings)
    if folder is None:
        return {}
    existing = frozenset(record.id for record in list_backups(settings))
    return read_results_file(folder / RESULTS_FILE, existing)


def _write_results(folder: Path, results: dict[str, BackupCheckResult]) -> None:
    data = {
        backup_id: {
            "checked_at": result.checked_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "reason": None if result.reason is None else result.reason.value,
        }
        for backup_id, result in sorted(results.items())
    }
    pending = folder / f"{RESULTS_FILE}{_PARTIAL_SUFFIX}"
    pending.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    os.replace(pending, folder / RESULTS_FILE)


def check_backup(settings: ProjectSettings, backup_id: str, *, now: datetime | None = None) -> BackupCheckResult:
    """Check one backup of the user's database and keep the result.

    The backup is copied to a temporary folder beside the database, checked there and the copy deleted, so the backup
    itself is never opened for writing. An identifier that names no backup is ``unreadable`` and no result is kept.

    Args:
        settings: The settings whose database's backups are checked.
        backup_id: The identifier of the backup, as ``list_backups`` returns it.
        now: The time recorded with the result; the present when omitted.

    Returns:
        The result, which is also kept for ``read_check_results``.
    """
    folder = backup_folder(settings)
    path = database_file(settings)
    moment = utc_now() if now is None else now
    if folder is None or path is None:
        return BackupCheckResult(backup_id, moment, BackupCheckReason.UNREADABLE)
    known = frozenset(record.id for record in list_backups(settings))
    if backup_id not in known:
        return BackupCheckResult(backup_id, moment, BackupCheckReason.UNREADABLE)
    reason = check_file(settings, folder / f"{backup_id}{_BACKUP_SUFFIX}")
    result = BackupCheckResult(backup_id, moment, reason)
    kept = read_check_results(settings)
    kept[backup_id] = result
    try:
        _write_results(folder, kept)
    except OSError:
        logger.warning("The result of the check of backup %s could not be kept.", backup_id)
        with contextlib.suppress(OSError):
            (folder / f"{RESULTS_FILE}{_PARTIAL_SUFFIX}").unlink()
    return result


__all__ = [
    "RESULTS_FILE",
    "BackupCheckReason",
    "BackupCheckResult",
    "check_backup",
    "check_file",
    "read_check_results",
    "read_results_file",
    "write_results_file",
]
