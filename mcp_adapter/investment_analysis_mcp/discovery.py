"""Finding the engine service on this computer.

The service writes ``service.json`` to the engine's settings folder once it listens. The file says on which port of
127.0.0.1 it listens and which engine runs. The file can be left over from a process that ended without cleanup, so a
client confirms it with ``GET /v1/info`` before it trusts it.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from investment_analysis_mcp.private_files import read_text_or_none

SERVICE_FILE_NAME: Final = "service.json"
"""The engine's service file, in its settings folder."""

CREDENTIAL_FILE_NAME: Final = "service-credential"
"""The engine's administrator credential, in its settings folder. It opens client registration."""

SERVICE_HOST: Final = "127.0.0.1"
"""The only address the engine service listens on."""

SUPPORTED_API_VERSION: Final = "v1"
"""The API version the adapter speaks."""

REQUIRED_FEATURE: Final = "license_classes"
"""The engine feature the adapter needs: the license marks, from which it withholds personal-use data."""


@dataclass(frozen=True)
class ServiceFile:
    """What the service file says about the running service."""

    port: int
    engine_version: str
    api_versions: tuple[str, ...]

    @property
    def base_url(self) -> str:
        """The URL the service answers at."""
        return f"http://{SERVICE_HOST}:{self.port}"


class ServiceFileError(Exception):
    """The service file exists but cannot be read as a service file."""


def read_service_file(engine_folder: Path) -> ServiceFile | None:
    """Return the service file of ``engine_folder``, or ``None`` when no service has written one.

    Raises:
        ServiceFileError: If the file is not a service file.
    """
    text = read_text_or_none(engine_folder / SERVICE_FILE_NAME)
    if text is None:
        return None
    try:
        document = json.loads(text)
        port = document["port"]
        engine_version = document["engine_version"]
        api_versions = document["api_versions"]
    except (ValueError, KeyError, TypeError) as error:
        raise ServiceFileError(f"{SERVICE_FILE_NAME} is not a service file: {error}") from None
    valid = (
        isinstance(port, int)
        and 1 <= port <= 65535
        and isinstance(engine_version, str)
        and isinstance(api_versions, list)
        and all(isinstance(version, str) for version in api_versions)
    )
    if not valid:
        raise ServiceFileError(f"{SERVICE_FILE_NAME} is not a service file.")
    return ServiceFile(port=port, engine_version=engine_version, api_versions=tuple(api_versions))


def read_administrator_credential(engine_folder: Path) -> str | None:
    """Return the engine's administrator credential, or ``None`` when the service has not made one yet."""
    return read_text_or_none(engine_folder / CREDENTIAL_FILE_NAME)
