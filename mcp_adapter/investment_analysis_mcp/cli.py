"""The ``ian-mcp`` command.

With no command, or with ``serve``, it serves an MCP host over standard input and output; the host starts it this way.
``setup`` registers the adapter with the engine service once and shows the lines for a host's configuration.
``status`` says whether the adapter can reach the engine, with which scopes, and with which sharing settings.
``data-use`` changes the data-use mode, and ``records`` changes whether an MCP host sees the person's own records,
each only after the person types ``yes``.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from collections.abc import Callable, Mapping
from enum import StrEnum
from pathlib import Path, PureWindowsPath
from typing import Any, Final

from investment_analysis_mcp.connection import Connection, connect
from investment_analysis_mcp.data_use import DataUse, read_data_use, write_data_use
from investment_analysis_mcp.engine_client import adapter_version
from investment_analysis_mcp.folders import FolderError, adapter_settings_folder, runtime_folder
from investment_analysis_mcp.records import RecordsAccess, read_records_access, write_records_access
from investment_analysis_mcp.registration import SetupOutcome, set_up
from investment_analysis_mcp.server import SERVER_NAME
from investment_analysis_mcp.transport import run_stdio

SUCCESSFUL_SETUP = frozenset({SetupOutcome.REGISTERED, SetupOutcome.ALREADY_SET_UP})

CONFIRMATION_WORD: Final = "yes"
"""The word the person types to change a sharing setting."""

MODE_EXPLANATIONS: Final = {
    DataUse.SHARE: (
        "In the mode share, the adapter passes every document unchanged, with data whose provider terms allow "
        "personal use only (Yahoo Finance prices, for example).\n"
        "Choose it when your MCP host runs its model on your own computers, or when you accept that this data goes "
        "to a cloud model provider.\n"
    ),
    DataUse.WITHHOLD: (
        "In the mode withhold, the adapter replaces each value whose provider terms allow personal use only with "
        "null, and tells the model which values it replaced.\n"
        "Choose it when your MCP host sends data to a cloud model provider.\n"
    ),
}
"""The two sentences the ``data-use`` command shows for each mode."""

RECORDS_EXPLANATIONS: Final = {
    RecordsAccess.SHARE: (
        "In the setting share, an MCP host can read your watchlists, saved runs and portfolio analyses, including "
        "your holdings with their values and weights, as the adapter's scopes allow.\n"
        "Choose it when your MCP host runs its model on your own computers, or when you accept that this data goes "
        "to a cloud model provider.\n"
    ),
    RecordsAccess.HIDE: (
        "In the setting hide, the adapter offers no tool that reads or returns your watchlists, saved runs or "
        "portfolio analyses.\n"
        "Choose it when your MCP host sends data to a cloud model provider.\n"
    ),
}
"""The two sentences the ``records`` command shows for each setting."""


def shim_path(runtime: Path, *, windows: bool) -> Path:
    """Return the stable shim of ``ian-mcp`` in the ``bin`` folder of the runtime folder."""
    return runtime / "bin" / ("ian-mcp.cmd" if windows else "ian-mcp")


def _fallback_command_path() -> str:
    """Return the full path of this command, for a computer whose runtime folder holds no shim."""
    found = shutil.which("ian-mcp")
    return found if found is not None else str(Path(sys.argv[0]).resolve())


def host_entry(
    workspace: str | None, environ: Mapping[str, str] | None = None, *, windows: bool | None = None
) -> dict[str, Any]:
    """Return the entry that makes an MCP host start the adapter.

    The entry names the shim in the runtime folder's ``bin`` folder, which an engine update keeps in place, never a
    path inside one installed version. On Windows it starts the shim through ``cmd.exe``, so it works whether or not
    the host starts a program through a shell. A computer whose runtime folder holds no shim, such as a Git copy, gets
    the full path of this command.

    Args:
        workspace: The workspace the entry names, or ``None`` for the user's default workspace.
        environ: The environment to read; the process environment when absent.
        windows: Whether the system is Windows; the running system when absent.
    """
    source = os.environ if environ is None else environ
    on_windows = (os.name == "nt") if windows is None else windows
    serve = ["serve"] if workspace is None else ["serve", "--workspace", workspace]
    shim = shim_path(runtime_folder(source, windows=on_windows), windows=on_windows)
    if not shim.is_file():
        return {"command": _fallback_command_path(), "args": serve}
    if on_windows:
        system_root = source.get("SystemRoot") or source.get("SYSTEMROOT") or "C:\\Windows"
        return {
            "command": str(PureWindowsPath(system_root) / "System32" / "cmd.exe"),
            "args": ["/d", "/c", str(shim), *serve],
        }
    return {"command": str(shim), "args": serve}


def host_configuration(workspace: str | None) -> str:
    """Return the JSON lines that make an MCP host start the adapter."""
    return json.dumps({"mcpServers": {SERVER_NAME: host_entry(workspace)}}, indent=2, ensure_ascii=False)


def _write_json(document: dict[str, Any]) -> None:
    """Write ``document`` as one JSON object on standard output."""
    sys.stdout.write(json.dumps(document, ensure_ascii=False) + "\n")


def _parser() -> argparse.ArgumentParser:
    """Return the command's argument parser."""
    parser = argparse.ArgumentParser(prog="ian-mcp", description="MCP adapter for the Investment Analysis Engine.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {adapter_version()}")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="serve an MCP host over standard input and output")
    serve.add_argument("--workspace", help="the workspace to use; the user's default workspace when absent")
    setup = commands.add_parser("setup", help="register the adapter with the engine service once")
    setup.add_argument("--workspace", help="the workspace the shown host configuration names")
    setup.add_argument("--json", action="store_true", help="write one JSON object instead of text")
    status = commands.add_parser("status", help="show whether the adapter can reach the engine service")
    status.add_argument("--workspace", help="the workspace to check; the user's default workspace when absent")
    status.add_argument("--json", action="store_true", help="write one JSON object instead of text")
    data_use = commands.add_parser("data-use", help="show or change the data-use mode")
    data_use.add_argument("--json", action="store_true", help="write one JSON object instead of text")
    data_use.add_argument("mode", nargs="?", choices=[mode.value for mode in DataUse], help="the mode to set")
    records = commands.add_parser("records", help="show or change whether an MCP host sees your own records")
    records.add_argument("--json", action="store_true", help="write one JSON object instead of text")
    records.add_argument(
        "access", nargs="?", choices=[access.value for access in RecordsAccess], help="the setting to keep"
    )
    return parser


