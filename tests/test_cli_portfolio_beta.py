"""The ``portfolio-beta`` command: the request file, the selection options, progress lines and the output modes.

The analysis itself is replaced by a result made from synthetic month pairs; the analyzer has its own tests.
"""

import json
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.application import portfolio_analyses
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.portfolio_analyses import list_portfolio_analyses
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaResult
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import PortfolioBetaReason
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from tests._portfolio_beta import failed, line, outcome, portfolio_of, run_portfolio

runner = CliRunner()
CALLS: list[tuple[PortfolioInput, PortfolioBetaSelection]] = []


@pytest.fixture(autouse=True)
def fake_run(isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("investment_analysis_engine.cli_support.settings", isolated_cli_settings)
    CALLS.clear()

    def run(  # noqa: PLR0913
        context: ApplicationContext,
        portfolio: PortfolioInput,
        selection: PortfolioBetaSelection,
        /,
        *,
        executed_at: datetime,
        cancellation: threading.Event | None = None,
        on_progress: Callable[[HoldingProgress], None] | None = None,
    ) -> PortfolioBetaResult:
        del context, executed_at, cancellation
        CALLS.append((portfolio, selection))
        if on_progress is not None:
            on_progress(HoldingProgress(0, "AAA", 1, 1))
        return run_portfolio(portfolio_of([line("a", "AAA", "100")]), {"AAA": outcome("AAA", 1.0)})

    monkeypatch.setattr(portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: run})


def _request(tmp_path: Path, body: dict[str, Any] | str | None = None) -> str:
    path = tmp_path / "request.json"
    text = (
        body
        if isinstance(body, str)
        else json.dumps(
            body
            or {
                "return_currency": "USD",
                "lines": [{"reference": "a", "ticker": "aaa", "currency": "USD", "value": "100"}],
            },
            ensure_ascii=False,
        )
    )
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_command_reads_the_request_and_prints_the_headline_with_one_progress_line(tmp_path: Path) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "Portfolio beta against SPY" in result.stdout
    assert "Read AAA (1 of 1)" in result.stderr
    portfolio, selection = CALLS[0]
    assert portfolio.lines[0].ticker == "AAA"
    assert (selection.periods, selection.minimum_periods, selection.benchmark) == (60, 36, None)


def test_the_selection_options_override_the_settings(tmp_path: Path) -> None:
    result = runner.invoke(
        app,
        [
            "portfolio-beta",
            "--request",
            _request(tmp_path),
            "--periods",
            "48",
            "--minimum-periods",
            "24",
            "--benchmark",
            "qqq",
            "--as-of",
            "2026-06-30",
            "--no-cache",
        ],
    )

    assert result.exit_code == 0, result.output
    selection = CALLS[0][1]
    assert (selection.periods, selection.minimum_periods, selection.benchmark) == (48, 24, "QQQ")
    assert selection.use_cache is False
    assert selection.as_of is not None
    assert selection.as_of.date().isoformat() == "2026-06-30"


@pytest.mark.parametrize(
    ("flag", "fragment"), [("--details", "Holdings in the beta"), ("--diagnostics", "Common months")]
)
def test_the_detail_modes_add_their_sections(tmp_path: Path, flag: str, fragment: str) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), flag])

    assert result.exit_code == 0, result.output
    assert fragment in result.stdout


def test_json_writes_the_document(tmp_path: Path) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), "--json"])

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["analysis"] == "portfolio_beta"
    assert document["status"] == "ok"
    assert document["license_classes"]["parts"] == {}


@pytest.mark.parametrize(
    ("body", "fragment"),
    [
        ("not json", "must hold one JSON object"),
        ({"return_currency": "EUR", "lines": []}, "return_currency must be one of USD, CAD"),
        (
            {"return_currency": "USD", "lines": [{"reference": "a", "currency": "USD", "value": "-1"}]},
            "greater than zero",
        ),
    ],
)
def test_a_request_that_is_not_a_portfolio_exits_with_invalid_parameter(
    tmp_path: Path, body: dict[str, Any] | str, fragment: str
) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path, body), "--json"])

    assert result.exit_code == 1
    document = json.loads(result.stdout)
    assert document["reason_code"] == "invalid_parameter"
    assert document["parameters"] == ["--request"]
    assert fragment in document["reason"]
    assert CALLS == []


def test_a_missing_request_file_is_rejected(tmp_path: Path) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", str(tmp_path / "missing.json")])

    assert result.exit_code == 1
    assert "--request could not be read" in result.stderr


def test_a_selection_option_that_breaks_a_rule_names_the_option(tmp_path: Path) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), "--periods", "12"])

    assert result.exit_code == 1
    assert "--periods" in result.stderr
    assert CALLS == []


def test_two_output_flags_are_rejected(tmp_path: Path) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), "--details", "--json"])

    assert result.exit_code == 1
    assert "Choose only one of" in result.stderr or "Choose only one of" in result.stdout


def test_a_run_without_a_beta_exits_with_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def run(*arguments: object, **keywords: object) -> PortfolioBetaResult:
        del arguments, keywords
        return run_portfolio(
            portfolio_of([line("a", "AAA", "100")]),
            {"AAA": failed("AAA", PortfolioBetaReason.INSUFFICIENT_HISTORY, CalculationStatus.INPUT_UNAVAILABLE)},
        )

    monkeypatch.setattr(portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: run})
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path)])

    assert result.exit_code == 1
    assert "No beta:" in result.stderr


def test_save_keeps_the_analysis_and_names_its_id(tmp_path: Path, isolated_cli_settings: ProjectSettings) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), "--save", "--json"])
    saved = list_portfolio_analyses(ApplicationContext(settings=isolated_cli_settings), 10, 0).summaries

    assert result.exit_code == 0
    assert len(saved) == 1
    assert f"Saved portfolio analysis {saved[0].portfolio_analysis_id}" in result.stderr
    assert json.loads(result.stdout)["portfolio_analysis_id"] == str(saved[0].portfolio_analysis_id)


def test_without_save_nothing_is_kept_and_the_document_names_no_id(
    tmp_path: Path, isolated_cli_settings: ProjectSettings
) -> None:
    result = runner.invoke(app, ["portfolio-beta", "--request", _request(tmp_path), "--json"])

    assert result.exit_code == 0
    assert json.loads(result.stdout)["portfolio_analysis_id"] is None
    assert list_portfolio_analyses(ApplicationContext(settings=isolated_cli_settings), 10, 0).summaries == ()
