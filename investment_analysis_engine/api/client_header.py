"""The ``IAN-Client`` request header: the name and version of the application that sends a request.

A client sends ``IAN-Client: <name>/<version>``, such as ``desktop/1.2.0``. The header is optional. The engine never
refuses a request for it: a missing header and a value that does not follow the form are both ignored. A valid value
is kept on the request state and written to the debug log, so a person who diagnoses a problem can see which
application made a request.
"""

import logging
import re
from typing import Final

from starlette.requests import Request

CLIENT_HEADER: Final = "IAN-Client"
"""The name of the request header."""

CLIENT_STATE_KEY: Final = "ian_client"
"""The request state key under which a valid value is kept, as a ``(name, version)`` pair."""

_CLIENT_PATTERN: Final = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]{0,63})/([A-Za-z0-9][A-Za-z0-9._+-]{0,63})")

logger = logging.getLogger(__name__)


def parse_client(value: str | None) -> tuple[str, str] | None:
    """Return the name and the version a header value states, or ``None`` for a missing or malformed value."""
    if value is None:
        return None
    match = _CLIENT_PATTERN.fullmatch(value.strip())
    return None if match is None else (match.group(1), match.group(2))


def record_client(request: Request) -> None:
    """Keep the client a request names on its state, and write it to the debug log; nothing is refused."""
    client = parse_client(request.headers.get(CLIENT_HEADER))
    if client is None:
        return
    request.scope.setdefault("state", {})[CLIENT_STATE_KEY] = client
    logger.debug("A request came from the client %s, version %s.", client[0], client[1])


__all__ = ["CLIENT_HEADER", "CLIENT_STATE_KEY", "parse_client", "record_client"]
