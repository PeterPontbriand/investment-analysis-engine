"""The Engine host's automatic backups and the copies another computer makes of them."""

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application.backup_checks import BackupChecker, report_of
from investment_analysis_engine.application.backup_copies import (
    HOST_SOURCE,
    BackupCopyError,
    make_host_backup,
    pull_backups,
    wanted_keys,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import BackupKind, create_backup, list_backups
from investment_analysis_engine.data.repositories.workspaces import database_file
from tests._migrated_database import migrated_database_url

VERSION = "9.9.9"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


@dataclass
class _Host:
    """An Engine host read straight from its folders, in place of the connection to it."""

    settings: ProjectSettings
    answers: bool = True

    def offered(self) -> tuple[str, Sequence[fetched.HeldBackup]]:
        if not self.answers:
            raise BackupCopyError("The Engine host did not answer.")
        return "pi", fetched.offered_backups(self.settings)

    def state(self) -> str:
        return json.dumps({"engine_name": "pi"}, ensure_ascii=False)

    def download(self, backup_id: str, target: Path, size: int) -> None:
        data = fetched.offered_file(self.settings, backup_id, None).read_bytes()
        if len(data) > size:
            raise BackupCopyError("The download is larger than the backup the host listed.")
        target.write_bytes(data)


def _settings(tmp_path: Path, name: str) -> ProjectSettings:
    return ProjectSettings(
        config_dir=tmp_path / name,
        data_dir=tmp_path / f"{name}-data",
        database_url=migrated_database_url(tmp_path / f"{name}-db"),
    )


@pytest.fixture
def host(tmp_path: Path) -> _Host:
    return _Host(_settings(tmp_path, "host"))


@pytest.fixture
def other(tmp_path: Path) -> ProjectSettings:
    return _settings(tmp_path, "other")


def _touch_database(settings: ProjectSettings) -> None:
    path = database_file(settings)
    assert path is not None
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS touched (value INTEGER)")
        connection.execute("INSERT INTO touched VALUES (1)")
    connection.close()


def _copied(settings: ProjectSettings) -> set[str]:
    return {item.record.id for item in fetched.fetched_backups(settings, HOST_SOURCE)}


def test_a_host_with_paired_computers_backs_up_changed_data_once(host: _Host) -> None:
    _touch_database(host.settings)

    assert make_host_backup(host.settings, has_paired_computers=False) is None
    assert make_host_backup(host.settings, has_paired_computers=True) is not None
    assert [item.kind for item in list_backups(host.settings)] == [BackupKind.AUTOMATIC]
    assert make_host_backup(host.settings, has_paired_computers=True) is None


def test_the_hosts_backup_is_copied_checked_and_its_state_kept(host: _Host, other: ProjectSettings) -> None:
    made = create_backup(host.settings, BackupKind.MANUAL, VERSION).id

    report = pull_backups(other, host)

    assert (report.source, report.copied, report.failed) == ("pi", [made], [])
    assert _copied(other) == {made}
    assert list_backups(other) == ()
    assert fetched.source_name(other, HOST_SOURCE) == "pi"
    assert report_of(other).last_success_at is not None
    assert pull_backups(other, host).copied == []


def test_a_copy_that_fails_its_check_is_deleted_and_reported_with_the_source(
    host: _Host, other: ProjectSettings
) -> None:
    made = create_backup(host.settings, BackupKind.MANUAL, VERSION).id
    fetched.offered_file(host.settings, made, None).write_bytes(b"this is not a database" * 400)

    report = pull_backups(other, host)

    assert report.failed == [made]
    assert _copied(other) == set()
    assert [(item.backup_id, item.source) for item in report_of(other).failed] == [(made, "pi")]


def test_the_checker_checks_copied_backups_that_are_due(host: _Host, other: ProjectSettings) -> None:
    create_backup(host.settings, BackupKind.MANUAL, VERSION)
    pull_backups(other, host)
    checker = BackupChecker(other, clock=lambda: NOW + timedelta(days=30), pause_seconds=0.0)

    assert checker.run_once(NOW + timedelta(days=30)) == 1


def test_a_host_that_does_not_answer_leaves_the_copies(host: _Host, other: ProjectSettings) -> None:
    create_backup(host.settings, BackupKind.MANUAL, VERSION)
    pull_backups(other, host)
    held = _copied(other)
    host.answers = False

    with pytest.raises(BackupCopyError, match="did not answer"):
        pull_backups(other, host)

    assert _copied(other) == held


def test_the_newest_of_each_day_and_week_is_kept_up_to_the_limit() -> None:
    moments = [(f"day{index}", NOW - timedelta(days=index)) for index in range(40)]
    moments.append(("earlier-today", NOW - timedelta(hours=1)))

    kept = wanted_keys(moments, 11)

    assert "day0" in kept
    assert "earlier-today" not in kept
    assert {f"day{index}" for index in range(7)} <= kept
    assert len(kept) <= 11
    assert len(wanted_keys(moments, 2)) == 2
