"""The backups this Engine holds for others and from others: what it offers, and what it fetched.

An Engine offers its own backups of the user's database and the backups it fetched from another Engine of its group.
The fetched ones live apart, in ``backups/<database>/fetched/<source>/``, so the list of the Engine's own backups and
the automatic deletion of them never see them. Each is two files, as the Engine's own are: the database and a
description, which also records the SHA-256 and the name of the Engine that made it. Failed fetches and the latest
check of each fetched backup are kept beside them.
"""

import contextlib
import hashlib
import json
import os
import shutil
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.backup_checks import (
    RESULTS_FILE,
    BackupCheckReason,
    BackupCheckResult,
    check_file,
    read_results_file,
    write_results_file,
)
from investment_analysis_engine.data.repositories.backups import (
    BackupKind,
    BackupNotFoundError,
    BackupRecord,
    backup_file,
    backup_folder,
    identity_of_file,
    list_backups,
    restore_file,
)

HOST_SOURCE: Final = "host"
"""The folder name of the backups copied from the Engine host."""

FETCHED_FOLDER: Final = "fetched"
"""The folder, inside the backups folder of a database, that holds one folder of fetched backups per source."""

FAILURES_FILE: Final = "failed-fetches.json"
"""The file of a source's folder that records the fetched backups that failed and were deleted."""

STATE_FILE: Final = "state.json"
"""The file of a source's folder that holds the state that travels with its backups."""

_DATABASE_SUFFIX: Final = ".sqlite3"
_DESCRIPTION_SUFFIX: Final = ".json"
_PARTIAL_SUFFIX: Final = ".partial"
_CHUNK: Final = 1024 * 1024


@dataclass(frozen=True)
class HeldBackup:
    """A backup this Engine holds, its own or fetched.

    Attributes:
        record: The backup's description.
        sha256: The SHA-256 of its database file, lower-case hexadecimal.
        source: The folder of the Engine it was fetched from; ``None`` for this Engine's own backup.
        origin_name: The name of the Engine that made it; ``None`` for this Engine's own backup.
    """

    record: BackupRecord
    sha256: str
    source: str | None = None
    origin_name: str | None = None


def file_sha256(path: Path) -> str:
    """Return the SHA-256 of the file ``path``, lower-case hexadecimal."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


_DIGESTS: dict[Path, tuple[int, int, str]] = {}
"""The digest of each own backup file already hashed, with the size and time it was hashed at."""


def _cached_sha256(path: Path) -> str:
    status = path.stat()
    known = _DIGESTS.get(path)
    if known is not None and known[:2] == (status.st_mtime_ns, status.st_size):
        return known[2]
    digest = file_sha256(path)
    _DIGESTS[path] = (status.st_mtime_ns, status.st_size, digest)
    return digest


def fetched_root(settings: ProjectSettings) -> Path | None:
    """Return the folder of the fetched backups of the user's database, or ``None`` for a memory database."""
    folder = backup_folder(settings)
    return None if folder is None else folder / FETCHED_FOLDER


def fetched_folder(settings: ProjectSettings, source: str) -> Path | None:
    """Return the folder of the backups fetched from ``source``, which may not exist yet."""
    root = fetched_root(settings)
    return None if root is None else root / source


def _sources(settings: ProjectSettings) -> tuple[str, ...]:
    root = fetched_root(settings)
    if root is None or not root.is_dir():
        return ()
    return tuple(sorted(item.name for item in root.iterdir() if item.is_dir()))


