"""Connecting the adapter to the engine service when the host starts it.

The adapter finds the service, checks that it serves the API version the adapter speaks, and reads the scopes of its
own client. When a step fails, the adapter still starts, so that every tool can tell the host what is wrong.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace

import httpx2

from investment_analysis_mcp.adapter_failures import AdapterFailureCode
from investment_analysis_mcp.data_use import DataUse, read_data_use
from investment_analysis_mcp.discovery import (
    REQUIRED_FEATURE,
    SUPPORTED_API_VERSION,
    ServiceFileError,
    read_service_file,
)
from investment_analysis_mcp.engine_client import EngineClient
from investment_analysis_mcp.folders import FolderError, adapter_settings_folder, engine_settings_folder
from investment_analysis_mcp.records import RecordsAccess, read_records_access
from investment_analysis_mcp.token_store import TokenFileError, read_token
from investment_analysis_mcp.tool_selection import Scope


@dataclass(frozen=True)
class ConnectionProblem:
    """Why the adapter cannot reach the engine, as a code and a sentence for the investor."""

    code: AdapterFailureCode
    reason: str


@dataclass(frozen=True)
class Connection:
    """The adapter's link to the engine, or the problem that stopped it, and the person's two sharing settings."""

    client: EngineClient | None
    scopes: frozenset[Scope]
    problem: ConnectionProblem | None
    data_use: DataUse = DataUse.WITHHOLD
    records: RecordsAccess = RecordsAccess.HIDE


START_SERVICE_HINT = "Start the engine service with `ian service start`, then restart the MCP host."
SET_UP_HINT = "Run `ian-mcp setup`, then restart the MCP host."


def _problem(code: AdapterFailureCode, reason: str) -> Connection:
    """Return a connection that failed for ``reason``."""
    return Connection(client=None, scopes=frozenset(), problem=ConnectionProblem(code, reason))


def engine_problem(document: object) -> str | None:
    """Return why the adapter cannot use the engine that answered ``document`` from ``/v1/info``, or ``None``.

    The adapter needs API ``v1`` and the engine feature that marks license classes, so that it can withhold
    personal-use data.
    """
    info = document if isinstance(document, dict) else {}
    found = f"version {info['engine_version']}" if "engine_version" in info else "of an unknown version"
    if SUPPORTED_API_VERSION not in info.get("api_versions", []):
        return (
            f"The engine service ({found}) does not serve API {SUPPORTED_API_VERSION}. Update the engine or the "
            "adapter."
        )
    if REQUIRED_FEATURE not in info.get("features", []):
        return (
            f"The engine service ({found}) does not mark the license classes of its data, so the adapter cannot "
            "withhold personal-use data. Update the engine to the version of the adapter."
        )
    return None


async def connect(
    *,
    workspace: str | None = None,
    environ: Mapping[str, str] | None = None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> Connection:
    """Find the engine service and return the adapter's connection to it, with the person's records setting.

    A connection that failed keeps the setting too, so that the adapter offers the same tools either way.

    Args:
        workspace: The workspace every request names, or ``None`` for the user's default workspace.
        environ: The process environment, which may name the settings folders.
        transport: A transport to use instead of the network, for tests.
    """
    environment = os.environ if environ is None else environ
    connection = await _connect(workspace=workspace, environment=environment, transport=transport)
    try:
        folder = adapter_settings_folder(environment)
    except FolderError:
        return connection
    return replace(connection, records=read_records_access(folder))


async def _connect(  # noqa: PLR0911 - each return is one documented connection problem
    *,
    workspace: str | None = None,
    environment: Mapping[str, str],
    transport: httpx2.AsyncBaseTransport | None,
) -> Connection:
    """Find the engine service and return the connection, without the records setting."""
    try:
        engine_folder = engine_settings_folder(environment)
        adapter_folder = adapter_settings_folder(environment)
        stored = read_token(adapter_folder)
        service = read_service_file(engine_folder)
    except (FolderError, TokenFileError, ServiceFileError) as error:
        return _problem(AdapterFailureCode.ADAPTER_NOT_SET_UP, f"{error} {SET_UP_HINT}")
    if stored is None:
        return _problem(AdapterFailureCode.ADAPTER_NOT_SET_UP, f"The adapter has no token yet. {SET_UP_HINT}")
    if service is None:
        return _problem(AdapterFailureCode.SERVICE_NOT_RUNNING, f"No engine service runs. {START_SERVICE_HINT}")
    client = EngineClient(service.base_url, stored.token, workspace=workspace, transport=transport)
    try:
        info = await client.request("GET", "/v1/info")
        clients = await client.request("GET", "/v1/clients") if info.succeeded else info
    except httpx2.TransportError:
        await client.aclose()
        return _problem(
            AdapterFailureCode.SERVICE_NOT_RUNNING, f"The engine service does not answer. {START_SERVICE_HINT}"
        )
    if info.status == 401 or clients.status == 401:
        await client.aclose()
        return _problem(
            AdapterFailureCode.ADAPTER_NOT_SET_UP, f"The engine no longer accepts the adapter's token. {SET_UP_HINT}"
        )
    unsupported = engine_problem(info.document if info.succeeded else None)
    if unsupported is not None:
        await client.aclose()
        return _problem(AdapterFailureCode.ENGINE_NOT_SUPPORTED, unsupported)
    return Connection(
        client=client,
        scopes=_own_scopes(clients.document, stored.client_id),
        problem=None,
        data_use=read_data_use(adapter_folder),
    )


def _own_scopes(document: object, client_id: str) -> frozenset[Scope]:
    """Return the scopes of the adapter's own client in a client list, or no scope when it is not listed."""
    if not isinstance(document, dict):
        return frozenset()
    for item in document.get("clients", []):
        if isinstance(item, dict) and item.get("client_id") == client_id:
            known = {scope.value for scope in Scope}
            return frozenset(Scope(name) for name in item.get("scopes", []) if name in known)
    return frozenset()
