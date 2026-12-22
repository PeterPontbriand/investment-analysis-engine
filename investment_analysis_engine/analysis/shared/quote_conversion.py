"""Conversion of a price into the currency of the financial statements.

A price comparison converts its quote here, and the shared market capitalization converts its price with the same
rate rule.

Only Canadian and US dollars are converted, with the Bank of Canada's daily average rate. The converted quote keeps the
original quote, the rate, its date, when the rate became usable and when it was read in the quote's notes, so a saved
run shows how its comparison was made. Any other pair of currencies is left as it is and the comparison stays
unavailable, as it was before conversion existed.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

from investment_analysis_engine.data.exchange_rate import (
    BANK_OF_CANADA_PROVIDER_ID,
    USD_CAD_SERIES,
    ExchangeRate,
    ExchangeRates,
    RateFailure,
    RateUnavailableError,
)
from investment_analysis_engine.data.financial.provenance import ResolvedInput

CONVERSION_SOURCE_NOTE: Final = "fx_source"
CONVERSION_SERIES_NOTE: Final = "fx_series"
CONVERSION_RATE_DATE_NOTE: Final = "fx_rate_date"
CONVERSION_RATE_NOTE: Final = "fx_rate"
CONVERSION_USABLE_FROM_NOTE: Final = "fx_usable_from"
CONVERSION_FETCHED_AT_NOTE: Final = "fx_fetched_at"
CONVERSION_ORIGINAL_QUOTE_NOTE: Final = "fx_original_quote"
CONVERSION_ORIGINAL_CURRENCY_NOTE: Final = "fx_original_currency"
CONVERSION_LABEL_NOTE: Final = "fx_label"
CONVERSION_LABEL: Final = "indicative daily average"

_EASTERN: Final = ZoneInfo("America/New_York")
_PAIR: Final = frozenset({"CAD", "USD"})


@dataclass(frozen=True)
class QuoteConversion:
    """The quote to compare, and why a needed conversion could not be made.

    ``price`` is the converted quote when a conversion was made, otherwise the quote as it was. ``failure`` is a stable
    reason when a conversion was needed and could not be made.
    """

    price: ResolvedInput | None
    failure: str | None = None


def _quote_day(price: ResolvedInput) -> date:
    """Return the Eastern calendar day the quote belongs to: when it was observed, else its boundary, else when read."""
    moment: datetime = price.observed_at or price.as_of or price.resolved_at
    return moment.astimezone(_EASTERN).date()


def _notes(price: ResolvedInput, rate: ExchangeRate) -> tuple[str, ...]:
    """Return the quote's notes with the evidence of the conversion appended."""
    return (
        *price.notes,
        f"{CONVERSION_SOURCE_NOTE}={BANK_OF_CANADA_PROVIDER_ID}",
        f"{CONVERSION_SERIES_NOTE}={rate.series}",
        f"{CONVERSION_RATE_DATE_NOTE}={rate.rate_date.isoformat()}",
        f"{CONVERSION_RATE_NOTE}={rate.value!r}",
        f"{CONVERSION_USABLE_FROM_NOTE}={rate.usable_from.isoformat()}",
        f"{CONVERSION_FETCHED_AT_NOTE}={rate.fetched_at.isoformat()}",
        f"{CONVERSION_ORIGINAL_QUOTE_NOTE}={price.value!r}",
        f"{CONVERSION_ORIGINAL_CURRENCY_NOTE}={price.currency}",
        f"{CONVERSION_LABEL_NOTE}={CONVERSION_LABEL}",
    )


def is_convertible(source_currency: str | None, target_currency: str | None) -> bool:
    """Return whether an amount in ``source_currency`` is converted into ``target_currency``.

    Only Canadian and US dollars are converted: both currencies must be known, differ and be that pair. A code keeps
    its case, so a currency quoted in a smaller unit, such as ``GBp``, is never taken for another.
    """
    if not source_currency or not target_currency:
        return False
    source, target = source_currency.strip(), target_currency.strip()
    return source != target and {source, target} == _PAIR


def rate_for_day(day: date, rates: ExchangeRates) -> ExchangeRate | RateFailure:
    """Return the rate an amount observed on ``day`` uses, or why there is none.

    The rate is the newest Bank of Canada rate dated strictly before ``day``, at most ``MAX_RATE_AGE`` older.
    """
    try:
        return rates.rate_for(USD_CAD_SERIES, day)
    except RateUnavailableError as error:
        return error.failure


def converted_amount(value: float, source_currency: str, rate: ExchangeRate) -> float:
    """Return ``value`` in the other currency of the pair, at ``rate`` Canadian dollars per US dollar."""
    return value / rate.value if source_currency.strip() == "CAD" else value * rate.value


def convert_quote(
    price: ResolvedInput | None, valuation_currency: str | None, rates: ExchangeRates | None
) -> QuoteConversion:
    """Return the quote in the valuation currency when the two differ and are Canadian and US dollars.

    A quote that needs no conversion, or whose currencies are not that pair, is returned as it is, as is any quote
    when no source of rates is given. When a rate cannot be found the quote is returned as it is with a ``failure``.
    """
    if price is None or rates is None or not is_convertible(price.currency, valuation_currency):
        return QuoteConversion(price)
    assert price.currency is not None  # a convertible quote has a known currency
    assert valuation_currency is not None  # and so has the valuation
    rate = rate_for_day(_quote_day(price), rates)
    if isinstance(rate, RateFailure):
        return QuoteConversion(price, rate.value)
    value = converted_amount(price.value, price.currency, rate)
    target = valuation_currency.strip()
    return QuoteConversion(replace(price, value=value, currency=target, notes=_notes(price, rate)))


__all__ = [
    "CONVERSION_LABEL",
    "QuoteConversion",
    "convert_quote",
    "converted_amount",
    "is_convertible",
    "rate_for_day",
]
