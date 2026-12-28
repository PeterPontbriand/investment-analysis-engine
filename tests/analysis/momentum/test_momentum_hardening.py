"""Slice F regression coverage for Momentum's shared contracts."""

from datetime import UTC, date, datetime, time

import pandas as pd
import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.evaluation.fixtures.market_data import FixtureMarketDataProvider
from investment_analysis_engine.strategies.momentum.analyzer import (
    MomentumAnalyzer,
    MomentumConfig,
    MomentumInputResolver,
    MomentumResolution,
    compute_momentum_metrics,
)
from tests._momentum_runs import assert_no_series_resolved, assert_not_calculated


def test_resolver_truncates_future_bars_and_retains_provenance() -> None:
    """No observation after effective as_of reaches calculation inputs."""
    frame = pd.DataFrame(
        {"Close": [10.0, 11.0, 12.0, 1000.0, 2000.0, 3000.0]},
        index=pd.date_range("2026-01-01", periods=6, tz=UTC),
    )
    resolver = MomentumInputResolver(
        FixtureMarketDataProvider(frame),
        clock=lambda: datetime(2026, 2, 1, tzinfo=UTC),
    )
    boundary = datetime.combine(date(2026, 1, 3), time.max, tzinfo=UTC)  # a date-only boundary

    resolved = resolver.resolve(
        ticker="TEST", start_date="2026-01-01", as_of=boundary, effective_as_of=boundary, use_cache=True
    )

    assert isinstance(resolved, MomentumResolution)
    assert resolved.market_data.frame["Close"].tolist() == [10.0, 11.0, 12.0]
    assert len(resolved.price_inputs) == 3
    assert all(value.provider_id == "fixture_market" for value in resolved.price_inputs)
    assert all(value.currency == "USD" for value in resolved.price_inputs)
    assert all(value.observed_at is not None and value.observed_at <= boundary for value in resolved.price_inputs)
    assert [event.stage.value for event in resolved.resolution_trace.events] == [
        "provider",
        "provider",
        "validation",
    ]


def test_metric_results_classify_insufficient_history() -> None:
    """A short history leaves the long SMA absent and RSI on the standard unavailable metric contract."""
    metrics = compute_momentum_metrics(
        df=pd.DataFrame({"Close": [10.0, 11.0, 12.0]}),
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=4),
        ticker="SHORT",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )

    assert metrics.short_sma_val is not None
    assert metrics.long_sma_val is None
    assert metrics.rsi_14.status is MetricStatus.UNAVAILABLE
    assert metrics.rsi_14.reason_code is ReasonCode.INSUFFICIENT_HISTORY


def test_momentum_config_validates_all_periods() -> None:
    """The typed config owns and validates SMA/RSI periods."""
    config = MomentumConfig(short_window=20, long_window=50, rsi_period=10)
    assert (config.short_window, config.long_window, config.rsi_period) == (20, 50, 10)
    with pytest.raises(ValueError, match="smaller than Long window"):
        MomentumConfig(short_window=50, long_window=20, rsi_period=14)


def test_first_valid_long_window_does_not_invent_a_crossover() -> None:
    """An event needs a prior valid pair even when today's trend is known."""
    metrics = compute_momentum_metrics(
        df=pd.DataFrame({"Close": [1.0, 2.0, 3.0]}),
        config=MomentumConfig(short_window=2, long_window=3, rsi_period=2),
        ticker="ACME",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )
    assert metrics.short_sma_val == 2.5
    assert metrics.long_sma_val == 2.0
    assert metrics.crossover_signal is None


@pytest.mark.parametrize("invalid", [float("nan"), float("inf")])
def test_run_analysis_rejects_invalid_values_outside_latest_windows(invalid: float) -> None:
    """run_analysis's re-check must still catch a concealed invalid observation.

    compute_momentum_metrics is now pure and trusts its input; only run_analysis's
    re-check protects against an invalid observation that rolling-window
    arithmetic would otherwise conceal outside the latest windows.
    """
    frame = pd.DataFrame(
        {"Close": [invalid, 2.0, 3.0, 4.0]},
        index=pd.date_range("2026-01-01", periods=4, tz=UTC),
    )
    context = AnalysisContext(as_of=None, executed_at=datetime(2026, 1, 5, tzinfo=UTC), use_cache=True)
    analyzer = MomentumAnalyzer(market_data_provider=FixtureMarketDataProvider(frame), start_date="2026-01-01")
    run = analyzer.run_analysis(
        ticker="ACME",
        config=MomentumConfig(short_window=2, long_window=3, rsi_period=2),
        context=context,
    )

    assert_not_calculated(run, CalculationStatus.INPUT_UNAVAILABLE, code=None, reason_contains="finite")
    assert_no_series_resolved(run)
