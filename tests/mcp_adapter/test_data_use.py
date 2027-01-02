"""The data-use mode: how it is kept and changed, and how the adapter withholds personal-use data."""

import copy
import json
from pathlib import Path

from investment_analysis_mcp.adapter_failures import AdapterFailureCode
from investment_analysis_mcp.cli import change_data_use, status_lines
from investment_analysis_mcp.connection import Connection, ConnectionProblem, engine_problem
from investment_analysis_mcp.data_use import (
    SETTINGS_FILE_NAME,
    DataUse,
    read_data_use,
    withhold_personal_use,
    write_data_use,
)
from investment_analysis_mcp.tool_selection import Scope


def _cell(key: str, value: float, classes: list[str]) -> dict[str, object]:
    return {"key": key, "value": value, "license_classes": classes}


def test_a_missing_or_unreadable_settings_file_means_withhold(tmp_path: Path) -> None:
    assert read_data_use(tmp_path) is DataUse.WITHHOLD
    for text in ("not json", "[]", '{"schema_version": 2, "data_use": "share"}', '{"schema_version": 1}'):
        (tmp_path / SETTINGS_FILE_NAME).write_text(text, encoding="utf-8")
        assert read_data_use(tmp_path) is DataUse.WITHHOLD


def test_the_mode_round_trips(tmp_path: Path) -> None:
    write_data_use(tmp_path, DataUse.SHARE)
    assert read_data_use(tmp_path) is DataUse.SHARE
    stored = json.loads((tmp_path / SETTINGS_FILE_NAME).read_text(encoding="utf-8"))
    assert stored == {"schema_version": 1, "data_use": "share"}


def test_the_mode_changes_only_when_the_person_types_yes(tmp_path: Path) -> None:
    questions: list[str] = []

    def refuse(question: str) -> str:
        questions.append(question)
        return "y"

    text, code = change_data_use(tmp_path, "share", refuse)
    assert code == 1
    assert "stays withhold" in text
    assert read_data_use(tmp_path) is DataUse.WITHHOLD
    assert "own computers" in questions[0]
    assert "cloud model provider" in questions[0]
    text, code = change_data_use(tmp_path, "share", lambda _question: " yes\n")
    assert code == 0
    assert read_data_use(tmp_path) is DataUse.SHARE


def test_showing_the_mode_asks_nothing(tmp_path: Path) -> None:
    def never(_question: str) -> str:
        raise AssertionError("no question is expected")

    text, code = change_data_use(tmp_path, None, never)
    assert (text.splitlines()[0], code) == ("Data-use mode: withhold", 0)
    assert change_data_use(tmp_path, "withhold", never) == ("The data-use mode is already withhold.\n", 0)


def test_split_parts_lose_only_their_field() -> None:
    document = {
        "result": {"graham_number": 42.4, "margin_of_safety_percent": 34.6},
        "quote": {"price": 31.5},
        "license_classes": {
            "document": ["open", "personal_use_only"],
            "parts": {"result.margin_of_safety_percent": ["personal_use_only"], "quote": ["personal_use_only"]},
        },
    }
    withholding = withhold_personal_use(document)
    assert withholding.document == {
        "result": {"graham_number": 42.4, "margin_of_safety_percent": None},
        "quote": None,
        "license_classes": document["license_classes"],
    }
    assert withholding.withheld == ["$.result.margin_of_safety_percent", "$.quote"]


def test_a_part_whose_cells_carry_marks_loses_only_their_values() -> None:
    overview = {
        "security_identity": {"ticker": "MSFT"},
        "headline": {"cells": [_cell("eps", 4.0, ["open"]), _cell("price", 31.5, ["personal_use_only"])]},
        "license_classes": {
            "document": ["open", "personal_use_only"],
            "parts": {"headline": ["open", "personal_use_only"]},
        },
    }
    withholding = withhold_personal_use(overview)
    assert withholding.document is not None
    cells = withholding.document["headline"]["cells"]
    assert [cell["value"] for cell in cells] == [4.0, None]
    assert withholding.withheld == ["$.headline.cells[1].value"]


def test_a_whole_marked_document_inside_a_list_becomes_null() -> None:
    listing = {
        "items": [
            {"text": "open text", "license_classes": {"document": ["open"], "parts": {}}},
            {"text": "Price 31.50", "license_classes": {"document": ["personal_use_only"], "parts": {}}},
        ]
    }
    withholding = withhold_personal_use(listing)
    assert withholding.document == {"items": [listing["items"][0], None]}
    assert withholding.withheld == ["$.items[1]"]


def test_a_whole_marked_top_document_is_withheld_whole() -> None:
    text = {"text": "Price 31.50", "license_classes": {"document": ["personal_use_only"], "parts": {}}}
    withholding = withhold_personal_use(text)
    assert withholding.document is None
    assert withholding.withheld == ["$"]


def test_a_document_without_personal_use_data_is_unchanged() -> None:
    document = {
        "result": {"value": 1.0},
        "cells": [_cell("eps", 4.0, ["open", "attribution_required"])],
        "license_classes": {"document": ["open", "user_supplied"], "parts": {"result": ["user_supplied"]}},
    }
    original = copy.deepcopy(document)
    withholding = withhold_personal_use(document)
    assert withholding.document == original
    assert withholding.withheld == []


def test_the_engine_must_serve_v1_and_mark_license_classes() -> None:
    assert engine_problem({"api_versions": ["v1"], "features": ["license_classes"]}) is None
    old = engine_problem({"engine_version": "0.2.0a12", "api_versions": ["v1"], "features": ["openapi"]})
    assert old is not None
    assert "0.2.0a12" in old
    assert "license classes" in old
    assert engine_problem({"api_versions": ["v2"], "features": ["license_classes"]}) is not None
    assert engine_problem(None) is not None


def test_status_names_the_scopes_the_mode_or_the_problem() -> None:
    connected = Connection(client=None, scopes=frozenset({Scope.READ, Scope.ANALYZE}), problem=None)
    assert status_lines(connected) == [
        "Connected to the engine service.",
        "Scopes: analyze, read",
        "Data-use mode: withhold",
        "Your records: hide",
    ]
    problem = ConnectionProblem(AdapterFailureCode.SERVICE_NOT_RUNNING, "No engine service runs.")
    failed = Connection(client=None, scopes=frozenset(), problem=problem, data_use=DataUse.SHARE)
    assert status_lines(failed) == [
        "Not connected (service_not_running): No engine service runs.",
        "Data-use mode: share",
        "Your records: hide",
    ]
