"""An ``--as-of`` Momentum run fetches history only up to the boundary (ESC-22).

The production historical cache client validates every frame it fetches, so a run that fetched the
whole history would fail on an invalid bar dated after the boundary even though that bar never reaches
the calculation. The resolver therefore asks the provider for a window that ends the day after the
boundary's UTC date (providers treat the end date as exclusive); the strict truncation to bars at or
before the boundary stays.
"""

from datetime import UTC, date, datetime, time, timedelta, timezone

import pandas as pd
import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.base_client import BaseDataClient
from investment_analysis_engine.data.cached_client import CachedHistoricalDataClient
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext
from investment_analysis_engine.data.repositories.market_data import MarketDataCacheKey, SQLiteMarketDataRepository
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.strategies.momentum.analyzer import MomentumAnalyzer, MomentumConfig, MomentumRun
from tests._momentum_runs import assert_no_series_resolved, assert_not_calculated

START = "2026-01-01"
VARIANT = "1d:adjusted"
EXECUTED_AT = datetime(2026, 3, 1, tzinfo=UTC)
CONFIG = MomentumConfig(short_window=2, long_window=5, rsi_period=2, rsi_method="wilder")
BAR_COUNT = 20
BOUNDARY_DAY = 10  # the bar dated 2026-01-11
BOUNDARY = datetime.combine(date(2026, 1, 11), time.max, tzinfo=UTC)  # a date-only boundary


class _EndDateProvider(BaseDataClient):
    """Daily bars with Yahoo's semantics: ``end_date`` is exclusive, and ``None`` means everything."""

    def __init__(self, closes: list[float], *, stamp_offset: timedelta = timedelta(0)) -> None:
        index = pd.DatetimeIndex(pd.date_range(START, periods=len(closes))) + stamp_offset
        self._frame = pd.DataFrame({"Close": closes}, index=index)
        self.calls: list[tuple[str, str, str | None]] = []

    @property
    def provider_id(self) -> str:
        return "Fixture"

    def fetch_data(self, ticker: str, start_date: str, end_date: str | None = None) -> pd.DataFrame:
        return self.fetch_historical_data(ticker, start_date, end_date, use_cache=True).frame

    def fetch_historical_data(
        self, ticker: str, start_date: str, end_date: str | None = None, *, use_cache: bool = True
    ) -> HistoricalMarketData:
        del use_cache
        self.calls.append((ticker, start_date, end_date))
        frame = self._frame
        if end_date is not None:
            frame = frame.loc[frame.index < pd.Timestamp(end_date)]
        frame = frame.copy()
        return HistoricalMarketData(
            frame,
            MarketDataContext(
                provider_id="Fixture",
                observation_interval="1d",
                data_as_of=frame.index[-1].date() if len(frame) else None,
                currency="USD",
                observation_count=len(frame),
                price_adjustment="adjusted",
            ),
        )

    def fetch_current_price(self, ticker: str) -> float:
        raise NotImplementedError


def _closes(*, bad_at: int | None = None) -> list[float]:
    closes = [float(10 + day) for day in range(BAR_COUNT)]
    if bad_at is not None:
        closes[bad_at] = float("nan")
    return closes


def _client(provider: _EndDateProvider, database: SQLiteDatabase) -> CachedHistoricalDataClient:
    repository = SQLiteMarketDataRepository(database, clock=lambda: EXECUTED_AT)
    return CachedHistoricalDataClient(
        provider, repository, request_variant=VARIANT, ttl=None, clock=lambda: EXECUTED_AT
    )


def _run(client: CachedHistoricalDataClient, *, as_of: datetime | None, use_cache: bool = True) -> MomentumRun:
    analyzer = MomentumAnalyzer(market_data_provider=client, start_date=START)
    context = AnalysisContext(as_of=as_of, executed_at=EXECUTED_AT, use_cache=use_cache)
    return analyzer.run_analysis("ACME", context, CONFIG)


def _stored(database: SQLiteDatabase, end: date | None) -> pd.DataFrame | None:
    repository = SQLiteMarketDataRepository(database, clock=lambda: EXECUTED_AT)
    entry = repository.get(MarketDataCacheKey("ACME", "Fixture", date.fromisoformat(START), end, VARIANT))
    return None if entry is None else entry.data.frame


