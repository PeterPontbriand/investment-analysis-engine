"""The group documents: the Engine's group, "Add a computer" and the steps of a pairing.

No document holds a credential, a credential's hash or the group's private key, except the answer that ends a pairing,
which holds the key once, for the computer whose number the person confirmed.
"""

from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp

NONCE_TEXT: Final = "A random 16-byte value as 32 lower-case hexadecimal characters."
"""The description of a pairing nonce."""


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

    state: str = Field(
        description=(
            "One of off, configured, listening or unavailable. off: no address is set. configured: an address is "
            "set and the answer comes from a command that cannot see the running service. listening: the running "
            "service listens there. unavailable: an address is set and the running service could not listen there."
        )
    )
    address: str | None = Field(description="The private address the Engine listens on; null when none is set.")
    port: int = Field(description="The port the Engine listens on when an address is set.")
    detail: str | None = Field(description="Why the Engine does not listen when the state is unavailable; else null.")


class PairingRequestDocument(BaseModel):
    """A computer that asks to join while "Add a computer" is open, waiting for a person to compare the number."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: UUID = Field(description="Names the request in the person's answer.")
    name: str = outside_text("The name the joining computer gave.")
    number: str = Field(description="The six digits both computers show.")


class GroupDocument(BaseModel):
    """What this Engine keeps of its group."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    in_group: bool = Field(description="Whether this Engine has a group. When false, only listening is set.")
    group_id: UUID | None = Field(description="The group's ID; null when this Engine has no group.")
    membership: str | None = Field(
        description="Either created (this Engine made the group) or joined (it joined one); null with no group."
    )
    engine_name: str | None = outside_text("The name of this Engine in the group; null with no group.")
    certificate_fingerprint: str | None = Field(
        description="The SHA-256 fingerprint of the group's certificate, in hexadecimal; null with no group."
    )
    members: tuple[GroupMemberDocument, ...] = Field(description="The computers that joined this Engine, oldest first.")
    host: GroupHostDocument | None = Field(description="The Engine this Engine joined; null when it made the group.")
    pairing_open: bool = Field(description="Whether Add a computer is open now.")
    pairing_expires_at: DocumentTimestamp | None = Field(
        description="When Add a computer closes, in UTC; null when it is not open."
    )
    pairing_request: PairingRequestDocument | None = Field(
        default=None, description="The computer waiting to be confirmed; null when none is."
    )
    listening: GroupListeningDocument = Field(description="Whether this Engine listens on the local network.")


class PairingWindowDocument(BaseModel):
    """The answer when "Add a computer" opens."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    expires_at: DocumentTimestamp = Field(description="When Add a computer closes, in UTC.")


class PairingHelloDocument(BaseModel):
    """The answer to the first step of a pairing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    request_id: UUID = Field(description="Names this pairing in the next steps.")
    nonce_host: str = Field(description=NONCE_TEXT)
    fingerprint: str = Field(description="The SHA-256 fingerprint of the group's certificate, in hexadecimal.")
    host_name: str = outside_text("The name of the Engine that answers.")


class PairingRevealDocument(BaseModel):
    """The answer to the second step: the host now shows the number."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    request_id: UUID = Field(description="The pairing the number belongs to.")


class PairingResultDocument(BaseModel):
    """The answer to the third step: waiting for the host's person, or the group and its certificate and key."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    state: str = Field(description="waiting while the host's person has not confirmed the number, else accepted.")
    group_id: UUID | None = Field(default=None, description="The group's ID; null while waiting.")
    host_name: str | None = outside_text("The name of the Engine that accepted; null while waiting.", default=None)
    member_id: UUID | None = Field(
        default=None, description="The ID the Engine gave the joining Engine as its member; null while waiting."
    )
    certificate_pem: str | None = Field(default=None, description="The group's certificate, as PEM text.")
    key_pem: str | None = Field(
        default=None, description="The private key of the group's certificate, as PEM text. It is a secret."
    )


class JoinStartedDocument(BaseModel):
    """A pairing this Engine started, waiting for the person to compare the number."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    host_name: str = outside_text("The name of the Engine to join.")
    number: str = Field(description="The six digits both computers show; the person confirms they are the same.")


class JoinStateDocument(BaseModel):
    """How a pairing this Engine started stands after the person confirmed or refused."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    state: str = Field(
        description="joined, waiting (the other computer has not confirmed yet; confirm again) or cancelled."
    )
    group: GroupDocument = Field(description="The group as it stands now.")


__all__ = [
    "GroupDocument",
    "GroupHostDocument",
    "GroupListeningDocument",
    "GroupMemberDocument",
    "JoinStartedDocument",
    "JoinStateDocument",
    "PairingHelloDocument",
    "PairingRequestDocument",
    "PairingResultDocument",
    "PairingRevealDocument",
    "PairingWindowDocument",
]
