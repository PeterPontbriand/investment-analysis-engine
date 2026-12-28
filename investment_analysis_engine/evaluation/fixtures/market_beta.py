"""Synthetic price histories and exchange rates for the Market beta Golden cases.

Every price and every rate here is synthetic: it is built from a fixed arithmetic pattern and is not a value from Yahoo
Finance, the Bank of Canada or any other data source. The tickers ``BETAX``, ``BETAC.TO`` and ``BETAS`` name no real
security; ``SPY`` is only the default benchmark's ticker, and its prices here are synthetic too.

The histories hold one close on the last weekday of each month, which is all the monthly returns read. The benchmark's
monthly return in month ``k`` (1 for 2023-01, 24 for 2024-12) is ``BENCHMARK_RETURNS[k - 1]``; the instruments' returns
are built from it as each fixture says, so the expected beta of each case follows from these tables and not from the
code under test.
"""

import calendar
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from types import MappingProxyType
from typing import Final

import pandas as pd

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext, latest_observation_date
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings

BETA_EXACT_FIXTURE_ID: Final = "market_beta_exact"
BETA_NOISY_FIXTURE_ID: Final = "market_beta_noisy"
BETA_CONVERTED_FIXTURE_ID: Final = "market_beta_converted"
BETA_BROKEN_CHAIN_FIXTURE_ID: Final = "market_beta_broken_chain"
BETA_SHORT_HISTORY_FIXTURE_ID: Final = "market_beta_short_history"

BETA_FIXTURE_IDS: Final = frozenset(
    {
        BETA_EXACT_FIXTURE_ID,
        BETA_NOISY_FIXTURE_ID,
        BETA_CONVERTED_FIXTURE_ID,
        BETA_BROKEN_CHAIN_FIXTURE_ID,
        BETA_SHORT_HISTORY_FIXTURE_ID,
    }
)

BETA_INSTRUMENT: Final = "BETAX"
BETA_CAD_INSTRUMENT: Final = "BETAC.TO"
BETA_SHORT_INSTRUMENT: Final = "BETAS"
BETA_BENCHMARK: Final = "SPY"

BETA_AS_OF: Final = datetime(2025, 1, 15, 21, 0, tzinfo=UTC)
"""The boundary of every case: the last complete month is 2024-12."""
BETA_PERIODS: Final = 24
"""The window of every case: 2023-01 to 2024-12."""
BETA_MINIMUM_PERIODS: Final = 12

GOLDEN_BETA_SETTINGS: Final = MarketBetaSettings(
    periods=60, minimum_periods=36, usd_benchmark=BETA_BENCHMARK, cad_benchmark="XIC.TO"
)
"""The fixed Market beta settings Golden composition uses; no settings file is read. The cases pass their own months."""

_FIRST_MONTH: Final = (2022, 12)
"""The month of the first close, the start of the first return."""
_MONTHS: Final = 25
"""Closes from 2022-12 to 2024-12: one starting close and 24 returns."""

BENCHMARK_RETURNS: Final = tuple(((37 * k) % 19 - 9) / 300 for k in range(1, _MONTHS))
"""The benchmark's synthetic monthly returns, from -3 to +3 percent."""
NOISE: Final = tuple(((53 * k) % 23 - 11) / 1000 for k in range(1, _MONTHS))
"""The noisy instrument's synthetic deviations from its line, from -1.1 to +1.1 percent."""
EXACT_RETURNS: Final = tuple(1.5 * value + 0.002 for value in BENCHMARK_RETURNS)
"""The exact instrument's returns: 1.5 times the benchmark's plus 0.2 percent, so beta is 1.5 and R-squared 1."""
NOISY_RETURNS: Final = tuple(1.2 * value + 0.001 + noise for value, noise in zip(BENCHMARK_RETURNS, NOISE, strict=True))
"""The noisy instrument's returns: 1.2 times the benchmark's plus 0.1 percent plus the noise."""

BROKEN_MONTH: Final = (2023, 10)
"""The month the broken-chain fixture has no close in: the returns into and out of it are missing."""
SHORT_FIRST_MONTH: Final = (2024, 3)
"""The month of the short history's first close: it has 9 returns, fewer than the minimum of 12."""


