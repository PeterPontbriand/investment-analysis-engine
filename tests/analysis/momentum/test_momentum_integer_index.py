"""ESC-25: Momentum never reports dates the provider's frame did not supply.

A historical frame whose index is not date-like fails the shared quality check, so Momentum rejects it
instead of reading the index as epoch nanoseconds (which produced observation dates of 1970-01-01).
Frames with an allowlisted date index keep their own dates in the result's provenance.
"""

from datetime import UTC, date, datetime, time
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext
from investment_analysis_engine.data.quality import (
    QualityContext,
    QualityOutcome,
    evaluate_historical_quality,
)
from investment_analysis_engine.strategies.momentum.analyzer import (
    MomentumAnalyzer,
    MomentumConfig,
    MomentumInputResolver,
    MomentumRun,
    MomentumUnresolved,
)
from tests._momentum_runs import assert_no_series_resolved, assert_not_calculated

EXECUTED_AT = datetime(2026, 9, 1, tzinfo=UTC)
CLOSES = [100.0, 101.0, 102.0, 103.0, 104.0]
CONFIG = MomentumConfig(short_window=2, long_window=3, rsi_period=3, rsi_method="wilder")
DAYS = [date(2026, 8, day) for day in range(10, 15)]


def _data(index: pd.Index | None) -> HistoricalMarketData:
    frame = pd.DataFrame({"Close": CLOSES}) if index is None else pd.DataFrame({"Close": CLOSES}, index=index)
    return HistoricalMarketData(
        frame,
        MarketDataContext(
            provider_id="fixture",
            observation_interval="1d",
            currency="USD",
            observation_count=5,
            data_as_of=None if index is None else DAYS[-1],
        ),
    )


def _run(data: HistoricalMarketData) -> MomentumRun:
    provider = MagicMock()
    provider.fetch_historical_data.return_value = data
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")
    context = AnalysisContext(as_of=None, executed_at=EXECUTED_AT, use_cache=True)
    return analyzer.run_analysis("ACME", context, CONFIG)


def test_integer_indexed_frame_is_rejected_with_the_index_rule() -> None:
    run = _run(_data(None))

    assert_not_calculated(run, CalculationStatus.INPUT_UNAVAILABLE, code=None, reason_contains="date-like index")
    assert_no_series_resolved(run)


@pytest.mark.parametrize(
    "index",
    [
        pd.Index([0.5, 1.5, 2.5, 3.5, 4.5]),
        pd.Index(["a", "b", "c", "d", "e"]),
    ],
    ids=["float", "string"],
)
def test_other_non_date_indexes_are_rejected(index: pd.Index) -> None:
    assert_not_calculated(_run(_data(index)), CalculationStatus.INPUT_UNAVAILABLE, code=None)


def test_quality_fails_an_integer_index() -> None:
    decisions = evaluate_historical_quality(_data(None), context=QualityContext("ACME:h", EXECUTED_AT, None))

    assert {item.rule_id: item.outcome for item in decisions}["historical.index"] is QualityOutcome.FAIL


@pytest.mark.parametrize(
    "index",
    [
        pd.DatetimeIndex(DAYS),
        pd.DatetimeIndex(DAYS, tz="UTC"),
        pd.Index(DAYS),
    ],
    ids=["naive", "utc", "python_dates"],
)
def test_provenance_carries_exactly_the_dates_the_frame_supplied(index: pd.Index) -> None:
    run = _run(_data(index))

    assert [item.observed_at.date() for item in run.price_inputs if item.observed_at is not None] == DAYS
    assert all(item.observed_at is not None and item.observed_at.year == 2026 for item in run.price_inputs)
    assert run.market_data.data_as_of == DAYS[-1]


@pytest.mark.parametrize("as_of", [None, datetime(2026, 8, 31, tzinfo=UTC)], ids=["live", "as_of"])
@pytest.mark.parametrize(
    "index",
    [
        pd.RangeIndex(5),
        pd.Index(["a", "b", "c", "d", "e"]),
        pd.Index([datetime(2026, 8, day) for day in range(10, 15)], dtype=object),
    ],
    ids=["integer", "string", "object_datetimes"],
)
def test_the_index_rule_runs_before_any_index_is_converted_to_dates(index: pd.Index, as_of: datetime | None) -> None:
    """Both ``pd.to_datetime`` calls in the resolver sit after the quality rejection, on every path."""
    provider = MagicMock()
    provider.provider_id = "fixture"
    provider.fetch_historical_data.return_value = _data(index)
    resolver = MomentumInputResolver(provider, clock=lambda: EXECUTED_AT)
    guard = AssertionError("index converted before the quality rule")

    with patch("investment_analysis_engine.strategies.momentum.analyzer.pd.to_datetime", side_effect=guard):
        resolved = resolver.resolve(
            ticker="ACME", start_date="2026-01-01", effective_as_of=EXECUTED_AT, use_cache=True, as_of=as_of
        )

    assert isinstance(resolved, MomentumUnresolved)
    assert resolved.status is CalculationStatus.INPUT_UNAVAILABLE


def test_python_date_index_with_an_as_of_boundary_keeps_its_own_dates() -> None:
    provider = MagicMock()
    provider.fetch_historical_data.return_value = _data(pd.Index(DAYS))
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date="2026-01-01")
    context = AnalysisContext(
        as_of=datetime.combine(date(2026, 8, 13), time.max, tzinfo=UTC), executed_at=EXECUTED_AT, use_cache=True
    )

    run = analyzer.run_analysis(
        "ACME", context, MomentumConfig(short_window=2, long_window=3, rsi_period=2, rsi_method="wilder")
    )

    assert [item.observed_at.date() for item in run.price_inputs if item.observed_at is not None] == DAYS[:4]
    assert run.market_data.data_as_of == DAYS[3]
