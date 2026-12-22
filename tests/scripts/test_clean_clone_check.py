"""Tests for the clean clone check with a stand-in ``ian``: the order of the commands and what counts as a failure."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path

import pytest

from scripts.clean_clone_check import (
    CheckError,
    check_workflow,
    isolated_environment,
    main,
    refresh_problems,
    run_ids,
)

RUN_IDS = ["r1", "r2", "r3", "r4", "r5"]


def result(outcome: str | None, error: str | None = None) -> dict[str, object]:
    return {"ticker": "KO", "method_id": "piotroski", "outcome": outcome, "reason_code": None, "error": error}


class FakeIan:
    """Answers each command as a working engine would, and records the commands."""

    def __init__(self, results: list[dict[str, object]], runs: list[str]) -> None:
        """Keep the refresh results and the saved run IDs to answer with."""
        self.calls: list[tuple[str, ...]] = []
        self.results = results
        self.runs = runs

    def __call__(self, arguments: Sequence[str]) -> str:
        """Record the command and answer it."""
        self.calls.append(tuple(arguments))
        head = arguments[0]
        if head == "--help":
            return "help"
        if head == "about":
            return json.dumps({"engine_version": "1.0.0rc1", "commit": None}, ensure_ascii=False)
        if head == "refresh":
            return json.dumps({"results": self.results}, ensure_ascii=False)
        if arguments[:2] == ("runs", "list"):
            return json.dumps(
                {"has_more": False, "items": [{"analysis_run_id": run} for run in self.runs]}, ensure_ascii=False
            )
        if arguments[:2] == ("runs", "show"):
            return "run"
        return json.dumps({"status": "ok"}, ensure_ascii=False)


def test_the_workflow_runs_every_step_and_opens_every_run_in_both_views() -> None:
    ian = FakeIan([result("completed"), result("unavailable")], RUN_IDS)
    lines: list[str] = []

    summary = check_workflow(ian, lines.append)

    assert summary == "clean clone check passed: engine 1.0.0rc1, 5 saved runs"
    assert ian.calls[:3] == [("--help",), ("about", "--json"), ("graham-number", "KO", "--save-run", "--json")]
    assert ("refresh", "clean-clone-check", "--json") in ian.calls
    assert ("watchlist", "add-selection", "piotroski", "clean-clone-check", "KO", "MSFT", "--json") in ian.calls
    for run in RUN_IDS:
        assert ("runs", "show", run) in ian.calls
        assert ("runs", "show", run, "--details") in ian.calls
    assert len(lines) == 4


def test_a_failed_refresh_result_stops_the_check() -> None:
    with pytest.raises(CheckError, match="outcome 'failed'"):
        check_workflow(FakeIan([result("completed"), result("failed")], RUN_IDS), lambda _line: None)


def test_too_few_saved_runs_stop_the_check() -> None:
    with pytest.raises(CheckError, match="expected at least 5"):
        check_workflow(FakeIan([result("completed")], RUN_IDS[:2]), lambda _line: None)


def test_refresh_problems_names_failures_errors_and_no_completed_result() -> None:
    assert refresh_problems({"results": [result("completed"), result("not_applicable")]}) == []
    assert refresh_problems({"results": []}) == ["the refresh summary lists no results"]
    problems = refresh_problems({"results": [result("unavailable"), result(None, error="boom")]})
    assert problems[-1] == "no refresh result completed"
    assert "error 'boom'" in problems[0]


def test_run_ids_refuses_more_pages_and_a_missing_list() -> None:
    assert run_ids({"has_more": False, "items": [{"analysis_run_id": "a"}]}) == ["a"]
    with pytest.raises(CheckError, match="more than one page"):
        run_ids({"has_more": True, "items": []})
    with pytest.raises(CheckError, match="no item list"):
        run_ids({"has_more": False})


def test_the_environment_uses_new_folders_and_drops_other_ian_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("IAN_DATABASE_URL", "sqlite:///elsewhere.sqlite3")
    env = isolated_environment(tmp_path)
    assert "IAN_DATABASE_URL" not in env
    assert env["IAN_DATA_DIR"] == str(tmp_path / "data")
    assert (tmp_path / "config").is_dir()


def test_main_refuses_to_run_without_an_sec_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    assert main(["--work-dir", str(tmp_path)]) == 1
    assert capsys.readouterr().err.startswith("clean_clone_check: SEC_USER_AGENT is not set")
