"""Unit tests for validating the Typer CLI controller commands and option routing."""

import json
import re
from collections.abc import Iterator
from contextlib import AbstractContextManager
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.constants import TrendStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField, ProviderFact
from investment_analysis_engine.data.instrument_profile import InstrumentKind
from investment_analysis_engine.data.market_data import MarketDataContext
from investment_analysis_engine.data.sec_edgar.financial_facts import AnchorYearEndRequest, AnchorYearEndResolution
from investment_analysis_engine.evaluation.fixtures.graham import (
    NOW,
    SECURITY_ID,
    SUBJECT_MISSING,
)
from investment_analysis_engine.evaluation.fixtures.instrument_profiles import fixture_instrument_profile
from investment_analysis_engine.strategies._graham.application import build_graham_resolver
from investment_analysis_engine.strategies.graham_growth.calculation import GrahamGrowthInputResolver
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputResolver
from investment_analysis_engine.strategies.momentum.analyzer import MomentumMetrics, MomentumRun
from tests._cli_helpers import carry_profile, normalize_cli_output
from tests._sec_labeled_graham import SecLabeledGrahamProvider, sec_labeled_growth_resolver, sec_labeled_number_resolver

pytestmark = pytest.mark.usefixtures("isolated_cli_settings")

runner = CliRunner()

# The suite switches the automatic provider check off (tests/conftest.py), which the first line after a Yahoo
# failure says.
_YAHOO_NOT_CHECKED_SWITCHED_OFF = "Yahoo Finance was not checked (the provider check is turned off)."
_PROVIDER_FAILURE_REASON = "Historical prices could not be retrieved from the market-data provider."


def test_root_help_exposes_analysis_commands_without_shell_setup() -> None:
    """Keep shell script generation out of the public investor interface."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    output = normalize_cli_output(result.output)
    for command in ("momentum", "graham-number", "graham-growth", "fcf-growth", "evaluate"):
        assert command in output
    assert "--help" in output
    assert "--install-completion" not in output
    assert "--show-completion" not in output


@pytest.mark.parametrize("option", ["--show-completion", "--install-completion"])
def test_shell_setup_options_are_not_public_commands(option: str) -> None:
    """Unsupported shell setup cannot emit scripts or install profile changes."""
    result = runner.invoke(app, [option])
    assert result.exit_code == 2
    assert "No such option" in normalize_cli_output(result.output)
    assert "Register-ArgumentCompleter" not in result.output


@pytest.fixture(autouse=True)
def disable_live_yfinance_identity_resolution() -> Iterator[None]:
    """Keep CLI tests deterministic by stubbing optional Yahoo identity metadata."""
    with (
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.resolve_security_identity",
            return_value=None,
        ),
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.resolve_instrument_kind", return_value=None
        ),
    ):
        yield


def test_normalize_cli_output_strips_ansi_and_box_characters() -> None:
    """Prove the helper removes ANSI escape codes and normalizes Rich box/border layout."""
    styled = "\x1b[1m--expected-growth\x1b[0m is required\n╭─╮\n│  use --no-cache for fresh data  │\n╰─╯"
    normalized = normalize_cli_output(styled)
    assert "--expected-growth is required" in normalized
    assert "use --no-cache for fresh data" in normalized
    assert "\x1b" not in normalized
    for ch in "─│┌┐└┘╭╮╰╯":
        assert ch not in normalized


class QuoteUnavailableProvider:
    """Delegate fixture fundamentals while making only the optional quote unavailable."""

    def __init__(self) -> None:
        """Initialize the deterministic fixture delegate."""
        self._delegate = SecLabeledGrahamProvider()

    def analysis_scope(
        self, *, subject_id: str, provider_id: str, as_of: datetime | None
    ) -> AbstractContextManager[None]:
        """Hold the analysis boundary for the anchor filing."""
        return self._delegate.analysis_scope(subject_id=subject_id, provider_id=provider_id, as_of=as_of)

    def resolve_anchor_year_end(self, request: AnchorYearEndRequest) -> AnchorYearEndResolution:
        """Return the fixture issuer's anchor annual filing."""
        return self._delegate.resolve_anchor_year_end(request)

    def fetch_facts(self, request: FinancialFactRequest, *, effective_as_of: datetime) -> tuple[ProviderFact, ...]:
        if request.field_name is FinancialField.CURRENT_PRICE:
            return ()
        return self._delegate.fetch_facts(request, effective_as_of=effective_as_of)