def test_an_invalid_bar_after_the_boundary_does_not_fail_an_as_of_run_on_a_cache_miss(
    migrated_database: SQLiteDatabase,
) -> None:
    provider = _EndDateProvider(_closes(bad_at=BAR_COUNT - 1))

    run = _run(_client(provider, migrated_database), as_of=BOUNDARY)

    assert run.metrics is not None
    assert run.metrics.current_price == 20.0  # the 2026-01-11 close
    assert provider.calls == [("ACME", START, "2026-01-12")]


def test_an_invalid_bar_after_the_boundary_does_not_fail_an_as_of_run_on_a_cache_hit(
    migrated_database: SQLiteDatabase,
) -> None:
    provider = _EndDateProvider(_closes(bad_at=BAR_COUNT - 1))
    client = _client(provider, migrated_database)
    first = _run(client, as_of=BOUNDARY)

    second = _run(client, as_of=BOUNDARY)

    assert len(provider.calls) == 1
    assert first.metrics is not None
    assert second.metrics is not None
    assert second.metrics.current_price == first.metrics.current_price == 20.0
    assert second.price_inputs[-1].source_kind.value == "cache"


def test_an_invalid_bar_after_the_boundary_does_not_fail_an_as_of_run_with_no_cache(
    migrated_database: SQLiteDatabase,
) -> None:
    provider = _EndDateProvider(_closes(bad_at=BAR_COUNT - 1))

    run = _run(_client(provider, migrated_database), as_of=BOUNDARY, use_cache=False)

    assert run.metrics is not None
    assert run.metrics.current_price == 20.0
    assert provider.calls == [("ACME", START, "2026-01-12")]
    assert _stored(migrated_database, date(2026, 1, 12)) is None


@pytest.mark.parametrize("bad_at", [BOUNDARY_DAY, BOUNDARY_DAY - 3, 0])
@pytest.mark.parametrize("use_cache", [True, False])
def test_an_invalid_bar_at_or_before_the_boundary_still_fails_the_run(
    migrated_database: SQLiteDatabase, bad_at: int, use_cache: bool
) -> None:
    provider = _EndDateProvider(_closes(bad_at=bad_at))

    run = _run(_client(provider, migrated_database), as_of=BOUNDARY, use_cache=use_cache)

    assert_not_calculated(run, CalculationStatus.INPUT_UNAVAILABLE, code=None)
    assert_no_series_resolved(run)


def test_a_cached_as_of_window_holds_no_bar_after_the_boundary(migrated_database: SQLiteDatabase) -> None:
    provider = _EndDateProvider(_closes())

    _run(_client(provider, migrated_database), as_of=BOUNDARY)

    stored = _stored(migrated_database, date(2026, 1, 12))
    assert stored is not None
    assert len(stored) == BOUNDARY_DAY + 1
    assert stored.index.max() <= pd.Timestamp(BOUNDARY.replace(tzinfo=None))
    assert _stored(migrated_database, None) is None


def test_a_live_run_fetches_and_caches_the_full_history_separately(migrated_database: SQLiteDatabase) -> None:
    provider = _EndDateProvider(_closes())
    client = _client(provider, migrated_database)

    _run(client, as_of=BOUNDARY)
    live = _run(client, as_of=None)

    assert provider.calls == [("ACME", START, "2026-01-12"), ("ACME", START, None)]
    assert live.metrics is not None
    assert live.metrics.current_price == 29.0
    full = _stored(migrated_database, None)
    assert full is not None
    assert len(full) == BAR_COUNT
    bounded = _stored(migrated_database, date(2026, 1, 12))
    assert bounded is not None
    assert len(bounded) == BOUNDARY_DAY + 1


UTC_MINUS_FIVE = timezone(timedelta(hours=-5))


