"""Unit tests for validating the stateless MomentumAnalyzer indicator logic."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.constants import TrendStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.instrument_profile import InstrumentKind
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext
from investment_analysis_engine.data.yfinance.client import YFinanceClient
from investment_analysis_engine.evaluation.fixtures.instrument_profiles import fixture_instrument_profile
from investment_analysis_engine.strategies.momentum.analyzer import (
    MomentumAnalyzer,
    MomentumConfig,
    compute_momentum_metrics,
)
from tests._momentum_runs import assert_no_series_resolved, assert_not_calculated

_CONTEXT = AnalysisContext(as_of=None, executed_at=datetime(2026, 1, 20, tzinfo=UTC), use_cache=True)


@pytest.fixture
def sample_ohlcv_data() -> pd.DataFrame:
    """Generate basic base DataFrame structure mimicking standard yfinance layouts."""
    dates = pd.date_range(start="2026-01-01", periods=20, freq="D")
    data = {
        "Open": [100.0] * 20,
        "High": [102.0] * 20,
        "Low": [98.0] * 20,
        "Close": [100.0 + (i * 0.5) for i in range(20)],
        "Volume": [1000000] * 20,
    }
    return pd.DataFrame(data, index=dates)


@pytest.fixture
def bullish_dataframe() -> pd.DataFrame:
    """Generate a mock DataFrame representing a golden cross (short SMA > long SMA)."""
    dates = pd.date_range(start="2026-01-01", periods=10, freq="D")
    data = {"Close": [10.0, 11.0, 12.0, 13.0, 15.0, 20.0, 25.0, 30.0, 35.0, 40.0]}
    return pd.DataFrame(data, index=dates)


@pytest.fixture
def bearish_dataframe() -> pd.DataFrame:
    """Generate a mock DataFrame representing a death cross (short SMA < long SMA)."""
    dates = pd.date_range(start="2026-01-01", periods=10, freq="D")
    data = {"Close": [40.0, 38.0, 35.0, 30.0, 25.0, 20.0, 15.0, 12.0, 10.0, 8.0]}
    return pd.DataFrame(data, index=dates)


def test_momentum_config_has_no_defaults() -> None:
    with pytest.raises(ValueError, match="Field required"):
        MomentumConfig()  # type: ignore[call-arg]
    assert all(field.is_required() for field in MomentumConfig.model_fields.values())


def test_momentum_config_rejects_non_positive_windows() -> None:
    with pytest.raises(ValueError, match="greater than 0"):
        MomentumConfig(short_window=0, long_window=5, rsi_period=14, rsi_method="wilder")


@patch("investment_analysis_engine.data.yfinance.client.read_history")
def test_fetch_market_data_handles_multiindex_flattening(mock_download: MagicMock) -> None:
    multi_cols = pd.MultiIndex.from_product([["Open", "High", "Low", "Close", "Volume"], ["BTC-USD"]])
    multi_df = pd.DataFrame(np.random.randn(5, 5), columns=multi_cols)
    mock_download.return_value = multi_df

    df = YFinanceClient().fetch_data("BTC-USD", start_date="2026-01-01")

    assert not isinstance(df.columns, pd.MultiIndex)
    assert "Close" in df.columns


def test_analyze_momentum_bullish(bullish_dataframe: pd.DataFrame) -> None:
    metrics = compute_momentum_metrics(
        df=bullish_dataframe,
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        ticker="BTC-USD",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )

    assert metrics.ticker == "BTC-USD"
    assert metrics.status == TrendStatus.BULLISH
    assert metrics.current_price == 40.0
    assert metrics.short_sma_val is not None
    assert metrics.long_sma_val is not None
    assert metrics.short_sma_val > metrics.long_sma_val
    assert isinstance(metrics.timestamp, datetime)


def test_analyze_momentum_bearish(bearish_dataframe: pd.DataFrame) -> None:
    metrics = compute_momentum_metrics(
        df=bearish_dataframe,
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        ticker="BTC-USD",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )

    assert metrics.status == TrendStatus.BEARISH
    assert metrics.current_price == 8.0
    assert metrics.short_sma_val is not None
    assert metrics.long_sma_val is not None
    assert metrics.short_sma_val < metrics.long_sma_val


def test_run_analysis_retains_market_metadata(bullish_dataframe: pd.DataFrame) -> None:
    market_data = HistoricalMarketData(
        frame=bullish_dataframe,
        context=MarketDataContext(
            provider_id="fixture-market",
            observation_interval="1d",
            data_as_of=date(2026, 1, 10),
            currency="USD",
            observation_count=10,
        ),
    )
    provider = MagicMock()
    provider.fetch_historical_data.return_value = market_data
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")

    run = analyzer.run_analysis(
        ticker="BTC-USD",
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        context=_CONTEXT,
    )

    assert run.metrics is not None
    assert run.metrics.status is TrendStatus.BULLISH
    assert run.market_data == market_data.context
    provider.fetch_historical_data.assert_called_once_with("BTC-USD", "2026-01-01", use_cache=True)


@pytest.mark.parametrize("with_profile", [True, False])
def test_run_analysis_embeds_the_context_instrument_profile(
    bullish_dataframe: pd.DataFrame, *, with_profile: bool
) -> None:
    """The result carries exactly the profile the caller supplied, or None when there is none."""
    provider = MagicMock()
    provider.fetch_historical_data.return_value = HistoricalMarketData(
        frame=bullish_dataframe, context=MarketDataContext(provider_id="fixture-market")
    )
    profile = fixture_instrument_profile("BTC-USD", kind=InstrumentKind.EQUITY, provider_value="EQUITY")
    context = AnalysisContext(
        as_of=None,
        executed_at=datetime(2026, 1, 20, tzinfo=UTC),
        use_cache=True,
        instrument_profile=profile if with_profile else None,
    )
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")

    run = analyzer.run_analysis(
        ticker="BTC-USD",
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        context=context,
    )

    assert run.instrument_profile is (profile if with_profile else None)


def test_run_analysis_forwards_disabled_cache_to_the_client(bullish_dataframe: pd.DataFrame) -> None:
    """``context.use_cache=False`` must reach the wrapped client's own per-call gate."""
    market_data = HistoricalMarketData(
        frame=bullish_dataframe,
        context=MarketDataContext(
            provider_id="fixture-market",
            observation_interval="1d",
            data_as_of=date(2026, 1, 10),
            currency="USD",
            observation_count=10,
        ),
    )
    provider = MagicMock()
    provider.fetch_historical_data.return_value = market_data
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")
    context = AnalysisContext(as_of=None, executed_at=datetime(2026, 1, 20, tzinfo=UTC), use_cache=False)

    analyzer.run_analysis(
        ticker="BTC-USD",
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        context=context,
    )

    provider.fetch_historical_data.assert_called_once_with("BTC-USD", "2026-01-01", use_cache=False)