@pytest.fixture
def mock_metrics() -> MomentumMetrics:
    """Generate static mock momentum results."""
    return MomentumMetrics(
        ticker="BTC-USD",
        status=TrendStatus.BULLISH,
        current_price=100.0,
        short_sma_val=98.0,
        long_sma_val=95.0,
        crossover_signal=1.0,
        timestamp=datetime(2026, 8, 22, 12, 0, tzinfo=UTC),
    )


@pytest.fixture
def fixture_resolver() -> GrahamNumberInputResolver:
    """Return the deterministic Slice-D resolver used by CLI tests."""
    return sec_labeled_number_resolver()


def test_cli_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "momentum" in result.output.lower()
    assert "graham" in result.output.lower()
    assert "financial" in result.output.lower()


def test_cli_main_callback() -> None:
    result = runner.invoke(app, [])
    assert result.exit_code in (0, 2)


@pytest.fixture
def mock_momentum_run(mock_metrics: MomentumMetrics) -> MomentumRun:
    """Pair mock Momentum metrics with retained daily market context."""
    return MomentumRun(
        ticker=mock_metrics.ticker,
        effective_as_of=mock_metrics.timestamp,
        execution_status=CalculationStatus.OK,
        metrics=mock_metrics,
        market_data=MarketDataContext(
            provider_id="fixture-market-source",
            observation_interval="1d",
            data_as_of=date(2026, 8, 21),
            currency="USD",
            observation_count=500,
        ),
    )


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_success_uses_investor_presenter(mock_run: MagicMock, mock_momentum_run: MomentumRun) -> None:
    mock_run.return_value = mock_momentum_run
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "BTC-USD"])

    assert result.exit_code == 0
    assert "BTC-USD — Momentum" in result.output
    assert "Status: Bullish Trend" in result.output
    assert "Price used (Close): 100.00 USD" in result.output
    assert "50-day SMA: 98.00 USD" in result.output
    assert "200-day SMA: 95.00 USD" in result.output
    assert "SMA spread:" in result.output
    assert "Data: fixture-market-source · daily · through 2026-08-21" in result.output
    assert "Limitation:" in result.output
    assert "Analysis Complete" not in result.output
    assert "cli_runtime" not in result.output


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_presents_only_the_profile_embedded_in_the_run(
    mock_run: MagicMock, mock_momentum_run: MomentumRun
) -> None:
    """The presenter reads ``run.instrument_profile``; a run without one is an invariant failure."""
    mock_run.return_value = replace(mock_momentum_run, instrument_profile=None)

    result = runner.invoke(app, ["momentum", "BTC-USD"])

    assert result.exit_code == 1
    assert "Unable to analyze BTC-USD: invalid analysis inputs or provider data." in normalize_cli_output(result.output)


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_known_etf_remains_applicable_and_retains_kind(
    mock_run: MagicMock,
    mock_momentum_run: MomentumRun,
) -> None:
    assert mock_momentum_run.metrics is not None
    mock_run.return_value = replace(
        mock_momentum_run, ticker="FLSW", metrics=replace(mock_momentum_run.metrics, ticker="FLSW")
    )
    carry_profile(mock_run)
    profile = fixture_instrument_profile(
        "FLSW",
        kind=InstrumentKind.ETF,
        provider_value="ETF",
        instrument_name="Franklin FTSE Switzerland ETF",
    )

    with patch(
        "investment_analysis_engine.strategies.momentum.workspace.compose_instrument_profile", return_value=profile
    ):
        result = runner.invoke(app, ["momentum", "FLSW", "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["status"] == "ok"
    assert payload["result"]["trend"] == "BULLISH"
    assert payload["security_identity"]["instrument_name"] == "Franklin FTSE Switzerland ETF"
    assert payload["instrument_kind"]["kind"] == "etf"


def test_cli_momentum_without_ticker_gives_the_message_the_other_commands_give() -> None:
    momentum = runner.invoke(app, ["momentum"])
    graham = runner.invoke(app, ["graham-number"])

    assert momentum.exit_code == graham.exit_code == 1
    assert momentum.stderr.strip() == "TICKER is required. Use 'ian momentum TICKER'."
    assert momentum.stderr.strip().replace("momentum", "graham-number") == graham.stderr.strip()


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_legacy_ticker_option_still_routes(mock_run: MagicMock, mock_momentum_run: MomentumRun) -> None:
    mock_run.return_value = mock_momentum_run
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "--ticker", "BTC-USD"])

    assert result.exit_code == 0
    mock_run.assert_called_once()
    assert mock_run.call_args.kwargs["ticker"] == "BTC-USD"


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_with_options(mock_run: MagicMock, mock_momentum_run: MomentumRun) -> None:
    mock_run.return_value = mock_momentum_run
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "AAPL", "-s", "10", "-l", "30"])

    assert result.exit_code == 0
    config_passed = mock_run.call_args.kwargs["config"]
    assert config_passed.short_window == 10
    assert config_passed.long_window == 30


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_reports_identity_from_retained_market_context(
    mock_run: MagicMock,
    mock_metrics: MomentumMetrics,
) -> None:
    mock_run.return_value = MomentumRun(
        ticker=mock_metrics.ticker,
        effective_as_of=mock_metrics.timestamp,
        execution_status=CalculationStatus.OK,
        metrics=mock_metrics,
        market_data=MarketDataContext(
            provider_id="alternate-market-source",
            observation_interval="1d",
            data_as_of=date(2026, 8, 21),
            currency="CAD",
            observation_count=300,
        ),
    )
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "BTC-USD", "--details"])

    assert result.exit_code == 0
    assert "Data provider: alternate-market-source" in result.output
    assert "Data provider: yfinance" not in result.output
    assert "Currency: CAD" in result.output


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_insufficient_history_is_unknown_without_nan(mock_run: MagicMock) -> None:
    metrics = MomentumMetrics(
        ticker="SHORT",
        status=TrendStatus.UNKNOWN,
        current_price=12.0,
        short_sma_val=None,
        long_sma_val=None,
        crossover_signal=None,
        timestamp=datetime(2026, 8, 22, 12, 0, tzinfo=UTC),
    )
    mock_run.return_value = MomentumRun(
        ticker=metrics.ticker,
        effective_as_of=metrics.timestamp,
        execution_status=CalculationStatus.INPUT_UNAVAILABLE,
        reason_code=ReasonCode.INSUFFICIENT_HISTORY,
        reason="The long moving average requires 200 observations; 3 were available.",
        metrics=metrics,
        market_data=MarketDataContext(
            provider_id="fixture-market-source",
            observation_interval="1d",
            data_as_of=date(2026, 8, 21),
            currency="USD",
            observation_count=3,
        ),
    )
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "SHORT"])

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "Unknown State" in result.stderr
    assert "insufficient history" in result.stderr.lower()
    assert "3 observations available; 50 required for the short SMA and 200 required for the long SMA." in result.stderr
    assert re.search(r"\bnan\b", result.output, flags=re.IGNORECASE) is None


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_json_uses_null_not_nan_and_semantic_state(mock_run: MagicMock) -> None:
    metrics = MomentumMetrics(
        ticker="SHORT",
        status=TrendStatus.UNKNOWN,
        current_price=12.0,
        short_sma_val=None,
        long_sma_val=None,
        crossover_signal=None,
        timestamp=datetime(2026, 8, 22, 12, 0, tzinfo=UTC),
    )
    mock_run.return_value = MomentumRun(
        ticker=metrics.ticker,
        effective_as_of=metrics.timestamp,
        execution_status=CalculationStatus.INPUT_UNAVAILABLE,
        reason_code=ReasonCode.INSUFFICIENT_HISTORY,
        reason="The long moving average requires 200 observations; 3 were available.",
        metrics=metrics,
        market_data=MarketDataContext(
            provider_id="fixture-market-source",
            observation_interval="1d",
            data_as_of=date(2026, 8, 21),
            currency="USD",
            observation_count=3,
        ),
    )
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "SHORT", "--json"])

    assert result.exit_code == 1
    assert "NaN" not in result.output
    payload = json.loads(result.stdout)
    assert payload["schema_version"] == 16
    assert payload["status"] == "input_unavailable"
    assert payload["reason_code"] == "insufficient_history"
    assert payload["result"]["short_sma"] is None
    assert payload["result"]["long_sma"] is None
    assert payload["result"]["crossover_signal"] is None
    assert payload["result"]["crossover_state"] is None
    assert payload["result"]["price_basis"] == "latest_historical_close"
    assert payload["source"]["interval"] == "1d"
    assert payload["source"]["observation_count"] == 3


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_diagnostics_are_retained_and_useful(mock_run: MagicMock, mock_momentum_run: MomentumRun) -> None:
    mock_run.return_value = mock_momentum_run
    carry_profile(mock_run)

    result = runner.invoke(app, ["momentum", "BTC-USD", "--diagnostics"])

    assert result.exit_code == 0
    assert "Raw crossover signal: 1" in result.output
    assert "Trend relationship: short_above_long" in result.output
    assert "provider=fixture-market-source" in result.output
    assert "No execution trace was retained" not in result.output


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_data_fetch_failure_is_one_clean_message(mock_run: MagicMock) -> None:
    mock_run.side_effect = DataFetchError("provider-library key currentTradingPeriod leaked here")

    result = runner.invoke(app, ["momentum", "FCIM"])

    assert result.exit_code == 1
    assert "Unable to analyze FCIM" in result.output
    assert "a data provider failed; the failure was not classified" in result.output.lower()
    assert "verify ticker" not in result.output.lower()
    assert "currentTradingPeriod" not in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize(
    ("kind", "message"),
    [
        (ProviderFailureKind.UNREACHABLE, "Unable to analyze FCIM: yfinance did not serve the request."),
        (ProviderFailureKind.RATE_LIMITED, "Unable to analyze FCIM: yfinance is limiting requests."),
        (
            ProviderFailureKind.UNEXPECTED_RESPONSE,
            "Unable to analyze FCIM. Yahoo Finance has changed how it answers, so this version of the Engine cannot "
            "read its prices. Your ticker and settings are not the cause. Check for an Engine update.",
        ),
        (ProviderFailureKind.NO_DATA, "Unable to analyze FCIM: yfinance returned no data for it."),
    ],
)
@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_classified_failure_names_its_kind_in_text_and_json(
    mock_run: MagicMock, kind: ProviderFailureKind, message: str
) -> None:
    mock_run.side_effect = DataFetchError("library detail leaked here", kind=kind, provider_id="yfinance")

    text = runner.invoke(app, ["momentum", "FCIM"])
    assert text.exit_code == 1
    assert text.stderr.strip() == message
    assert "library detail" not in text.output

    document = json.loads(runner.invoke(app, ["momentum", "FCIM", "--json"]).stdout)
    assert document["reason_code"] == f"provider_{kind.value}"
    assert document["status"] == "input_unavailable"
    assert document["reason"] == message
    assert document["provider_failure"] == {
        "reason_code": f"provider_{kind.value}",
        "inputs": [{"input": None, "provider_id": "yfinance", "kind": kind.value}],
    }


