"""The JSON output of the adapter's commands and the stable command in the host entry."""

import json
import os
import sys
from pathlib import Path

import pytest
from investment_analysis_mcp import cli
from investment_analysis_mcp.adapter_failures import AdapterFailureCode
from investment_analysis_mcp.cli import host_entry, shim_path
from investment_analysis_mcp.connection import Connection, ConnectionProblem
from investment_analysis_mcp.data_use import DataUse, read_data_use, write_data_use
from investment_analysis_mcp.folders import FolderError, runtime_folder
from investment_analysis_mcp.registration import SetupOutcome, SetupReport
from investment_analysis_mcp.tool_selection import Scope

from scripts import install_engine as install_script


def _runtime_with_shim(tmp_path: Path, *, windows: bool) -> tuple[dict[str, str], Path]:
    runtime = tmp_path / "runtime folder"
    shim = shim_path(runtime, windows=windows)
    shim.parent.mkdir(parents=True)
    shim.write_text("shim", encoding="utf-8")
    return {"IAN_RUNTIME_DIR": str(runtime), "SystemRoot": "C:\\Windows"}, shim


def test_runtime_folder_rule_agrees_with_the_install_script(tmp_path: Path) -> None:
    home = tmp_path / "home"
    for windows, macos in ((False, False), (False, True), (True, False)):
        for environ in ({}, {"LOCALAPPDATA": str(tmp_path / "local")}, {"IAN_RUNTIME_DIR": str(tmp_path / "chosen")}):
            expected = install_script.default_runtime_folder(environ, home, windows=windows, macos=macos)
            assert runtime_folder(environ, home=home, windows=windows, macos=macos) == expected


def test_runtime_folder_refuses_a_relative_variable() -> None:
    with pytest.raises(FolderError):
        runtime_folder({"IAN_RUNTIME_DIR": "relative"}, home=Path("/home/x"), windows=False, macos=False)


def test_host_entry_names_the_shim_on_macos_and_linux(tmp_path: Path) -> None:
    environ, shim = _runtime_with_shim(tmp_path, windows=False)
    assert host_entry(None, environ, windows=False) == {"command": str(shim), "args": ["serve"]}
    assert host_entry("work", environ, windows=False)["args"] == ["serve", "--workspace", "work"]


def test_host_entry_starts_the_shim_through_cmd_on_windows(tmp_path: Path) -> None:
    environ, shim = _runtime_with_shim(tmp_path, windows=True)
    entry = host_entry(None, environ, windows=True)
    assert entry["command"].replace("/", "\\") == "C:\\Windows\\System32\\cmd.exe"
    assert entry["args"] == ["/d", "/c", str(shim), "serve"]


def test_host_entry_never_names_an_installed_version(tmp_path: Path) -> None:
    environ, _ = _runtime_with_shim(tmp_path, windows=False)
    assert "installs" not in json.dumps(host_entry(None, environ, windows=False), ensure_ascii=False)


def test_host_entry_without_a_shim_names_this_command(tmp_path: Path) -> None:
    environ = {"IAN_RUNTIME_DIR": str(tmp_path / "empty")}
    entry = host_entry(None, environ, windows=False)
    assert entry["args"] == ["serve"]
    assert entry["command"]


def test_setup_json_returns_the_entry_on_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    environ, shim = _runtime_with_shim(tmp_path, windows=False)
    monkeypatch.setenv("IAN_RUNTIME_DIR", environ["IAN_RUNTIME_DIR"])
    monkeypatch.setattr(cli, "set_up", lambda _env: SetupReport(SetupOutcome.REGISTERED, "Registered."))
    monkeypatch.setattr(os, "name", "posix")
    assert cli.main(["setup", "--json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["outcome"] == "registered"
    assert document["detail"] == "Registered."
    assert document["host_entry"]["args"] == ["serve"]


def test_setup_json_has_no_entry_on_failure(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    report = SetupReport(SetupOutcome.SERVICE_NOT_RUNNING, "No engine service runs.")
    monkeypatch.setattr(cli, "set_up", lambda _env: report)
    assert cli.main(["setup", "--json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"outcome": "service_not_running", "detail": "No engine service runs."}
    assert captured.err == ""


def test_setup_json_reports_a_refused_folder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("IAN_MCP_CONFIG_DIR", "relative")
    assert cli.main(["setup", "--json"]) == 1
    document = json.loads(capsys.readouterr().out)
    assert document["outcome"] == "refused"
    assert "absolute" in document["detail"]


def test_status_json_for_a_connected_and_a_failed_adapter(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    connected = Connection(client=None, scopes=frozenset({Scope.READ}), problem=None, data_use=DataUse.SHARE)

    async def connect_ok(*, workspace: str | None) -> Connection:  # noqa: ARG001
        return connected

    monkeypatch.setattr(cli, "connect", connect_ok)
    assert cli.main(["status", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "connected": True,
        "problem": None,
        "scopes": ["read"],
        "data_use": "share",
    }
    problem = ConnectionProblem(AdapterFailureCode.SERVICE_NOT_RUNNING, "The engine is not running.")
    failed = Connection(client=None, scopes=frozenset(), problem=problem)

    async def connect_failed(*, workspace: str | None) -> Connection:  # noqa: ARG001
        return failed

    monkeypatch.setattr(cli, "connect", connect_failed)
    assert cli.main(["status", "--json"]) == 1
    document = json.loads(capsys.readouterr().out)
    assert document["connected"] is False
    assert document["problem"] == AdapterFailureCode.SERVICE_NOT_RUNNING.value
    assert document["scopes"] == []


def test_data_use_json_shows_and_changes_the_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("IAN_MCP_CONFIG_DIR", str(tmp_path))
    assert cli.main(["data-use", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"data_use": "withhold", "changed": False}

    class Input:
        def __init__(self, text: str) -> None:
            self.text = text

        def readline(self) -> str:
            return self.text

    monkeypatch.setattr(sys, "stdin", Input("no\n"))
    assert cli.main(["data-use", "share", "--json"]) == 1
    assert json.loads(capsys.readouterr().out) == {"data_use": "withhold", "changed": False}
    assert read_data_use(tmp_path) is DataUse.WITHHOLD

    monkeypatch.setattr(sys, "stdin", Input("yes\n"))
    assert cli.main(["data-use", "share", "--json"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out) == {"data_use": "share", "changed": True}
    assert "Type yes" not in captured.out
    assert read_data_use(tmp_path) is DataUse.SHARE
    write_data_use(tmp_path, DataUse.WITHHOLD)
