"""Hidden technical commands for inspecting and migrating configured storage."""

import json
from typing import Annotated, Literal

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database_care import (
    backups,
    build_backup_document,
    build_backup_list_document,
    build_database_status_document,
    erase,
    make_backup,
    remove_backup,
    restore,
)
from investment_analysis_engine.application.database_care import (
    upgrade as upgrade_with_backup,
)
from investment_analysis_engine.cli_database_target import file_backed_settings
from investment_analysis_engine.cli_sample_workspace import confirm_action
from investment_analysis_engine.cli_support import (
    database_message,
    document_json,
    parameter_failures,
    report_failure,
    workspace_failures,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError
from investment_analysis_engine.data.repositories.backups import BackupFailedError, BackupRecord
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.readiness import (
    DatabaseState,
    inspect_database,
)
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.reporting.documents.database import DatabaseMaintenanceReport
from investment_analysis_engine.reporting.failure_envelope import failure_envelope

app = typer.Typer(help="Inspect or explicitly migrate application storage.", add_completion=False)


def _selected_settings(database_url: str | None, *, json_output: bool) -> ProjectSettings:
    """Return the settings of the selected target, which must be a validated file-backed SQLite database.

    A supplied ``--database-url`` the settings reject, or one that selects private memory, is an
    ``invalid_parameter`` failure. A private-memory target that came from the settings is a
    ``configuration_error``: no parameter is at fault.
    """
    with parameter_failures(json_output=json_output):
        try:
            return file_backed_settings(database_url)
        except AnalysisConfigurationError as exc:
            report_failure(
                failure_envelope(FailureReasonCode.CONFIGURATION_ERROR, str(exc)),
                json_output=json_output,
            )


def _open_database(database_url: str | None, *, json_output: bool) -> SQLiteDatabase:
    """Open the selected target (see :func:`_selected_settings`)."""
    return SQLiteDatabase(_selected_settings(database_url, json_output=json_output))


def _run(*, upgrade: bool, database_url: str | None, json_output: bool, backup_first: bool = True) -> None:
    selected = _selected_settings(database_url, json_output=json_output)
    database = SQLiteDatabase(selected)
    report: DatabaseMaintenanceReport
    code = 0
    backup: BackupRecord | None = None
    try:
        path = database.database_path
        assert path is not None  # _open_database refuses private memory
        command: Literal["db upgrade", "db status"] = "db upgrade" if upgrade else "db status"
        try:
            if upgrade:
                result = upgrade_with_backup(ApplicationContext(settings=selected), backup_first=backup_first)
                backup = result.backup
                report = DatabaseMaintenanceReport(
                    command=command,
                    status="success",
                    database_path=str(path),
                    state=result.outcome.value,
                    current_revision=result.to_revision,
                    expected_revision=result.to_revision,
                    reason_code=None,
                    reason="Database is ready.",
                )
            else:
                inspection = inspect_database(database)
                state = inspection.state
                reason = {
                    DatabaseState.UPGRADE_REQUIRED: DatabaseReason.UPGRADE_REQUIRED,
                    DatabaseState.INCOMPATIBLE: DatabaseReason.INCOMPATIBLE_SCHEMA,
                }.get(state)
                reason_text = (
                    database_message(DatabaseError(reason, path, inspection.expected_revision))
                    if reason is not None
                    else "Database is ready."
                    if state is DatabaseState.READY
                    else (
                        "Database is not initialized yet. The first command that needs it creates it; "
                        "to create it now, run ian db upgrade with this same target."
                    )
                )
                report = DatabaseMaintenanceReport(
                    command=command,
                    status="success",
                    database_path=str(path),
                    state=state.value,
                    current_revision=inspection.current_revision,
                    expected_revision=inspection.expected_revision,
                    reason_code=FailureReasonCode(reason.value) if reason else None,
                    reason=reason_text,
                )
                code = 0 if state is DatabaseState.READY else 1
        except DatabaseError as exc:
            report = DatabaseMaintenanceReport(
                command=command,
                status="error",
                database_path=str(path),
                state=None,
                current_revision=None,
                expected_revision=exc.expected_revision,
                reason_code=FailureReasonCode(exc.reason.value),
                reason=database_message(exc),
            )
            code = 1
        except BackupFailedError as exc:
            report = DatabaseMaintenanceReport(
                command=command,
                status="error",
                database_path=str(path),
                state=None,
                current_revision=None,
                expected_revision=None,
                reason_code=exc.reason_code,
                reason=f"{exc} The database was not changed.",
            )
            code = 1
        if json_output:
            typer.echo(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, allow_nan=False))
        else:
            typer.echo(
                f"Database: {json.dumps(report.database_path, ensure_ascii=False)}\n"
                f"State: {report.state or 'unavailable'}\n"
                f"Revision: {report.current_revision or 'unknown'}; expected: {report.expected_revision or 'unknown'}\n"
                f"{report.reason}",
                err=report.status == "error",
            )
            if backup is not None:
                typer.echo(f"A backup of your data was made first: {backup.id}.")
    finally:
        database.close()
    raise typer.Exit(code)


@app.command()
def status(
    database_url: str | None = typer.Option(None, help="Override the configured SQLite target."),
    json_output: bool = typer.Option(False, "--json", help="Emit one versioned maintenance report."),
) -> None:
    """Inspect readiness without initializing or upgrading storage."""
    _run(upgrade=False, database_url=database_url, json_output=json_output)