def status_lines(connection: Connection) -> list[str]:
    """Return the lines that ``ian-mcp status`` shows for ``connection``."""
    lines = [f"Data-use mode: {connection.data_use.value}", f"Your records: {connection.records.value}"]
    if connection.problem is not None:
        return [f"Not connected ({connection.problem.code.value}): {connection.problem.reason}", *lines]
    scopes = ", ".join(sorted(scope.value for scope in connection.scopes)) or "none"
    return ["Connected to the engine service.", f"Scopes: {scopes}", *lines]


def status_document(connection: Connection) -> dict[str, Any]:
    """Return the object that ``ian-mcp status --json`` writes for ``connection``."""
    return {
        "connected": connection.problem is None,
        "problem": None if connection.problem is None else connection.problem.code.value,
        "scopes": sorted(scope.value for scope in connection.scopes),
        "data_use": connection.data_use.value,
        "records": connection.records.value,
    }


async def _status(workspace: str | None, *, as_json: bool) -> tuple[str, bool]:
    """Connect once, and return the text to write and whether the adapter is connected."""
    connection = await connect(workspace=workspace)
    if connection.client is not None:
        await connection.client.aclose()
    connected = connection.problem is None
    if as_json:
        return json.dumps(status_document(connection), ensure_ascii=False) + "\n", connected
    return "\n".join(status_lines(connection)) + "\n", connected


def change_data_use(folder: Path, requested: str | None, answer: Callable[[str], str]) -> tuple[str, int]:
    """Show or change the data-use mode kept in ``folder``, and return the text to show and the exit code.

    Args:
        folder: The adapter's settings folder.
        requested: The mode to set, or ``None`` to show the current mode.
        answer: Asks the person a question and returns the typed answer.
    """
    current = read_data_use(folder)
    if requested is None:
        return f"Data-use mode: {current.value}\n{MODE_EXPLANATIONS[current]}", 0
    mode = DataUse(requested)
    if mode is current:
        return f"The data-use mode is already {mode.value}.\n", 0
    typed = answer(f"{MODE_EXPLANATIONS[mode]}Type {CONFIRMATION_WORD} to set the data-use mode to {mode.value}: ")
    if typed.strip() != CONFIRMATION_WORD:
        return f"The data-use mode stays {current.value}.\n", 1
    write_data_use(folder, mode)
    return f"The data-use mode is now {mode.value}. Restart the MCP host to use it.\n", 0


