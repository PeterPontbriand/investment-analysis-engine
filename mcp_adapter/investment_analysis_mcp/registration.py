"""Registering the adapter as a client of the engine service, once, and reporting its state.

Registration reads the engine's administrator credential once and asks the service for a client named
``MCP adapter`` with scope ``read`` only. The person adds ``analyze`` or ``edit`` later in the desktop application or
with ``ian client scopes``. The token goes to the adapter's token file and nowhere else.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import httpx2

from investment_analysis_mcp.discovery import (
    SUPPORTED_API_VERSION,
    ServiceFile,
    read_administrator_credential,
    read_service_file,
)
from investment_analysis_mcp.engine_client import CLIENT_HEADER, PACKAGE_NAME, adapter_version
from investment_analysis_mcp.folders import adapter_settings_folder, engine_settings_folder
from investment_analysis_mcp.token_store import StoredToken, read_token, write_token

CLIENT_NAME: Final = "MCP adapter"
"""The name the adapter registers under. The desktop application shows it in its client list."""

INITIAL_SCOPES: Final = ("read",)
"""The scopes the adapter asks for at registration."""

REGISTRATION_TIMEOUT_SECONDS: Final = 30.0
"""How long registration waits for each answer of the service."""


class SetupOutcome(StrEnum):
    """What ``ian-mcp setup`` did."""

    REGISTERED = "registered"
    ALREADY_SET_UP = "already_set_up"
    SERVICE_NOT_RUNNING = "service_not_running"
    NO_CREDENTIAL = "no_credential"
    ENGINE_NOT_SUPPORTED = "engine_not_supported"
    REFUSED = "refused"


@dataclass(frozen=True)
class SetupReport:
    """The outcome of setup, with the client it registered or found."""

    outcome: SetupOutcome
    detail: str
    client_id: str | None = None


def _client(service: ServiceFile, token: str, transport: httpx2.BaseTransport | None) -> httpx2.Client:
    """Return an HTTP client of the service that presents ``token``."""
    headers = {"Authorization": f"Bearer {token}", CLIENT_HEADER: f"{PACKAGE_NAME}/{adapter_version()}"}
    return httpx2.Client(
        base_url=service.base_url, headers=headers, timeout=REGISTRATION_TIMEOUT_SECONDS, transport=transport
    )


def set_up(  # noqa: PLR0911 - each return is one setup outcome
    environ: Mapping[str, str], *, transport: httpx2.BaseTransport | None = None
) -> SetupReport:
    """Register the adapter with the running engine service, unless its kept token still works.

    Args:
        environ: The process environment, which may name the settings folders.
        transport: A transport to use instead of the network, for tests.
    """
    engine_folder = engine_settings_folder(environ)
    adapter_folder = adapter_settings_folder(environ)
    service = read_service_file(engine_folder)
    if service is None:
        return SetupReport(
            SetupOutcome.SERVICE_NOT_RUNNING, "No engine service runs. Start it with `ian service start`."
        )
    stored = read_token(adapter_folder)
    try:
        if stored is not None:
            with _client(service, stored.token, transport) as client:
                if client.get("/v1/clients").status_code == 200:
                    return SetupReport(SetupOutcome.ALREADY_SET_UP, "The adapter's token works.", stored.client_id)
        credential = read_administrator_credential(engine_folder)
        if credential is None:
            return SetupReport(SetupOutcome.NO_CREDENTIAL, "The engine service has no administrator credential yet.")
        with _client(service, credential, transport) as client:
            info = client.get("/v1/info")
            versions = info.json().get("api_versions", []) if info.status_code == 200 else []
            if SUPPORTED_API_VERSION not in versions:
                return SetupReport(
                    SetupOutcome.ENGINE_NOT_SUPPORTED,
                    f"The engine service does not serve API {SUPPORTED_API_VERSION}. Update the engine or the adapter.",
                )
            answer = client.post("/v1/clients", json={"name": CLIENT_NAME, "scopes": list(INITIAL_SCOPES)})
    except httpx2.TransportError:
        return SetupReport(
            SetupOutcome.SERVICE_NOT_RUNNING, "The engine service does not answer. Start it with `ian service start`."
        )
    if answer.status_code != 201:
        return SetupReport(SetupOutcome.REFUSED, f"The engine service refused the registration ({answer.status_code}).")
    document = answer.json()
    registered = StoredToken(client_id=document["client"]["client_id"], token=document["token"])
    write_token(adapter_folder, registered)
    return SetupReport(SetupOutcome.REGISTERED, f"Registered as {CLIENT_NAME} with scope read.", registered.client_id)
