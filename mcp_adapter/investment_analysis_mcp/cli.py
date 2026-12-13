"""The ``ian-mcp`` command.

With no command, or with ``serve``, it serves an MCP host over standard input and output; the host starts it this way.
``setup`` registers the adapter with the engine service once and shows the lines for a host's configuration.
"""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

from investment_analysis_mcp.engine_client import adapter_version
from investment_analysis_mcp.folders import FolderError
from investment_analysis_mcp.registration import SetupOutcome, set_up
from investment_analysis_mcp.server import SERVER_NAME
from investment_analysis_mcp.transport import run_stdio

SUCCESSFUL_SETUP = frozenset({SetupOutcome.REGISTERED, SetupOutcome.ALREADY_SET_UP})


def _command_path() -> str:
    """Return the full path of this command, for a host's configuration."""
    found = shutil.which("ian-mcp")
    return found if found is not None else str(Path(sys.argv[0]).resolve())


def host_configuration(workspace: str | None) -> str:
    """Return the JSON lines that make an MCP host start the adapter."""
    arguments = ["serve"] if workspace is None else ["serve", "--workspace", workspace]
    entry = {"command": _command_path(), "args": arguments}
    return json.dumps({"mcpServers": {SERVER_NAME: entry}}, indent=2)


def _parser() -> argparse.ArgumentParser:
    """Return the command's argument parser."""
    parser = argparse.ArgumentParser(prog="ian-mcp", description="MCP adapter for the Investment Analysis Engine.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {adapter_version()}")
    commands = parser.add_subparsers(dest="command")
    serve = commands.add_parser("serve", help="serve an MCP host over standard input and output")
    serve.add_argument("--workspace", help="the workspace to use; the user's default workspace when absent")
    setup = commands.add_parser("setup", help="register the adapter with the engine service once")
    setup.add_argument("--workspace", help="the workspace the shown host configuration names")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command and return its exit code."""
    arguments = _parser().parse_args(argv)
    if arguments.command in (None, "serve"):
        run_stdio(getattr(arguments, "workspace", None))
        return 0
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
