"""The ``ian-mcp`` command.

With no command, or with ``serve``, it serves an MCP host over standard input and output; the host starts it this way.
``setup`` registers the adapter with the engine service once and shows the lines for a host's configuration.
``status`` says whether the adapter can reach the engine, with which scopes, and in which data-use mode.
``data-use`` changes the data-use mode, only after the person types ``yes``.
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final

from investment_analysis_mcp.connection import Connection, connect
from investment_analysis_mcp.data_use import DataUse, read_data_use, write_data_use
from investment_analysis_mcp.engine_client import adapter_version
from investment_analysis_mcp.folders import FolderError, adapter_settings_folder
from investment_analysis_mcp.registration import SetupOutcome, set_up
from investment_analysis_mcp.server import SERVER_NAME
from investment_analysis_mcp.transport import run_stdio

SUCCESSFUL_SETUP = frozenset({SetupOutcome.REGISTERED, SetupOutcome.ALREADY_SET_UP})

CONFIRMATION_WORD: Final = "yes"
"""The word the person types to change the data-use mode."""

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


def _command_path() -> str:
    """Return the full path of this command, for a host's configuration."""
    found = shutil.which("ian-mcp")
    return found if found is not None else str(Path(sys.argv[0]).resolve())


def host_configuration(workspace: str | None) -> str:
    """Return the JSON lines that make an MCP host start the adapter."""
    arguments = ["serve"] if workspace is None else ["serve", "--workspace", workspace]
    entry = {"command": _command_path(), "args": arguments}
    return json.dumps({"mcpServers": {SERVER_NAME: entry}}, indent=2, ensure_ascii=False)


def _parser() -> argparse.ArgumentParser:
    """Return the command's argument parser."""
    parser = argparse.ArgumentParser(prog="ian-mcp", description="MCP adapter for the Investment Analysis Engine.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {adapter_version()}")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="serve an MCP host over standard input and output")
    serve.add_argument("--workspace", help="the workspace to use; the user's default workspace when absent")
    setup = commands.add_parser("setup", help="register the adapter with the engine service once")
    setup.add_argument("--workspace", help="the workspace the shown host configuration names")
    status = commands.add_parser("status", help="show whether the adapter can reach the engine service")
    status.add_argument("--workspace", help="the workspace to check; the user's default workspace when absent")
    data_use = commands.add_parser("data-use", help="show or change the data-use mode")
    data_use.add_argument("mode", nargs="?", choices=[mode.value for mode in DataUse], help="the mode to set")
    return parser


def status_lines(connection: Connection) -> list[str]:
    """Return the lines that ``ian-mcp status`` shows for ``connection``."""
    lines = [f"Data-use mode: {connection.data_use.value}"]
    if connection.problem is not None:
        return [f"Not connected ({connection.problem.code.value}): {connection.problem.reason}", *lines]
    scopes = ", ".join(sorted(scope.value for scope in connection.scopes)) or "none"
    return ["Connected to the engine service.", f"Scopes: {scopes}", *lines]


async def _status(workspace: str | None) -> tuple[list[str], bool]:
    """Connect once, and return the status lines and whether the adapter is connected."""
    connection = await connect(workspace=workspace)
    if connection.client is not None:
        await connection.client.aclose()
    return status_lines(connection), connection.problem is None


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


def main(argv: list[str] | None = None) -> int:  # noqa: PLR0911 - each return is one command's exit code
    """Run the command and return its exit code."""
    arguments = _parser().parse_args(argv)
    if arguments.command in (None, "serve"):
        run_stdio(getattr(arguments, "workspace", None))
        return 0
    if arguments.command == "status":
        lines, connected = asyncio.run(_status(arguments.workspace))
        sys.stdout.write("\n".join(lines) + "\n")
        return 0 if connected else 1
    if arguments.command == "data-use":
        try:
            folder = adapter_settings_folder(os.environ)
        except FolderError as error:
            sys.stderr.write(f"{error}\n")
            return 1
        text, code = change_data_use(folder, arguments.mode, input)
        sys.stdout.write(text)
        return code
    try:
        report = set_up(os.environ)
    except FolderError as error:
        sys.stderr.write(f"{error}\n")
        return 1
    if report.outcome not in SUCCESSFUL_SETUP:
        sys.stderr.write(f"{report.detail}\n")
        return 1
    sys.stdout.write(f"{report.detail}\n\nAdd this to your MCP host's configuration:\n\n")
    sys.stdout.write(host_configuration(arguments.workspace) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