def change_records(folder: Path, requested: str | None, answer: Callable[[str], str]) -> tuple[str, int]:
    """Show or change the records setting kept in ``folder``, and return the text to show and the exit code.

    Args:
        folder: The adapter's settings folder.
        requested: The setting to keep, or ``None`` to show the current one.
        answer: Asks the person a question and returns the typed answer.
    """
    current = read_records_access(folder)
    if requested is None:
        return f"Your records: {current.value}\n{RECORDS_EXPLANATIONS[current]}", 0
    access = RecordsAccess(requested)
    if access is current:
        return f"The records setting is already {access.value}.\n", 0
    typed = answer(
        f"{RECORDS_EXPLANATIONS[access]}Type {CONFIRMATION_WORD} to set the records setting to {access.value}: "
    )
    if typed.strip() != CONFIRMATION_WORD:
        return f"The records setting stays {current.value}.\n", 1
    write_records_access(folder, access)
    return f"The records setting is now {access.value}. Restart the MCP host to use it.\n", 0


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code."""
    arguments = _parser().parse_args(argv)
    if arguments.command in (None, "serve"):
        run_stdio(getattr(arguments, "workspace", None))
        return 0
    if arguments.command == "status":
        text, connected = asyncio.run(_status(arguments.workspace, as_json=arguments.json))
        sys.stdout.write(text)
        return 0 if connected else 1
    if arguments.command == "data-use":
        return _data_use_command(arguments.mode, as_json=arguments.json)
    if arguments.command == "records":
        return _records_command(arguments.access, as_json=arguments.json)
    return _setup_command(arguments.workspace, as_json=arguments.json)


def _data_use_command(mode: str | None, *, as_json: bool) -> int:
    """Run ``ian-mcp data-use`` and return its exit code."""
    return _setting_command("data_use", read_data_use, change_data_use, mode, as_json=as_json)


def _records_command(access: str | None, *, as_json: bool) -> int:
    """Run ``ian-mcp records`` and return its exit code."""
    return _setting_command("records", read_records_access, change_records, access, as_json=as_json)


def _setting_command(
    key: str,
    read: Callable[[Path], StrEnum],
    change: Callable[[Path, str | None, Callable[[str], str]], tuple[str, int]],
    requested: str | None,
    *,
    as_json: bool,
) -> int:
    """Run the command of one sharing setting and return its exit code.

    With ``--json`` the command writes no question; it reads the confirmation word from the first line of standard
    input, so that another program can confirm the change for the person who clicked a button.
    """
    try:
        folder = adapter_settings_folder(os.environ)
    except FolderError as error:
        if as_json:
            _write_json({key: None, "changed": False, "detail": str(error)})
        else:
            sys.stderr.write(f"{error}\n")
        return 1
    if not as_json:
        text, code = change(folder, requested, input)
        sys.stdout.write(text)
        return code
    before = read(folder)
    _, code = change(folder, requested, lambda _question: sys.stdin.readline())
    after = read(folder)
    _write_json({key: after.value, "changed": after is not before})
    return code


def _setup_command(workspace: str | None, *, as_json: bool) -> int:
    """Run ``ian-mcp setup`` and return its exit code."""
    try:
        report = set_up(os.environ)
    except FolderError as error:
        if as_json:
            _write_json({"outcome": SetupOutcome.REFUSED.value, "detail": str(error)})
        else:
            sys.stderr.write(f"{error}\n")
        return 1
    succeeded = report.outcome in SUCCESSFUL_SETUP
    if as_json:
        document: dict[str, Any] = {"outcome": report.outcome.value, "detail": report.detail}
        if succeeded:
            document["host_entry"] = host_entry(workspace)
        _write_json(document)
        return 0 if succeeded else 1
    if not succeeded:
        sys.stderr.write(f"{report.detail}\n")
        return 1
    sys.stdout.write(f"{report.detail}\n\nAdd this to your MCP host's configuration:\n\n")
    sys.stdout.write(host_configuration(workspace) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
