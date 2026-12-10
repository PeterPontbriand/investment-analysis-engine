"""The headers that state which workspace and which database answered: ``IAN-Workspace`` and ``IAN-Database``.

``IAN-Workspace`` is ``user`` or ``sample``. ``IAN-Database`` names the registry entry of the database the request used;
it is ``default`` until several databases exist. Every response carries both, a failure and a rejected request
included, so a client can check which workspace it is looking at without a second request. A response without the
workspace header comes from an engine that has no sample workspace. The workspace is read when the response starts,
after the handler has run, so the answer to a switch already states the workspace it switched to.
"""

from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from investment_analysis_engine.application.service_store import DEFAULT_DATABASE_NAME
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind, active_workspace

WORKSPACE_HEADER = "IAN-Workspace"
"""The name of the header that states the workspace."""

DATABASE_HEADER = "IAN-Database"
"""The name of the header that names the database, in a request and in every response."""


def _stated_workspace(settings: ProjectSettings) -> str:
    """Return the active workspace's name; when the database cannot be read at all, the user's own.

    A response whose database cannot be read is itself a database failure, so nothing was read or written in either
    workspace; the header must still be present.
    """
    try:
        return active_workspace(settings).value
    except DatabaseError:
        return WorkspaceKind.USER.value


def add_workspace_header(headers: MutableHeaders, settings: ProjectSettings) -> None:
    """State the active workspace and the database on a response's headers."""
    headers[WORKSPACE_HEADER] = _stated_workspace(settings)
    headers[DATABASE_HEADER] = DEFAULT_DATABASE_NAME


class WorkspaceHeader:
    """ASGI middleware that states the active workspace and the database on every response.

    It runs outside the locale negotiation and the request checks, so a request they reject carries the header too.
    """

    def __init__(self, app: ASGIApp, *, settings: ProjectSettings) -> None:
        """Keep the application the middleware wraps and the settings that locate the database."""
        self._app = app
        self._settings = settings

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Add the header to the response start of an HTTP request."""
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def stating(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers[WORKSPACE_HEADER] = await run_in_threadpool(_stated_workspace, self._settings)
                headers[DATABASE_HEADER] = DEFAULT_DATABASE_NAME
            await send(message)

        await self._app(scope, receive, stating)


__all__ = ["DATABASE_HEADER", "WORKSPACE_HEADER", "WorkspaceHeader", "add_workspace_header"]
