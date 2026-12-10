"""The engine's users: who they are, their name and email, and the limit of one user.

Each user database belongs to one user, and the name and email of that user are the SEC identity of the database. The
engine holds at most one user while a configured provider's terms allow personal use only; the first user, whom the
engine creates with its store, is that user and the administrator. No operation adds a second user yet: the guard is
fixed here so a later version keeps it. No message or log line contains a name or an email.
"""

import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Final
from uuid import UUID, uuid4

from investment_analysis_engine.application.service_store import (
    ServiceStore,
    StoredUser,
    change_store,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.license_classes import personal_use_provider_configured
from investment_analysis_engine.workspace_documents.users import UserDocument

MAX_NAME_LENGTH: Final = 100
"""The most characters a user's name may have."""

MAX_EMAIL_LENGTH: Final = 100
"""The most characters a user's email address may have."""

USER_LIMIT_MESSAGE: Final = (
    "This engine already has its one user. A data source whose terms allow personal use only is configured, so its "
    "data is for one person."
)
"""The message of :class:`UserLimitReachedError`."""


class UserLimitReachedError(RuntimeError):
    """A second user was refused because a configured provider allows personal use only."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.USER_LIMIT_REACHED


def _has_control_character(text: str) -> bool:
    return any(unicodedata.category(character).startswith("C") for character in text)


def validate_name(name: str, *, parameter: str = "name") -> str:
    """Return ``name`` trimmed, or refuse it.

    Raises:
        InvalidParameterError: If it is empty, longer than :data:`MAX_NAME_LENGTH` characters, or has a control
            character such as a line break, which cannot go in a request header.
    """
    trimmed = name.strip()
    if not trimmed:
        raise InvalidParameterError("The name must not be empty.", parameters=(parameter,))
    if len(trimmed) > MAX_NAME_LENGTH:
        raise InvalidParameterError(
            f"The name must not be longer than {MAX_NAME_LENGTH} characters.", parameters=(parameter,)
        )
    if _has_control_character(trimmed):
        raise InvalidParameterError(
            "The name must not contain line breaks or other control characters.", parameters=(parameter,)
        )
    return trimmed


def validate_email(email: str, *, parameter: str = "email") -> str:
    """Return ``email`` trimmed, or refuse it.

    The check is a shape check only: one ``@``, a part before it, a domain after it with a dot inside, no space and no
    control character, and at most :data:`MAX_EMAIL_LENGTH` characters.

    Raises:
        InvalidParameterError: If it does not have that shape.
    """
    trimmed = email.strip()
    if len(trimmed) > MAX_EMAIL_LENGTH:
        raise InvalidParameterError(
            f"The email address must not be longer than {MAX_EMAIL_LENGTH} characters.", parameters=(parameter,)
        )
    local, _, domain = trimmed.partition("@")
    if (
        not local
        or "@" in domain
        or "." not in domain.strip(".")
        or domain.startswith(".")
        or domain.endswith(".")
        or any(character.isspace() for character in trimmed)
        or _has_control_character(trimmed)
    ):
        raise InvalidParameterError(
            "The email address must look like name@example.com, with no spaces.", parameters=(parameter,)
        )
    return trimmed


def identity_of(user: StoredUser) -> str | None:
    """Return the SEC identity of ``user``: the name, a space and the email; ``None`` unless both are set."""
    if user.name is None or user.email is None:
        return None
    return f"{user.name} {user.email}"


def owner_identity(store: ServiceStore) -> str | None:
    """Return the SEC identity of the default database: its owner's name and email, or ``None`` unless both are set."""
    return identity_of(store.owner_of(store.default_database()))


def set_name_and_email(
    folder: Path, user_id: UUID, name: str, email: str, *, clock: Callable[[], datetime] = utc_now
) -> StoredUser:
    """Set the name and email of the user ``user_id`` and return the user afterwards.

    Raises:
        InvalidParameterError: If the name or the email is refused.
        LookupError: If the store has no such user.
    """
    checked_name = validate_name(name)
    checked_email = validate_email(email)

    def change(store: ServiceStore) -> tuple[ServiceStore, StoredUser]:
        user = store.user(user_id)
        if user is None:
            raise LookupError("No such user.")
        updated = user.model_copy(update={"name": checked_name, "email": checked_email})
        users = tuple(updated if item.user_id == user_id else item for item in store.users)
        return store.model_copy(update={"users": users}), updated

    return change_store(folder, change, clock=clock)


def add_user(folder: Path, name: str, email: str, *, clock: Callable[[], datetime] = utc_now) -> StoredUser:
    """Add a user who is not the administrator, and return the user.

    No interface calls it yet. It holds the one-user rule, so the version that adds users keeps it.

    Raises:
        InvalidParameterError: If the name or the email is refused.
        UserLimitReachedError: If the engine has a user and a configured provider allows personal use only.
    """
    checked_name = validate_name(name)
    checked_email = validate_email(email)

    def change(store: ServiceStore) -> tuple[ServiceStore, StoredUser]:
        if store.users and personal_use_provider_configured():
            raise UserLimitReachedError(USER_LIMIT_MESSAGE)
        user = StoredUser(
            user_id=uuid4(), name=checked_name, email=checked_email, administrator=False, created_at=clock()
        )
        return store.model_copy(update={"users": (*store.users, user)}), user

    return change_store(folder, change, clock=clock)


def split_identity(text: str) -> tuple[str, str] | None:
    """Split an SEC identity text into a name and an email, or return ``None`` when it does not split.

    The last word that contains ``@`` is the email, and the words before it are the name, so
    ``"Jane Doe jane@example.com"`` gives ``("Jane Doe", "jane@example.com")``. A text with no such word, with no word
    before it, or whose parts the name and email checks refuse, does not split.
    """
    words = text.split()
    positions = [index for index, word in enumerate(words) if "@" in word]
    if not positions or positions[-1] == 0:
        return None
    position = positions[-1]
    try:
        name = validate_name(" ".join(words[:position]))
        email = validate_email(words[position])
    except InvalidParameterError:
        return None
    return name, email


def adopt_stored_identity(folder: Path, text: str, *, clock: Callable[[], datetime] = utc_now) -> bool:
    """Copy an identity an older database stores into the owner of the default database, when it has none yet.

    The copy happens only when the owner has no name and no email, and only when the text splits
    (:func:`split_identity`). Returns whether the owner's name and email were set.

    Raises:
        ServiceStoreUnreadableError: If the store exists but cannot be read.
        TimeoutError: If another process holds the store's lock for too long.
    """
    parts = split_identity(text)

    def change(store: ServiceStore) -> tuple[ServiceStore, bool]:
        owner = store.owner_of(store.default_database())
        if parts is None or owner.name is not None or owner.email is not None:
            return store, False
        updated = owner.model_copy(update={"name": parts[0], "email": parts[1]})
        users = tuple(updated if item.user_id == owner.user_id else item for item in store.users)
        return store.model_copy(update={"users": users}), True

    return change_store(folder, change, clock=clock)


def build_user_document(user: StoredUser) -> UserDocument:
    """Build the document of one user."""
    return UserDocument(
        user_id=user.user_id,
        name=user.name,
        email=user.email,
        administrator=user.administrator,
        sec_identity_configured=identity_of(user) is not None,
    )


__all__ = [
    "MAX_EMAIL_LENGTH",
    "MAX_NAME_LENGTH",
    "USER_LIMIT_MESSAGE",
    "UserLimitReachedError",
    "add_user",
    "adopt_stored_identity",
    "build_user_document",
    "identity_of",
    "owner_identity",
    "set_name_and_email",
    "split_identity",
    "validate_email",
    "validate_name",
]
