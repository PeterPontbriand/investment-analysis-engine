"""The service documents: the service file a running engine service writes, and the status the service commands print.

The service file tells a client on the same computer where the service listens. It holds no secret: the token a client
presents is in a separate file that only the user can read.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace_documents.database_care import DatabaseStatusDocument
from investment_analysis_engine.workspace_documents.engine_host import EngineConnectionDocument
from investment_analysis_engine.workspace_documents.sample_workspace import WorkspaceKindName


class ServiceFileDocument(BaseModel):
    """Where the running engine service listens, and which engine it is.

    The service writes it to its settings folder once it listens, and deletes it when it stops normally. A file whose
    engine does not answer ``GET /v1/info`` is left over from a process that ended without cleanup.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    port: int = Field(ge=1, le=65535, description="The port on 127.0.0.1 where the service listens.")
    pid: int = Field(ge=1, description="The process ID of the service.")
    engine_version: str = Field(description="The version of the engine package that runs the service.")
    api_versions: tuple[str, ...] = Field(description="The API versions the service serves, such as v1.")
    started_at: DocumentTimestamp = Field(description="When the service started to listen, in UTC.")


class LatestErrorDocument(BaseModel):
    """The latest request the engine could not serve because of a problem on its side, with the request's ID."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reason_code: str = Field(description="The reason code of the failure document the request answered with.")
    occurred_at: DocumentTimestamp = Field(description="When the request ended, in UTC.")
    request_id: str = Field(
        description="The request's ID, which names the line in the engine's log and the failure document's request_id."
    )


class PriceLookupCountsDocument(BaseModel):
    """How the price lookups this engine process answered were served, since it started."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider_calls: int = Field(
        description="The prices this process asked a data source for, including the requests that failed."
    )
    provider_requests: int = Field(
        description=(
            "The requests this process sent to a data source for its price lookups, including the ones that failed. "
            "A price can need more than one: a price as of a date asks for the history and, when the engine does not "
            "hold it yet, for the currency."
        )
    )
    cache_hits: int = Field(description="The prices this process reused from the engine's cache.")
    shared_requests: int = Field(
        description=(
            "The price requests that arrived while the same price was already being looked up and shared its answer."
        )
    )


class FailedBackupCheckDocument(BaseModel):
    """A backup whose latest automatic check failed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    backup_id: str = Field(description="The identifier of the backup, as the list of backups gives it.")
    checked_at: DocumentTimestamp = Field(description="When the check ended, in UTC.")
    reason: str = Field(
        description=(
            "Why the backup failed: `integrity_failed` (SQLite's integrity check did not pass), `unreadable` (the "
            "file could not be read) or `schema_incompatible` (the file is not a database this engine understands: "
            "it was made by a newer engine, or its structure is damaged)."
        )
    )


class BackupChecksDocument(BaseModel):
    """What the engine reports about the automatic checks of its own backups."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = Field(
        description=(
            "Whether this engine runs the automatic checks. False for `ian serve` and when the setting "
            "`IAN_BACKUP_CHECK_ENABLED` is false."
        )
    )
    newest_backup_at: DocumentTimestamp | None = Field(
        description="When the newest backup of the user's database was made, in UTC; null when there is none."
    )
    last_success_at: DocumentTimestamp | None = Field(
        description="When the most recent check that passed ended, in UTC; null when none has passed yet."
    )
    failed: tuple[FailedBackupCheckDocument, ...] = Field(
        description=(
            "The backups that still exist and whose latest check failed, the newest check first; empty when none "
            "failed."
        )
    )


class EngineStatusDocument(BaseModel):
    """What a running engine reports about itself: ``GET /v1/service``.

    It holds no name, email, token or path.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[4] = Field(default=4, description=SCHEMA_VERSION_TEXT)
    engine_version: str = Field(description="The version of the engine package that answers.")
    started_at: DocumentTimestamp = Field(description="When this engine process started to serve, in UTC.")
    running_refresh_id: UUID | None = Field(
        description="The refresh that runs or is stopping; null when no refresh runs."
    )
    queued_refresh_ids: tuple[UUID, ...] = Field(
        description="The refreshes that wait behind the running one, in the order they will run; empty when none waits."
    )
    next_scheduled_run: DocumentTimestamp | None = Field(
        description="When the next scheduled refresh is due, in UTC; null when none is scheduled."
    )
    latest_error: LatestErrorDocument | None = Field(
        description="The latest request that failed because of a problem on the engine's side; null when none has."
    )
    price_lookups: PriceLookupCountsDocument = Field(
        description="How the price lookups of this engine process were served: from a data source or from the cache."
    )
    backup_checks: BackupChecksDocument = Field(
        description="The automatic checks of the engine's own backups, and which backups failed their latest check."
    )
    connection: EngineConnectionDocument | None = Field(
        default=None,
        description=(
            "The Engine host this computer is connected to and whether the apps use its data; null when this computer "
            "is connected to none."
        ),
    )


class DiagnosticWorkspaceDocument(BaseModel):
    """One workspace of the user, as the diagnostic report lists it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = outside_text("The workspace's name.")
    kind: WorkspaceKindName = Field(description="Whether the workspace is the user's own or a sample.")


