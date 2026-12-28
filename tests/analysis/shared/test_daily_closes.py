"""The dated closes of a daily history and the last day whose close is certainly final. Every close is synthetic."""

import math
from datetime import UTC, date, datetime

import pandas as pd

from investment_analysis_engine.analysis.shared.daily_closes import daily_closes, finished_through
from investment_analysis_engine.analysis.shared.monthly_returns import DailyClose
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.market_data import (
    HistoricalDataResolution,
    HistoricalMarketData,
    MarketDataContext,
)


def _data(index: pd.DatetimeIndex, closes: list[float], retrieved_at: datetime | None = None) -> HistoricalMarketData:
    frame = pd.DataFrame({"Close": closes}, index=index)
    resolution = (
        None
        if retrieved_at is None
        else HistoricalDataResolution(
            source_kind=SourceKind.PROVIDER, retrieved_at=retrieved_at, cached_at=None, resolved_at=retrieved_at
        )
    )
    context = MarketDataContext(provider_id="fixture_market", observation_interval="1d", currency="USD")
    return HistoricalMarketData(frame=frame, context=context, resolution=resolution)


def test_a_local_midnight_index_is_dated_by_its_local_days() -> None:
    index = pd.DatetimeIndex(["2024-01-31", "2024-02-29"]).tz_localize("America/Toronto")
    assert daily_closes(_data(index, [10.0, 11.0])) == (
        DailyClose(date(2024, 1, 31), 10.0),
        DailyClose(date(2024, 2, 29), 11.0),
    )


def test_any_other_zoned_index_is_dated_in_utc() -> None:
    index = pd.DatetimeIndex(["2024-01-31 20:00", "2024-02-29 21:00"]).tz_localize("America/Toronto")
    assert [item.day for item in daily_closes(_data(index, [10.0, 11.0]))] == [date(2024, 2, 1), date(2024, 3, 1)]


def test_a_naive_index_keeps_its_days_and_a_missing_close_stays_nan() -> None:
    index = pd.DatetimeIndex(["2024-01-31", "2024-02-29"])
    closes = daily_closes(_data(index, [10.0, math.nan]))
    assert [item.day for item in closes] == [date(2024, 1, 31), date(2024, 2, 29)]
    assert math.isnan(closes[1].close)


def test_the_last_final_close_is_the_day_before_the_history_was_given() -> None:
    index = pd.DatetimeIndex(["2024-12-31"], tz="UTC")
    data = _data(index, [10.0], retrieved_at=datetime(2024, 12, 31, 15, 0, tzinfo=UTC))
    assert finished_through(data, datetime(2025, 1, 15, tzinfo=UTC)) == date(2024, 12, 30)


def test_without_a_retrieval_time_the_run_day_stands_for_it() -> None:
    index = pd.DatetimeIndex(["2024-12-31"], tz="UTC")
    assert finished_through(_data(index, [10.0]), datetime(2025, 1, 15, 2, 0, tzinfo=UTC)) == date(2025, 1, 14)
