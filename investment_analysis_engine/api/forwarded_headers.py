"""The headers with which a computer tells its Engine host about the app that sent a forwarded request.

The host reads them only from a confirmed computer's credential. They narrow what the request may do and name it in the
records; they never give it more.
"""

from typing import Final
from urllib.parse import unquote

from starlette.requests import Request

from investment_analysis_engine.application.clients import MAX_CLIENT_NAME_LENGTH, Caller
from investment_analysis_engine.core.scopes import Scope

APP_NAME_HEADER: Final = "IAN-App-Name"
"""The registered name of the app that sent the request, percent-encoded."""

APP_SCOPES_HEADER: Final = "IAN-App-Scopes"
"""The scopes the app holds on its own computer, separated by spaces."""


def caller_for_app(caller: Caller, request: Request) -> Caller:
    """Return the caller of a paired computer's request, narrowed to the app that sent it.

    Without a scopes header the request only reads. A caller that is no paired computer is returned as it is.
    """
    if caller.computer is None:
        return caller
    named = request.headers.get(APP_SCOPES_HEADER)
    wanted = {Scope.READ.value} if named is None else set(named.split())
    name = "".join(ch for ch in unquote(request.headers.get(APP_NAME_HEADER, "")) if ch.isprintable()).strip()
    return Caller(
        user_id=caller.user_id,
        scopes=frozenset(scope for scope in caller.scopes if scope.value in wanted),
        name=name[:MAX_CLIENT_NAME_LENGTH] or caller.computer,
        operations=caller.operations,
        computer=caller.computer,
    )


__all__ = ["APP_NAME_HEADER", "APP_SCOPES_HEADER", "caller_for_app"]
