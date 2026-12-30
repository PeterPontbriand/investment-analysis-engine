"""Backups between the computers of an Engine host: the host makes them, and the other computers copy them.

The Engine does not connect computers. The Suite link pairs them and carries the requests, so this module takes what it
needs from that connection as arguments: whether the Engine host has paired computers, and, on the other side, a
:class:`BackupSource` that reads the host's backups. Nothing in the engine service calls it yet.

What is worth keeping is the newest backup of each of the last seven days that have one and of each of the last four
weeks that have one, at most :data:`KEPT_COPIES`. Older copies are deleted only after the wanted ones are there, so a
host that lost its backups never empties a copy.
"""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Final, Protocol

from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import BackupKind, create_backup, list_backups
from investment_analysis_engine.data.repositories.workspaces import database_file

logger = logging.getLogger(__name__)

HOST_SOURCE: Final = "host"
"""The folder name of the backups copied from the Engine host."""

KEPT_COPIES: Final = 11
"""The most backups copied from the Engine host: the last seven days and the last four weeks."""

_DAYS_KEPT: Final = 7
_WEEKS_KEPT: Final = 4


class BackupCopyError(RuntimeError):
    """A copy of the Engine host's backups could not be made."""

    reason_code = FailureReasonCode.CONFIGURATION_ERROR


class BackupSource(Protocol):
    """The Engine host, as the connection to it lets this Engine read it.

    Every method raises :class:`BackupCopyError` when the host does not answer or its answer cannot be read.
    """

    def offered(self) -> tuple[str, Sequence[fetched.HeldBackup]]:
        """Return the host's name and the backups it made itself."""
        ...

    def state(self) -> str:
        """Return the state that travels with the host's backups, as JSON text."""
        ...

    def download(self, backup_id: str, target: Path, size: int) -> None:
        """Write the database file of one backup to ``target``, refusing more than ``size`` bytes."""
        ...


@dataclass
class CopyReport:
    """What one pull did.

    Attributes:
        source: The name of the Engine copied from.
        copied: The identifiers of the backups copied.
        failed: The identifiers of the backups that failed their check or could not be downloaded.
    """

    source: str
    copied: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)


def wanted_keys(items: Sequence[tuple[str, datetime]], keep: int) -> frozenset[str]:
    """Return the keys of the backups worth keeping among ``items``, pairs of a key and the time it was made."""
    newest_first = sorted(items, key=lambda item: (item[1], item[0]), reverse=True)
    days: dict[object, str] = {}
    weeks: dict[object, str] = {}
    for key, moment in newest_first:
        day = moment.date()
        week = moment.isocalendar()[:2]
        if day not in days and len(days) < _DAYS_KEPT:
            days[day] = key
        if week not in weeks and len(weeks) < _WEEKS_KEPT:
            weeks[week] = key
    chosen = set(days.values()) | set(weeks.values())
    return frozenset([key for key, _moment in newest_first if key in chosen][:keep])


def database_changed_since(settings: ProjectSettings, moment: datetime | None) -> bool:
    """Return whether the user's database file, or its write-ahead log, was written after ``moment``."""
    path = database_file(settings)
    if path is None or not path.is_file():
        return False
    if moment is None:
        return True
    newest = 0.0
    for candidate in (path, path.with_name(f"{path.name}-wal")):
        try:
            newest = max(newest, candidate.stat().st_mtime)
        except FileNotFoundError:
            continue
    return newest > moment.timestamp() + 1


def make_host_backup(settings: ProjectSettings, *, has_paired_computers: bool) -> str | None:
    """Make a backup when the Engine host has paired computers and its data changed since its newest one.

    Returns:
        The identifier of the backup made, or ``None``.

    Raises:
        BackupFailedError: If the backup could not be made or did not verify.
    """
    if not has_paired_computers:
        return None
    newest = max((item.created_at for item in list_backups(settings)), default=None)
    if not database_changed_since(settings, newest):
        return None
    return create_backup(settings, BackupKind.AUTOMATIC, engine_version()).id


def pull_backups(
    settings: ProjectSettings, source: BackupSource, *, clock: Callable[[], datetime] = utc_now
) -> CopyReport:
    """Copy the host's backups that are worth keeping, check each and delete the copies no longer wanted.

    Raises:
        BackupCopyError: If the host does not answer or its answer cannot be read.
    """
    name, listed = source.offered()
    fetched.save_state(settings, HOST_SOURCE, source.state())
    report = CopyReport(source=name)
    held = {item.record.id: item for item in fetched.fetched_backups(settings, HOST_SOURCE)}
    offered = {item.record.id: item for item in listed}
    known = {key: item.record.created_at for key, item in held.items()}
    known.update({key: item.record.created_at for key, item in offered.items()})
    wanted = wanted_keys(tuple(known.items()), KEPT_COPIES)
    fetched.drop_failures_except(settings, HOST_SOURCE, offered)
    complete = True
    for key in sorted(wanted - held.keys(), key=lambda item: known[item], reverse=True):
        item = offered[key]
        partial = fetched.partial_path(settings, HOST_SOURCE)
        try:
            source.download(key, partial, item.record.size_bytes)
        except BackupCopyError:
            logger.warning("The backup %s could not be copied.", key, exc_info=True)
            fetched.discard_partial(partial)
            report.failed.append(key)
            complete = False
            continue
        reason = fetched.keep_fetched(
            settings,
            HOST_SOURCE,
            partial,
            item.record,
            sha256=item.sha256,
            source_name=name,
            now=clock(),
        )
        if reason is None:
            report.copied.append(key)
        else:
            logger.warning("The backup %s of %s failed its check (%s).", key, name, reason.value)
            report.failed.append(key)
            complete = False
    if complete:
        for key in held.keys() - wanted:
            fetched.delete_fetched(settings, HOST_SOURCE, key)
    return report


__all__ = [
    "HOST_SOURCE",
    "KEPT_COPIES",
    "BackupCopyError",
    "BackupSource",
    "CopyReport",
    "database_changed_since",
    "make_host_backup",
    "pull_backups",
    "wanted_keys",
]