def test_insufficient_window_history_returns_unknown_without_nan() -> None:
    df = pd.DataFrame({"Close": [10.0, 11.0, 12.0]})

    metrics = compute_momentum_metrics(
        df=df,
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        ticker="SHORT",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )

    assert metrics.status is TrendStatus.UNKNOWN
    assert metrics.current_price == 12.0
    assert metrics.short_sma_val == pytest.approx(11.5)
    assert metrics.long_sma_val is None
    assert metrics.crossover_signal is None


def test_non_finite_latest_price_is_rejected() -> None:
    df = pd.DataFrame({"Close": [10.0, 11.0, float("nan")]})

    with pytest.raises(ValueError, match="Momentum latest close must be finite"):
        compute_momentum_metrics(
            df=df,
            config=MomentumConfig(short_window=2, long_window=3, rsi_period=14, rsi_method="wilder"),
            ticker="BAD",
            timestamp=datetime(2026, 1, 20, tzinfo=UTC),
        )


def test_analyze_momentum_ticker_override_invariant(sample_ohlcv_data: pd.DataFrame) -> None:
    metrics = compute_momentum_metrics(
        df=sample_ohlcv_data,
        config=MomentumConfig(short_window=3, long_window=7, rsi_period=14, rsi_method="wilder"),
        ticker="ETH-USD",
        timestamp=datetime(2026, 1, 20, tzinfo=UTC),
    )

    assert metrics.ticker == "ETH-USD"


def test_analyze_momentum_window_validation() -> None:
    with pytest.raises(ValueError, match="must be smaller than Long window"):
        MomentumConfig(short_window=20, long_window=10, rsi_period=14, rsi_method="wilder")


@patch("investment_analysis_engine.data.yfinance.client.YFinanceClient.fetch_data_with_context")
def test_analyze_momentum_empty_dataset_fault(mock_fetch: MagicMock) -> None:
    mock_fetch.side_effect = DataFetchError("No market data was returned for ticker 'XYZ'.")

    analyzer = MomentumAnalyzer(market_data_provider=YFinanceClient(), start_date="2026-01-01")
    run = analyzer.run_analysis(
        ticker="XYZ",
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        context=_CONTEXT,
    )

    assert_not_calculated(run, CalculationStatus.PROVIDER_ERROR, code=ReasonCode.PROVIDER_ERROR)
    assert_no_series_resolved(run)
    assert run.provider_failure is None
    assert run.reason is not None
    assert "No market data was returned" not in run.reason
    assert run.ticker == "XYZ"
    assert run.effective_as_of == _CONTEXT.effective_as_of


def test_a_successful_run_reports_ok_with_its_identity_and_no_reason(bullish_dataframe: pd.DataFrame) -> None:
    provider = MagicMock()
    provider.fetch_historical_data.return_value = HistoricalMarketData(
        frame=bullish_dataframe, context=MarketDataContext(provider_id="fixture-market")
    )
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")

    run = analyzer.run_analysis(
        ticker=" btc-usd ",
        config=MomentumConfig(short_window=2, long_window=5, rsi_period=14, rsi_method="wilder"),
        context=_CONTEXT,
    )

    assert run.execution_status is CalculationStatus.OK
    assert (run.ticker, run.effective_as_of) == ("BTC-USD", _CONTEXT.effective_as_of)
    assert (run.reason, run.reason_code, run.provider_failure) == (None, None, None)
    assert run.metrics is not None
    assert run.metrics.ticker == run.ticker
