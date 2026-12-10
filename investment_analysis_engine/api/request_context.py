"""The request ID and what the API learns about one request while it runs.

The request log middleware gives each request a :class:`RequestRecord` and makes it the current one for the code that
serves the request, including the threads that run an endpoint. The response writer reads the record to put the request
ID on a failure document and to note the failure's code, so the log line and the status document can name it. Code that
serves no request, such as the command line, sees no record and writes ``request_id`` as null.
"""

import secrets
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Final

from starlette.types import Scope

from investment_analysis_engine.core.failure_codes import FailureReasonCode

REQUEST_ID_HEADER: Final = "IAN-Request-Id"
"""The name of the response header that carries the request ID."""

RECORD_STATE_KEY: Final = "ian_request_record"
"""The request state key under which the middleware keeps the request's record."""

_REQUEST_ID_BYTES: Final = 8
"""The random bytes of a request ID: it is 16 hexadecimal characters."""


@dataclass
class RequestRecord:
    """What is known about one request while it runs.

    Attributes:
        request_id: The ID the engine gave the request.
        reason_code: The code of the failure document the request answered with; ``None`` until one is written.
    """

    request_id: str
    reason_code: FailureReasonCode | None = None


_current: ContextVar[RequestRecord | None] = ContextVar("ian_request_record", default=None)


def new_request_id() -> str:
    """Return a new request ID."""
    return secrets.token_hex(_REQUEST_ID_BYTES)


def current_record() -> RequestRecord | None:
    """Return the record of the request being served, or ``None`` outside a request."""
    return _current.get()


@contextmanager
def serving(record: RequestRecord) -> Iterator[None]:
    """Make ``record`` the current record for the block."""
    token = _current.set(record)
    try:
        yield
    finally:
        _current.reset(token)


def record_of(scope: Scope) -> RequestRecord | None:
    """Return the record the middleware kept on a request's scope, or ``None`` when it kept none."""
    record = scope.get("state", {}).get(RECORD_STATE_KEY)
    return record if isinstance(record, RequestRecord) else None


__all__ = [
    "RECORD_STATE_KEY",
    "REQUEST_ID_HEADER",
    "RequestRecord",
    "current_record",
    "new_request_id",
    "record_of",
    "serving",
]
