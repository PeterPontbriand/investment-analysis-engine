"""The user and client documents: the user a token acts for, and the applications registered to use the engine.

No document holds a client's token or its hash, except the one answer to a registration, which holds the token once.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp


class UserDocument(BaseModel):
    """The user a request acts for: the name and email that are the SEC identity of the user's databases."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    user_id: UUID = Field(description="The user's ID, which never changes.")
    name: str | None = outside_text("The user's name; null until it is set.")
    email: str | None = outside_text("The user's email address; null until it is set.")
    administrator: bool = Field(description="Whether the user is the engine's administrator, its first user.")
    sec_identity_configured: bool = Field(
        description=(
            "Whether both the name and the email are set, so the engine can send them to SEC as the identity it "
            "requires."
        )
    )


class ClientDocument(BaseModel):
    """One application registered to use the engine service."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    client_id: UUID = Field(description="The client's ID, which names it to change or remove it.")
    name: str = outside_text("The name the application registered with; names need not be unique.")
    scopes: tuple[Scope, ...] = Field(
        description=(
            "What the client may do, in the order read, analyze, edit, admin, engine_admin. read: every GET. "
            "analyze: analyses, lookups and refreshes. edit: watchlists, the workspace and the user's name and email. "
            "admin: database care and client registrations. engine_admin: care of the engine, such as stopping it."
        )
    )
    origin: str | None = Field(
        description="The origin of the client's pages, which the service allows; null for a client that is not a page."
    )
    user_id: UUID = Field(description="The user the client acts for.")
    created_at: DocumentTimestamp = Field(description="When the client registered, in UTC.")


class ClientListDocument(BaseModel):
    """The applications registered for one user, oldest first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    clients: tuple[ClientDocument, ...] = Field(description="Each registered client, oldest first.")


class ClientRegisteredDocument(BaseModel):
    """The answer to a registration: the client and its token, which the engine shows this once."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    client: ClientDocument = Field(description="The client just registered.")
    token: str = Field(
        description=(
            "The client's bearer token. The engine keeps only a hash of it and never shows it again; keep it in the "
            "operating system's secret store."
        )
    )


__all__ = ["ClientDocument", "ClientListDocument", "ClientRegisteredDocument", "UserDocument"]
