"""CLI coverage for the deterministic Golden Suite."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.core.trajectory_events import TrajectoryEvent
from investment_analysis_engine.evaluation.catalog import DETERMINISTIC_CASES
from investment_analysis_engine.evaluation.models import ComponentKind, ComponentOutcome, ComponentResult
from investment_analysis_engine.evaluation.reporting import EvaluationReport, build_case_result, build_evaluation_report
from investment_analysis_engine.evaluation.runner import DETERMINISTIC_REQUIRED_COMPONENT_KINDS
from investment_analysis_engine.telemetry.recorder import TrajectoryRecorder
from investment_analysis_engine.telemetry.run_context import RunContext
from tests._cli_helpers import normalize_cli_output

runner = CliRunner()


class NullSink:
    """Accept deterministic evaluation telemetry without persistence."""

    def record(self, event: TrajectoryEvent) -> None:
        """Accept one trajectory event."""
        del event

    def flush(self) -> None:
        """Accept a flush request."""

    def close(self) -> None:
        """Accept recorder closure."""


def _recorder() -> TrajectoryRecorder:
    """Return a fresh in-memory recorder for one CLI invocation."""
    return TrajectoryRecorder(RunContext.new(), NullSink())


def _failed_deterministic_report() -> EvaluationReport:
    """Build one valid deterministic report containing a required execution failure."""
    diagnostic = "max_steps_exceeded: reliability limit reached (run_id=12345678-1234-5678-1234-567812345678)."
    components = (
        ComponentResult(kind=ComponentKind.FIXTURE_STATUS, outcome=ComponentOutcome.PASS),
        ComponentResult(
            kind=ComponentKind.EXECUTION_STATUS,
            outcome=ComponentOutcome.FAIL,
            failure_reason=diagnostic,
        ),
        ComponentResult(kind=ComponentKind.NUMERICAL_CORRECTNESS, outcome=ComponentOutcome.PASS),
    )
    case = build_case_result(
        case_id="GRN-01",
        components=components,
        required_component_kinds=DETERMINISTIC_REQUIRED_COMPONENT_KINDS,
    )
    return build_evaluation_report(
        suite_id="cli-failure-test",
        suite_version="test-v1",
        fixture_set_version="fixtures-v1",
        executed_at=datetime(2026, 8, 31, 22, 0, tzinfo=UTC),
        required_component_kinds=DETERMINISTIC_REQUIRED_COMPONENT_KINDS,
        case_results=(case,),
    )


def test_evaluate_cli_runs_full_deterministic_suite_and_writes_report(tmp_path: Path) -> None:
    """The default command executes all reviewed cases without a model or live provider."""
    target = tmp_path / "reports" / "golden.json"

    with (
        patch(
            "investment_analysis_engine.cli.TrajectoryRecorder.from_settings",
            side_effect=lambda *_args, **_kwargs: _recorder(),
        ),
        patch(
            "investment_analysis_engine.application.providers.ensure_database_ready",
            side_effect=AssertionError("Evaluation must not migrate"),
        ) as ready,
        patch(
            "investment_analysis_engine.cli_support.SQLiteDatabase",
            side_effect=AssertionError("Evaluation must not open storage"),
        ) as storage,
    ):
        result = runner.invoke(app, ["evaluate", "--report", str(target)])
    ready.assert_not_called()
    storage.assert_not_called()

    assert result.exit_code == 0
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert "execution_mode" not in payload
    assert "model_configuration" not in payload
    assert payload["total_cases"] == len(DETERMINISTIC_CASES)
    assert payload["passed_cases"] == len(DETERMINISTIC_CASES)
    assert payload["failed_cases"] == 0
    assert f"{len(DETERMINISTIC_CASES)} passed, 0 failed, 0 skipped" in result.output


def test_evaluate_cli_selects_one_named_case_case_insensitively(tmp_path: Path) -> None:
    """A stable case ID narrows both execution and the serialized report."""
    target = tmp_path / "one-case.json"

    with patch(
        "investment_analysis_engine.cli.TrajectoryRecorder.from_settings",
        side_effect=lambda *_args, **_kwargs: _recorder(),
    ):
        result = runner.invoke(app, ["evaluate", "--case", "grn-01", "--report", str(target)])

    assert result.exit_code == 0
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["total_cases"] == 1
    assert payload["case_results"][0]["case_id"] == "GRN-01"


def test_evaluate_cli_rejects_unknown_case_and_does_not_create_report(tmp_path: Path) -> None:
    """Unknown identities fail as usage errors before execution or file creation."""
    target = tmp_path / "unknown.json"

    result = runner.invoke(app, ["evaluate", "--case", "NOT-A-CASE", "--report", str(target)])

    assert result.exit_code == 1
    assert "Unknown Golden case ID" in result.output
    assert not target.exists()


@pytest.mark.parametrize("report", ["/e/ir8-probe/report.json", r"\e\ir8-probe\report.json", "E:ir8-probe/report.json"])
def test_evaluate_cli_rejects_a_partly_anchored_windows_report_path(
    report: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A path Windows would anchor to the wrong place fails as a usage error before any work or file creation."""
    monkeypatch.setattr("investment_analysis_engine.config.paths.is_windows", lambda: True)
    monkeypatch.chdir(tmp_path)

    result = runner.invoke(app, ["evaluate", "--report", report])

    assert result.exit_code == 1
    output = normalize_cli_output(result.output)
    assert "--report path" in output
    assert "Windows would" in output
    assert list(tmp_path.iterdir()) == []
    if sys.platform == "win32":
        assert not Path(report).parent.exists()


