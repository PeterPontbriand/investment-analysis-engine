"""The database care operations: status, backups, upgrade, restore and removal of all data.

They work on the user's own database, whichever workspace is active, and need no running analysis. An upgrade makes a
verified backup first; a restore makes one of the data it replaces; removing all data cannot be undone and takes the
backups with it. The operations never name a file: a backup is an identifier and a time.
"""

import contextlib
import logging
from dataclasses import dataclass
from importlib.metadata import version
from typing import ClassVar, Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_user_database
from investment_analysis_engine.application.users import adopt_stored_identity
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.backups import (
    BackupKind,
    BackupRecord,
    create_backup,
    delete_backup,
    erase_all,
    list_backups,
    restore_backup,
)
from investment_analysis_engine.data.repositories.database_identity import read_database_facts
from investment_analysis_engine.data.repositories.personal_use_mark import personal_use_data_stored
from investment_analysis_engine.data.repositories.readiness import (
    DatabaseInspection,
    DatabaseState,
    ReadinessOutcome,
    inspect_database,
    upgrade_database,
)
from investment_analysis_engine.data.repositories.sec_identity import read_stored_identity
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import (
    WorkspaceKind,
    active_workspace,
    discard_working_copy,
    sample_files,
    set_active_workspace,
)
from investment_analysis_engine.workspace_documents.database_care import (
    BackupDocument,
    BackupListDocument,
    DatabaseStatusDocument,
    DatabaseUpgradeDocument,
)

logger = logging.getLogger(__name__)

ENGINE_DISTRIBUTION: Final = "investment-analysis-engine"
"""The name of the installed distribution whose version is recorded with a backup."""


class OperationInProgressError(ValueError):
    """The operation cannot run while a refresh is running."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.OPERATION_IN_PROGRESS


@dataclass(frozen=True)
class DatabaseCareStatus:
    """The state of the user's database and how many backups it has.

    Attributes:
        state: The state of the database, as ``ian db status`` reports it.
        current_revision: The revision of the schema the database holds; ``None`` when it holds none yet.
        expected_revision: The revision this version of the application needs.
        backups: How many backups of the database there are.
        personal_use_data_stored: Whether the database carries the personal-use mark.
        database_id: The identity of the database, which an outside record of a saved run names; ``None`` when there
            is no database file yet or it has not reached the revision that writes the identity.
        saved_runs: How many saved runs the database holds; ``None`` when there is no database file.
        size_bytes: How many bytes the database holds on disk; ``None`` when there is no database file.
    """

    state: DatabaseState
    current_revision: str | None
    expected_revision: str
    backups: int
    personal_use_data_stored: bool
    database_id: UUID | None
    saved_runs: int | None
    size_bytes: int | None

    @property
    def upgrade_needed(self) -> bool:
        """Whether the database comes from an older version and needs its one-time upgrade."""
        return self.state is DatabaseState.UPGRADE_REQUIRED


@dataclass(frozen=True)
class UpgradeResult:
    """What an upgrade did.

    Attributes:
        outcome: ``upgraded``, ``initialized`` (a new database was created) or ``ready`` (nothing to do).
        backup: The backup made first; ``None`` when there was nothing to back up.
        from_revision: The revision the database held before; ``None`` when it held none.
        to_revision: The revision it holds now.
    """

    outcome: ReadinessOutcome
    backup: BackupRecord | None
    from_revision: str | None
    to_revision: str


def engine_version() -> str:
    """Return the installed version of the engine, which a backup records."""
    return version(ENGINE_DISTRIBUTION)


def _inspect(context: ApplicationContext) -> DatabaseInspection:
    database = SQLiteDatabase(context.settings)
    try:
        return inspect_database(database)
    finally:
        database.close()


def database_status(context: ApplicationContext) -> DatabaseCareStatus:
    """Return the state of the user's database without creating or changing anything.

    Raises:
        DatabaseError: If the database cannot be read because of a storage problem.
    """
    inspection = _inspect(context)
    facts = read_database_facts(context.settings)
    return DatabaseCareStatus(
        state=inspection.state,
        current_revision=inspection.current_revision,
        expected_revision=inspection.expected_revision,
        backups=len(list_backups(context.settings)),
        personal_use_data_stored=personal_use_data_stored(context.settings),
        database_id=facts.database_id,
        saved_runs=facts.saved_runs,
        size_bytes=facts.size_bytes,
    )


def make_backup(context: ApplicationContext) -> BackupRecord:
    """Make a backup the user asked for; it is kept until the user deletes it.

    Raises:
        BackupFailedError: If there is no database yet, or the backup could not be made or verified.
    """
    return create_backup(context.settings, BackupKind.MANUAL, engine_version())


def backups(context: ApplicationContext) -> tuple[BackupRecord, ...]:
    """Return the backups of the user's database, newest first."""
    return list_backups(context.settings)


def remove_backup(context: ApplicationContext, backup_id: str) -> None:
    """Delete one backup.

    Raises:
        BackupNotFoundError: If no backup has that identifier.
    """
    delete_backup(context.settings, backup_id)


def _repair_workspace(context: ApplicationContext) -> None:
    """Make the user's own workspace active when a restored database records the sample but its copy is gone."""
    files = sample_files(context.settings)
    if files is None or files.working.is_file() or active_workspace(context.settings) is not WorkspaceKind.SAMPLE:
        return
    with open_user_database(context) as database:
        set_active_workspace(database, WorkspaceKind.USER)


