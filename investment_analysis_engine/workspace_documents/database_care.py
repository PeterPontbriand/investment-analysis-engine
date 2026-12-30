"""The database care documents: the state of the user's database, its backups and what an upgrade did.

They are the documents of the API's database endpoints and of the ``ian db`` commands that care for the data. No
document holds a path: a backup is an identifier and a time.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp

type DatabaseStateName = Literal["ready", "missing", "fresh", "upgrade_required", "incompatible"]
"""The state of the user's database; a client treats a value it does not know as not ready."""

type BackupKindName = Literal["manual", "before_upgrade", "before_restore", "automatic"]
"""Why a backup was made."""

type UpgradeOutcomeName = Literal["upgraded", "initialized", "ready"]
"""What an upgrade did."""

DATABASE_STATE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "ready": "database-state",
        "missing": "database-state",
        "fresh": "database-state",
        "upgrade_required": "database-state",
        "incompatible": "database-state",
    }
)
"""The glossary term that explains each state of the database; the states share one entry."""

BACKUP_KIND_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {"manual": "backup", "before_upgrade": "backup", "before_restore": "backup", "automatic": "backup"}
)
"""The glossary term that explains each kind of backup; the kinds share one entry."""

UPGRADE_OUTCOME_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {"upgraded": "database-upgrade", "initialized": "database-upgrade", "ready": "database-upgrade"}
)
"""The glossary term that explains each outcome of an upgrade; the outcomes share one entry."""


class DatabaseStatusDocument(BaseModel):
    """The state of the user's database, how many backups it has and whether it holds personal-use data."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    state: DatabaseStateName = Field(
        description=(
            "ready: usable. missing: no database yet; the first use creates it. fresh: an empty database that the "
            "first use sets up. upgrade_required: it comes from an older version and needs its one-time upgrade, "
            "which keeps the data. incompatible: its structure does not match this version, for example because a "
            "newer version made it."
        )
    )
    current_revision: str | None = Field(description="The revision of the structure the database holds; null if none.")
    expected_revision: str = Field(description="The revision this version needs.")
    upgrade_needed: bool = Field(
        description="Whether the database needs its one-time upgrade: state is upgrade_required."
    )
    backups: int = Field(description="How many backups of the database there are.")
    personal_use_data_stored: bool = Field(
        description=(
            "Whether the database has ever stored data from a source whose terms allow personal use only. Once true it "
            "stays true; a backup taken afterwards carries it too."
        )
    )
    database_id: UUID | None = Field(
        description=(
            "The database's identity. A record outside the engine that names a saved run gives this ID with the run's "
            "ID. A backup, a restore and a moved file keep the identity; a database created again after an erase has a "
            "new one. Null while there is no database file, or while it comes from a version that did not write one."
        )
    )
    saved_runs: int | None = Field(
        description="How many saved runs the database holds; null while there is no database file."
    )
    size_bytes: int | None = Field(
        description="How many bytes the database holds on disk; null while there is no database file."
    )


class BackupDocument(BaseModel):
    """One backup of the user's database."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    id: str = Field(description="The backup's identifier, made from the time it was taken; the only way to name it.")
    created_at: DocumentTimestamp = Field(description="When the backup was taken, in UTC.")
    kind: BackupKindName = Field(
        description=(
            "manual: asked for, kept until deleted. before_upgrade and before_restore: made automatically, and only "
            "the newest few of those are kept. automatic: made by an Engine host after its data changed, and only the "
            "newest 24 are kept."
        )
    )
    engine_version: str = Field(description="The version of the engine that made the backup.")
    revision: str | None = Field(description="The revision of the structure the backup holds; null if none.")
    size_bytes: int = Field(description="The size of the backup in bytes.")


class BackupListDocument(BaseModel):
    """The backups of the user's database, newest first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    backups: list[BackupDocument] = Field(description="The backups, newest first.")


class DatabaseUpgradeDocument(BaseModel):
    """What an upgrade of the user's database did."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    outcome: UpgradeOutcomeName = Field(
        description=(
            "upgraded: the database was brought up to date. initialized: a new database was created. ready: it was "
            "up to date already and nothing changed."
        )
    )
    backup: BackupDocument | None = Field(
        description="The backup made before the upgrade; null when there was nothing to back up."
    )
    from_revision: str | None = Field(description="The revision the database held before; null if none.")
    to_revision: str = Field(description="The revision it holds now.")


__all__ = [
    "BACKUP_KIND_TERMS",
    "DATABASE_STATE_TERMS",
    "UPGRADE_OUTCOME_TERMS",
    "BackupDocument",
    "BackupKindName",
    "BackupListDocument",
    "DatabaseStateName",
    "DatabaseStatusDocument",
    "DatabaseUpgradeDocument",
    "UpgradeOutcomeName",
]
