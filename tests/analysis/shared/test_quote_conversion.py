"""Verify the conversion of a quote into the currency of the statements."""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from investment_analysis_engine.analysis.shared.quote_conversion import convert_quote
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from tests.data.test_exchange_rate import PUBLISHED, Source

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
# Noon Eastern on Friday 2026-12-04, so the rate of Thursday 2026-12-03 applies.
OBSERVED = datetime(2026, 12, 4, 17, 0, tzinfo=UTC)


def _quote(value: float = 71.0, currency: str | None = "CAD", observed_at: datetime | None = OBSERVED) -> ResolvedInput:
    return ResolvedInput(
        field_name="current_price",
        value=value,
        source_kind=SourceKind.PROVIDER,
        resolved_at=NOW,
        provider_id="yfinance",
        provider_field="fast_info.last_price",
        units="currency_per_share",
        currency=currency,
        observed_at=observed_at,
        retrieved_at=NOW,
        notes=("earlier=note",),
    )


def _rates(source: Source | None = None) -> ExchangeRates:
    return ExchangeRates(source or Source(), clock=lambda: NOW)


def test_a_canadian_quote_becomes_us_dollars_at_the_rate_of_the_day_before() -> None:
    conversion = convert_quote(_quote(), "USD", _rates())
    assert conversion.failure is None
    assert conversion.price is not None
    assert conversion.price.currency == "USD"
    assert conversion.price.value == pytest.approx(71.0 / PUBLISHED[date(2026, 12, 3)])


def test_a_us_quote_becomes_canadian_dollars() -> None:
    conversion = convert_quote(_quote(50.0, "USD"), "CAD", _rates())
    assert conversion.price is not None
    assert conversion.price.currency == "CAD"
    assert conversion.price.value == pytest.approx(50.0 * PUBLISHED[date(2026, 12, 3)])


def test_the_conversion_is_written_into_the_notes_and_the_rest_is_kept() -> None:
    quote = _quote()
    price = convert_quote(quote, "USD", _rates()).price
    assert price is not None
    assert price.notes == (
        "earlier=note",
        "fx_source=bank_of_canada",
        "fx_series=FXUSDCAD",
        "fx_rate_date=2026-12-03",
        "fx_rate=1.4266",
        "fx_usable_from=2026-12-04",
        f"fx_fetched_at={NOW.isoformat()}",
        "fx_original_quote=71.0",
        "fx_original_currency=CAD",
        "fx_label=indicative daily average",
    )
    assert replace(price, value=quote.value, currency=quote.currency, notes=quote.notes) == quote


def test_the_quote_day_is_the_eastern_day_of_the_observation() -> None:
    # 02:00 UTC on 2026-12-04 is still the evening of 2026-12-03 in Toronto, so the rate of 2026-12-02 applies.
    late = convert_quote(_quote(observed_at=datetime(2026, 12, 4, 2, 0, tzinfo=UTC)), "USD", _rates()).price
    assert late is not None
    assert "fx_rate_date=2026-12-02" in late.notes


def test_a_quote_without_an_observation_time_uses_the_time_it_was_read() -> None:
    price = convert_quote(_quote(observed_at=None), "USD", _rates()).price
    assert price is not None
    assert "fx_rate_date=2026-12-04" in price.notes


@pytest.mark.parametrize(
    ("currency", "valuation"),
    [("USD", "USD"), ("usd", "USD"), ("EUR", "USD"), ("CAD", "EUR"), (None, "USD"), ("CAD", None), ("CAD", "")],
)
def test_a_quote_that_needs_no_conversion_is_returned_as_it_is(currency: str | None, valuation: str | None) -> None:
    source = Source()
    quote = _quote(currency=currency)
    conversion = convert_quote(quote, valuation, _rates(source))
    assert conversion.price is quote
    assert conversion.failure is None
    assert source.requests == []


def test_no_source_of_rates_leaves_the_quote_as_it_is() -> None:
    quote = _quote()
    assert convert_quote(quote, "USD", None).price is quote
    assert convert_quote(None, "USD", _rates()).price is None


def test_a_missing_rate_names_its_reason_and_keeps_the_quote() -> None:
    quote = _quote()
    unavailable = convert_quote(quote, "USD", _rates(Source({})))
    assert (unavailable.price, unavailable.failure) == (quote, "exchange_rate_unavailable")
    stale = convert_quote(quote, "USD", _rates(Source({date(2026, 11, 20): 1.4325})))
    assert (stale.price, stale.failure) == (quote, "exchange_rate_stale")