@patch("investment_analysis_engine.strategies.momentum.workspace.MomentumAnalyzer.run_analysis")
def test_cli_momentum_analysis_failure_does_not_expose_internal_text(mock_run: MagicMock) -> None:
    mock_run.side_effect = ValueError("Validation error. See https://errors.pydantic.dev/2.0/v/value_error")

    result = runner.invoke(app, ["momentum", "AAPL"])

    assert result.exit_code == 1
    assert "Unable to analyze AAPL: invalid analysis inputs or provider data." in result.output
    assert "pydantic.dev" not in result.output


def test_cli_momentum_rejects_reversed_windows_specifically() -> None:
    result = runner.invoke(app, ["momentum", "AAPL", "--short-window", "30", "--long-window", "10"])

    assert result.exit_code == 1
    assert "--short-window (30) must be smaller than --long-window (10)" in result.output
    assert "available price history" not in result.output


def test_cli_momentum_rejects_non_positive_window_specifically() -> None:
    result = runner.invoke(app, ["momentum", "AAPL", "--short-window", "0", "--long-window", "30"])

    assert result.exit_code == 1
    assert "--short-window must be positive (received 0)" in result.output


def test_cli_momentum_help_explains_daily_windows_and_defaults() -> None:
    result = runner.invoke(app, ["momentum", "--help"])

    assert result.exit_code == 0
    normalized_output = normalize_cli_output(result.output)
    assert "Short SMA window in daily market observations" in normalized_output
    assert "Long SMA window in daily market observations" in normalized_output
    assert "[default: (from settings: 50)]" in normalized_output
    assert "[default: (from settings: 200)]" in normalized_output