@pytest.mark.parametrize(
    ("as_of", "expected_end"),
    [
        (datetime(2026, 1, 11, tzinfo=UTC), "2026-01-12"),
        (datetime(2026, 1, 11, 23, 59, 59, tzinfo=UTC), "2026-01-12"),
        (datetime(2026, 1, 11, 18, 59, 59, tzinfo=UTC_MINUS_FIVE), "2026-01-12"),
        (datetime(2026, 1, 11, 19, 0, tzinfo=UTC_MINUS_FIVE), "2026-01-13"),
    ],
)
def test_the_requested_window_ends_the_day_after_the_boundarys_utc_date(
    migrated_database: SQLiteDatabase, as_of: datetime, expected_end: str
) -> None:
    provider = _EndDateProvider(_closes())

    _run(_client(provider, migrated_database), as_of=as_of)

    assert provider.calls[0][2] == expected_end


def test_a_boundary_on_the_last_day_of_a_month_rolls_the_end_date_over() -> None:
    provider = _EndDateProvider(_closes())
    analyzer = MomentumAnalyzer(market_data_provider=provider, start_date=START)

    analyzer.run_analysis(
        "ACME",
        AnalysisContext(as_of=datetime(2026, 1, 31, tzinfo=UTC), executed_at=EXECUTED_AT, use_cache=True),
        CONFIG,
    )

    assert provider.calls[0][2] == "2026-02-01"


def test_an_invalid_bar_dated_on_the_boundary_day_but_stamped_after_the_boundary_instant_still_fails(
    migrated_database: SQLiteDatabase,
) -> None:
    """The one remaining case (ESC-22).

    Daily bars are stamped at midnight, which is never after a boundary on the same date, so this cannot
    occur for them. A provider that stamps a daily bar later in its date can return one that is fetched
    (it falls inside the requested window) yet truncated, and an invalid one still stops the run.
    """
    provider = _EndDateProvider(_closes(bad_at=BOUNDARY_DAY), stamp_offset=timedelta(hours=12))
    boundary = datetime(2026, 1, 11, 6, tzinfo=UTC)

    run = _run(_client(provider, migrated_database), as_of=boundary)

    assert_not_calculated(run, CalculationStatus.INPUT_UNAVAILABLE, code=None)


def test_a_valid_bar_dated_on_the_boundary_day_but_stamped_after_the_boundary_instant_is_dropped(
    migrated_database: SQLiteDatabase,
) -> None:
    provider = _EndDateProvider(_closes(), stamp_offset=timedelta(hours=12))

    run = _run(_client(provider, migrated_database), as_of=datetime(2026, 1, 11, 6, tzinfo=UTC))

    assert run.metrics is not None
    assert run.metrics.current_price == 19.0  # the 2026-01-10 bar; the 2026-01-11 12:00 bar is later


@pytest.mark.parametrize("use_cache", [True, False])
@pytest.mark.parametrize(
    "as_of",
    [datetime(1990, 1, 1, tzinfo=UTC), datetime(2025, 12, 31, 23, 59, 59, tzinfo=UTC)],
    ids=["1990", "one-second-before-the-start-date"],
)
def test_a_boundary_before_the_series_start_date_reports_no_eligible_observations_without_fetching(
    migrated_database: SQLiteDatabase, use_cache: bool, as_of: datetime
) -> None:
    provider = _EndDateProvider(_closes())

    run = _run(_client(provider, migrated_database), as_of=as_of, use_cache=use_cache)

    assert_not_calculated(
        run,
        CalculationStatus.INPUT_UNAVAILABLE,
        code=ReasonCode.NOT_AVAILABLE_AS_OF,
        reason_contains="No price history is available at or before",
    )
    assert_no_series_resolved(run)
    assert provider.calls == []
    assert _stored(migrated_database, None) is None


def test_a_boundary_at_the_series_start_date_is_fetched_and_keeps_the_first_bar(
    migrated_database: SQLiteDatabase,
) -> None:
    provider = _EndDateProvider(_closes())

    run = _run(_client(provider, migrated_database), as_of=datetime.combine(date(2026, 1, 1), time.max, tzinfo=UTC))

    assert provider.calls == [("ACME", START, "2026-01-02")]
    assert run.metrics is not None
    assert run.metrics.current_price == 10.0
