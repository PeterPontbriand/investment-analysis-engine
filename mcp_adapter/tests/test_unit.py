"""Unit tests of the MCP adapter that need no engine."""

import json
import subprocess
import sys
from pathlib import Path

import httpx2
import pytest
from mcp import types

from investment_analysis_mcp.adapter_failures import AdapterFailureCode
from investment_analysis_mcp.connection import Connection
from investment_analysis_mcp.discovery import ServiceFileError, read_service_file
from investment_analysis_mcp.engine_client import EngineClient, operation_request
from investment_analysis_mcp.folders import FolderError, adapter_settings_folder, engine_settings_folder
from investment_analysis_mcp.operations import operations
from investment_analysis_mcp.token_store import StoredToken, TokenFileError, read_token, write_token
from investment_analysis_mcp.tool_selection import TOOL_RULES, Change, Scope
from investment_analysis_mcp.tools import MAX_DOCUMENT_CHARACTERS, call_tool, list_tools, offered_tool_names

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _text(result: types.CallToolResult) -> str:
    """Return the one text a tool result holds."""
    content = result.content[0]
    assert isinstance(content, types.TextContent)
    return content.text


def test_operations_table_is_current() -> None:
    script = REPOSITORY_ROOT / "mcp_adapter" / "scripts" / "generate_operations.py"
    completed = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr


def test_every_tool_names_an_operation() -> None:
    assert set(TOOL_RULES) <= set(operations())


def test_read_scope_offers_only_tools_that_change_nothing() -> None:
    names = offered_tool_names(frozenset({Scope.READ}), can_confirm=False)
    assert names
    assert all(TOOL_RULES[name].change is Change.NOTHING for name in names)


def test_without_confirmation_no_tool_that_always_changes_records_is_offered() -> None:
    every_scope = frozenset(Scope)
    names = offered_tool_names(every_scope, can_confirm=False)
    assert "analyze" in names
    assert "create_watchlist" not in names
    assert "start_refresh" not in names
    assert "create_watchlist" in offered_tool_names(every_scope, can_confirm=True)


def test_no_scope_offers_no_tool() -> None:
    assert list_tools(frozenset(), can_confirm=True) == []


def test_tool_definitions_carry_hints() -> None:
    tools = {tool.name: tool for tool in list_tools(frozenset(Scope), can_confirm=True)}
    assert tools["list_runs"].annotations is not None
    assert tools["list_runs"].annotations.read_only_hint is True
    assert tools["delete_watchlist"].annotations is not None
    assert tools["delete_watchlist"].annotations.destructive_hint is True


def test_path_parameters_stay_one_segment_and_queries_are_text() -> None:
    operation = operations()["list_runs"]
    path, query, body = operation_request(operation, {"ticker": "BRK/B", "limit": 5})
    assert path == "/v1/runs"
    assert query == {"ticker": "BRK/B", "limit": "5"}
    assert body is None
    path, _, _ = operation_request(operations()["get_company_about"], {"ticker": "BRK/B"})
    assert path == "/v1/company-about/BRK%2FB"


def test_body_holds_only_body_inputs() -> None:
    _, query, body = operation_request(operations()["analyze"], {"ticker": "MSFT", "method_id": "piotroski"})
    assert query == {}
    assert body == {"ticker": "MSFT", "method_id": "piotroski"}


def test_engine_folder_follows_the_variable(tmp_path: Path) -> None:
    assert engine_settings_folder({"ian_config_dir": str(tmp_path)}) == tmp_path.resolve()
    assert adapter_settings_folder({"INVESTMENT_ANALYSIS_MCP_CONFIG_DIR": str(tmp_path)}) == tmp_path.resolve()
    with pytest.raises(FolderError):
        engine_settings_folder({"IAN_CONFIG_DIR": "relative/folder"})


def test_engine_folder_matches_the_engine_rule(tmp_path: Path) -> None:
    engine_rule = pytest.importorskip("investment_analysis_engine.config.user_folders")
    assert engine_settings_folder({}) == engine_rule.resolve_settings_folder({})
    environ = {"IAN_CONFIG_DIR": str(tmp_path)}
    assert engine_settings_folder(environ) == engine_rule.resolve_settings_folder(environ)


