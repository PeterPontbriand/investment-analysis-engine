"""The SEC identity document: whether an identity is set, where it comes from, and the stored value, for the API.

``identity`` is the value the user stored through the engine and nothing else: an identity that comes from the
environment or the settings folder is never written into a document.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

type SecIdentitySourceName = Literal["stored", "environment", "settings_file", "none"]
"""Where the identity the engine uses comes from; a client treats a value it does not know as not configured."""

SEC_IDENTITY_SOURCE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "stored": "sec-identity-source",
        "environment": "sec-identity-source",
        "settings_file": "sec-identity-source",
        "none": "sec-identity-source",
    }
)
"""The glossary term that explains each source of the SEC identity; the sources share one entry."""


class SecIdentityDocument(BaseModel):
    """The SEC identity the engine uses."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    configured: bool = Field(description="Whether the engine has an SEC identity to send with its requests.")
    source: SecIdentitySourceName = Field(
        description=(
            "Where the identity comes from, in the order the engine reads them: stored, set through the engine; "
            "environment, the SEC_USER_AGENT environment variable; settings_file, the SEC_USER_AGENT entry of the "
            "settings folder's .env file; none."
        )
    )
    identity: str | None = Field(
        description=(
            "The identity stored through the engine; null when none is stored, also when the identity in use comes "
            "from the environment or the settings folder, whose value is never shown."
        )
    )


__all__ = ["SEC_IDENTITY_SOURCE_TERMS", "SecIdentityDocument", "SecIdentitySourceName"]
