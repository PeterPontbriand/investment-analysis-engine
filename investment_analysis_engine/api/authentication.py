"""Who a bearer token stands for: the caller a request acts as, with the user, the scopes and the name it records.

Two servers serve the API. ``ian serve`` prints one token at each launch; it stands for the administrator with every
scope, under the name ``api``. The engine service keeps an administrator credential in its settings folder and accepts
the tokens of registered clients. The credential opens only client registration, the engine description, the
status and the service stop, so an application registers once and then uses its own token, which records its name.
"""

import logging
import secrets
from collections.abc import Callable
from pathlib import Path
from typing import Final

from investment_analysis_engine.application.backup_copies import BackupCopyError
from investment_analysis_engine.application.clients import Caller, administrator_caller, caller_of_token
from investment_analysis_engine.application.engine_host import (
    REQUEST_OPERATIONS,
    backup_key_caller,
    caller_of_credential,
)
from investment_analysis_engine.application.host_connection import CONNECTIONS_PATH, read_connection
from investment_analysis_engine.application.host_move import ROLE_PATH
from investment_analysis_engine.application.service_store import StoreCache
from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.workspace.refresh_records import ORIGIN_API

logger = logging.getLogger(__name__)

type Authenticator = Callable[[str], Caller | None]
"""Returns the caller a presented bearer token stands for, or ``None`` when the token opens nothing."""

CREDENTIAL_CALLER_NAME: Final = "administrator credential"
"""The name of the caller that presents the service's administrator credential."""

CREDENTIAL_OPERATIONS: Final = frozenset(
    {"register_client", "get_info", "get_service_status", "get_host_work", "stop_service"}
)
"""The operations the service's administrator credential opens: client registration, the description, the status and
the stop."""


def launch_token_authenticator(token: str, folder: Path) -> Authenticator:
    """Return the authenticator of ``ian serve``: its launch token stands for the administrator with every scope.

    ``folder`` is the settings folder whose service store names the administrator; the store is created when there is
    none.
    """
    expected = token.encode("utf-8")
    cache = StoreCache(folder)

    def authenticate(presented: str) -> Caller | None:
        if not secrets.compare_digest(presented.encode("utf-8"), expected):
            return None
        return administrator_caller(cache.current(), ORIGIN_API)

    return authenticate


def service_authenticator(credential: str, folder: Path) -> Authenticator:
    """Return the authenticator of the engine service: its administrator credential and the registered clients' tokens.

    The store is read again only when its file changes, so a client registered or removed by a command applies to the
    next request.
    """
    expected = credential.encode("utf-8")
    cache = StoreCache(folder)

    def authenticate(presented: str) -> Caller | None:
        store = cache.current()
        if secrets.compare_digest(presented.encode("utf-8"), expected):
            return administrator_caller(store, CREDENTIAL_CALLER_NAME, operations=CREDENTIAL_OPERATIONS)
        return (
            caller_of_token(store, presented)
            or caller_of_credential(folder, store, presented)
            or backup_key_caller(store, _connected_key(folder), presented)
        )

    return authenticate


def _connected_key(folder: Path) -> str | None:
    """Return the backup key of the Engine host this computer is connected to, whose copies it offers."""
    try:
        connection = read_connection(folder)
    except BackupCopyError as exc:
        logger.warning("%s", exc)
        return None
    return None if connection is None else connection.backup_key


def open_request_caller(folder: Path) -> Callable[[str, str], Caller | None]:
    """Return who a request without a token stands for: a computer that asks to connect, for those two calls only."""
    cache = StoreCache(folder)

    def open_caller(method: str, path: str) -> Caller | None:
        asks = method == "POST" and path == CONNECTIONS_PATH
        reads = method == "GET" and (path.startswith(f"{CONNECTIONS_PATH}/") or path == ROLE_PATH)
        if not (asks or reads):
            return None
        return Caller(
            user_id=cache.current().administrator().user_id,
            scopes=frozenset({Scope.READ}),
            name="asking computer",
            operations=REQUEST_OPERATIONS,
        )

    return open_caller


__all__ = [
    "CREDENTIAL_CALLER_NAME",
    "CREDENTIAL_OPERATIONS",
    "Authenticator",
    "launch_token_authenticator",
    "open_request_caller",
    "service_authenticator",
]
