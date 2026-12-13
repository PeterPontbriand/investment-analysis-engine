"""The adapter against a real engine service, started in temporary folders with a sample workspace.

The service reads no provider: every tool called here reads stored data. The tests need the engine's ``ian`` command.
"""

import json
import os
import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest
from mcp import Client, types

from investment_analysis_mcp.connection import connect
from investment_analysis_mcp.registration import SetupOutcome, set_up
from investment_analysis_mcp.server import build_server
from investment_analysis_mcp.tool_selection import Scope

IAN = shutil.which("ian")
pytestmark = pytest.mark.skipif(IAN is None, reason="needs the engine's ian command")
SAMPLE_WORKSPACE = "sample-for-adapter"


def _text(result: types.CallToolResult) -> str:
    """Return the one text a tool result holds."""
    content = result.content[0]
    assert isinstance(content, types.TextContent)
    return content.text


def _run(arguments: list[str], environ: dict[str, str]) -> str:
    assert IAN is not None
    completed = subprocess.run([IAN, *arguments], env=environ, capture_output=True, text=True, timeout=90, check=False)
    assert completed.returncode == 0, completed.stdout + completed.stderr
    return completed.stdout


@pytest.fixture(scope="module")
def engine_environ(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, str]]:
    root = tmp_path_factory.mktemp("engine")
    environ = dict(os.environ)
    for variable, folder in (
        ("IAN_CONFIG_DIR", "config"),
        ("IAN_DATA_DIR", "data"),
        ("IAN_LOG_DIR", "logs"),
        ("INVESTMENT_ANALYSIS_MCP_CONFIG_DIR", "adapter"),
    ):
        environ[variable] = str((root / folder).resolve())
    engine_only = {key: value for key, value in environ.items() if key != "INVESTMENT_ANALYSIS_MCP_CONFIG_DIR"}
    _run(["workspace", "create", SAMPLE_WORKSPACE], engine_only)
    _run(["service", "start"], engine_only)
    try:
        yield environ
    finally:
        _run(["service", "stop"], engine_only)


def test_setup_registers_once_and_keeps_the_token(engine_environ: dict[str, str]) -> None:
    first = set_up(engine_environ)
    assert first.outcome is SetupOutcome.REGISTERED
    token_file = Path(engine_environ["INVESTMENT_ANALYSIS_MCP_CONFIG_DIR"]) / "token.json"
    if os.name != "nt":
        assert token_file.stat().st_mode & 0o077 == 0
    second = set_up(engine_environ)
    assert second.outcome is SetupOutcome.ALREADY_SET_UP
    assert second.client_id == first.client_id


async def test_read_tools_answer_stored_runs(engine_environ: dict[str, str]) -> None:
    set_up(engine_environ)
    connection = await connect(workspace=SAMPLE_WORKSPACE, environ=engine_environ)
    assert connection.problem is None
    assert connection.scopes == frozenset({Scope.READ})
    assert connection.client is not None
    try:
        async with Client(build_server(connection)) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
            assert "list_runs" in tools
            assert "analyze" not in tools
            runs = await client.call_tool("list_runs", {"limit": "5"})
            assert runs.is_error is False
            items = json.loads(_text(runs))["items"]
            assert items
            overview = await client.call_tool("get_run_overview", {"analysis_run_id": items[0]["analysis_run_id"]})
            assert overview.is_error is False
            missing = await client.call_tool("get_run", {"analysis_run_id": "00000000-0000-0000-0000-000000000000"})
            assert missing.is_error is True
            assert json.loads(_text(missing))["reason_code"]
    finally:
        await connection.client.aclose()


async def test_without_a_token_every_tool_says_to_set_up(engine_environ: dict[str, str], tmp_path: Path) -> None:
    environ = dict(engine_environ, INVESTMENT_ANALYSIS_MCP_CONFIG_DIR=str(tmp_path))
    connection = await connect(environ=environ)
    assert connection.problem is not None
    assert connection.problem.code == "adapter_not_set_up"
    async with Client(build_server(connection)) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        assert "list_runs" in tools
        result = await client.call_tool("list_runs", {})
        assert result.is_error is True
        assert json.loads(_text(result))["reason_code"] == "adapter_not_set_up"