def _months() -> list[tuple[int, int]]:
    year, month = _FIRST_MONTH
    found = []
    for _ in range(_MONTHS):
        found.append((year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)  # noqa: PLR2004 - December
    return found


def _last_weekday(year: int, month: int) -> date:
    day = calendar.monthrange(year, month)[1]
    while calendar.weekday(year, month, day) >= 5:  # noqa: PLR2004 - Saturday and Sunday
        day -= 1
    return date(year, month, day)


MONTH_END_DAYS: Final = tuple(_last_weekday(year, month) for year, month in _months())
"""The day of each close: the last weekday of each month from 2022-12 to 2024-12."""

CAD_PER_USD: Final[Mapping[date, float]] = MappingProxyType(
    {day: 1.30 + 0.01 * (index % 5) for index, day in enumerate(MONTH_END_DAYS)}
)
"""Synthetic Canadian dollars per US dollar, one rate dated on each month-end close's own day."""


def _closes(start: float, returns: Sequence[float]) -> list[float]:
    closes = [start]
    for value in returns:
        closes.append(closes[-1] * (1.0 + value))
    return closes


def _frame(days: Sequence[date], closes: Sequence[float]) -> pd.DataFrame:
    index = pd.DatetimeIndex([pd.Timestamp(day) for day in days], tz="UTC", name="Timestamp")
    return pd.DataFrame({"Close": list(closes)}, index=index)


def benchmark_frame() -> pd.DataFrame:
    """Return the benchmark's synthetic history."""
    return _frame(MONTH_END_DAYS, _closes(400.0, BENCHMARK_RETURNS))


def exact_frame() -> pd.DataFrame:
    """Return the exact instrument's synthetic history."""
    return _frame(MONTH_END_DAYS, _closes(50.0, EXACT_RETURNS))


def noisy_frame() -> pd.DataFrame:
    """Return the noisy instrument's synthetic history."""
    return _frame(MONTH_END_DAYS, _closes(50.0, NOISY_RETURNS))


def converted_frame() -> pd.DataFrame:
    """Return the noisy instrument's history in Canadian dollars: each US-dollar close times that day's rate."""
    closes = _closes(50.0, NOISY_RETURNS)
    return _frame(MONTH_END_DAYS, [close * CAD_PER_USD[day] for close, day in zip(closes, MONTH_END_DAYS, strict=True)])


def broken_chain_frame() -> pd.DataFrame:
    """Return the noisy instrument's history without its close in ``BROKEN_MONTH``."""
    pairs = zip(MONTH_END_DAYS, _closes(50.0, NOISY_RETURNS), strict=True)
    kept = [(day, close) for day, close in pairs if (day.year, day.month) != BROKEN_MONTH]
    return _frame([day for day, _ in kept], [close for _, close in kept])


def short_history_frame() -> pd.DataFrame:
    """Return the noisy instrument's history from ``SHORT_FIRST_MONTH`` only."""
    pairs = zip(MONTH_END_DAYS, _closes(50.0, NOISY_RETURNS), strict=True)
    kept = [(day, close) for day, close in pairs if (day.year, day.month) >= SHORT_FIRST_MONTH]
    return _frame([day for day, _ in kept], [close for _, close in kept])


class FixtureBetaMarketData:
    """A deterministic price history provider that serves one synthetic frame for each known ticker."""

    provider_id = "fixture_market"

    def __init__(self, frames: Mapping[str, tuple[pd.DataFrame, str]]) -> None:
        """Retain each ticker's frame and currency."""
        self._frames = dict(frames)

    def fetch_historical_data(
        self, ticker: str, start_date: str, end_date: str | None = None, *, use_cache: bool = True
    ) -> HistoricalMarketData:
        """Return the whole fixture series of ``ticker``, or a ``no_data`` failure for an unknown ticker.

        The dates and ``use_cache`` are accepted for interface uniformity and ignored, so the analyzer must keep only
        the months it may use.
        """
        del start_date, end_date, use_cache
        if ticker not in self._frames:
            raise DataFetchError(
                f"The fixture holds no prices for {ticker}.",
                kind=ProviderFailureKind.NO_DATA,
                provider_id=self.provider_id,
            )
        frame, currency = self._frames[ticker]
        return HistoricalMarketData(
            frame=frame,
            context=MarketDataContext(
                provider_id=self.provider_id,
                observation_interval="1d",
                data_as_of=latest_observation_date(frame),
                currency=currency,
                observation_count=len(frame),
                price_adjustment="adjusted",
            ),
        )


class FixtureRateSource:
    """A deterministic source of the synthetic rates in ``CAD_PER_USD``."""

    def fetch(self, series: str, start: date, end: date) -> Sequence[tuple[date, float]]:
        """Return the synthetic rates dated from ``start`` to ``end`` inclusive, oldest first."""
        del series
        return [(day, rate) for day, rate in sorted(CAD_PER_USD.items()) if start <= day <= end]


def fixture_frames(fixture_id: str | None) -> Mapping[str, tuple[pd.DataFrame, str]]:
    """Return the synthetic frames of the selected fixture, by ticker; the benchmark is in every fixture."""
    frames: dict[str, tuple[pd.DataFrame, str]] = {BETA_BENCHMARK: (benchmark_frame(), "USD")}
    if fixture_id == BETA_EXACT_FIXTURE_ID:
        frames[BETA_INSTRUMENT] = (exact_frame(), "USD")
    elif fixture_id == BETA_NOISY_FIXTURE_ID:
        frames[BETA_INSTRUMENT] = (noisy_frame(), "USD")
    elif fixture_id == BETA_CONVERTED_FIXTURE_ID:
        frames[BETA_CAD_INSTRUMENT] = (converted_frame(), "CAD")
    elif fixture_id == BETA_BROKEN_CHAIN_FIXTURE_ID:
        frames[BETA_INSTRUMENT] = (broken_chain_frame(), "USD")
    elif fixture_id == BETA_SHORT_HISTORY_FIXTURE_ID:
        frames[BETA_SHORT_INSTRUMENT] = (short_history_frame(), "USD")
    return frames