def test_evaluate_cli_protects_existing_report_unless_overwrite_is_explicit(tmp_path: Path) -> None:
    """The report boundary never replaces prior evidence implicitly."""
    target = tmp_path / "existing.json"
    target.write_text("preserve me", encoding="utf-8")

    blocked = runner.invoke(
        app,
        ["evaluate", "--case", "GRN-01", "--report", str(target)],
        terminal_width=80,
    )

    assert blocked.exit_code == 1
    assert "Use --overwrite" in normalize_cli_output(blocked.output)
    assert target.read_text(encoding="utf-8") == "preserve me"

    with patch(
        "investment_analysis_engine.cli.TrajectoryRecorder.from_settings",
        side_effect=lambda *_args, **_kwargs: _recorder(),
    ):
        replaced = runner.invoke(
            app,
            ["evaluate", "--case", "GRN-01", "--report", str(target), "--overwrite"],
        )

    assert replaced.exit_code == 0
    assert json.loads(target.read_text(encoding="utf-8"))["total_cases"] == 1


def test_evaluate_cli_writes_deterministic_failure_report_before_returning_status_one(tmp_path: Path) -> None:
    """A deterministic benchmark failure remains inspectable and fails the process."""
    target = tmp_path / "failed-deterministic.json"
    failed_report = _failed_deterministic_report()

    with patch("investment_analysis_engine.cli._run_evaluation_command", AsyncMock(return_value=failed_report)):
        result = runner.invoke(app, ["evaluate", "--case", "GRN-01", "--report", str(target)])

    assert result.exit_code == 1
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["failed_cases"] == 1
    expected = (
        "execution_status: max_steps_exceeded: reliability limit reached (run_id=12345678-1234-5678-1234-567812345678)."
    )
    assert payload["case_results"][0]["failure_reasons"] == [expected]
    assert f"GRN-01: {expected}" in result.output


def test_evaluate_cli_has_no_model_options(tmp_path: Path) -> None:
    """The command takes no model controls; an option that names one is a usage error and writes nothing."""
    target = tmp_path / "unused.json"

    result = runner.invoke(app, ["evaluate", "--report", str(target), "--model", "some-model"])

    assert result.exit_code == 2
    assert not target.exists()
