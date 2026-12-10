"""The database care operations: status, backups, the upgrade with its backup, restore and erase."""

from pathlib import Path

import pytest
from sqlalchemy import text

from investment_analysis_engine.application import database_care
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.users import set_name_and_email
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import migrations
from investment_analysis_engine.data.repositories.backups import BackupFailedError, BackupKind, BackupNotFoundError
from investment_analysis_engine.data.repositories.readiness import DatabaseState, ReadinessOutcome
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from tests._migrated_database import migrated_database_url
from tests._older_database import OLDER_REVISION, older_database_settings


def test_the_status_of_a_ready_database_counts_its_backups(tmp_path: Path) -> None:
    context = ApplicationContext(settings=ProjectSettings(database_url=migrated_database_url(tmp_path)))

    before = database_care.database_status(context)
    database_care.make_backup(context)
    after = database_care.database_status(context)

    assert (before.state, before.upgrade_needed, before.backups) == (DatabaseState.READY, False, 0)
    assert after.backups == 1


def test_the_status_of_a_missing_database_says_so_and_creates_nothing(tmp_path: Path) -> None:
    settings = ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'none.sqlite3').as_posix()}")

    status = database_care.database_status(ApplicationContext(settings=settings))

    assert (status.state, status.current_revision) == (DatabaseState.MISSING, None)
    assert not (tmp_path / "none.sqlite3").exists()


def test_an_upgrade_backs_up_first_and_reports_both_revisions(tmp_path: Path) -> None:
    context = ApplicationContext(settings=older_database_settings(tmp_path))
    assert database_care.database_status(context).upgrade_needed

    result = database_care.upgrade(context)

    assert result.outcome is ReadinessOutcome.UPGRADED
    assert (result.from_revision, result.to_revision == result.to_revision) == (OLDER_REVISION, True)
    assert result.backup is not None
    assert (result.backup.kind, result.backup.revision) == (BackupKind.BEFORE_UPGRADE, OLDER_REVISION)
    status = database_care.database_status(context)
    assert (status.state, status.backups) == (DatabaseState.READY, 1)


def test_restoring_the_backup_made_before_an_upgrade_brings_the_old_data_back_to_be_upgraded_again(
    tmp_path: Path,
) -> None:
    context = ApplicationContext(settings=older_database_settings(tmp_path))
    result = database_care.upgrade(context)
    assert result.backup is not None

    restored = database_care.restore(context, result.backup.id)

    assert (restored.state, restored.current_revision) == (DatabaseState.UPGRADE_REQUIRED, OLDER_REVISION)
    assert database_care.upgrade(context).outcome is ReadinessOutcome.UPGRADED


def test_an_upgrade_of_a_new_or_current_database_makes_no_backup(tmp_path: Path) -> None:
    fresh = ApplicationContext(
        settings=ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'new.sqlite3').as_posix()}")
    )
    first = database_care.upgrade(fresh)
    second = database_care.upgrade(fresh)

    assert (first.outcome, first.backup, first.from_revision) == (ReadinessOutcome.INITIALIZED, None, None)
    assert (second.outcome, second.backup) == (ReadinessOutcome.READY, None)


def test_a_failed_backup_stops_the_upgrade_and_changes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    context = ApplicationContext(settings=older_database_settings(tmp_path))

    def refuse(*_arguments: object) -> None:
        raise BackupFailedError("no space")

    monkeypatch.setattr(database_care, "create_backup", refuse)

    with pytest.raises(BackupFailedError):
        database_care.upgrade(context)
    assert database_care.database_status(context).state is DatabaseState.UPGRADE_REQUIRED


def test_the_upgrade_can_skip_its_backup_when_asked_to(tmp_path: Path) -> None:
    context = ApplicationContext(settings=older_database_settings(tmp_path))

    result = database_care.upgrade(context, backup_first=False)

    assert (result.outcome, result.backup) == (ReadinessOutcome.UPGRADED, None)
    assert database_care.backups(context) == ()