class DiagnosticReportDocument(BaseModel):
    """The diagnostic report: what a person attaches to a problem report, made on request and never sent.

    It holds no token, no user name and no email address. A folder under the user's home folder is written with ``~``
    in place of the home folder, and the log lines have every token, name and email address replaced.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    generated_at: DocumentTimestamp = Field(description="When the report was made, in UTC.")
    engine_version: str = Field(description="The version of the engine package that made the report.")
    python_version: str = Field(description="The version of the Python interpreter that runs the engine.")
    platform: str = Field(description="The operating system, its release and the processor architecture.")
    settings_folder: str = Field(description="The engine's settings folder.")
    data_folder: str = Field(description="The folder that holds the engine's data.")
    log_folder: str = Field(description="The folder that holds the engine's log.")
    service: EngineStatusDocument | None = Field(
        description="What the running service reports about itself; null when no service answered."
    )
    workspaces: tuple[DiagnosticWorkspaceDocument, ...] = Field(
        description="The workspaces of the user the report was made for."
    )
    database: DatabaseStatusDocument | None = Field(
        description="The state of the user's own database; null when it could not be read."
    )
    database_problem: str | None = Field(
        description="The reason code of the failure that stopped the database's state from being read; else null."
    )
    log_lines: tuple[str, ...] = Field(
        description="The last lines of the engine's log, oldest first, at most 1,000, with secrets and names removed."
    )


class ServiceStatusDocument(BaseModel):
    """Whether the engine service runs on this computer, whether it starts at login, and what it reports."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[4] = Field(default=4, description=SCHEMA_VERSION_TEXT)
    running: bool = Field(description="Whether a service answers for this user's settings folder.")
    service: ServiceFileDocument | None = Field(
        description="The running service's service file; null when no service runs."
    )
    login_start: bool = Field(
        description="Whether the operating system starts the service when the user logs in (ian service enable)."
    )
    engine: EngineStatusDocument | None = Field(
        default=None,
        description="What the running service reports about itself; null when no service runs or it did not answer.",
    )


class ServiceOriginsDocument(BaseModel):
    """The origins whose pages may call the engine service: the service's ``service-origins.json``.

    The service reads it for each request that names an origin, so a change applies without a restart.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    origins: tuple[str, ...] = Field(
        description="Each allowed origin as scheme://host or scheme://host:port, lower-cased, in the order added."
    )


__all__ = [
    "DiagnosticReportDocument",
    "DiagnosticWorkspaceDocument",
    "EngineStatusDocument",
    "LatestErrorDocument",
    "ServiceFileDocument",
    "ServiceOriginsDocument",
    "ServiceStatusDocument",
]


class KeptFoldersDocument(BaseModel):
    """The folders that an uninstall leaves as they are, so a screen can say where the user's data stays."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    settings_folder: str = Field(description="The settings folder, which holds the user's settings and the store.")
    data_folder: str = Field(description="The data folder, which holds the databases and the backups.")
    log_folder: str = Field(description="The log folder, which holds the engine's log.")


class ServiceUninstallDocument(BaseModel):
    """What ``ian service uninstall`` did. Each step does nothing when its work was already done."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    service_stopped: bool = Field(description="Whether a service ran and was stopped by this command.")
    login_start_removed: bool = Field(description="Whether the start at login was set and was removed.")
    clients_removed: int = Field(ge=0, description="How many registered clients were removed.")
    path_entry_removed: bool = Field(
        description="Whether the entry that puts the command shims on the PATH was removed."
    )
    runtime_folder: str = Field(description="The runtime folder, which holds the installed engine program.")
    runtime_folder_removed: bool = Field(
        description=(
            "Whether the runtime folder is gone. False when the system kept a file that a program still uses, as "
            "Windows does for a running program; the caller deletes the folder after this command has ended."
        )
    )
    kept: KeptFoldersDocument = Field(description="The folders that the command left as they were.")
