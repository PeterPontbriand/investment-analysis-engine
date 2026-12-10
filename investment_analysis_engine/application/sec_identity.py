"""The SEC identity operations: what the engine sends SEC to say who is asking, and how a user sets or clears it.

A value stored through these operations comes first; then the ``SEC_USER_AGENT`` environment variable; then the
``SEC_USER_AGENT`` entry of the settings folder's ``.env`` file. The stored value lives in the user's own database
and is read at each operation, so a change made by any interface applies to the next request without a restart. The
settings folder is never written to. No message or log line contains the value.
"""

import os
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_user_database
from investment_analysis_engine.config import DOTENV_SUPPLIED_NAMES
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.sec_identity import (
    clear_identity,
    read_stored_identity,
    store_identity,
)
from investment_analysis_engine.workspace_documents.sec_identity import SecIdentityDocument

ENVIRONMENT_NAME: Final = "SEC_USER_AGENT"
"""The environment variable and settings-file key that name the identity, in any letter case."""

MAX_IDENTITY_LENGTH: Final = 200
"""The most characters an identity may have."""


class SecIdentitySource(StrEnum):
    """Where the identity the engine uses comes from; the values are the ones the API uses."""

    STORED = "stored"
    ENVIRONMENT = "environment"
    SETTINGS_FILE = "settings_file"
    NONE = "none"


@dataclass(frozen=True)
class SecIdentityStatus:
    """The identity in use and where it comes from.

    Attributes:
        source: Where the identity in use comes from.
        stored: The identity stored through the engine; ``None`` when none is stored.
    """

    source: SecIdentitySource
    stored: str | None

    @property
    def configured(self) -> bool:
        """Whether an identity is available."""
        return self.source is not SecIdentitySource.NONE


def _environment_has_identity() -> bool:
    """Return whether the identity is in the process environment, as opposed to only in the settings folder's file."""
    return any(
        name.upper() == ENVIRONMENT_NAME and value.strip() and name.upper() not in DOTENV_SUPPLIED_NAMES
        for name, value in os.environ.items()
    )


def sec_identity_status(context: ApplicationContext) -> SecIdentityStatus:
    """Return the identity in use and its source, reading the stored value afresh.

    Raises:
        DatabaseError: If the user's database cannot be read because of a storage problem.
    """
    stored = read_stored_identity(context.settings)
    if stored is not None and stored.strip():
        return SecIdentityStatus(SecIdentitySource.STORED, stored)
    return settings_identity_status(context)


def settings_identity_status(context: ApplicationContext) -> SecIdentityStatus:
    """Return the identity in use when the database is left out: the environment's or the settings file's, or none.

    It is the status a caller reports when the database cannot be read, because a stored identity in a database the
    engine cannot read is not used for any request.
    """
    from_settings = context.settings.sec_user_agent
    if from_settings is not None and from_settings.strip():
        source = SecIdentitySource.ENVIRONMENT if _environment_has_identity() else SecIdentitySource.SETTINGS_FILE
        return SecIdentityStatus(source, None)
    return SecIdentityStatus(SecIdentitySource.NONE, None)


def effective_sec_identity(context: ApplicationContext) -> str | None:
    """Return the identity to send with a request to SEC, trimmed, or ``None`` when there is none.

    Raises:
        DatabaseError: If the user's database cannot be read because of a storage problem.
    """
    stored = read_stored_identity(context.settings)
    if stored is not None and stored.strip():
        return stored.strip()
    from_settings = context.settings.sec_user_agent
    return from_settings.strip() if from_settings is not None and from_settings.strip() else None


def validate_sec_identity(identity: str, *, parameter: str) -> str:
    """Return ``identity`` trimmed, or refuse it.

    Raises:
        InvalidParameterError: If it is empty, longer than :data:`MAX_IDENTITY_LENGTH` characters, or has a control
            character such as a line break, which cannot go in a request header. ``parameter`` names it in the error.
    """
    trimmed = identity.strip()
    if not trimmed:
        raise InvalidParameterError("The SEC identity must not be empty.", parameters=(parameter,))
    if len(trimmed) > MAX_IDENTITY_LENGTH:
        raise InvalidParameterError(
            f"The SEC identity must not be longer than {MAX_IDENTITY_LENGTH} characters.", parameters=(parameter,)
        )
    if any(unicodedata.category(character).startswith("C") for character in trimmed):
        raise InvalidParameterError(
            "The SEC identity must not contain line breaks or other control characters.", parameters=(parameter,)
        )
    return trimmed


def set_sec_identity(context: ApplicationContext, identity: str, *, parameter: str = "identity") -> SecIdentityStatus:
    """Store ``identity`` as the SEC identity and return the status afterwards.

    Raises:
        InvalidParameterError: If the identity is refused; ``parameter`` names it in the error.
        DatabaseError: If the user's database is not ready.
    """
    trimmed = validate_sec_identity(identity, parameter=parameter)
    with open_user_database(context) as database:
        store_identity(database, trimmed)
    return sec_identity_status(context)


def clear_sec_identity(context: ApplicationContext) -> SecIdentityStatus:
    """Remove the stored identity, so the environment and the settings folder apply again; return the status afterwards.

    Raises:
        DatabaseError: If the user's database is not ready.
    """
    with open_user_database(context) as database:
        clear_identity(database)
    return sec_identity_status(context)


def build_sec_identity_document(status: SecIdentityStatus) -> SecIdentityDocument:
    """Build the SEC identity document; it holds the stored value and never one from the environment or settings."""
    return SecIdentityDocument(configured=status.configured, source=status.source.value, identity=status.stored)


__all__ = [
    "ENVIRONMENT_NAME",
    "MAX_IDENTITY_LENGTH",
    "SecIdentitySource",
    "SecIdentityStatus",
    "build_sec_identity_document",
    "clear_sec_identity",
    "effective_sec_identity",
    "sec_identity_status",
    "set_sec_identity",
    "settings_identity_status",
    "validate_sec_identity",
]
