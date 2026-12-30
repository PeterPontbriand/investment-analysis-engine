"""The documents a paired computer reads to copy an Engine's backups: the list of them and the state beside them.

The state holds the hashes of the paired computers' credentials and of the registered clients' tokens, never a token or
a credential itself. It is served only to a paired computer and to a client that may administer the Engine.
"""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace_documents.database_care import BackupKindName


class GroupBackupDocument(BaseModel):
    """One backup an Engine holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    id: str = Field(description="The backup's identifier, made from the time it was taken.")
    source: str | None = Field(
        description="Null for the Engine's own backup; else the name of the folder of the Engine it was copied from."
    )
    origin: str | None = outside_text(
        "The name of the Engine that made a copied backup; null for the Engine's own backup.", default=None
    )
    created_at: DocumentTimestamp = Field(description="When the backup was taken, in UTC.")
    kind: BackupKindName = Field(description="Why the backup was made, as the list of backups says.")
    engine_version: str = Field(description="The version of the engine that made the backup.")
    revision: str | None = Field(description="The revision of the structure the backup holds; null if none.")
    size_bytes: int = Field(description="The size of the backup in bytes.")
    sha256: str = Field(description="The SHA-256 of the backup's database file, in lower-case hexadecimal.")


class GroupBackupListDocument(BaseModel):
    """The backups an Engine holds, newest first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    engine_name: str = outside_text("The name of the Engine that answers.")
    backups: list[GroupBackupDocument] = Field(description="The backups, newest first.")


class GroupStateMemberDocument(BaseModel):
    """A paired computer, with the hash of its credential."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    member_id: UUID = Field(description="The member's ID.")
    name: str = outside_text("The name the member gave when it joined.")
    token_hash: str = Field(description="The SHA-256 of the member's credential; the credential is not stored.")
    joined_at: DocumentTimestamp = Field(description="When the member joined, in UTC.")


class GroupStateDocument(BaseModel):
    """What travels with an Engine's backups: its group, its paired computers and its service store."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    group_id: UUID = Field(description="The ID of the group.")
    engine_name: str = outside_text("The name of the Engine that answers.")
    members: list[GroupStateMemberDocument] = Field(description="The computers that joined the Engine.")
    service_store: dict[str, Any] = Field(
        description="The Engine's service store: its users, workspaces and registered clients, with token hashes."
    )


class GroupPullDocument(BaseModel):
    """What one pass of the group's backups did."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    source: str | None = outside_text(
        "The name of the Engine copied from; null when this Engine copies from none.", default=None
    )
    made: str | None = Field(description="The backup an Engine host made in this pass; null when it made none.")
    copied: list[str] = Field(description="The backups copied and checked in this pass.")
    failed: list[str] = Field(description="The backups that could not be copied or failed their check.")


__all__ = [
    "GroupBackupDocument",
    "GroupBackupListDocument",
    "GroupPullDocument",
    "GroupStateDocument",
    "GroupStateMemberDocument",
]
