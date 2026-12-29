"""The group documents: the Engine's group, a pairing code, and the two steps of a pairing.

No document holds a credential, a credential's hash or the group's private key, except the answer that ends a pairing,
which holds the key once, for the Engine that has proved it knows the pairing code.
"""

from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp

NONCE_TEXT: Final = "A random 16-byte value as 32 lower-case hexadecimal characters."
"""The description of a pairing nonce."""

PROOF_TEXT: Final = "An HMAC-SHA256 value as 64 lower-case hexadecimal characters."
"""The description of a pairing proof."""


class GroupMemberDocument(BaseModel):
    """A computer that joined this Engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    member_id: UUID = Field(description="The member's ID, which names it to remove it.")
    name: str = outside_text("The name the member gave when it joined; names need not be unique.")
    joined_at: DocumentTimestamp = Field(description="When the member joined, in UTC.")


class GroupHostDocument(BaseModel):
    """The Engine this Engine joined."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = outside_text("The name the Engine gave when this Engine joined it.")
    address: str = Field(description="The address this Engine reaches it on.")
    port: int = Field(description="The port this Engine reaches it on.")
    member_id: UUID = Field(description="The ID the Engine gave this Engine as its member.")


class GroupListeningDocument(BaseModel):
    """Whether this Engine listens on the local network."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: Literal["off", "configured", "listening", "unavailable"] = Field(
        description=(
            "off: no address is set. configured: an address is set and the answer comes from a command that cannot "
            "see the running service. listening: the running service listens there. unavailable: an address is set "
            "and the running service could not listen there."
        )
    )
    address: str | None = Field(description="The private address the Engine listens on; null when none is set.")
    port: int = Field(description="The port the Engine listens on when an address is set.")
    detail: str | None = Field(description="Why the Engine does not listen when the state is unavailable; else null.")


class GroupDocument(BaseModel):
    """What this Engine keeps of its group."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    in_group: bool = Field(description="Whether this Engine has a group. When false, only listening is set.")
    group_id: UUID | None = Field(description="The group's ID; null when this Engine has no group.")
    membership: Literal["created", "joined"] | None = Field(
        description="Whether this Engine made the group (created) or joined one (joined); null with no group."
    )
    engine_name: str | None = outside_text("The name of this Engine in the group; null with no group.")
    certificate_fingerprint: str | None = Field(
        description="The SHA-256 fingerprint of the group's certificate, in hexadecimal; null with no group."
    )
    members: tuple[GroupMemberDocument, ...] = Field(description="The computers that joined this Engine, oldest first.")
    host: GroupHostDocument | None = Field(description="The Engine this Engine joined; null when it made the group.")
    pairing_open: bool = Field(description="Whether a pairing code is open now.")
    pairing_expires_at: DocumentTimestamp | None = Field(
        description="When the open pairing code ends, in UTC; null when none is open."
    )
    listening: GroupListeningDocument = Field(description="Whether this Engine listens on the local network.")


class PairingCodeDocument(BaseModel):
    """A new pairing code, which the Engine shows this once."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    code: str = Field(
        description=(
            "The pairing code: sixteen letters and digits in four groups. It works once, until expires_at, and a "
            "fifth wrong attempt cancels it. Only a person at the Engine that joins should receive it."
        )
    )
    expires_at: DocumentTimestamp = Field(description="When the code ends, in UTC.")


class PairingHelloDocument(BaseModel):
    """The answer to the first step of a pairing: the Engine proves it knows the pairing code."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    nonce_host: str = Field(description=NONCE_TEXT)
    fingerprint: str = Field(description="The SHA-256 fingerprint of the group's certificate, in hexadecimal.")
    proof: str = Field(
        description=(
            "HMAC-SHA256, keyed by the pairing code, over the label ian-pairing-host, the fingerprint as bytes, "
            "nonce_joiner and nonce_host."
        )
    )


class PairingJoinedDocument(BaseModel):
    """The answer that ends a pairing: the group, and the certificate and key every member holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    group_id: UUID = Field(description="The group's ID.")
    host_name: str = outside_text("The name of the Engine that accepted the pairing.")
    member_id: UUID = Field(description="The ID the Engine gave the joining Engine as its member.")
    certificate_pem: str = Field(description="The group's certificate, as PEM text.")
    key_pem: str = Field(description="The private key of the group's certificate, as PEM text. It is a secret.")


__all__ = [
    "GroupDocument",
    "GroupHostDocument",
    "GroupListeningDocument",
    "GroupMemberDocument",
    "PairingCodeDocument",
    "PairingHelloDocument",
    "PairingJoinedDocument",
]
