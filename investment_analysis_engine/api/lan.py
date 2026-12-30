"""The application served on the local network: the group's routes, a certificate and its own request checks.

The loopback server serves every route to the applications on this computer over plain HTTP. When the Engine has a
group and a private address to listen on, a second server serves this application on that address over TLS. It
serves only the group's status, the backups and state a paired computer copies, and the steps of a pairing. Its
checks differ from the loopback server's in four ways: the ``Host`` header must be the address and port the Engine
listens on, no request may name an ``Origin``, only a paired computer's credential opens a route that needs one,
and the pairing steps open without a token (they are refused unless a person has opened "Add a computer", and a
person confirms the same number on both computers).
"""

import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from investment_analysis_engine.api.checks import CALLER_STATE_KEY
from investment_analysis_engine.api.responses import failure_of
from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.api.workspace_header import WORKSPACE_HEADER
from investment_analysis_engine.application.clients import Caller
from investment_analysis_engine.application.group import GroupCache
from investment_analysis_engine.application.group_documents import LanStatus
from investment_analysis_engine.application.service_store import StoreCache
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.scopes import Scope as ClientScope

GROUP_STATUS_OPERATION: Final = "get_group"
"""The operation that reports the group."""

MEMBER_OPERATIONS: Final = frozenset(
    {GROUP_STATUS_OPERATION, "list_group_backups", "get_group_backup", "get_group_state"}
)
"""Every operation a paired computer's credential opens; all of them only read."""

PUBLIC_OPERATIONS: Final = frozenset({"pairing_hello", "pairing_reveal", "pairing_result"})
"""The operations the local network port opens without a token."""

LAN_OPERATIONS: Final = frozenset({*MEMBER_OPERATIONS, *PUBLIC_OPERATIONS})
"""Every operation the local network port serves."""

PAIRING_CALLER_NAME: Final = "pairing"
"""The name of the caller of a pairing step."""

_BEARER_PREFIX = "bearer "
_WORKSPACE_HEADER_BYTES: Final = WORKSPACE_HEADER.lower().encode("ascii")


@dataclass(frozen=True)
class LanBinding:
    """The private address and port the local network server listens on."""

    address: str
    port: int

    @property
    def host(self) -> str:
        """Return the ``Host`` header value a request must carry."""
        return f"{self.address}:{self.port}"


class LanStatusHolder:
    """What the local network server reports of itself: set by the thread that starts it, read by status calls."""

    def __init__(self) -> None:
        """Start with no report: the service has not tried to listen."""
        self._lock = threading.Lock()
        self._status: LanStatus | None = None

    def set(self, status: LanStatus | None) -> None:
        """Replace the report."""
        with self._lock:
            self._status = status

    def get(self) -> LanStatus | None:
        """Return the report, or ``None`` when the service did not try to listen."""
        with self._lock:
            return self._status


class LanChecks:
    """ASGI middleware of the local network server: the Host, the Origin and the credential, in that order."""

    def __init__(self, app: ASGIApp, *, host: str, folder: Path) -> None:
        """Keep the exact ``Host`` value and the settings folder, whose group says who is paired."""
        self._app = app
        self._host = host
        self._group = GroupCache(folder)
        self._store = StoreCache(folder)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check an HTTP request and pass it on, or answer it with a failure."""
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close"})
            return
        headers = Headers(scope=scope)
        if headers.get("host") != self._host:
            await failure_of(
                FailureReasonCode.HOST_NOT_ALLOWED, "The Host header must name the address and port this Engine uses."
            )(scope, receive, send)
            return
        if headers.get("origin") is not None:
            await failure_of(FailureReasonCode.ORIGIN_NOT_ALLOWED, "Requests from a web page are not allowed.")(
                scope, receive, send
            )
            return
        caller = self._caller(scope, headers)
        if caller is None:
            await failure_of(
                FailureReasonCode.NOT_AUTHENTICATED,
                "A paired computer's credential is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )(scope, receive, send)
            return
        scope.setdefault("state", {})[CALLER_STATE_KEY] = caller
        # A paired computer reads the default user's database only, so a workspace header names nothing here.
        scope["headers"] = [item for item in scope["headers"] if item[0] != _WORKSPACE_HEADER_BYTES]
        await self._app(scope, receive, send)

    def _caller(self, scope: Scope, headers: Headers) -> Caller | None:
        """Return the caller of the request: a pairing step, a paired computer, or ``None``."""
        user_id = self._store.current().administrator().user_id
        if scope["method"] == "POST" and scope["path"] in _PUBLIC_PATHS:
            return Caller(
                user_id=user_id,
                scopes=frozenset({ClientScope.READ}),
                name=PAIRING_CALLER_NAME,
                operations=frozenset({_PUBLIC_PATHS[scope["path"]]}),
            )
        authorization = headers.get("authorization")
        if authorization is None or not authorization.lower().startswith(_BEARER_PREFIX):
            return None
        group = self._group.current()
        member = None if group is None else group.member_of_credential(authorization[len(_BEARER_PREFIX) :].strip())
        if member is None:
            return None
        return Caller(
            user_id=user_id,
            scopes=frozenset({ClientScope.READ}),
            name=member.name,
            operations=MEMBER_OPERATIONS,
        )


_PUBLIC_PATHS: Final = {route.path: route.operation_id for route in ROUTES if route.operation_id in PUBLIC_OPERATIONS}
"""The path of each operation the local network port opens without a token."""


__all__ = [
    "GROUP_STATUS_OPERATION",
    "LAN_OPERATIONS",
    "MEMBER_OPERATIONS",
    "PAIRING_CALLER_NAME",
    "PUBLIC_OPERATIONS",
    "LanBinding",
    "LanChecks",
    "LanStatusHolder",
]
