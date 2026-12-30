"""The engine service's automatic checks of its own backups.

The checker runs inside the engine service, in a thread of its own, and nowhere else. A while after the service starts,
and then once an hour while it runs, it looks at the backups of the user's database and checks the ones that are due:
a backup that was never checked, or whose last check is older than the interval the settings give. It checks the newest
due backups first, a few at a time, one after another with a pause between them, so the check never holds up a user. A
check that fails is recorded and shown in the engine's status; it never stops the service or interrupts a request.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backup_checks import (
    BackupCheckResult,
    check_backup,
    check_file,
    read_check_results,
)
from investment_analysis_engine.data.repositories.backups import BackupRecord, list_backups

logger = logging.getLogger(__name__)

START_DELAY_SECONDS: Final = 60.0
"""How long after the service starts the first pass waits, so that the first requests are served first."""

PAUSE_SECONDS: Final = 1.0
"""The pause between the checks of two backups."""

LOOK_AGAIN_SECONDS: Final = 3_600.0
"""How long the checker waits between two passes while the service runs."""


@dataclass(frozen=True)
class FailedBackupCheck:
    """A backup whose latest check failed.

    Attributes:
        backup_id: The identifier of the backup.
        checked_at: When the check ended, in UTC.
        reason: The reason the check gave, as the status document names it.
        source: The name of the Engine a copied backup came from; ``None`` for the user's own backup.
    """

    backup_id: str
    checked_at: datetime
    reason: str
    source: str | None = None


@dataclass(frozen=True)
class BackupChecksReport:
    """What the engine reports about the checks of its backups.

    Attributes:
        enabled: Whether this engine runs the automatic checks.
        newest_backup_at: When the newest backup was made, in UTC; ``None`` when there is none.
        last_success_at: When the most recent check that passed ended, in UTC; ``None`` when none has.
        failed: The backups whose latest check failed, newest check first.
    """

    enabled: bool
    newest_backup_at: datetime | None
    last_success_at: datetime | None
    failed: tuple[FailedBackupCheck, ...]


NO_BACKUP_CHECKS: Final = BackupChecksReport(enabled=False, newest_backup_at=None, last_success_at=None, failed=())
"""The report of an engine that runs no checker (``ian serve``)."""


def _due(
    records: tuple[BackupRecord, ...], results: dict[str, BackupCheckResult], now: datetime, days: int
) -> list[str]:
    """Return the identifiers of the backups that are due, newest first."""
    interval = timedelta(days=days)
    due: list[str] = []
    for record in records:
        result = results.get(record.id)
        if result is None or now - result.checked_at >= interval:
            due.append(record.id)
    return due


class BackupChecker:
    """Checks the engine's own backups in the background."""

    def __init__(
        self,
        settings: ProjectSettings,
        *,
        clock: Callable[[], datetime] = utc_now,
        start_delay_seconds: float = START_DELAY_SECONDS,
        pause_seconds: float = PAUSE_SECONDS,
        look_again_seconds: float = LOOK_AGAIN_SECONDS,
    ) -> None:
        """Keep what the checker needs; nothing runs until :meth:`start`.

        Args:
            settings: The settings of the user's own database. They also say whether the checks run, how old a check
                may be and how many backups one pass examines.
            clock: The clock that tells the present.
            start_delay_seconds: How long after :meth:`start` the first pass waits.
            pause_seconds: The pause between the checks of two backups.
            look_again_seconds: The wait between two passes.
        """
        self._settings = settings
        self._clock = clock
        self._start_delay = start_delay_seconds
        self._pause = pause_seconds
        self._look_again = look_again_seconds
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the checker's thread, unless the settings turn the checks off."""
        if self._thread is not None:
            raise RuntimeError("The backup checker already started.")
        if not self._settings.backup_check_enabled:
            return
        self._thread = threading.Thread(target=self._run, name="backup-checker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the checker's thread to end and wait for it."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def _run(self) -> None:
        wait = self._start_delay
        while not self._stopping.wait(wait):
            try:
                self.run_once()
            except Exception:
                logger.warning("The automatic check of the backups stopped early.", exc_info=True)
            wait = self._look_again

    def run_once(self, now: datetime | None = None) -> int:
        """Check the backups that are due, at most as many as the settings allow, and return how many were checked."""
        present = self._clock() if now is None else now
        settings = self._settings
        due = _due(list_backups(settings), read_check_results(settings), present, settings.backup_check_interval_days)
        checked = 0
        for backup_id in due[: settings.backup_checks_per_run]:
            if checked and self._stopping.wait(self._pause):
                break
            try:
                result = check_backup(settings, backup_id, now=self._clock())
            except Exception:
                logger.warning("The automatic check of one backup stopped early.", exc_info=True)
                continue
            checked += 1
            if not result.passed:
                logger.warning("Backup %s failed its automatic check (%s).", backup_id, result.reason)
        return checked + self._check_fetched(present, settings.backup_checks_per_run - checked)

    def _check_fetched(self, present: datetime, limit: int) -> int:
        """Check the copied backups that are due, at most ``limit``, and return how many were checked."""
        settings = self._settings
        checked = 0
        for source in fetched.fetched_sources(settings):
            held = fetched.fetched_backups(settings, source)
            results = fetched.check_results(settings, source)
            records = tuple(item.record for item in held)
            for backup_id in _due(records, results, present, settings.backup_check_interval_days):
                if checked >= limit or (checked and self._stopping.wait(self._pause)):
                    return checked
                reason = check_file(settings, fetched.offered_file(settings, backup_id, source))
                fetched.save_check(settings, source, BackupCheckResult(backup_id, self._clock(), reason))
                checked += 1
                if reason is not None:
                    logger.warning("A copied backup %s failed its automatic check (%s).", backup_id, reason.value)
        return checked

    def report(self) -> BackupChecksReport:
        """Return what the engine reports about the checks of its backups."""
        return report_of(self._settings)


def report_of(settings: ProjectSettings) -> BackupChecksReport:
    """Return the report of the checks of the user's backups, read from what is stored."""
    records = list_backups(settings)
    results = read_check_results(settings)
    found = [
        FailedBackupCheck(result.backup_id, result.checked_at, result.reason.value)
        for result in results.values()
        if result.reason is not None
    ]
    passed = [result.checked_at for result in results.values() if result.passed]
    for source in fetched.fetched_sources(settings):
        name = fetched.source_name(settings, source)
        for copied in (fetched.check_results(settings, source), fetched.failed_fetches(settings, source)):
            found.extend(
                FailedBackupCheck(result.backup_id, result.checked_at, result.reason.value, name)
                for result in copied.values()
                if result.reason is not None
            )
            passed.extend(result.checked_at for result in copied.values() if result.passed)
    failed = sorted(found, key=lambda item: item.checked_at, reverse=True)
    return BackupChecksReport(
        enabled=settings.backup_check_enabled,
        newest_backup_at=max((record.created_at for record in records), default=None),
        last_success_at=max(passed, default=None),
        failed=tuple(failed),
    )


__all__ = [
    "LOOK_AGAIN_SECONDS",
    "NO_BACKUP_CHECKS",
    "PAUSE_SECONDS",
    "START_DELAY_SECONDS",
    "BackupChecker",
    "BackupChecksReport",
    "FailedBackupCheck",
    "report_of",
]
