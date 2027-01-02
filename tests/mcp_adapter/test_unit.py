"""Unit tests of the MCP adapter that need no engine."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from investment_analysis_mcp.discovery import ServiceFileError, read_service_file
from investment_analysis_mcp.engine_client import operation_request
from investment_analysis_mcp.folders import FolderError, adapter_settings_folder, engine_settings_folder
from investment_analysis_mcp.operations import operations
from investment_analysis_mcp.records import RecordsAccess
from investment_analysis_mcp.token_store import StoredToken, TokenFileError, read_token, write_token
from investment_analysis_mcp.tool_selection import TOOL_RULES, Change, Scope
from investment_analysis_mcp.tools import list_tools, offered_tool_names

from scripts.repository_root import REPOSITORY_ROOT


def test_operations_table_is_current() -> None:
    script = REPOSITORY_ROOT / "mcp_adapter" / "scripts" / "generate_operations.py"
    completed = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True, check=False)
    assert completed.returncode == 0, completed.stderr


def test_every_tool_names_an_operation() -> None:
    assert set(TOOL_RULES) <= set(operations())


def test_read_scope_offers_only_tools_that_change_no_records() -> None:
    names = offered_tool_names(frozenset({Scope.READ}), can_confirm=False)
    assert names
    assert all(TOOL_RULES[name].change in {Change.NOTHING, Change.CACHE} for name in names)
    # The price lookup and the exchange-rate lookup are the read tools that may keep fetched data in the engine.
    assert [name for name in names if TOOL_RULES[name].change is Change.CACHE] == ["get_prices", "get_exchange_rates"]


def test_without_confirmation_no_tool_that_always_changes_records_is_offered() -> None:
    every_scope = frozenset(Scope)
    names = offered_tool_names(every_scope, can_confirm=False, records=RecordsAccess.SHARE)
    assert "analyze" in names
    assert "create_watchlist" not in names
    assert "start_refresh" not in names
    assert "create_watchlist" in offered_tool_names(every_scope, can_confirm=True, records=RecordsAccess.SHARE)


def test_hidden_records_leave_only_tools_that_reach_none_of_them() -> None:
    """A new tool fails here until someone decides whether it reaches the investor's own records."""
    assert set(offered_tool_names(frozenset(Scope), can_confirm=True)) == {
        "get_info",
        "get_service_status",
        "list_strategies",
        "get_selection_form",
        "list_portfolio_strategies",
        "get_portfolio_selection_form",
        "list_workspaces",
        "get_instrument_profile",
        "get_company_about",
        "get_help_index",
        "get_help_term",
        "get_help_document",
        "get_help_references",
        "get_prices",
        "get_exchange_rates",
        "get_listing_match",
        "analyze",
        "look_up_instrument_profile",
        "look_up_company_about",
        "create_workspace",
        "delete_workspace",
    }


def test_no_scope_offers_no_tool() -> None:
    assert list_tools(frozenset(), can_confirm=True) == []


def test_tool_definitions_carry_hints() -> None:
    tools = {tool.name: tool for tool in list_tools(frozenset(Scope), can_confirm=True, records=RecordsAccess.SHARE)}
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
    assert adapter_settings_folder({"IAN_MCP_CONFIG_DIR": str(tmp_path)}) == tmp_path.resolve()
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
        json.dumps(
            {"schema_version": 1, "port": 8123, "pid": 7, "engine_version": "x", "api_versions": ["v1"]},
            ensure_ascii=False,
        ),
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
