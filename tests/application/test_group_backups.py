"""The Engine host's automatic backups and the copies a joined Engine makes of them, over a real TLS connection."""

import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application.backup_checks import BackupChecker, report_of
from investment_analysis_engine.application.group import (
    open_pairing,
    read_group,
    remove_member,
)
from investment_analysis_engine.application.group_backups import (
    HOST_SOURCE,
    GroupSync,
    GroupSyncError,
    sync_once,
    wanted_keys,
)
from investment_analysis_engine.application.group_join import join_group
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import BackupKind, create_backup, list_backups
from investment_analysis_engine.data.repositories.workspaces import database_file
from tests._migrated_database import migrated_database_url
from tests.application._lan_server import running_lan

VERSION = "9.9.9"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


@dataclass(frozen=True)
class _Pair:
    host: ProjectSettings
    joined: ProjectSettings


@pytest.fixture
def pair(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> Iterator[_Pair]:
    host = isolated_cli_settings.model_copy(update={"database_url": migrated_database_url(tmp_path / "host-db")})
    joined = ProjectSettings(
        config_dir=tmp_path / "joiner",
        data_dir=tmp_path / "joiner-data",
        database_url=migrated_database_url(tmp_path / "joiner-db"),
    )
    with running_lan(host, name="pi") as running:
        join_group(
            joined.config_dir,
            address=running.address,
            code=open_pairing(running.folder).code,
            port=running.port,
            name="laptop",
        )
        yield _Pair(host, joined)


def _touch_database(settings: ProjectSettings) -> None:
    path = database_file(settings)
    assert path is not None
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS touched (value INTEGER)")
        connection.execute("INSERT INTO touched VALUES (1)")
    connection.close()


def _copied(settings: ProjectSettings) -> set[str]:
    return {item.record.id for item in fetched.fetched_backups(settings, HOST_SOURCE)}


def test_a_host_with_a_paired_computer_backs_up_changed_data_once(pair: _Pair) -> None:
    first = sync_once(pair.host)

    assert first.made is not None
    assert [item.kind for item in list_backups(pair.host)] == [BackupKind.AUTOMATIC]
    assert sync_once(pair.host).made is None


def test_a_joined_engine_copies_the_hosts_backup_checks_it_and_keeps_the_state(pair: _Pair) -> None:
    made = sync_once(pair.host).made

    report = sync_once(pair.joined)

    assert report.source == "pi"
    assert report.copied == [made]
    assert report.failed == []
    assert _copied(pair.joined) == {made}
    assert list_backups(pair.joined) == ()
    folder = fetched.fetched_folder(pair.joined, HOST_SOURCE)
    assert folder is not None
    state = (folder / fetched.STATE_FILE).read_text(encoding="utf-8")
    assert '"laptop"' in state
    assert "ianp_" not in state
    assert report_of(pair.joined).last_success_at is not None
    assert sync_once(pair.joined).copied == []


def test_a_copy_that_fails_its_check_is_deleted_and_reported_with_the_source(pair: _Pair) -> None:
    made = create_backup(pair.host, BackupKind.MANUAL, VERSION).id
    database = database_file(pair.host)
    assert database is not None
    stored = database.parent / "backups" / database.stem / f"{made}.sqlite3"
    stored.write_bytes(b"this is not a database" * 400)

    report = sync_once(pair.joined)

    assert report.failed == [made]
    assert _copied(pair.joined) == set()
    failed = report_of(pair.joined).failed
    assert [(item.backup_id, item.source) for item in failed] == [(made, "pi")]


def test_the_checker_checks_copied_backups_that_are_due(pair: _Pair) -> None:
    create_backup(pair.host, BackupKind.MANUAL, VERSION)
    sync_once(pair.joined)
    checker = BackupChecker(pair.joined, clock=lambda: NOW + timedelta(days=30), pause_seconds=0.0)

    assert checker.run_once(NOW + timedelta(days=30)) == 1


def test_a_removed_computer_copies_nothing_more_and_keeps_what_it_has(pair: _Pair) -> None:
    create_backup(pair.host, BackupKind.MANUAL, VERSION)
    sync_once(pair.joined)
    held = _copied(pair.joined)
    state = read_group(pair.host.config_dir)
    assert state is not None
    remove_member(pair.host.config_dir, state.members[0].member_id)

    with pytest.raises(GroupSyncError, match="refused"):
        sync_once(pair.joined)

    assert _copied(pair.joined) == held


def test_an_engine_with_no_group_or_with_the_pull_off_does_nothing(pair: _Pair, tmp_path: Path) -> None:
    create_backup(pair.host, BackupKind.MANUAL, VERSION)
    alone = ProjectSettings(config_dir=tmp_path / "alone", database_url=migrated_database_url(tmp_path / "alone-db"))

    assert sync_once(alone).copied == []
    assert sync_once(pair.joined.model_copy(update={"backup_pull_enabled": False})).copied == []
    assert sync_once(pair.host.model_copy(update={"host_backup_enabled": False})).made is None


def test_the_newest_of_each_day_and_week_is_kept_up_to_the_limit() -> None:
    moments = [(f"day{index}", NOW - timedelta(days=index)) for index in range(40)]
    moments.append(("earlier-today", NOW - timedelta(hours=1)))

    kept = wanted_keys(moments, 11)

    assert "day0" in kept
    assert "earlier-today" not in kept
    assert {f"day{index}" for index in range(7)} <= kept
    assert len(kept) <= 11
    assert len(wanted_keys(moments, 2)) == 2


def test_the_background_job_runs_a_pass_and_stops(pair: _Pair) -> None:
    job = GroupSync(pair.host, start_delay_seconds=0.0)
    job.start()
    try:
        for _ in range(500):
            if list_backups(pair.host):
                break
            job._stopping.wait(0.01)
    finally:
        job.stop()

    assert list_backups(pair.host)