def test_service_file_is_read_and_checked(tmp_path: Path) -> None:
    assert read_service_file(tmp_path) is None
    (tmp_path / "service.json").write_text(
        json.dumps({"schema_version": 1, "port": 8123, "pid": 7, "engine_version": "x", "api_versions": ["v1"]}),
        encoding="utf-8",
    )
    service = read_service_file(tmp_path)
    assert service is not None
    assert service.base_url == "http://127.0.0.1:8123"
    (tmp_path / "service.json").write_text('{"port": "high"}', encoding="utf-8")
    with pytest.raises(ServiceFileError):
        read_service_file(tmp_path)


def test_token_round_trip_and_refusal(tmp_path: Path) -> None:
    assert read_token(tmp_path) is None
    write_token(tmp_path, StoredToken(client_id="c1", token="t1"))
    assert read_token(tmp_path) == StoredToken(client_id="c1", token="t1")
    (tmp_path / "token.json").write_text('{"schema_version": 9}', encoding="utf-8")
    with pytest.raises(TokenFileError):
        read_token(tmp_path)


def _connection(handler: httpx2.MockTransport, scopes: frozenset[Scope]) -> Connection:
    client = EngineClient("http://127.0.0.1:9", "token", transport=handler)
    return Connection(client=client, scopes=scopes, problem=None)


async def test_engine_failure_reaches_the_host_as_a_tool_error() -> None:
    failure = {"schema_version": 17, "status": "error", "reason_code": "run_not_found", "reason": "No run."}
    transport = httpx2.MockTransport(lambda _request: httpx2.Response(404, json=failure))
    connection = _connection(transport, frozenset({Scope.READ}))
    result = await call_tool(connection, "get_run", {"analysis_run_id": "x"}, offered=("get_run",))
    assert result.is_error is True
    assert json.loads(_text(result))["reason_code"] == "run_not_found"


async def test_a_long_document_is_refused() -> None:
    long_document = {"text": "x" * (MAX_DOCUMENT_CHARACTERS + 1)}
    transport = httpx2.MockTransport(lambda _request: httpx2.Response(200, json=long_document))
    connection = _connection(transport, frozenset({Scope.READ}))
    result = await call_tool(connection, "get_run", {"analysis_run_id": "x"}, offered=("get_run",))
    assert result.is_error is True
    document = json.loads(_text(result))
    assert document["reason_code"] == AdapterFailureCode.DOCUMENT_TOO_LONG
    assert "get_run_overview" in document["reason"]


async def test_inputs_are_checked_by_name_before_any_request() -> None:
    def refuse(_request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("no request is expected")

    connection = _connection(httpx2.MockTransport(refuse), frozenset({Scope.READ}))
    missing = await call_tool(connection, "get_run", {}, offered=("get_run",))
    unknown = await call_tool(connection, "get_run", {"analysis_run_id": "x", "extra": 1}, offered=("get_run",))
    for result in (missing, unknown):
        assert json.loads(_text(result))["reason_code"] == AdapterFailureCode.INVALID_TOOL_INPUT


async def test_a_saving_analysis_needs_a_confirmation() -> None:
    def refuse(_request: httpx2.Request) -> httpx2.Response:
        raise AssertionError("no request is expected")

    connection = _connection(httpx2.MockTransport(refuse), frozenset({Scope.ANALYZE}))
    arguments = {"ticker": "MSFT", "method_id": "piotroski", "save": True}
    result = await call_tool(connection, "analyze", arguments, offered=("analyze",))
    assert json.loads(_text(result))["reason_code"] == AdapterFailureCode.CONFIRMATION_UNAVAILABLE


async def test_a_tool_not_offered_is_refused() -> None:
    connection = _connection(httpx2.MockTransport(lambda _r: httpx2.Response(200, json={})), frozenset({Scope.READ}))
    result = await call_tool(connection, "erase_database", {}, offered=("get_run",))
    assert json.loads(_text(result))["reason_code"] == AdapterFailureCode.UNKNOWN_TOOL
