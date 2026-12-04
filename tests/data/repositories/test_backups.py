"""The backups of the user's database: making, listing, deleting, restoring and erasing, on real files."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import backups
from investment_analysis_engine.data.repositories.backups import (
    KEEP_AUTOMATIC,
    BackupFailedError,
    BackupIncompatibleError,
    BackupKind,
    BackupNotFoundError,
    create_backup,
    delete_backup,
    erase_all,
    list_backups,
    restore_backup,
)
from investment_analysis_engine.data.repositories.readiness import DatabaseState, inspect_database
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from tests._migrated_database import migrated_database_url
from tests._older_database import OLDER_REVISION, RETAINED_KEY, older_database_settings

VERSION = "9.9.9"


def _settings(folder: Path) -> ProjectSettings:
    return ProjectSettings(database_url=migrated_database_url(folder))


def _database_path(settings: ProjectSettings) -> Path:
    return Path(settings.database_url.removeprefix("sqlite:///"))


def _write_marker(settings: ProjectSettings, value: int) -> None:
    with closing(sqlite3.connect(_database_path(settings))) as connection:
        connection.execute("INSERT OR REPLACE INTO schema_metadata VALUES ('marker', ?)", (value,))
        connection.commit()


def _marker(settings: ProjectSettings) -> int | None:
    with closing(sqlite3.connect(_database_path(settings))) as connection:
        row = connection.execute("SELECT metadata_value FROM schema_metadata WHERE metadata_key = 'marker'").fetchone()
    return None if row is None else int(row[0])


def test_a_backup_holds_the_data_and_is_named_by_an_id_and_a_time(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _write_marker(settings, 1)

    record = create_backup(settings, BackupKind.MANUAL, VERSION)

    assert record.id.startswith("bk-")
    assert record.kind is BackupKind.MANUAL
    assert (record.engine_version, record.revision is not None, record.size_bytes > 0) == (VERSION, True, True)
    assert list_backups(settings) == (record,)
    _write_marker(settings, 2)
    restore_backup(settings, record.id, VERSION)
    assert _marker(settings) == 1


def test_backups_list_newest_first_and_two_in_one_second_get_distinct_ids(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    first = create_backup(settings, BackupKind.MANUAL, VERSION)
    second = create_backup(settings, BackupKind.MANUAL, VERSION)

    assert first.id != second.id
    assert [item.id for item in list_backups(settings)] == sorted([first.id, second.id], reverse=True)


def test_a_backup_of_a_missing_database_is_refused(tmp_path: Path) -> None:
    settings = ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'none.sqlite3').as_posix()}")

    with pytest.raises(BackupFailedError):
        create_backup(settings, BackupKind.MANUAL, VERSION)
    assert list_backups(settings) == ()


def test_a_backup_of_a_file_that_is_not_a_database_is_refused_and_keeps_nothing(tmp_path: Path) -> None:
    path = tmp_path / "junk.sqlite3"
    path.write_text("not a database" * 20, encoding="utf-8")
    settings = ProjectSettings(database_url=f"sqlite:///{path.as_posix()}")

    with pytest.raises(BackupFailedError):
        create_backup(settings, BackupKind.MANUAL, VERSION)
    assert list_backups(settings) == ()
    assert [item.name for item in (tmp_path / "backups" / "junk").iterdir()] == []


def test_only_the_newest_automatic_backups_are_kept_and_manual_ones_stay(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    manual = create_backup(settings, BackupKind.MANUAL, VERSION)

    for _ in range(KEEP_AUTOMATIC + 2):
        create_backup(settings, BackupKind.BEFORE_UPGRADE, VERSION)

    kept = list_backups(settings)
    assert len([item for item in kept if item.kind is BackupKind.BEFORE_UPGRADE]) == KEEP_AUTOMATIC
    assert manual in kept


def test_deleting_a_backup_removes_it_and_an_unknown_or_unsafe_id_is_not_found(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)

    delete_backup(settings, record.id)

    assert list_backups(settings) == ()
    for bad in (record.id, "bk-20200101T000000Z", "../../etc/passwd", "", "bk-1"):
        with pytest.raises(BackupNotFoundError):
            delete_backup(settings, bad)
        with pytest.raises(BackupNotFoundError):
            restore_backup(settings, bad, VERSION)


def test_restoring_makes_a_backup_of_the_data_it_replaces(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _write_marker(settings, 1)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    _write_marker(settings, 2)

    restore_backup(settings, record.id, VERSION)

    assert _marker(settings) == 1
    safety = [item for item in list_backups(settings) if item.kind is BackupKind.BEFORE_RESTORE]
    assert len(safety) == 1
    restore_backup(settings, safety[0].id, VERSION)
    assert _marker(settings) == 2


def test_restoring_over_a_missing_database_recreates_it(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _write_marker(settings, 7)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    _database_path(settings).unlink()

    restore_backup(settings, record.id, VERSION)

    assert _marker(settings) == 7
    assert [item.kind for item in list_backups(settings)] == [BackupKind.MANUAL]


def test_restoring_an_older_backup_leaves_the_database_needing_its_upgrade(tmp_path: Path) -> None:
    settings = older_database_settings(tmp_path)
    record = create_backup(settings, BackupKind.BEFORE_UPGRADE, VERSION)
    assert record.revision == OLDER_REVISION

    restore_backup(settings, record.id, VERSION)

    database = SQLiteDatabase(settings)
    try:
        inspection = inspect_database(database)
    finally:
        database.close()
    assert inspection.state is DatabaseState.UPGRADE_REQUIRED
    with closing(sqlite3.connect(_database_path(settings))) as connection:
        row = connection.execute("SELECT metadata_value FROM schema_metadata WHERE metadata_key = ?", (RETAINED_KEY,))
        assert row.fetchone() == (42,)


def test_a_backup_made_by_a_newer_version_or_damaged_is_refused_and_nothing_changes(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _write_marker(settings, 5)
    newer = create_backup(settings, BackupKind.MANUAL, VERSION)
    damaged = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = tmp_path / "backups" / "migrated"
    with closing(sqlite3.connect(folder / f"{newer.id}.sqlite3")) as connection:
        connection.execute("UPDATE alembic_version SET version_num = 'from_a_newer_version'")
        connection.commit()
    (folder / f"{damaged.id}.sqlite3").write_bytes(b"garbage" * 100)

    for item in (newer, damaged):
        with pytest.raises(BackupIncompatibleError):
            restore_backup(settings, item.id, VERSION)

    assert _marker(settings) == 5
    assert not [item for item in list_backups(settings) if item.kind is BackupKind.BEFORE_RESTORE]
    assert not list((tmp_path).glob("*restore*"))


def test_erasing_with_delete_backups_deletes_the_database_the_sample_files_and_every_backup(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    create_backup(settings, BackupKind.MANUAL, VERSION)
    working = tmp_path / "migrated.sample-working.sqlite3"
    working.write_bytes(b"sample")
    settings_folder_file = tmp_path / "settings" / ".env"
    settings_folder_file.parent.mkdir()
    settings_folder_file.write_text("A=1", encoding="utf-8")

    erase_all(settings, delete_backups=True)

    assert not _database_path(settings).exists()
    assert not working.exists()
    assert not (tmp_path / "backups").exists()
    assert list_backups(settings) == ()
    assert settings_folder_file.read_text(encoding="utf-8") == "A=1"
    erase_all(settings, delete_backups=True)  # nothing left is not an error


def test_erasing_keeps_the_backups_by_default_and_a_kept_backup_restores_the_data(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _write_marker(settings, 7)
    kept = create_backup(settings, BackupKind.MANUAL, VERSION)
    automatic = create_backup(settings, BackupKind.BEFORE_UPGRADE, VERSION)
    working = tmp_path / "migrated.sample-working.sqlite3"
    working.write_bytes(b"sample")

    erase_all(settings)

    assert not _database_path(settings).exists()
    assert not working.exists()
    assert {item.id for item in list_backups(settings)} == {kept.id, automatic.id}
    restore_backup(settings, kept.id, VERSION)
    assert _marker(settings) == 7
    erase_all(settings, delete_backups=True)
    assert list_backups(settings) == ()


def test_a_backup_of_private_memory_is_refused() -> None:
    with pytest.raises(BackupFailedError):
        create_backup(ProjectSettings(database_url="sqlite:///:memory:"), BackupKind.MANUAL, VERSION)
    assert backups.BACKUPS_FOLDER == "backups"
