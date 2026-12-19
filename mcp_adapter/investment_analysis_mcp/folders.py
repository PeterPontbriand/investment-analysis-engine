"""The folders the adapter reads and writes.

The adapter reads the engine's settings folder to find the engine service. It follows the engine's own rule:
``IAN_CONFIG_DIR`` when it is set, else the per-user settings folder of the engine. A test checks that this rule and the
engine's rule agree. The adapter keeps its own files in a folder of its own.
"""

import os
import sys
from collections.abc import Mapping
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Final

import platformdirs

ENGINE_FOLDER_NAME: Final = "investment-analysis-engine"
"""The name of the engine's per-user settings folder."""

ENGINE_CONFIG_DIR_VARIABLE: Final = "IAN_CONFIG_DIR"
"""The variable that names the engine's settings folder."""

ADAPTER_FOLDER_NAME: Final = "investment-analysis-mcp"
"""The name of the adapter's own per-user settings folder."""

ADAPTER_CONFIG_DIR_VARIABLE: Final = "IAN_MCP_CONFIG_DIR"
"""The variable that names the adapter's own settings folder."""


RUNTIME_FOLDER_NAME: Final = "investment-analysis-engine-runtime"
"""The name of the engine's runtime folder, which holds the stable command shims in its ``bin`` folder."""

RUNTIME_DIR_VARIABLE: Final = "IAN_RUNTIME_DIR"
"""The variable that names the engine's runtime folder."""


class FolderError(Exception):
    """A folder variable holds a path that the adapter refuses."""


def _variable(environ: Mapping[str, str], name: str) -> str | None:
    """Return the value of ``name`` in any letter case, or ``None`` when it is unset or empty."""
    for key in sorted(environ):
        if key.upper() == name and environ[key]:
            return environ[key]
    return None


def _absolute(value: str, name: str) -> Path:
    """Return ``value`` as a resolved path, or raise when it is not absolute on this system."""
    absolute = PureWindowsPath(value).is_absolute() if os.name == "nt" else PurePosixPath(value).is_absolute()
    if not absolute:
        raise FolderError(f"{name} path '{value}' must be an absolute path.")
    return Path(value).resolve()


def engine_settings_folder(environ: Mapping[str, str] | None = None) -> Path:
    """Return the engine's settings folder, which holds the service file and the administrator credential.

    Raises:
        FolderError: If ``IAN_CONFIG_DIR`` is set to a path that is not absolute.
    """
    value = _variable(os.environ if environ is None else environ, ENGINE_CONFIG_DIR_VARIABLE)
    if value is not None:
        return _absolute(value, ENGINE_CONFIG_DIR_VARIABLE)
    return Path(platformdirs.user_config_dir(ENGINE_FOLDER_NAME, appauthor=False, roaming=True))


def adapter_settings_folder(environ: Mapping[str, str] | None = None) -> Path:
    """Return the adapter's own settings folder, which holds its token and its settings.

    Raises:
        FolderError: If ``IAN_MCP_CONFIG_DIR`` is set to a path that is not absolute.
    """
    value = _variable(os.environ if environ is None else environ, ADAPTER_CONFIG_DIR_VARIABLE)
    if value is not None:
        return _absolute(value, ADAPTER_CONFIG_DIR_VARIABLE)
    return Path(platformdirs.user_config_dir(ADAPTER_FOLDER_NAME, appauthor=False, roaming=True))


def runtime_folder(
    environ: Mapping[str, str] | None = None,
    *,
    home: Path | None = None,
    windows: bool | None = None,
    macos: bool | None = None,
) -> Path:
    """Return the engine's runtime folder, by the rule of the install script.

    The rule is ``IAN_RUNTIME_DIR`` when it is set, else the per-user default of the system. A test checks that this
    rule and the install script's rule agree.

    Args:
        environ: The environment to read; the process environment when absent.
        home: The user's home folder; the real one when absent.
        windows: Whether the system is Windows; the running system when absent.
        macos: Whether the system is macOS; the running system when absent.

    Raises:
        FolderError: If ``IAN_RUNTIME_DIR`` is set to a path that is not absolute.
    """
    source = os.environ if environ is None else environ
    on_windows = (os.name == "nt") if windows is None else windows
    on_macos = (sys.platform == "darwin") if macos is None else macos
    user_home = Path.home() if home is None else home
    chosen = source.get(RUNTIME_DIR_VARIABLE, "")
    if chosen:
        path = Path(chosen)
        if not path.is_absolute():
            raise FolderError(f"{RUNTIME_DIR_VARIABLE} path '{chosen}' must be an absolute path.")
        return path
    if on_windows:
        local = source.get("LOCALAPPDATA", "")
        base = Path(local) if local else user_home / "AppData" / "Local"
    elif on_macos:
        base = user_home / "Library" / "Application Support"
    else:
        base = user_home / ".local" / "share"
    return base / RUNTIME_FOLDER_NAME