def test_cli_presentation_modes_are_mutually_exclusive() -> None:
    result = runner.invoke(app, ["momentum", "AAPL", "--details", "--json"])

    assert result.exit_code == 1
    assert "Choose only one" in json.loads(result.stdout)["reason"]


def test_cli_graham_missing_sec_user_agent_is_clean_configuration_error() -> None:
    with patch("investment_analysis_engine.cli_support.settings.sec_user_agent", None):
        result = runner.invoke(app, ["graham-number", "AAPL"])

    assert result.exit_code == 1
    assert "SEC EDGAR access is not configured" in result.output
    assert "SEC_USER_AGENT" in result.output
    assert "ian user set" in result.output
    assert "your-email@example.com" in result.output
    assert "Pass user_agent" not in result.output
    assert "Traceback" not in result.output


@pytest.mark.parametrize("resolver_type", [GrahamNumberInputResolver, GrahamGrowthInputResolver])
@patch("investment_analysis_engine.application.providers.SecEdgarFinancialFactsAdapter")
def test_graham_resolver_passes_configured_sec_identity_explicitly(
    mock_sec_adapter: MagicMock,
    resolver_type: type[GrahamNumberInputResolver | GrahamGrowthInputResolver],
    tmp_path: Path,
) -> None:
    declared_identity = "investment-analysis-engine-test test@example.invalid"
    context = ApplicationContext(
        settings=ProjectSettings.model_validate({"config_dir": tmp_path, "SEC_USER_AGENT": declared_identity})
    )

    build_graham_resolver(context, resolver_type=resolver_type, clock=lambda: datetime.now(UTC))

    mock_sec_adapter.assert_called_once()
    keywords = mock_sec_adapter.call_args.kwargs
    assert keywords["user_agent"] == declared_identity
    assert keywords["ticker_overrides"] == {}
    assert keywords["listing_links"] is None


