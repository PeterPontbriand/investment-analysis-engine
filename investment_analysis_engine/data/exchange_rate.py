"""Daily exchange rates, the rule for which rate a quote may use, and the stored record of rates.

The conversion of a quote into the currency of the financial statements uses the Bank of Canada's daily average rate of
Canadian dollars per US dollar. That rate is published after the day it describes, so a quote observed on a day uses the
latest rate dated strictly before that day, and a rate that is too old is never used. This module holds the vocabulary
the rate reader, the repository and the conversion share: the rate, the freshness rule, the in-memory store and the
object that finds the rate a quote needs.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from investment_analysis_engine.data.financial.facts import FinancialProviderError

EXCHANGE_RATE_SCHEMA_VERSION: Final = 1
"""The version of the stored rate's shape; a row under another version counts as absent."""

USD_CAD_SERIES: Final = "FXUSDCAD"
"""The Bank of Canada series: Canadian dollars per one US dollar, one value for each business day."""

MAX_RATE_AGE: Final = timedelta(days=7)
"""How far before the quote's day the newest usable rate may be dated: a long weekend plus a holiday is about 5 days."""

LOOKBACK: Final = timedelta(days=14)
"""How far back a request for missing rates reaches, twice the longest age a rate may have."""

PUBLICATION_DELAY: Final = timedelta(days=1)
"""A day's rate is published after 16:30 Eastern, so it is known from the next calendar day."""

BANK_OF_CANADA_PROVIDER_ID: Final = "bank_of_canada"


logger = logging.getLogger(__name__)


class RateFailure(StrEnum):
    """Why no rate could be found for a quote."""

    UNAVAILABLE = "exchange_rate_unavailable"
    STALE = "exchange_rate_stale"


RATE_FAILURE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        RateFailure.UNAVAILABLE.value: "currency-conversion",
        RateFailure.STALE.value: "currency-conversion",
    }
)
"""The glossary term that explains each reason a conversion could not be made."""


@dataclass(frozen=True)
class ExchangeRate:
    """One day's rate of a series, with when this application read it."""

    series: str
    rate_date: date
    value: float
    fetched_at: datetime

    def __post_init__(self) -> None:
        """Require a positive finite value and an aware fetch time."""
        if not math.isfinite(self.value) or self.value <= 0:
            raise ValueError("An exchange rate must be a positive finite number.")
        if self.fetched_at.tzinfo is None or self.fetched_at.tzinfo.utcoffset(self.fetched_at) is None:
            raise ValueError("fetched_at must be timezone-aware.")

    @property
    def usable_from(self) -> date:
        """Return the first day a quote may use this rate: the day after the rate's date."""
        return self.rate_date + PUBLICATION_DELAY


class RateSource(Protocol):
    """Reads a series' daily rates from the service that publishes them."""

    def fetch(self, series: str, start: date, end: date) -> Sequence[tuple[date, float]]:
        """Return the (date, rate) pairs published from ``start`` to ``end`` inclusive, oldest first."""
        ...


class RateStore(Protocol):
    """Keeps the rates already read."""

    def latest_before(self, series: str, day: date) -> ExchangeRate | None:
        """Return the newest rate of ``series`` dated strictly before ``day``, or ``None``."""
        ...

    def put_many(self, rates: Sequence[ExchangeRate]) -> None:
        """Keep ``rates``; a rate already kept for the same series and date stays as it is."""
        ...


class InMemoryRateStore:
    """A store that lives as long as its owner, for a run that has no database open."""

    def __init__(self) -> None:
        """Start empty."""
        self._rates: dict[tuple[str, date], ExchangeRate] = {}

    def latest_before(self, series: str, day: date) -> ExchangeRate | None:
        """Return the newest held rate of ``series`` dated before ``day``."""
        dates = [d for (s, d) in self._rates if s == series and d < day]
        return self._rates[(series, max(dates))] if dates else None

    def put_many(self, rates: Sequence[ExchangeRate]) -> None:
        """Hold each rate unless one is held for its date."""
        for rate in rates:
            self._rates.setdefault((rate.series, rate.rate_date), rate)


class RateUnavailableError(Exception):
    """No usable rate exists for a quote's day; ``failure`` says whether none was found or the newest was too old."""

    def __init__(self, failure: RateFailure) -> None:
        """Record the failure."""
        super().__init__(failure.value)
        self.failure = failure


class ExchangeRates:
    """Finds the rate a quote observed on a given day may use, asking the source only when the store lacks it.

    The newest rate that could exist for a day is the one dated the day before, so a store whose newest rate is older
    is topped up from the source once for that day in this object's life. If the source fails, a stored rate that is
    still young enough is used and an older one is not.
    """

    def __init__(self, source: RateSource, store: RateStore | None = None, *, clock: Callable[[], datetime]) -> None:
        """Take the source, the store (in memory when ``None``) and the clock that stamps each read."""
        self._source = source
        self._store: RateStore = store if store is not None else InMemoryRateStore()
        self._clock = clock
        self._topped_up: set[tuple[str, date]] = set()

    def rate_for(self, series: str, quote_day: date) -> ExchangeRate:
        """Return the rate a quote observed on ``quote_day`` uses.

        Raises:
            RateUnavailableError: If the source holds no rate for the days before ``quote_day`` that is young enough.
        """
        newest = self._store.latest_before(series, quote_day)
        if newest is None or newest.rate_date < quote_day - PUBLICATION_DELAY:
            newest = self._top_up(series, quote_day, newest)
        if newest is None:
            raise RateUnavailableError(RateFailure.UNAVAILABLE)
        if newest.rate_date < quote_day - MAX_RATE_AGE:
            raise RateUnavailableError(RateFailure.STALE)
        return newest

    def _top_up(self, series: str, quote_day: date, held: ExchangeRate | None) -> ExchangeRate | None:
        """Read the days before ``quote_day`` that the store may lack and return the newest rate then held."""
        key = (series, quote_day)
        if key in self._topped_up:
            return held
        start = (held.rate_date + PUBLICATION_DELAY) if held is not None else quote_day - LOOKBACK
        end = quote_day - PUBLICATION_DELAY
        try:
            published = self._source.fetch(series, start, end)
        except FinancialProviderError as exc:
            logger.warning("Exchange rates for %s could not be read (%s): %s", series, exc.kind, exc)
            return held
        self._topped_up.add(key)
        stamp = self._clock()
        self._store.put_many([ExchangeRate(series, day, value, stamp) for day, value in published])
        return self._store.latest_before(series, quote_day)


__all__ = [
    "BANK_OF_CANADA_PROVIDER_ID",
    "EXCHANGE_RATE_SCHEMA_VERSION",
    "LOOKBACK",
    "MAX_RATE_AGE",
    "PUBLICATION_DELAY",
    "RATE_FAILURE_TERMS",
    "USD_CAD_SERIES",
    "ExchangeRate",
    "ExchangeRates",
    "InMemoryRateStore",
    "RateFailure",
    "RateSource",
    "RateStore",
    "RateUnavailableError",
]
