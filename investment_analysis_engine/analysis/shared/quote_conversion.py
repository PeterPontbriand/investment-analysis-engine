"""Conversion of a quote into the currency of the financial statements, for a price comparison.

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


def convert_quote(
    price: ResolvedInput | None, valuation_currency: str | None, rates: ExchangeRates | None
) -> QuoteConversion:
    """Return the quote in the valuation currency when the two differ and are Canadian and US dollars.

    A quote that needs no conversion, or whose currencies are not that pair, is returned as it is, as is any quote
    when no source of rates is given. When a rate cannot be found the quote is returned as it is with a ``failure``.
    """
    if price is None or rates is None or not valuation_currency or not price.currency:
        return QuoteConversion(price)
    target, source = valuation_currency.strip().upper(), price.currency.strip().upper()
    if target == source or {target, source} != _PAIR:
        return QuoteConversion(price)
    try:
        rate = rates.rate_for(USD_CAD_SERIES, _quote_day(price))
    except RateUnavailableError as error:
        return QuoteConversion(price, error.failure.value)
    value = price.value / rate.value if source == "CAD" else price.value * rate.value
    return QuoteConversion(replace(price, value=value, currency=target, notes=_notes(price, rate)))


__all__ = ["CONVERSION_LABEL", "QuoteConversion", "convert_quote"]