def test_cli_graham_number_concise_analysis(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(app, ["graham-number", SECURITY_ID])

    assert result.exit_code == 0
    assert f"{SECURITY_ID} — Graham Number" in result.output
    assert "Graham Number (maximum indicated price):" in result.output
    assert "screening ceiling" in result.output
    assert "Intrinsic Value" not in result.output
    assert "USER ASSUMPTION" not in result.output


def test_cli_graham_legacy_ticker_option_still_routes(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(app, ["graham-number", "--ticker", SECURITY_ID])

    assert result.exit_code == 0
    assert f"{SECURITY_ID} — Graham Number" in result.output


def test_cli_graham_number_json_has_schema_and_provenance(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(app, ["graham-number", SECURITY_ID, "--json"])

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["schema_version"] == 17
    assert payload["analysis"] == "graham_number"
    assert payload["method"] == "graham_number"
    assert payload["ticker"] == SECURITY_ID
    assert payload["status"] == "ok"
    assert payload["result"]["maximum_indicated_price"] is not None
    assert payload["inputs"]["eps"]["basis"] == "three_year_average"
    assert payload["inputs"]["eps"]["source_kind"] == "derived"


@pytest.mark.parametrize(
    ("method_arguments", "method_label"),
    [
        ([], "Graham Number"),
        (
            ["--expected-growth", "5.0", "--aaa-yield", "4.4"],
            "Graham Growth Value",
        ),
    ],
)
def test_cli_graham_known_etf_is_successful_not_applicable_before_input_resolution(
    fixture_resolver: GrahamNumberInputResolver,
    growth_fixture_resolver: GrahamGrowthInputResolver,
    method_arguments: list[str],
    method_label: str,
) -> None:
    profile = fixture_instrument_profile(
        "FLSW",
        kind=InstrumentKind.ETF,
        provider_value="ETF",
        instrument_name="Franklin FTSE Switzerland ETF",
    )
    with (
        patch(
            "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
            return_value=growth_fixture_resolver if method_arguments else fixture_resolver,
        ),
        patch(
            "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver",
            return_value=growth_fixture_resolver if method_arguments else fixture_resolver,
        ),
        patch(
            "investment_analysis_engine.strategies._shared.invocation.compose_production_profile",
            return_value=profile,
        ),
        patch(
            "investment_analysis_engine.strategies._shared.invocation.compose_production_profile",
            return_value=profile,
        ),
        patch.object(
            fixture_resolver,
            "assemble_graham_number",
            wraps=fixture_resolver.assemble_graham_number,
        ) as number,
        patch.object(
            growth_fixture_resolver, "assemble_growth_value", wraps=growth_fixture_resolver.assemble_growth_value
        ) as growth,
    ):
        result = runner.invoke(
            app,
            [
                "graham-growth" if method_arguments else "graham-number",
                "FLSW",
                *method_arguments,
            ],
        )

    assert result.exit_code == 0
    assert result.output.startswith(f"Franklin FTSE Switzerland ETF (FLSW) — {method_label}")
    assert "Status: not applicable" in result.output
    assert "company-level" in result.output
    assert "verify ticker" not in result.output.lower()
    number.assert_not_called()
    growth.assert_not_called()


def test_cli_graham_number_eps_override_inherits_default_basis(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(
            app,
            ["graham-number", SECURITY_ID, "--eps", "4.0", "--json"],
        )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["inputs"]["eps"]["source_kind"] == "override"
    assert payload["inputs"]["eps"]["basis"] == "three_year_average"
    assert any("EPS is a user override" in warning for warning in payload["warnings"])


def test_cli_graham_number_optional_quote_failure_preserves_value() -> None:
    resolver = GrahamNumberInputResolver(QuoteUnavailableProvider(), clock=lambda: NOW)

    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver", return_value=resolver
    ):
        result = runner.invoke(app, ["graham-number", SECURITY_ID])

    assert result.exit_code == 0
    assert "Graham Number (maximum indicated price):" in result.output
    assert "Current price: unavailable" in result.output
    assert "Price comparison: unavailable" in result.output
    assert "Current quote unavailable" in result.output
    assert "Provider returned no data for the requested field" not in result.output


def test_cli_graham_growth_requires_expected_growth() -> None:
    result = runner.invoke(app, ["graham-growth", "AAPL", "--aaa-yield", "4.2"])

    assert result.exit_code == 2
    assert "Missing option '--expected-growth'" in normalize_cli_output(result.output)


def test_cli_graham_growth_requires_aaa_override_until_series_is_approved() -> None:
    result = runner.invoke(app, ["graham-growth", "AAPL", "--expected-growth", "6.0"])

    assert result.exit_code == 2
    assert "Missing option '--aaa-yield'" in normalize_cli_output(result.output)


def test_cli_graham_number_rejects_growth_only_flags() -> None:
    result = runner.invoke(app, ["graham-number", "AAPL", "--expected-growth", "6.0"])

    assert result.exit_code == 2
    assert "No such option: --expected-growth" in normalize_cli_output(result.output)


def test_cli_graham_growth_rejects_bvps() -> None:
    result = runner.invoke(
        app,
        [
            "graham-growth",
            "AAPL",
            "--expected-growth",
            "6.0",
            "--aaa-yield",
            "4.2",
            "--bvps",
            "20",
        ],
    )

    assert result.exit_code == 2
    assert "No such option: --bvps" in normalize_cli_output(result.output)


def test_cli_graham_growth_override_heavy_analysis_is_conspicuous(
    growth_fixture_resolver: GrahamGrowthInputResolver,
) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver",
        return_value=growth_fixture_resolver,
    ):
        result = runner.invoke(
            app,
            [
                "graham-growth",
                SECURITY_ID,
                "--eps",
                "4.8",
                "--expected-growth",
                "6.5",
                "--aaa-yield",
                "4.15",
            ],
        )

    assert result.exit_code == 0
    assert "Expected growth assumption: 6.50 percentage points" in result.output
    assert "Graham Growth Value:" in result.output
    assert "EPS is a user override, not provider-verified data" in result.output
    assert "Warning: AAA yield is user-supplied rather than provider-verified." in result.output
    assert "expected_growth is a user override" not in result.output
    assert "current_aaa_yield is a user override" not in result.output


def test_cli_graham_fully_override_driven_unverified_ticker_is_rejected(
    growth_fixture_resolver: GrahamGrowthInputResolver,
) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver",
        return_value=growth_fixture_resolver,
    ):
        result = runner.invoke(
            app,
            [
                "graham-growth",
                "NOTREAL",
                "--eps",
                "4.8",
                "--expected-growth",
                "6.5",
                "--aaa-yield",
                "4.15",
                "--current-price",
                "50.0",
            ],
        )

    assert result.exit_code == 1
    assert "Unable to analyze NOTREAL" in result.output
    assert "verify ticker" not in result.output.lower()
    assert "no provider-backed security fact or quote was resolved" in result.output
    assert "Graham Growth Value:" not in result.output


def test_cli_graham_invalid_or_unavailable_ticker_has_one_clean_failure(
    fixture_resolver: GrahamNumberInputResolver,
) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(app, ["graham-number", SUBJECT_MISSING])

    assert result.exit_code == 1
    lines = [line for line in result.output.splitlines() if line.strip()]
    assert lines[0] == f"{SUBJECT_MISSING} — Graham Number"
    assert "Status: input unavailable" in lines
    assert any(line.startswith("Reason: Earnings per share is unavailable: ") for line in lines)
    assert "verify ticker" not in result.output.lower()
    assert "Traceback" not in result.output
    assert "pydantic.dev" not in result.output


def test_cli_graham_diagnostics_exposes_trace_only_when_requested(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        concise = runner.invoke(app, ["graham-number", SECURITY_ID])
        diagnostics = runner.invoke(
            app,
            ["graham-number", SECURITY_ID, "--diagnostics"],
        )

    assert concise.exit_code == 0
    assert diagnostics.exit_code == 0
    assert "Diagnostics" not in concise.output
    assert "Diagnostics" in diagnostics.output
    assert "cache" in diagnostics.output.lower()
    assert "provider" in diagnostics.output.lower()


def test_cli_graham_details_shows_financial_provenance(fixture_resolver: GrahamNumberInputResolver) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver",
        return_value=fixture_resolver,
    ):
        result = runner.invoke(app, ["graham-number", SECURITY_ID, "--details"])

    assert result.exit_code == 0
    assert "Details" in result.output
    assert "3-year average" in result.output
    assert "Source:" in result.output
    assert "sqrt(22.5" in result.output
    assert "derivation: arithmetic_mean" not in result.output


def test_cli_graham_conflicting_positional_and_option_tickers_are_an_invalid_parameter() -> None:
    result = runner.invoke(app, ["graham-number", "AAPL", "--ticker", "MSFT"])

    assert result.exit_code == 1
    assert "refer to different symbols" in result.output


def test_cli_graham_unexpected_failure_does_not_leak_exception_text() -> None:
    resolver = MagicMock(spec=GrahamNumberInputResolver)
    resolver.provider = SecLabeledGrahamProvider()
    resolver.assemble_graham_number.side_effect = RuntimeError("secret provider implementation detail")

    with patch(
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver", return_value=resolver
    ):
        result = runner.invoke(app, ["graham-number", "AAPL"])

    assert result.exit_code == 1
    assert "Unable to analyze AAPL: the analysis failed unexpectedly." in result.output
    assert "secret provider implementation detail" not in result.output
    assert "Traceback" not in result.output


def test_cli_graham_transitional_growth_flag_aliases_remain_supported(
    growth_fixture_resolver: GrahamGrowthInputResolver,
) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver",
        return_value=growth_fixture_resolver,
    ):
        result = runner.invoke(
            app,
            [
                "graham-growth",
                SECURITY_ID,
                "--expected-growth-rate",
                "6.5",
                "--current-aaa-yield",
                "4.15",
            ],
        )

    assert result.exit_code == 0
    assert "Graham Growth Value" in result.output


