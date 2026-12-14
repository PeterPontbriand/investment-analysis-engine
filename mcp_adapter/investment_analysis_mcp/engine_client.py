"""Calling the engine service over its local HTTP API."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import metadata
from typing import Any, Final
from urllib.parse import quote

import httpx2

from investment_analysis_mcp.operations import Operation

PACKAGE_NAME: Final = "investment-analysis-mcp"
"""The distribution name of the adapter."""

CLIENT_HEADER: Final = "IAN-Client"
"""The header that names the calling program and its version to the engine."""

WORKSPACE_HEADER: Final = "IAN-Workspace"
"""The header that names the workspace a request uses."""

REQUEST_TIMEOUT_SECONDS: Final = 120.0
"""How long the adapter waits for one answer. An analysis that fetches provider data can take tens of seconds."""


def adapter_version() -> str:
    """Return the installed version of the adapter."""
    return metadata.version(PACKAGE_NAME)


@dataclass(frozen=True)
class EngineAnswer:
    """One answer of the engine: its status and its JSON document, or its text when it sent no JSON."""

    status: int
    document: Any
    text: str

    @property
    def succeeded(self) -> bool:
        """Whether the engine answered with a 2xx status."""
        return 200 <= self.status < 300


def operation_request(operation: Operation, arguments: Mapping[str, Any]) -> tuple[str, dict[str, str], Any]:
    """Return the path, the query and the JSON body that call ``operation`` with ``arguments``.

    A path parameter is quoted so that it stays one path segment. Query values are sent as text, as the engine's
    description types them.
    """
    path = operation.path
    for name in operation.path_parameters:
        path = path.replace("{" + name + "}", quote(str(arguments[name]), safe=""))
    query = {
        name: _query_text(arguments[name])
        for name in operation.query_parameters
        if name in arguments and arguments[name] is not None
    }
    body: Any = None
    if operation.body_parameters is not None:
        body = {name: arguments[name] for name in operation.body_parameters if name in arguments}
    return path, query, body


def _query_text(value: Any) -> str:
    """Return a query value as the text the engine reads."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class EngineClient:
    """An HTTP client of one engine service, acting with one token."""

    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        workspace: str | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """Prepare a client; it opens no connection until the first request.

        Args:
            base_url: The service's URL, such as ``http://127.0.0.1:8123``.
            token: The bearer token the client presents.
            workspace: The workspace every request names, or ``None`` for the user's default workspace.
            transport: A transport to use instead of the network, for tests.
        """
        headers = {"Authorization": f"Bearer {token}", CLIENT_HEADER: f"{PACKAGE_NAME}/{adapter_version()}"}
        if workspace is not None:
            headers[WORKSPACE_HEADER] = workspace
        self._client = httpx2.AsyncClient(
            base_url=base_url, headers=headers, timeout=REQUEST_TIMEOUT_SECONDS, transport=transport
        )

    async def request(
        self, method: str, path: str, *, query: Mapping[str, str] | None = None, body: Any = None
    ) -> EngineAnswer:
        """Send one request and return the engine's answer.

        Raises:
            httpx2.TransportError: If the service does not answer.
        """
        response = await self._client.request(method, path, params=dict(query or {}), json=body)
        text = response.text
        try:
            document = json.loads(text) if text else None
        except ValueError:
            document = None
        return EngineAnswer(status=response.status_code, document=document, text=text)

    async def call(self, operation: Operation, arguments: Mapping[str, Any]) -> EngineAnswer:
        """Call one operation with a tool's arguments."""
        path, query, body = operation_request(operation, arguments)
        return await self.request(operation.method, path, query=query, body=body)

    async def aclose(self) -> None:
        """Close the client's connections."""
        await self._client.aclose()