def _adopt_stored_identity(context: ApplicationContext) -> None:
    """Copy the SEC identity an older database stores into the user who owns it, before the upgrade drops it.

    A user who already has a name or an email keeps them. The value is never logged.
    """
    stored = read_stored_identity(context.settings)
    if stored is None:
        return
    if adopt_stored_identity(context.settings.config_dir, stored):
        logger.info("The upgrade moved the stored SEC identity to the user who owns the database.")
    else:
        logger.info("The upgrade left the stored SEC identity out: the user already has one, or it has no email.")


def upgrade(context: ApplicationContext, *, backup_first: bool = True) -> UpgradeResult:
    """Bring the user's database up to date, after a verified backup of the data it holds.

    A database that is missing or new is created without a backup, as there is nothing to lose. If the backup fails
    the upgrade is not attempted and nothing changes. An SEC identity the older database stores is copied into the
    user who owns it first, when that user has no name and no email yet; when the copy cannot be written, the upgrade
    is not attempted.

    Args:
        context: What the operation needs.
        backup_first: ``False`` skips the backup; only the command line offers it, for scripts.

    Raises:
        BackupFailedError: If the backup could not be made or verified.
        DatabaseError: If the database cannot be upgraded; its schema migration is rolled back.
    """
    before = _inspect(context)
    backup: BackupRecord | None = None
    if before.state is DatabaseState.UPGRADE_REQUIRED and backup_first:
        backup = create_backup(context.settings, BackupKind.BEFORE_UPGRADE, engine_version())
    if before.state is DatabaseState.UPGRADE_REQUIRED:
        _adopt_stored_identity(context)
    database = SQLiteDatabase(context.settings)
    try:
        outcome, revision = upgrade_database(database)
    finally:
        database.close()
    if outcome is ReadinessOutcome.UPGRADED:
        _repair_workspace(context)
    return UpgradeResult(outcome=outcome, backup=backup, from_revision=before.current_revision, to_revision=revision)


def restore(context: ApplicationContext, backup_id: str) -> DatabaseCareStatus:
    """Replace the user's database with a backup of it and return the state afterwards.

    The data being replaced is backed up first. A backup made before an upgrade leaves the database needing that
    upgrade again, as the status says. The sample workspace's copy is discarded, so the user's own workspace is active.

    Raises:
        BackupNotFoundError: If no backup has that identifier.
        BackupIncompatibleError: If the backup is damaged or was made by a newer version.
        BackupFailedError: If the data being replaced could not be backed up.
        DatabaseError: If the database is in use by another process.
    """
    restore_backup(context.settings, backup_id, engine_version())
    discard_working_copy(context.settings)
    status = database_status(context)
    if status.state is DatabaseState.READY:
        with contextlib.suppress(OSError):
            _repair_workspace(context)
    return status


def erase(context: ApplicationContext, *, delete_backups: bool = False) -> DatabaseCareStatus:
    """Delete all the user's data and the sample workspace's files, and return the state afterwards.

    This cannot be undone. The backups are kept unless ``delete_backups`` is true, so the data can be restored from
    one afterwards. The settings folder is left as it is.

    Args:
        context: The application context whose database is erased.
        delete_backups: Whether to delete every backup too.

    Raises:
        DatabaseError: If a file cannot be deleted because another process uses it.
    """
    erase_all(context.settings, delete_backups=delete_backups)
    return database_status(context)


def build_backup_document(record: BackupRecord) -> BackupDocument:
    """Build the document of one backup; it names no path."""
    return BackupDocument(
        id=record.id,
        created_at=record.created_at,
        kind=record.kind.value,
        engine_version=record.engine_version,
        revision=record.revision,
        size_bytes=record.size_bytes,
    )


def build_backup_list_document(records: tuple[BackupRecord, ...]) -> BackupListDocument:
    """Build the document that lists backups in the order given."""
    return BackupListDocument(backups=[build_backup_document(record) for record in records])


def build_database_status_document(status: DatabaseCareStatus) -> DatabaseStatusDocument:
    """Build the document of the database's state."""
    return DatabaseStatusDocument(
        state=status.state.value,
        current_revision=status.current_revision,
        expected_revision=status.expected_revision,
        upgrade_needed=status.upgrade_needed,
        backups=status.backups,
        personal_use_data_stored=status.personal_use_data_stored,
        database_id=status.database_id,
        saved_runs=status.saved_runs,
        size_bytes=status.size_bytes,
    )


def build_upgrade_document(result: UpgradeResult) -> DatabaseUpgradeDocument:
    """Build the document of what an upgrade did."""
    return DatabaseUpgradeDocument(
        outcome=result.outcome.value,
        backup=None if result.backup is None else build_backup_document(result.backup),
        from_revision=result.from_revision,
        to_revision=result.to_revision,
    )


__all__ = [
    "DatabaseCareStatus",
    "OperationInProgressError",
    "UpgradeResult",
    "backups",
    "build_backup_document",
    "build_backup_list_document",
    "build_database_status_document",
    "build_upgrade_document",
    "database_status",
    "engine_version",
    "erase",
    "make_backup",
    "remove_backup",
    "restore",
    "upgrade",
]
