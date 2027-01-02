"""The checks every request passes before routing: Host, Origin, the preflight answer and the bearer token.

The bearer token names the caller: the checks store it in the request state, and each endpoint checks that the
caller holds the scope its route needs.
"""

from collections.abc import Callable, Collection
from typing import Final

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from investment_analysis_engine.api.authentication import Authenticator
from investment_analysis_engine.api.origins import normalize_origin
from investment_analysis_engine.api.responses import failure_of
from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.application.clients import Caller
from investment_analysis_engine.core.failure_codes import FailureReasonCode

PREFLIGHT_MAX_AGE_SECONDS = 600
"""How long a browser may reuse a preflight answer."""

PREFLIGHT_ALLOWED_METHODS = ", ".join(dict.fromkeys(route.method for route in ROUTES))
"""The methods a preflight allows: exactly those the route table declares, in the order it first uses them."""

PREFLIGHT_ALLOWED_HEADERS = "Authorization, Content-Type, Accept-Language, IAN-Workspace, IAN-Client"
"""The request headers a preflight allows: the bearer token, a body's type, the language wanted, the workspace and the
client."""

EXPOSED_HEADERS = "WWW-Authenticate, IAN-Workspace, IAN-Workspace-Kind, IAN-Request-Id"
"""The response headers a page from an allowed origin may read."""

ORIGIN_STATE_KEY: Final = "accepted_origin"
"""The key of the request state under which the origin the checks accepted is stored."""

CALLER_STATE_KEY: Final = "caller"
"""The key of the request state under which the caller the bearer token names is stored."""

_BEARER_PREFIX = "bearer "


class RequestChecks:
    """ASGI middleware that rejects a request before any route sees it.

    The checks run in a fixed order: the ``Host`` header, then the ``Origin`` header, then the answer to a preflight
    (an ``OPTIONS`` request from an allowed origin that carries ``Access-Control-Request-Method``), then the bearer
    token. A request that fails none of them is passed on, with its caller in the request state.
    """

    def __init__(  # noqa: PLR0913 - each argument is one part of what the checks need
        self,
        app: ASGIApp,
        *,
        authenticate: Authenticator,
        port: int,
        allowed_origins: Callable[[], Collection[str]],
        open_caller: Callable[[str, str], Caller | None] = lambda _method, _path: None,
        notice_peer: Callable[[Caller, Headers], bool] = lambda _caller, _headers: False,
    ) -> None:
        """Keep the authenticator, the exact ``Host`` values of the loopback binding and the source of the origins.

        ``allowed_origins`` returns the normalized origins; it is called for each request that carries an ``Origin``,
        so a service picks up a change to its list without a restart. ``open_caller`` returns the caller of a request
        that needs no token, by its method and path, or ``None``; it is asked only for a request with neither an
        ``Origin``
        nor an ``Authorization`` header. ``notice_peer`` reads what an authenticated computer says about itself; when
        it returns ``True``, this server no longer accepts that computer and answers as for a wrong token.
        """
        self._app = app
        self._authenticate = authenticate
        self._hosts = frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})
        self._origins = allowed_origins
        self._open_caller = open_caller
        self._notice_peer = notice_peer

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check an HTTP request and pass it on, or answer it with a failure."""
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close"})
            return
        headers = Headers(scope=scope)
        if headers.get("host") not in self._hosts:
            response = failure_of(
                FailureReasonCode.HOST_NOT_ALLOWED,
                "The Host header must name this server's loopback address and port.",
            )
            await response(scope, receive, send)
            return
        origin = headers.get("origin")
        if origin is not None:
            canonical = normalize_origin(origin)
            if canonical is None or canonical not in self._origins():
                response = failure_of(
                    FailureReasonCode.ORIGIN_NOT_ALLOWED, "Requests from this origin are not allowed."
                )
                await response(scope, receive, send)
                return
        if origin is not None:
            scope.setdefault("state", {})[ORIGIN_STATE_KEY] = origin
        reply = send if origin is None else _with_cors_headers(send, origin)
        if origin is not None and scope["method"] == "OPTIONS" and "access-control-request-method" in headers:
            preflight = Response(
                status_code=204,
                headers={
                    "Access-Control-Allow-Methods": PREFLIGHT_ALLOWED_METHODS,
                    "Access-Control-Allow-Headers": PREFLIGHT_ALLOWED_HEADERS,
                    "Access-Control-Max-Age": str(PREFLIGHT_MAX_AGE_SECONDS),
                    "Cache-Control": "no-store",
                },
            )
            await preflight(scope, receive, reply)
            return
        caller = self._caller(headers.get("authorization"))
        if caller is None and origin is None and "authorization" not in headers:
            caller = self._open_caller(scope["method"], scope["path"])
        if caller is not None and self._notice_peer(caller, headers):
            caller = None
        if caller is None:
            response = failure_of(
                FailureReasonCode.NOT_AUTHENTICATED,
                "A valid bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, reply)
            return
        scope.setdefault("state", {})[CALLER_STATE_KEY] = caller
        await self._app(scope, receive, reply)

    def _caller(self, authorization: str | None) -> Caller | None:
        """Return the caller the ``Authorization`` header's bearer token stands for, or ``None``."""
        if authorization is None or not authorization.lower().startswith(_BEARER_PREFIX):
            return None
        presented = authorization[len(_BEARER_PREFIX) :].strip()
        return self._authenticate(presented) if presented else None


def add_cors_headers(headers: MutableHeaders, origin: str) -> None:
    """Add the headers an allowed origin needs: the origin echoed, ``Origin`` added to ``Vary``, the exposed headers."""
    headers["Access-Control-Allow-Origin"] = origin
    headers.append("Vary", "Origin")
    headers["Access-Control-Expose-Headers"] = EXPOSED_HEADERS


def _with_cors_headers(send: Send, origin: str) -> Send:
    """Wrap ``send`` so the response start carries the headers an allowed origin needs."""

    async def wrapped(message: Message) -> None:
        if message["type"] == "http.response.start":
            add_cors_headers(MutableHeaders(scope=message), origin)
        await send(message)

    return wrapped


__all__ = [
    "CALLER_STATE_KEY",
    "EXPOSED_HEADERS",
    "ORIGIN_STATE_KEY",
    "PREFLIGHT_ALLOWED_HEADERS",
    "PREFLIGHT_ALLOWED_METHODS",
    "PREFLIGHT_MAX_AGE_SECONDS",
    "RequestChecks",
    "add_cors_headers",
]
