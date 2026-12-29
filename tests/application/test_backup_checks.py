"""The engine service's automatic checks of its own backups."""

import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application import backup_checks
from investment_analysis_engine.application.backup_checks import BackupChecker, report_of
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.backup_checks import check_backup, read_check_results
from investment_analysis_engine.data.repositories.backups import BackupKind, backup_folder, create_backup
from tests._migrated_database import migrated_database_url

VERSION = "9.9.9"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _settings(folder: Path, **changes: object) -> ProjectSettings:
    return ProjectSettings(database_url=migrated_database_url(folder), **changes)  # type: ignore[arg-type]


def _backups(settings: ProjectSettings, count: int) -> list[str]:
    return [create_backup(settings, BackupKind.MANUAL, VERSION).id for _ in range(count)]


def _checker(settings: ProjectSettings, **changes: float) -> BackupChecker:
    return BackupChecker(settings, clock=lambda: NOW, pause_seconds=0.0, **changes)


def _break(settings: ProjectSettings, backup_id: str) -> None:
    folder = backup_folder(settings)
    assert folder is not None
    (folder / f"{backup_id}.sqlite3").write_bytes(b"this is not a database" * 400)


def test_a_backup_that_was_never_checked_is_due_and_a_recent_check_is_not(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _backups(settings, 1)
    checker = _checker(settings)

    assert checker.run_once(NOW) == 1
    assert checker.run_once(NOW + timedelta(days=6)) == 0
    assert checker.run_once(NOW + timedelta(days=7)) == 1


def test_one_pass_checks_the_newest_due_backups_up_to_the_limit(tmp_path: Path) -> None:
    settings = _settings(tmp_path, backup_checks_per_run=2)
    identifiers = _backups(settings, 3)
    checker = _checker(settings)

    assert checker.run_once(NOW) == 2
    assert set(read_check_results(settings)) == set(sorted(identifiers, reverse=True)[:2])
    assert checker.run_once(NOW) == 1


def test_a_failed_check_is_reported_with_its_reason_and_a_passed_one_sets_the_last_success(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    good, bad = _backups(settings, 2)
    _break(settings, bad)
    checker = _checker(settings)

    checker.run_once(NOW)
    report = checker.report()

    assert report.enabled is True
    assert [item.backup_id for item in report.failed] == [bad]
    assert report.failed[0].reason == "integrity_failed"
    assert report.last_success_at == NOW
    assert report.newest_backup_at is not None
    assert good in read_check_results(settings)


def test_an_interval_setting_changes_when_a_backup_is_due(tmp_path: Path) -> None:
    settings = _settings(tmp_path, backup_check_interval_days=1)
    _backups(settings, 1)
    checker = _checker(settings)

    assert checker.run_once(NOW) == 1
    assert checker.run_once(NOW + timedelta(days=1)) == 1


def test_a_database_with_no_backup_has_an_empty_report(tmp_path: Path) -> None:
    report = report_of(_settings(tmp_path))

    assert report.newest_backup_at is None
    assert report.last_success_at is None
    assert report.failed == ()


def test_the_checks_do_not_run_when_the_settings_turn_them_off(tmp_path: Path) -> None:
    settings = _settings(tmp_path, backup_check_enabled=False)
    _backups(settings, 1)
    checker = BackupChecker(settings, start_delay_seconds=0.0, pause_seconds=0.0)

    checker.start()
    checker.stop()

    assert read_check_results(settings) == {}
    assert checker.report().enabled is False


def test_a_failure_inside_one_check_does_not_stop_the_other_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    settings = _settings(tmp_path)
    first, second = sorted(_backups(settings, 2), reverse=True)

    def flaky(settings: ProjectSettings, backup_id: str, *, now: datetime) -> object:
        if backup_id == first:
            raise RuntimeError("the check broke")
        return check_backup(settings, backup_id, now=now)

    monkeypatch.setattr(backup_checks, "check_backup", flaky)
    checker = _checker(settings)

    assert checker.run_once(NOW) == 1
    assert set(read_check_results(settings)) == {second}
    assert "stopped early" in caplog.text


def test_the_thread_runs_a_pass_after_its_start_delay_and_stops_on_request(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    (identifier,) = _backups(settings, 1)
    checker = BackupChecker(settings, start_delay_seconds=0.0, pause_seconds=0.0, look_again_seconds=3_600.0)

    checker.start()
    deadline = time.monotonic() + 10
    while identifier not in read_check_results(settings) and time.monotonic() < deadline:
        time.sleep(0.05)
    checker.stop()

    assert identifier in read_check_results(settings)
    assert all(thread.name != "backup-checker" for thread in threading.enumerate())


def test_a_second_start_is_refused(tmp_path: Path) -> None:
    checker = BackupChecker(_settings(tmp_path), start_delay_seconds=3_600.0)

    checker.start()
    try:
        with pytest.raises(RuntimeError):
            checker.start()
    finally:
        checker.stop()