def test_cli_graham_growth_eps_override_inherits_three_year_average_basis(
    growth_fixture_resolver: GrahamGrowthInputResolver,
) -> None:
    with patch(
        "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver",
        return_value=growth_fixture_resolver,
    ):
        result = runner.invoke(
            app,
            [
                "graham-growth",
                SECURITY_ID,
                "--eps",
                "4.8",
                "--expected-growth",
                "6.5",
                "--aaa-yield",
                "4.15",
                "--json",
            ],
        )

    assert result.exit_code == 0
    payload = json.loads(result.output)
    assert payload["inputs"]["eps"]["source_kind"] == "override"
    assert payload["inputs"]["eps"]["basis"] == "three_year_average"


@pytest.fixture
def growth_fixture_resolver() -> GrahamGrowthInputResolver:
    """Return the deterministic Slice-D resolver used by CLI tests."""
    return sec_labeled_growth_resolver()


def test_cli_momentum_download_exception_names_the_unreachable_service_without_the_log() -> None:
    """D-b: an exception of the history read reaches the command's own output."""
    with patch(
        "investment_analysis_engine.data.yfinance.client.read_history",
        side_effect=ConnectionError("connection refused"),
    ):
        text = runner.invoke(app, ["momentum", "FCIM", "--no-cache"])
        document = json.loads(runner.invoke(app, ["momentum", "FCIM", "--no-cache", "--json"]).stdout)

    assert text.exit_code == 1
    lines = text.stderr.strip().splitlines()
    assert lines[0] == _YAHOO_NOT_CHECKED_SWITCHED_OFF
    assert "Status: provider error" in lines
    assert f"Reason: {_PROVIDER_FAILURE_REASON}" in lines
    assert "connection refused" not in text.stderr
    assert document["status"] == "provider_error"
    assert document["reason_code"] == "provider_error"
    assert document["reason"] == _PROVIDER_FAILURE_REASON
    assert document["result"] is None
    assert document["provider_failure"]["reason_code"] == "provider_unreachable"
    assert document["provider_failure"]["inputs"] == [
        {"input": "historical_close", "provider_id": "yfinance", "kind": "unreachable"}
    ]


def test_cli_momentum_empty_history_is_no_data_and_does_not_call_the_ticker_unknown() -> None:
    """D-b: an empty history is ``no_data``, and the message does not call the ticker unknown."""
    with patch("investment_analysis_engine.data.yfinance.client.read_history", return_value=pd.DataFrame()):
        text = runner.invoke(app, ["momentum", "FCIM", "--no-cache"])
        document = json.loads(runner.invoke(app, ["momentum", "FCIM", "--no-cache", "--json"]).stdout)

    assert text.exit_code == 1
    lines = text.stderr.strip().splitlines()
    assert lines[0] == _YAHOO_NOT_CHECKED_SWITCHED_OFF
    assert "Status: input unavailable" in lines
    assert "Reason: Yahoo Finance returned no price history for FCIM." in lines
    assert document["status"] == "input_unavailable"
    assert document["reason_code"] == "provider_no_data"
    assert document["reason"] == "Yahoo Finance returned no price history for FCIM."
    assert document["provider_failure"]["reason_code"] == "provider_no_data"
    for claim in ("unknown", "invalid", "does not exist", "not found", "delisted"):
        assert claim not in text.stderr.lower()
