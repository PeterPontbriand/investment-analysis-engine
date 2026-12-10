"""The request log: a request ID for every request, one log line for each, and the engine's latest error.

``RequestLog`` is the outermost middleware. It gives each request an ID, writes it on the response as
``IAN-Request-Id`` (a rejected request and an unexpected failure included), and writes one INFO line when the request
ends. The line names the request ID, the caller's registered name, the application named by ``IAN-Client``, the
user's ID, the method, the path pattern, the status and
the time taken. The path pattern is the route's template, such as ``/v1/runs/{analysis_run_id}``, so no value from the
path reaches the log. The line never holds a token, a user's name or an email address.

``ServiceActivity`` keeps what ``GET /v1/service`` reports that only requests can tell: when the engine started and the
latest request that failed because of a problem on the engine's side (status 500 or above).
"""

import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from investment_analysis_engine.api.checks import CALLER_STATE_KEY
from investment_analysis_engine.api.client_header import CLIENT_HEADER, parse_client
from investment_analysis_engine.api.request_context import (
    RECORD_STATE_KEY,
    REQUEST_ID_HEADER,
    RequestRecord,
    new_request_id,
    serving,
)
from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.application.clients import Caller
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode

logger = logging.getLogger(__name__)

ERROR_STATUS_FLOOR: Final = 500
"""The lowest status that counts as a problem on the engine's side."""

UNROUTED_PATTERN: Final = "(no route)"
"""The path pattern of a request whose path and method no route serves."""

_UNKNOWN: Final = "-"
_CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]")


def _template_pattern(path: str) -> re.Pattern[str]:
    """Return the expression that matches the paths a route template serves."""
    parts = re.split(r"(\{[a-z_]+\})", path)
    return re.compile("".join("[^/]+" if part.startswith("{") else re.escape(part) for part in parts))


_PATTERNS: Final = tuple((route.method, route.path, _template_pattern(route.path)) for route in ROUTES)


def path_pattern(method: str, path: str) -> str:
    """Return the route template that serves ``method`` and ``path``, or :data:`UNROUTED_PATTERN` when none does."""
    for route_method, template, pattern in _PATTERNS:
        if route_method == method and pattern.fullmatch(path) is not None:
            return template
    return UNROUTED_PATTERN


def _plain(text: str) -> str:
    """Return ``text`` on one line, so a value a client chose cannot start a new log line."""
    return _CONTROL.sub("?", text)


@dataclass(frozen=True)
class LatestError:
    """The latest request that failed because of a problem on the engine's side."""

    reason_code: FailureReasonCode
    occurred_at: datetime
    request_id: str


class ServiceActivity:
    """What the engine learns from the requests it serves, shared by every request thread."""

    def __init__(self) -> None:
        """Start the clock: the engine serves from now."""
        self.started_at = utc_now()
        self._lock = threading.Lock()
        self._latest_error: LatestError | None = None

    def note_error(self, error: LatestError) -> None:
        """Keep ``error`` as the latest error."""
        with self._lock:
            self._latest_error = error

    @property
    def latest_error(self) -> LatestError | None:
        """The latest request that failed because of a problem on the engine's side, or ``None``."""
        with self._lock:
            return self._latest_error


class RequestLog:
    """ASGI middleware that identifies, times and logs every HTTP request."""

    def __init__(self, app: ASGIApp, *, activity: ServiceActivity) -> None:
        """Keep the application the middleware wraps and the activity it feeds."""
        self._app = app
        self._activity = activity

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve an HTTP request under a new request ID; pass every other scope on untouched."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        record = RequestRecord(request_id=new_request_id())
        scope.setdefault("state", {})[RECORD_STATE_KEY] = record
        started = time.perf_counter()
        status = 500

        async def identified(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = record.request_id
            await send(message)

        try:
            with serving(record):
                await self._app(scope, receive, identified)
        except BaseException:
            self._finish(scope, record, 500, started)
            raise
        self._finish(scope, record, status, started)

    def _finish(self, scope: Scope, record: RequestRecord, status: int, started: float) -> None:
        """Write the request's log line and note the request when it failed on the engine's side."""
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        caller = scope.get("state", {}).get(CALLER_STATE_KEY)
        who, user = (_plain(caller.name), str(caller.user_id)) if isinstance(caller, Caller) else (_UNKNOWN, _UNKNOWN)
        method = _plain(str(scope.get("method", _UNKNOWN)))
        named = parse_client(Headers(scope=scope).get(CLIENT_HEADER))
        logger.info(
            "request %s client=%s app=%s user=%s %s %s -> %d in %d ms",
            record.request_id,
            who,
            _UNKNOWN if named is None else f"{named[0]}/{named[1]}",
            user,
            method,
            path_pattern(method, str(scope.get("path", ""))),
            status,
            elapsed_ms,
        )
        if status >= ERROR_STATUS_FLOOR:
            code = record.reason_code or FailureReasonCode.EXECUTION_ERROR
            self._activity.note_error(LatestError(code, utc_now(), record.request_id))


__all__ = [
    "ERROR_STATUS_FLOOR",
    "UNROUTED_PATTERN",
    "LatestError",
    "RequestLog",
    "ServiceActivity",
    "path_pattern",
]
