"""The documents an Engine host answers with: a connection request and its outcome, its backups and their state.

A computer reaches them through the Suite link. Only :class:`HostConnectionDocument` ever holds a secret, and only in
the one answer that hands a confirmed computer its credential.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace_documents.database_care import BackupKindName


class HostConnectionRequestedDocument(BaseModel):
    """A connection request that now waits for the user to confirm it on the Engine host."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    request_id: str = Field(description="The identifier with which the asking computer reads the outcome.")
    number: str = Field(description="The six digits that both computers show.")
    expires_in_seconds: int = Field(description="How long the request waits for an answer.")


class HostConnectionDocument(BaseModel):
    """The outcome of a connection request."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    status: str = Field(
        description=(
            "waiting: not answered yet. allowed: confirmed; the answer holds the credential, once. denied: refused on "
            "the Engine host. expired: not answered in time. A client treats a value it does not know as not allowed."
        )
    )
    engine_name: str | None = outside_text(
        default=None, description="The name of the Engine host's computer, when allowed."
    )
    credential: str | None = Field(default=None, description="The asking computer's own credential, when allowed.")
    backup_key: str | None = Field(
        default=None, description="The key that reads the backups of the computers of this arrangement, when allowed."
    )


class HostBackupDocument(BaseModel):
    """One backup an Engine host offers, with what a computer needs to check its copy."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(description="The identifier of the backup.")
    created_at: DocumentTimestamp = Field(description="When the backup was made, in UTC.")
    kind: BackupKindName = Field(description="Why the backup was made, as the list of backups says it.")
    engine_version: str = Field(description="The version of the engine that made the backup.")
    revision: str | None = Field(description="The revision of the database structure, when it is known.")
    size_bytes: int = Field(ge=0, description="The size of the database file.")
    sha256: str = Field(description="The SHA-256 of the database file, lower-case hexadecimal.")
    database_id: str | None = Field(default=None, description="The identity of the database the backup holds.")
    failover_counter: int = Field(
        default=0, ge=0, description="The failover counter of the computer when the backup was made."
    )
    final: bool = Field(
        default=False, description="Whether it is the last backup an Engine host made when the user stopped it."
    )


class HostBackupListDocument(BaseModel):
    """The backups a computer offers, newest first: its own as the Engine host, or the copies it fetched."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    engine_name: str = outside_text(description="The name of the computer that answers.")
    engine_version: str = Field(description="The version of the engine that answers.")
    backups: list[HostBackupDocument] = Field(description="The backups, newest first.")


class EngineConnectionDocument(BaseModel):
    """Which Engine's data the apps on this computer use, once this computer is connected to an Engine host."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: str = Field(
        description=(
            "configured_host: the apps use the Engine host's data. local: they use this computer's own data, although "
            "it is connected to an Engine host. host_unreachable: they should use the Engine host's data, but it does "
            "not answer. A client treats a value it does not know as not using the Engine host."
        )
    )
    engine_name: str = outside_text(description="The name of the Engine host's computer.")
    host_engine_version: str | None = Field(
        description="The version of the Engine host's engine; null when the state is not configured_host."
    )
    host_engine_older: bool = Field(
        description="Whether the Engine host's engine is older than this computer's, so that it should be updated."
    )


class HostComputerDocument(BaseModel):
    """A confirmed computer, with the hash of its credential and never the credential."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    computer_id: str = Field(description="The identifier of the computer on the Engine host.")
    name: str = outside_text(description="The name the computer gave.")
    credential_hash: str = Field(description="The SHA-256 of the computer's credential.")
    added_at: DocumentTimestamp = Field(description="When the computer was confirmed, in UTC.")


class HostStateDocument(BaseModel):
    """What travels with an Engine host's backups, so that another computer can take over the role."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    engine_name: str = outside_text(description="The name of the Engine host's computer.")
    backup_key: str = Field(description="The key that reads the backups of the computers of this arrangement.")
    computers: list[HostComputerDocument] = Field(description="The confirmed computers.")
    service_store: dict[str, JsonValue] = Field(
        description="The service store: users, databases, workspaces and clients, with token hashes and no token."
    )
    counter: int = Field(default=0, ge=0, description="The failover counter of the Engine host.")
    planned_since: int = Field(
        default=0,
        ge=0,
        description=(
            "The lowest failover counter from which every move of the Engine host was planned. A computer connected "
            "at that counter or later follows the move by itself."
        ),
    )


class HostRoleDocument(BaseModel):
    """Whether a computer is an Engine host. It needs no token and answers nothing else."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    host: bool = Field(description="Whether the computer offers its Engine as the Engine host now.")
    counter: int = Field(ge=0, description="The failover counter of an Engine host; zero for another computer.")


class HostWorkDocument(BaseModel):
    """Whether a refresh or a portfolio analysis runs or waits, which the move of the Engine host waits for."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    busy: bool = Field(description="Whether a refresh or a portfolio analysis runs or waits.")


__all__ = [
    "HostBackupDocument",
    "HostBackupListDocument",
    "HostComputerDocument",
    "HostConnectionDocument",
    "HostConnectionRequestedDocument",
    "HostRoleDocument",
    "HostStateDocument",
    "HostWorkDocument",
]
