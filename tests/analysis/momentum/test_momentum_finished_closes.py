"""An as-of Momentum run never reads a close that is not final at the boundary.

The closes are synthetic. 10.0 to 12.0 stand for finished sessions and 99.0 for a bar that can hold the latest trade of
a session that has not ended.
"""

from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta, timezone

import pandas as pd

from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.market_data import HistoricalDataResolution, HistoricalMarketData
from investment_analysis_engine.evaluation.fixtures.market_data import FixtureMarketDataProvider
from investment_analysis_engine.strategies.momentum.analyzer import MomentumInputResolver, MomentumResolution

_FRAME = pd.DataFrame(
    {"Close": [10.0, 11.0, 12.0, 99.0]},
    index=pd.date_range("2026-01-01", periods=4, tz=UTC),
)
_BOUNDARY = datetime.combine(date(2026, 1, 4), time.max, tzinfo=UTC)  # a date-only boundary


class _RetrievedAt(FixtureMarketDataProvider):
    """The fixture series, with the retrieval evidence of a series the data source gave at ``retrieved_at``."""

    def __init__(self, frame: pd.DataFrame, retrieved_at: datetime) -> None:
        super().__init__(frame)
        self._retrieved_at = retrieved_at

    def fetch_historical_data(
        self, ticker: str, start_date: str, end_date: str | None = None, *, use_cache: bool = True
    ) -> HistoricalMarketData:
        data = super().fetch_historical_data(ticker, start_date, end_date, use_cache=use_cache)
        resolution = HistoricalDataResolution(SourceKind.PROVIDER, self._retrieved_at, None, self._retrieved_at)
        return replace(data, resolution=resolution)


def _closes(resolver: MomentumInputResolver, boundary: datetime = _BOUNDARY) -> list[float]:
    resolved = resolver.resolve(
        ticker="TEST", start_date="2026-01-01", as_of=boundary, effective_as_of=boundary, use_cache=True
    )
    assert isinstance(resolved, MomentumResolution)
    return [float(value) for value in resolved.market_data.frame["Close"]]


def test_a_bar_of_the_retrieval_day_is_dropped_from_an_as_of_run() -> None:
    during_the_session = datetime(2026, 1, 4, 15, 0, tzinfo=UTC)
    resolver = MomentumInputResolver(_RetrievedAt(_FRAME, during_the_session), clock=lambda: during_the_session)
    assert _closes(resolver) == [10.0, 11.0, 12.0]


def test_a_series_retrieved_the_next_utc_day_keeps_the_bar_of_the_as_of_day() -> None:
    next_day = datetime(2026, 1, 5, 0, 30, tzinfo=UTC)
    resolver = MomentumInputResolver(_RetrievedAt(_FRAME, next_day), clock=lambda: next_day)
    assert _closes(resolver) == [10.0, 11.0, 12.0, 99.0]


def test_the_retrieval_time_of_the_series_counts_not_the_time_of_the_run() -> None:
    stored_during_the_session = datetime(2026, 1, 4, 15, 0, tzinfo=UTC)
    run_the_next_day = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    resolver = MomentumInputResolver(_RetrievedAt(_FRAME, stored_during_the_session), clock=lambda: run_the_next_day)
    assert _closes(resolver) == [10.0, 11.0, 12.0]


def test_a_series_without_retrieval_evidence_takes_the_resolver_clock() -> None:
    resolver = MomentumInputResolver(
        FixtureMarketDataProvider(_FRAME), clock=lambda: datetime(2026, 1, 4, 15, tzinfo=UTC)
    )
    assert _closes(resolver) == [10.0, 11.0, 12.0]


def test_a_past_boundary_keeps_every_bar_on_or_before_it() -> None:
    resolver = MomentumInputResolver(FixtureMarketDataProvider(_FRAME), clock=lambda: datetime(2026, 2, 1, tzinfo=UTC))
    assert _closes(resolver, datetime.combine(date(2026, 1, 3), time.max, tzinfo=UTC)) == [10.0, 11.0, 12.0]


def test_a_boundary_during_a_session_does_not_read_the_close_of_that_session() -> None:
    resolver = MomentumInputResolver(FixtureMarketDataProvider(_FRAME), clock=lambda: datetime(2026, 2, 1, tzinfo=UTC))
    during_the_session = datetime(2026, 1, 3, 15, 0, tzinfo=timezone(timedelta(hours=-5)))
    assert _closes(resolver, during_the_session) == [10.0, 11.0]


def test_an_evening_boundary_west_of_utc_does_not_read_the_next_days_close() -> None:
    resolver = MomentumInputResolver(FixtureMarketDataProvider(_FRAME), clock=lambda: datetime(2026, 2, 1, tzinfo=UTC))
    evening = datetime(2026, 1, 3, 22, 0, tzinfo=timezone(timedelta(hours=-5)))  # 03:00 UTC on 4 January
    assert _closes(resolver, evening) == [10.0, 11.0, 12.0]
