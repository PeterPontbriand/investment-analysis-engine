"""Conversion of a dated series of closes into another currency.

A strategy that compares prices over time, such as a beta against a benchmark, converts each close here. The rate of a
close is the Bank of Canada rate dated on the close's own day, or the newest earlier one at most ``MAX_RATE_AGE``
older, and only a rate that was already published before the analysis boundary. This differs from the rule for a live
quote in ``quote_conversion``, which takes the rate strictly before the quote's day because that day's rate does not
exist yet when a live quote is read.

Only Canadian and US dollars are converted. Any other pair of currencies, and a close for which no rate can be found,
is reported with a stable reason code and never replaced with zero. Bank of Canada rates start on 2017-01-03, so a
close before then has no rate.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from investment_analysis_engine.analysis.shared.quote_conversion import converted_amount, is_convertible
from investment_analysis_engine.data.exchange_rate import (
    LOOKBACK,
    MAX_RATE_AGE,
    PUBLICATION_DELAY,
    USD_CAD_SERIES,
    ExchangeRate,
    ExchangeRates,
    RateFailure,
)

_EASTERN: Final = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class DatedClose:
    """One close of a price series: the calendar day it belongs to and its value in the series' currency."""

    day: date
    value: float

    def __post_init__(self) -> None:
        """Require a finite value."""
        if not math.isfinite(self.value):
            raise ValueError("A close must be a finite number.")


@dataclass(frozen=True)
class ConvertedClose:
    """A close after conversion, with the evidence of how it was converted.

    ``value`` is the close in the target currency, or ``None`` when ``failure`` says why it could not be converted.
    ``rate`` is the rate used, or ``None`` when the close needed no conversion or none could be found.
    """

    day: date
    original_value: float
    value: float | None
    rate: ExchangeRate | None
    failure: RateFailure | None


@dataclass(frozen=True)
class SeriesConversion:
    """The closes of a series in the target currency, in the order they were given."""

    closes: tuple[ConvertedClose, ...]

    @property
    def failures(self) -> tuple[ConvertedClose, ...]:
        """Return the closes that could not be converted."""
        return tuple(close for close in self.closes if close.failure is not None)


def convert_series(
    closes: tuple[DatedClose, ...] | list[DatedClose],
    source_currency: str | None,
    target_currency: str | None,
    rates: ExchangeRates | None,
    boundary: datetime,
) -> SeriesConversion:
    """Return ``closes`` in ``target_currency``, converting each close with the rate that was known at ``boundary``.

    A series whose two currencies are the same is returned as it is. A pair other than Canadian and US dollars, an
    unknown currency, or a missing source of rates gives every close the failure ``exchange_rate_unavailable``. A rate
    counts as known when the day after its date is not after the boundary's Eastern calendar day, as for a live quote.

    Args:
        closes: The closes to convert, in any order.
        source_currency: The currency the closes are in.
        target_currency: The currency to convert to.
        rates: The source of rates, or ``None`` when no conversion is available.
        boundary: The analysis boundary; a rate published after it is never used.

    Returns:
        The converted closes in the order given.

    Raises:
        ValueError: If ``boundary`` is not timezone-aware.
    """
    if boundary.tzinfo is None or boundary.tzinfo.utcoffset(boundary) is None:
        raise ValueError("The boundary must be timezone-aware.")
    source = (source_currency or "").strip()
    target = (target_currency or "").strip()
    if source and source == target:
        return SeriesConversion(tuple(ConvertedClose(c.day, c.value, c.value, None, None) for c in closes))
    if not closes:
        return SeriesConversion(())
    if rates is None or not is_convertible(source, target):
        return _all_unavailable(closes)

    boundary_day = boundary.astimezone(_EASTERN).date()
    newest_known = boundary_day - PUBLICATION_DELAY
    first = min(close.day for close in closes) - LOOKBACK
    last = min(max(close.day for close in closes), newest_known)
    if first > last:
        return _all_unavailable(closes)
    published = rates.rates_between(USD_CAD_SERIES, first, last)
    known = [rate for rate in published.rates if rate.rate_date <= newest_known]
    dates = [rate.rate_date for rate in known]
    converted = []
    for close in closes:
        position = bisect_right(dates, close.day)
        rate = known[position - 1] if position else None
        if rate is None or (published.failure is not None and rate.rate_date < close.day - MAX_RATE_AGE):
            converted.append(ConvertedClose(close.day, close.value, None, None, RateFailure.UNAVAILABLE))
        elif rate.rate_date < close.day - MAX_RATE_AGE:
            converted.append(ConvertedClose(close.day, close.value, None, None, RateFailure.STALE))
        else:
            value = converted_amount(close.value, source, rate)
            converted.append(ConvertedClose(close.day, close.value, value, rate, None))
    return SeriesConversion(tuple(converted))


def _all_unavailable(closes: tuple[DatedClose, ...] | list[DatedClose]) -> SeriesConversion:
    """Return every close as not convertible, with the failure ``exchange_rate_unavailable``."""
    return SeriesConversion(tuple(ConvertedClose(c.day, c.value, None, None, RateFailure.UNAVAILABLE) for c in closes))


__all__ = ["ConvertedClose", "DatedClose", "SeriesConversion", "convert_series"]
