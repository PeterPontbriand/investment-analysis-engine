"""Client registrations: the applications that use the engine service, each with its own token and scopes.

A client registers once with its name, the scopes it asks for and, when it is a web page, its origin. The engine
answers with the client's token once and keeps only its hash. A caller can grant only scopes it holds itself, and only
a client of the administrator can hold ``engine_admin``. The engine cannot tell one program from another: a name is
what the program says it is, so no rule here depends on a client's name.

A client's origin joins the allowed origins of the service, and leaves them when the last client with that origin is
removed. An origin added by hand stays until it is removed by hand or by that last client.
"""

import secrets
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Final
from uuid import UUID, uuid4

from investment_analysis_engine.application.service import add_allowed_origins, remove_allowed_origins
from investment_analysis_engine.application.service_store import (
    ServiceStore,
    StoredClient,
    change_store,
    token_hash,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.scopes import ALL_SCOPES, Scope, ordered_scopes
from investment_analysis_engine.workspace.refresh_records import ORIGIN_API, ORIGIN_COMMAND_LINE, ORIGIN_SCHEDULE
from investment_analysis_engine.workspace_documents.users import (
    ClientDocument,
    ClientListDocument,
    ClientRegisteredDocument,
)

TOKEN_PREFIX: Final = "ian_"
"""The start of every client token, so a person can tell one apart from other secrets."""

TOKEN_BYTES: Final = 32
"""The random bytes in a client token: 43 URL-safe characters after the prefix."""

MAX_CLIENT_NAME_LENGTH: Final = 100
"""The most characters a client's name may have."""

RESERVED_CLIENT_NAMES: Final = frozenset({ORIGIN_API, ORIGIN_COMMAND_LINE, ORIGIN_SCHEDULE})
"""The words the engine writes as the origin of a refresh that no client started; no client may take one."""

COMMAND_LINE_CLIENT_NAME: Final = "command line"
"""The name of the caller when a command acts directly on the store, as the administrator."""


class ClientNotFoundError(LookupError):
    """No client of the user has the ID asked for."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CLIENT_NOT_FOUND


class ScopeNotGrantedError(PermissionError):
    """The caller lacks a scope the request needs, or asked to grant one it does not hold."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SCOPE_NOT_GRANTED


@dataclass(frozen=True)
class Caller:
    """Who makes a request: the user it acts for, the scopes it holds and the name records give it.

    Attributes:
        user_id: The user the caller acts for.
        scopes: The scopes the caller holds.
        name: The name refresh records give a refresh the caller starts.
        operations: The operations the caller may use whatever its scopes, or ``None`` when its scopes decide alone.
            The service's administrator credential uses it, as it opens three operations only.
        computer: The name of the paired computer the request comes from, or ``None`` for a request from this one.
    """

    user_id: UUID
    scopes: frozenset[Scope]
    name: str
    operations: frozenset[str] | None = None
    computer: str | None = None


@dataclass(frozen=True)
class RegisteredClient:
    """A client just registered, with its token, which the engine shows this once."""

    client: StoredClient
    token: str


def new_token() -> str:
    """Return a new client token: the prefix and 43 random URL-safe characters."""
    return TOKEN_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)


def validate_client_name(name: str, *, parameter: str = "name") -> str:
    """Return ``name`` trimmed, or refuse it when it is empty, too long, has a control character or is reserved.

    Raises:
        InvalidParameterError: If the name is refused.
    """
    trimmed = name.strip()
    if not trimmed:
        raise InvalidParameterError("The client name must not be empty.", parameters=(parameter,))
    if len(trimmed) > MAX_CLIENT_NAME_LENGTH:
        raise InvalidParameterError(
            f"The client name must not be longer than {MAX_CLIENT_NAME_LENGTH} characters.", parameters=(parameter,)
        )
    if any(unicodedata.category(character).startswith("C") for character in trimmed):
        raise InvalidParameterError(
            "The client name must not contain line breaks or other control characters.", parameters=(parameter,)
        )
    if trimmed in RESERVED_CLIENT_NAMES:
        raise InvalidParameterError(
            f"The client name must not be {', '.join(sorted(RESERVED_CLIENT_NAMES))}: "
            "the engine uses these words for refreshes that no client started.",
            parameters=(parameter,),
        )
    return trimmed


def _granted(store: ServiceStore, caller: Caller, scopes: tuple[Scope, ...], *, parameter: str) -> tuple[Scope, ...]:
    """Return ``scopes`` in the fixed order once the caller may grant every one of them.

    Raises:
        InvalidParameterError: If no scope is given.
        ScopeNotGrantedError: If the caller lacks a scope it asks to grant, or asks for ``engine_admin`` for a user who
            is not the administrator.
    """
    if not scopes:
        raise InvalidParameterError("At least one scope must be given.", parameters=(parameter,))
    missing = [scope.value for scope in ordered_scopes(frozenset(scopes)) if scope not in caller.scopes]
    if missing:
        raise ScopeNotGrantedError(
            f"A client can be given only scopes the caller holds; missing: {', '.join(missing)}."
        )
    user = store.user(caller.user_id)
    if Scope.ENGINE_ADMIN in scopes and (user is None or not user.administrator):
        raise ScopeNotGrantedError("Only a client of the administrator can hold the scope engine_admin.")
    return ordered_scopes(frozenset(scopes))