def test_erasing_with_delete_backups_leaves_a_missing_database_and_no_backups(tmp_path: Path) -> None:
    context = ApplicationContext(settings=ProjectSettings(database_url=migrated_database_url(tmp_path)))
    record = database_care.make_backup(context)
    database_care.remove_backup(context, record.id)
    with pytest.raises(BackupNotFoundError):
        database_care.remove_backup(context, record.id)
    database_care.make_backup(context)

    status = database_care.erase(context, delete_backups=True)

    assert (status.state, status.backups) == (DatabaseState.MISSING, 0)


def test_erasing_keeps_the_backups_unless_told_otherwise_and_a_kept_backup_restores(tmp_path: Path) -> None:
    context = ApplicationContext(settings=ProjectSettings(database_url=migrated_database_url(tmp_path)))
    record = database_care.make_backup(context)

    status = database_care.erase(context)
    restored = database_care.restore(context, record.id)

    assert (status.state, status.backups) == (DatabaseState.MISSING, 1)
    assert (restored.state, restored.backups) == (DatabaseState.READY, 1)


def test_the_documents_name_no_path(tmp_path: Path) -> None:
    context = ApplicationContext(settings=ProjectSettings(database_url=migrated_database_url(tmp_path)))
    record = database_care.make_backup(context)

    text = database_care.build_backup_list_document((record,)).model_dump_json()
    status_text = database_care.build_database_status_document(database_care.database_status(context)).model_dump_json()

    assert str(tmp_path) not in text + status_text
    assert record.id in text


def _database_with_identity(folder: Path, identity: str) -> ProjectSettings:
    """Return settings naming a database at the revision before users, which stores ``identity``."""
    settings = ProjectSettings(
        database_url=f"sqlite:///{(folder / 'identity.sqlite3').as_posix()}", config_dir=folder / "config"
    )
    database = SQLiteDatabase(settings)
    try:
        with database.transaction() as connection:
            migrations.upgrade_database_revision(connection, migrations.migration_resources(), "0013_refresh_records")
            connection.execute(
                text("INSERT INTO sec_identity VALUES (1, :identity, '2026-12-01T12:00:00.000000Z')"),
                {"identity": identity},
            )
    finally:
        database.close()
    return settings


def test_an_upgrade_moves_the_stored_identity_to_the_user_and_the_backup_keeps_it(tmp_path: Path) -> None:
    settings = _database_with_identity(tmp_path, "Jane Q. Doe jane@example.com")
    context = ApplicationContext(settings=settings)

    result = database_care.upgrade(context)

    user = load_store(settings.config_dir).administrator()
    assert (user.name, user.email) == ("Jane Q. Doe", "jane@example.com")
    assert result.backup is not None
    assert result.backup.revision == "0013_refresh_records"
    assert database_care.database_status(context).personal_use_data_stored is False


@pytest.mark.parametrize("identity", ["Jane Doe", "jane@example.com"], ids=["no email", "no name"])
def test_an_identity_that_does_not_split_is_left_out(tmp_path: Path, identity: str) -> None:
    settings = _database_with_identity(tmp_path, identity)

    database_care.upgrade(ApplicationContext(settings=settings))

    user = load_store(settings.config_dir).administrator()
    assert (user.name, user.email) == (None, None)


def test_a_user_with_a_name_keeps_it_when_an_older_database_is_upgraded(tmp_path: Path) -> None:
    settings = _database_with_identity(tmp_path, "Jane Doe jane@example.com")
    folder = settings.config_dir
    set_name_and_email(folder, load_store(folder).administrator().user_id, "John Roe", "john@example.com")

    database_care.upgrade(ApplicationContext(settings=settings))

    user = load_store(folder).administrator()
    assert (user.name, user.email) == ("John Roe", "john@example.com")
