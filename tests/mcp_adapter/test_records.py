"""The records setting of the MCP adapter."""

import io
import json
from pathlib import Path

import pytest
from investment_analysis_mcp import cli
from investment_analysis_mcp.records import RecordsAccess, read_records_access, write_records_access


def test_records_stay_hidden_without_a_valid_setting(tmp_path: Path) -> None:
    assert read_records_access(tmp_path) is RecordsAccess.HIDE
    for text in ("not json", "[]", '{"schema_version": 2, "records": "share"}', '{"schema_version": 1}'):
        (tmp_path / "records.json").write_text(text, encoding="utf-8")
        assert read_records_access(tmp_path) is RecordsAccess.HIDE


def test_the_setting_changes_only_after_yes(tmp_path: Path) -> None:
    text, code = cli.change_records(tmp_path, "share", lambda _question: "no")
    assert (code, read_records_access(tmp_path)) == (1, RecordsAccess.HIDE)
    assert "stays hide" in text
    _, code = cli.change_records(tmp_path, "share", lambda _question: " yes\n")
    assert (code, read_records_access(tmp_path)) == (0, RecordsAccess.SHARE)
    assert cli.change_records(tmp_path, None, lambda _question: "")[0].startswith("Your records: share")


def test_records_json_shows_and_changes_the_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("IAN_MCP_CONFIG_DIR", str(tmp_path))
    assert cli.main(["records", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"records": "hide", "changed": False}
    monkeypatch.setattr("sys.stdin", io.StringIO("yes\n"))
    assert cli.main(["records", "share", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"records": "share", "changed": True}
    write_records_access(tmp_path, RecordsAccess.HIDE)
    assert read_records_access(tmp_path) is RecordsAccess.HIDE