def register_client(  # noqa: PLR0913 - each argument is one field of the registration
    folder: Path,
    caller: Caller,
    *,
    name: str,
    scopes: tuple[Scope, ...],
    origin: str | None,
    clock: Callable[[], datetime] = utc_now,
) -> RegisteredClient:
    """Register a client of the caller's user and return it with its token.

    Args:
        folder: The settings folder that holds the store.
        caller: Who registers the client.
        name: The client's name, as the person will see it.
        scopes: The scopes the client asks for.
        origin: The normalized origin of the client's pages, or ``None`` for a client that is not a web page.
        clock: The clock that stamps the registration.

    Raises:
        InvalidParameterError: If the name is refused or no scope is given.
        ScopeNotGrantedError: If the caller cannot grant a scope it asks for.
    """
    checked_name = validate_client_name(name)
    token = new_token()

    def change(store: ServiceStore) -> tuple[ServiceStore, StoredClient]:
        client = StoredClient(
            client_id=uuid4(),
            name=checked_name,
            scopes=_granted(store, caller, scopes, parameter="scopes"),
            origin=origin,
            user_id=caller.user_id,
            token_hash=token_hash(token),
            created_at=clock(),
        )
        return store.model_copy(update={"clients": (*store.clients, client)}), client

    client = change_store(folder, change, clock=clock)
    if origin is not None:
        add_allowed_origins(folder, (origin,))
    return RegisteredClient(client=client, token=token)


def clients_of(store: ServiceStore, user_id: UUID) -> tuple[StoredClient, ...]:
    """Return the clients of the user ``user_id``, oldest first."""
    return tuple(client for client in store.clients if client.user_id == user_id)


def _client(store: ServiceStore, user_id: UUID, client_id: UUID) -> StoredClient:
    client = next(
        (item for item in store.clients if item.client_id == client_id and item.user_id == user_id),
        None,
    )
    if client is None:
        raise ClientNotFoundError(f"No client {client_id} is registered for this user.")
    return client


def change_client_scopes(
    folder: Path,
    caller: Caller,
    client_id: UUID,
    scopes: tuple[Scope, ...],
    *,
    clock: Callable[[], datetime] = utc_now,
) -> StoredClient:
    """Replace the scopes of one client of the caller's user and return the client afterwards.

    Raises:
        ClientNotFoundError: If the user has no such client.
        InvalidParameterError: If no scope is given.
        ScopeNotGrantedError: If the caller cannot grant a scope it asks for.
    """

    def change(store: ServiceStore) -> tuple[ServiceStore, StoredClient]:
        client = _client(store, caller.user_id, client_id)
        updated = client.model_copy(update={"scopes": _granted(store, caller, scopes, parameter="scopes")})
        clients = tuple(updated if item.client_id == client_id else item for item in store.clients)
        return store.model_copy(update={"clients": clients}), updated

    return change_store(folder, change, clock=clock)


def remove_client(
    folder: Path, user_id: UUID, client_id: UUID, *, clock: Callable[[], datetime] = utc_now
) -> StoredClient:
    """Remove one client of the user ``user_id``, so its token stops working, and return it.

    Its origin leaves the allowed origins unless another client has the same origin.

    Raises:
        ClientNotFoundError: If the user has no such client.
    """

    def change(store: ServiceStore) -> tuple[ServiceStore, tuple[StoredClient, bool]]:
        client = _client(store, user_id, client_id)
        remaining = tuple(item for item in store.clients if item.client_id != client_id)
        shared = client.origin is not None and any(item.origin == client.origin for item in remaining)
        return store.model_copy(update={"clients": remaining}), (client, shared)

    client, shared = change_store(folder, change, clock=clock)
    if client.origin is not None and not shared:
        remove_allowed_origins(folder, (client.origin,))
    return client


def caller_of_token(store: ServiceStore, token: str) -> Caller | None:
    """Return the caller a client token stands for, or ``None`` when no client has it.

    Every stored hash is compared in constant time, so the time taken says nothing about which hash came close.
    """
    presented = token_hash(token)
    match: StoredClient | None = None
    for client in store.clients:
        if secrets.compare_digest(presented, client.token_hash):
            match = client
    if match is None:
        return None
    return Caller(user_id=match.user_id, scopes=frozenset(match.scopes), name=match.name)


def administrator_caller(store: ServiceStore, name: str, *, operations: frozenset[str] | None = None) -> Caller:
    """Return a caller that acts for the administrator with every scope, under ``name``."""
    return Caller(user_id=store.administrator().user_id, scopes=frozenset(ALL_SCOPES), name=name, operations=operations)


def build_client_document(client: StoredClient) -> ClientDocument:
    """Build the document of one client; it never holds the token or its hash."""
    return ClientDocument(
        client_id=client.client_id,
        name=client.name,
        scopes=client.scopes,
        origin=client.origin,
        user_id=client.user_id,
        created_at=client.created_at,
    )


def build_client_list_document(clients: tuple[StoredClient, ...]) -> ClientListDocument:
    """Build the document of a user's clients, oldest first."""
    return ClientListDocument(clients=tuple(build_client_document(client) for client in clients))


def build_registered_document(registered: RegisteredClient) -> ClientRegisteredDocument:
    """Build the answer to a registration, which holds the token this once."""
    return ClientRegisteredDocument(client=build_client_document(registered.client), token=registered.token)


__all__ = [
    "COMMAND_LINE_CLIENT_NAME",
    "MAX_CLIENT_NAME_LENGTH",
    "TOKEN_BYTES",
    "TOKEN_PREFIX",
    "Caller",
    "ClientNotFoundError",
    "RegisteredClient",
    "ScopeNotGrantedError",
    "administrator_caller",
    "build_client_document",
    "build_client_list_document",
    "build_registered_document",
    "caller_of_token",
    "change_client_scopes",
    "clients_of",
    "new_token",
    "register_client",
    "remove_client",
    "validate_client_name",
]
