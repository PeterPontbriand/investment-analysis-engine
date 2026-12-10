"""The headers that name the workspace a request uses: ``IAN-Workspace`` and ``IAN-Workspace-Kind``.

A request names its workspace with ``IAN-Workspace``; a request without it uses the user's workspace ``default``. Every
response carries both headers, a failure and a rejected request included, so a client can check which workspace it
is looking at without a second request. ``IAN-Workspace`` is the workspace's name and ``IAN-Workspace-Kind`` is
``user`` or ``sample``. The engine keeps no current workspace: the answer to a request states the workspace that
request named, and a request rejected before its workspace is known states ``default``.
"""

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from investment_analysis_engine.application.service_store import DEFAULT_WORKSPACE_NAME
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind

WORKSPACE_HEADER = "IAN-Workspace"
"""The name of the header that names the workspace, in a request and in every response."""

WORKSPACE_KIND_HEADER = "IAN-Workspace-Kind"
"""The name of the response header that states the kind of the workspace a request used."""

WORKSPACE_STATE_KEY = "ian_workspace"
"""The request state key under which the request's handler records the workspace it used."""


def record_workspace(scope: Scope, name: str, kind: WorkspaceKind) -> None:
    """Record the workspace a request used, for the middleware that states it on the response."""
    scope.setdefault("state", {})[WORKSPACE_STATE_KEY] = (name, kind.value)


def stated_workspace(scope: Scope) -> tuple[str, str]:
    """Return the name and the kind of the workspace a request used; ``default`` when none was recorded."""
    recorded = scope.get("state", {}).get(WORKSPACE_STATE_KEY)
    if isinstance(recorded, tuple) and len(recorded) == 2:  # noqa: PLR2004 - a name and a kind
        return recorded
    return DEFAULT_WORKSPACE_NAME, WorkspaceKind.USER.value


def add_workspace_headers(headers: MutableHeaders, scope: Scope) -> None:
    """State the workspace a request used on a response's headers."""
    name, kind = stated_workspace(scope)
    headers[WORKSPACE_HEADER] = name
    headers[WORKSPACE_KIND_HEADER] = kind


class WorkspaceHeader:
    """ASGI middleware that states the workspace a request used on every response.

    It runs outside the locale negotiation and the request checks, so a request they reject carries the headers too.
    """

    def __init__(self, app: ASGIApp) -> None:
        """Keep the application the middleware wraps."""
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Add the headers to the response start of an HTTP request."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def stating(message: Message) -> None:
            if message["type"] == "http.response.start":
                add_workspace_headers(MutableHeaders(scope=message), scope)
            await send(message)

        await self._app(scope, receive, stating)


__all__ = [
    "WORKSPACE_HEADER",
    "WORKSPACE_KIND_HEADER",
    "WORKSPACE_STATE_KEY",
    "WorkspaceHeader",
    "add_workspace_headers",
    "record_workspace",
    "stated_workspace",
]