@app.command()
def upgrade(
    database_url: str | None = typer.Option(None, help="Override the configured SQLite target."),
    json_output: bool = typer.Option(False, "--json", help="Emit one versioned maintenance report."),
    no_backup: bool = typer.Option(False, "--no-backup", help="Upgrade without the backup made first, for scripts."),
) -> None:
    """Migrate supported storage after a verified backup of the data. Let other application processes finish first."""
    _run(upgrade=True, database_url=database_url, json_output=json_output, backup_first=not no_backup)


_DATABASE_URL = Annotated[str | None, typer.Option(help="Override the configured SQLite target.")]
_JSON = Annotated[bool, typer.Option("--json", help="Emit the document of the result.")]


def _context(database_url: str | None, *, json_output: bool) -> ApplicationContext:
    return ApplicationContext(settings=_selected_settings(database_url, json_output=json_output))


def _backup_line(record: BackupRecord) -> str:
    revision = record.revision or "none"
    return (
        f"{record.id}  {record.created_at.strftime('%Y-%m-%d %H:%M:%S')} UTC  {record.kind.value}  "
        f"revision {revision}  {record.size_bytes} bytes"
    )


@app.command()
def backup(database_url: _DATABASE_URL = None, *, json_output: _JSON = False) -> None:
    """Make a verified backup of the user's database. It is kept until it is deleted."""
    context = _context(database_url, json_output=json_output)
    with workspace_failures("db backup", json_output=json_output):
        record = make_backup(context)
    typer.echo(document_json(build_backup_document(record)) if json_output else f"Backup made: {_backup_line(record)}")


@app.command("backups")
def backups_list(database_url: _DATABASE_URL = None, *, json_output: _JSON = False) -> None:
    """List the backups of the user's database, newest first."""
    context = _context(database_url, json_output=json_output)
    with workspace_failures("db backups", json_output=json_output):
        records = backups(context)
    if json_output:
        typer.echo(document_json(build_backup_list_document(records)))
    else:
        typer.echo("\n".join(_backup_line(record) for record in records) if records else "There are no backups.")


@app.command("restore")
def restore_backup(
    backup_id: Annotated[str, typer.Argument(help="The backup to restore, as `ian db backups` lists it.")],
    database_url: _DATABASE_URL = None,
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Restore without asking for confirmation.")] = False,
    json_output: _JSON = False,
) -> None:
    """Replace the user's database with a backup of it, after a backup of the data being replaced."""
    context = _context(database_url, json_output=json_output)
    with workspace_failures("db restore", json_output=json_output):
        known = {record.id: record for record in backups(context)}
        when = f" from {known[backup_id].created_at.strftime('%Y-%m-%d %H:%M')} UTC" if backup_id in known else ""
        confirm_action(
            f"Restore backup {backup_id}{when}? All your data changes back to how it was then, including the SEC "
            "identity; changes made since are lost. A backup of the current data is made first.",
            yes=yes,
        )
        status = restore(context, backup_id)
    typer.echo(
        document_json(build_database_status_document(status))
        if json_output
        else f"Restored. The database is {status.state.value}."
    )


@app.command("backup-delete")
def backup_delete(
    backup_id: Annotated[str, typer.Argument(help="The backup to delete, as `ian db backups` lists it.")],
    database_url: _DATABASE_URL = None,
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Delete without asking for confirmation.")] = False,
    json_output: _JSON = False,
) -> None:
    """Delete one backup."""
    context = _context(database_url, json_output=json_output)
    with workspace_failures("db backup-delete", json_output=json_output):
        confirm_action(f"Delete backup {backup_id}? It cannot be recovered.", yes=yes)
        remove_backup(context, backup_id)
        records = backups(context)
    typer.echo(
        document_json(build_backup_list_document(records)) if json_output else f"Deleted. {len(records)} remain."
    )


@app.command("erase")
def erase_all_data(
    database_url: _DATABASE_URL = None,
    *,
    delete_backups: Annotated[
        bool,
        typer.Option(
            "--delete-backups",
            help="Also delete every backup. Without it the backups are kept, so the data can be restored from one.",
        ),
    ] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Delete without asking for confirmation.")] = False,
    json_output: _JSON = False,
) -> None:
    """Delete all the user's data and the sample workspace's files. It cannot be undone. Backups are kept."""
    context = _context(database_url, json_output=json_output)
    with workspace_failures("db erase", json_output=json_output):
        confirm_action(
            "Delete ALL your data: watchlists, saved runs, refreshed data and the stored SEC identity, with the "
            "sample workspace's files? This cannot be undone. Your backups are "
            + ("deleted as well, which you confirm next" if delete_backups else "kept")
            + ". Your settings folder is not touched.",
            yes=yes,
        )
        if delete_backups:
            count = len(backups(context))
            confirm_action(
                f"Also permanently delete your {count} backup(s)? They are the only way to get your data back, "
                "and this cannot be undone.",
                yes=yes,
            )
        status = erase(context, delete_backups=delete_backups)
    typer.echo(
        document_json(build_database_status_document(status))
        if json_output
        else "All your data was deleted"
        + (" with its backups" if delete_backups else f"; {status.backups} backup(s) were kept")
        + ". The next use creates an empty database."
    )