def _read_fetched(folder: Path, source: str, backup_id: str) -> HeldBackup:
    database = folder / f"{backup_id}{_DATABASE_SUFFIX}"
    try:
        data = json.loads((folder / f"{backup_id}{_DESCRIPTION_SUFFIX}").read_text(encoding="utf-8"))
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
        return HeldBackup(record, str(data["sha256"]), source, str(data["source_name"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BackupNotFoundError("There is no backup with that identifier.") from exc


def fetched_backups(settings: ProjectSettings, source: str) -> tuple[HeldBackup, ...]:
    """Return the backups fetched from ``source``, newest first."""
    folder = fetched_folder(settings, source)
    if folder is None or not folder.is_dir():
        return ()
    found: list[HeldBackup] = []
    for description in folder.glob(f"bk-*{_DESCRIPTION_SUFFIX}"):
        with contextlib.suppress(BackupNotFoundError):
            found.append(_read_fetched(folder, source, description.stem))
    return tuple(sorted(found, key=lambda item: (item.record.created_at, item.record.id), reverse=True))


def offered_backups(settings: ProjectSettings) -> tuple[HeldBackup, ...]:
    """Return every backup of the user's database this Engine holds, newest first."""
    held: list[HeldBackup] = []
    for record in list_backups(settings):
        with contextlib.suppress(OSError, BackupNotFoundError):
            held.append(HeldBackup(record, _cached_sha256(backup_file(settings, record.id))))
    for source in _sources(settings):
        held.extend(fetched_backups(settings, source))
    return tuple(sorted(held, key=lambda item: (item.record.created_at, item.record.id), reverse=True))


def offered_file(settings: ProjectSettings, backup_id: str, source: str | None) -> Path:
    """Return the database file of one offered backup.

    Raises:
        BackupNotFoundError: If the Engine holds no such backup.
    """
    if source is None:
        return backup_file(settings, backup_id)
    folder = fetched_folder(settings, source) if source in _sources(settings) else None
    if folder is None or backup_id not in {item.record.id for item in fetched_backups(settings, source)}:
        raise BackupNotFoundError("There is no backup with that identifier.")
    return folder / f"{backup_id}{_DATABASE_SUFFIX}"


def restore_offered(settings: ProjectSettings, backup_id: str, source: str, engine_version: str) -> None:
    """Replace the user's database with a backup fetched from another computer.

    Raises:
        BackupNotFoundError: If this Engine holds no such backup.
        BackupIncompatibleError: If the backup is damaged or was made by a newer engine.
        BackupFailedError: If the data being replaced could not be backed up; nothing is changed then.
        DatabaseError: If the database is in use by another process.
    """
    restore_file(settings, offered_file(settings, backup_id, source), engine_version)


def partial_path(settings: ProjectSettings, source: str) -> Path:
    """Return a new file in ``source``'s folder to download into; the folder is made.

    Raises:
        OSError: If the folder cannot be made.
    """
    folder = fetched_folder(settings, source)
    if folder is None:
        raise OSError("The data is kept in memory only, so there is nowhere to keep a backup.")
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{uuid.uuid4().hex}{_PARTIAL_SUFFIX}"


def keep_fetched(  # noqa: PLR0913 - each argument is one fact about the downloaded file
    settings: ProjectSettings,
    source: str,
    partial: Path,
    record: BackupRecord,
    *,
    sha256: str,
    source_name: str,
    now: datetime,
) -> BackupCheckReason | None:
    """Check the downloaded ``partial`` file and keep it, or delete it and record why it failed.

    Returns:
        ``None`` when the backup was kept; otherwise the reason it was not.
    """
    folder = fetched_folder(settings, source)
    assert folder is not None  # partial_path made it
    try:
        matches = partial.stat().st_size == record.size_bytes and file_sha256(partial) == sha256
    except OSError:
        matches = False
    reason = check_file(settings, partial) if matches else BackupCheckReason.UNREADABLE
    if reason is not None:
        discard_partial(partial)
        record_failure(settings, source, BackupCheckResult(record.id, now, reason))
        return reason
    data = {
        "created_at": record.created_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
        "kind": record.kind.value,
        "engine_version": record.engine_version,
        "revision": record.revision,
        "sha256": sha256,
        "source_name": source_name,
        "database_id": record.database_id or identity_of_file(partial),
        "failover_counter": record.failover_counter,
        "final": record.final,
    }
    os.replace(partial, folder / f"{record.id}{_DATABASE_SUFFIX}")
    description = folder / f"{record.id}{_DESCRIPTION_SUFFIX}"
    pending = description.with_name(description.name + _PARTIAL_SUFFIX)
    pending.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
    os.replace(pending, description)
    clear_failure(settings, source, record.id)
    save_check(settings, source, BackupCheckResult(record.id, now, None))
    return None


def discard_partial(partial: Path) -> None:
    """Delete a download that did not finish or did not pass."""
    with contextlib.suppress(OSError):
        partial.unlink()


def delete_fetched(settings: ProjectSettings, source: str, backup_id: str) -> None:
    """Delete one fetched backup."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return
    for suffix in (_DESCRIPTION_SUFFIX, _DATABASE_SUFFIX):
        with contextlib.suppress(OSError):
            (folder / f"{backup_id}{suffix}").unlink()


def remove_source(settings: ProjectSettings, source: str) -> None:
    """Delete everything fetched from ``source``."""
    folder = fetched_folder(settings, source)
    if folder is not None:
        shutil.rmtree(folder, ignore_errors=True)


def save_state(settings: ProjectSettings, source: str, text: str) -> None:
    """Keep the state that travels with ``source``'s backups, readable only by the user."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return
    folder.mkdir(parents=True, exist_ok=True)
    pending = folder / f"{STATE_FILE}{_PARTIAL_SUFFIX}"
    descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.replace(pending, folder / STATE_FILE)


def read_state(settings: ProjectSettings, source: str) -> str | None:
    """Return the state kept with ``source``'s backups as JSON text, or ``None`` when there is none."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return None
    try:
        return (folder / STATE_FILE).read_text(encoding="utf-8")
    except OSError:
        return None


def forget_state(settings: ProjectSettings, source: str) -> None:
    """Delete the state kept with ``source``'s backups, which holds a backup key; the backups stay."""
    folder = fetched_folder(settings, source)
    if folder is not None:
        (folder / STATE_FILE).unlink(missing_ok=True)


def source_name(settings: ProjectSettings, source: str) -> str:
    """Return the name of the Engine ``source`` was copied from, as its state gives it, or the folder's name."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return source
    try:
        return str(json.loads((folder / STATE_FILE).read_text(encoding="utf-8"))["engine_name"])
    except (OSError, ValueError, KeyError, TypeError):
        return source


def _results_of(folder: Path, name: str, existing: Iterable[str] | None) -> dict[str, BackupCheckResult]:
    path = folder / name
    if existing is None:
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return read_results_file(path, frozenset(existing))


def check_results(settings: ProjectSettings, source: str) -> dict[str, BackupCheckResult]:
    """Return the latest check of each fetched backup of ``source`` that still exists."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return {}
    return _results_of(folder, RESULTS_FILE, [item.record.id for item in fetched_backups(settings, source)])


def failed_fetches(settings: ProjectSettings, source: str) -> dict[str, BackupCheckResult]:
    """Return the fetched backups of ``source`` that failed their check and were deleted."""
    folder = fetched_folder(settings, source)
    return {} if folder is None else _results_of(folder, FAILURES_FILE, None)


def save_check(settings: ProjectSettings, source: str, result: BackupCheckResult) -> None:
    """Keep the latest check of one fetched backup."""
    folder = fetched_folder(settings, source)
    if folder is None:
        return
    results = check_results(settings, source)
    results[result.backup_id] = result
    with contextlib.suppress(OSError):
        write_results_file(folder, results)


def _write_failures(folder: Path, results: dict[str, BackupCheckResult]) -> None:
    data = {
        backup_id: {
            "checked_at": result.checked_at.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "reason": None if result.reason is None else result.reason.value,
        }
        for backup_id, result in sorted(results.items())
    }
    pending = folder / f"{FAILURES_FILE}{_PARTIAL_SUFFIX}"
    with contextlib.suppress(OSError):
        pending.write_text(json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8")
        os.replace(pending, folder / FAILURES_FILE)


def record_failure(settings: ProjectSettings, source: str, result: BackupCheckResult) -> None:
    """Record that a fetched backup failed its check."""
    folder = fetched_folder(settings, source)
    if folder is not None:
        _write_failures(folder, {**failed_fetches(settings, source), result.backup_id: result})


def clear_failure(settings: ProjectSettings, source: str, backup_id: str) -> None:
    """Forget the recorded failure of ``backup_id``."""
    folder = fetched_folder(settings, source)
    failures = failed_fetches(settings, source)
    if folder is not None and failures.pop(backup_id, None) is not None:
        _write_failures(folder, failures)


def drop_failures_except(settings: ProjectSettings, source: str, offered: Iterable[str]) -> None:
    """Forget the failures of backups that ``source`` no longer offers."""
    folder = fetched_folder(settings, source)
    failures = failed_fetches(settings, source)
    kept = {key: value for key, value in failures.items() if key in set(offered)}
    if folder is not None and kept != failures:
        _write_failures(folder, kept)


def fetched_sources(settings: ProjectSettings) -> tuple[str, ...]:
    """Return the sources this Engine has fetched from."""
    return _sources(settings)


__all__ = [
    "FAILURES_FILE",
    "FETCHED_FOLDER",
    "HOST_SOURCE",
    "STATE_FILE",
    "HeldBackup",
    "check_results",
    "clear_failure",
    "delete_fetched",
    "discard_partial",
    "drop_failures_except",
    "failed_fetches",
    "fetched_backups",
    "fetched_folder",
    "fetched_root",
    "fetched_sources",
    "file_sha256",
    "keep_fetched",
    "offered_backups",
    "offered_file",
    "partial_path",
    "forget_state",
    "read_state",
    "record_failure",
    "remove_source",
    "restore_offered",
    "save_check",
    "save_state",
    "source_name",
]
