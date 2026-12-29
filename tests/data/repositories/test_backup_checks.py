"""The checks of the user's backups and the results kept for them, on real files."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.backup_checks import (
    RESULTS_FILE,
    BackupCheckReason,
    check_backup,
    read_check_results,
)
from investment_analysis_engine.data.repositories.backups import (
    BackupKind,
    backup_folder,
    create_backup,
    delete_backup,
    list_backups,
)
from tests._migrated_database import migrated_database_url
from tests._older_database import older_database_settings

VERSION = "9.9.9"
MOMENT = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def _settings(folder: Path) -> ProjectSettings:
    return ProjectSettings(database_url=migrated_database_url(folder))


def _listing(folder: Path) -> dict[str, str]:
    return {item.name: hashlib.sha256(item.read_bytes()).hexdigest() for item in sorted(folder.iterdir())}


def test_a_sound_backup_passes_and_the_result_is_kept(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)

    result = check_backup(settings, record.id, now=MOMENT)

    assert result.passed
    assert result.reason is None
    assert read_check_results(settings) == {record.id: result}


def test_a_check_changes_no_file_of_the_backups_folder_and_leaves_no_copy_beside_the_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    before = _listing(folder)
    files_before = sorted(path.name for path in tmp_path.iterdir())

    check_backup(settings, record.id, now=MOMENT)

    after = _listing(folder)
    assert {name: digest for name, digest in after.items() if name != RESULTS_FILE} == before
    assert sorted(path.name for path in tmp_path.iterdir()) == files_before


def test_a_backup_made_before_an_upgrade_passes(tmp_path: Path) -> None:
    settings = older_database_settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)

    assert check_backup(settings, record.id, now=MOMENT).passed


def test_a_backup_with_damaged_contents_fails_the_integrity_check(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    target = folder / f"{record.id}.sqlite3"
    content = bytearray(target.read_bytes())
    content[100:4_196] = b"\xff" * 4_096
    target.write_bytes(bytes(content))

    result = check_backup(settings, record.id, now=MOMENT)

    assert not result.passed
    assert result.reason in (BackupCheckReason.INTEGRITY_FAILED, BackupCheckReason.SCHEMA_INCOMPATIBLE)


def test_a_backup_that_is_not_a_database_fails_and_the_failure_is_kept(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    (folder / f"{record.id}.sqlite3").write_bytes(b"this is not a database" * 400)

    result = check_backup(settings, record.id, now=MOMENT)

    assert result.reason is BackupCheckReason.INTEGRITY_FAILED
    assert read_check_results(settings)[record.id].reason is BackupCheckReason.INTEGRITY_FAILED


def test_a_backup_whose_file_is_gone_is_unreadable(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    (folder / f"{record.id}.sqlite3").unlink()

    result = check_backup(settings, record.id, now=MOMENT)

    assert result.reason is BackupCheckReason.UNREADABLE
    assert list_backups(settings) == ()


def test_an_identifier_that_names_no_backup_is_unreadable_and_keeps_no_result(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    result = check_backup(settings, "bk-20260101T000000Z", now=MOMENT)

    assert result.reason is BackupCheckReason.UNREADABLE
    assert read_check_results(settings) == {}


def test_a_memory_database_has_no_backups_to_check() -> None:
    settings = ProjectSettings(database_url="sqlite:///:memory:")

    assert read_check_results(settings) == {}
    assert check_backup(settings, "bk-20260101T000000Z", now=MOMENT).reason is BackupCheckReason.UNREADABLE


def test_the_results_file_does_not_appear_in_the_list_of_backups(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)

    check_backup(settings, record.id, now=MOMENT)

    assert [item.id for item in list_backups(settings)] == [record.id]


def test_the_result_of_a_deleted_backup_is_no_longer_read(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    kept = create_backup(settings, BackupKind.MANUAL, VERSION)
    gone = create_backup(settings, BackupKind.MANUAL, VERSION)
    check_backup(settings, kept.id, now=MOMENT)
    check_backup(settings, gone.id, now=MOMENT)

    delete_backup(settings, gone.id)

    assert set(read_check_results(settings)) == {kept.id}


def test_a_damaged_results_file_counts_as_no_results_and_is_replaced_at_the_next_check(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    (folder / RESULTS_FILE).write_text("{ not json", encoding="utf-8")
    assert read_check_results(settings) == {}

    check_backup(settings, record.id, now=MOMENT)

    assert json.loads((folder / RESULTS_FILE).read_text(encoding="utf-8"))[record.id]["reason"] is None


def test_an_entry_with_a_wrong_shape_is_ignored(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    record = create_backup(settings, BackupKind.MANUAL, VERSION)
    folder = backup_folder(settings)
    assert folder is not None
    (folder / RESULTS_FILE).write_text(
        json.dumps({record.id: {"checked_at": "yesterday", "reason": None}, "bk-x": 1}, ensure_ascii=False),
        encoding="utf-8",
    )

    assert read_check_results(settings) == {}
