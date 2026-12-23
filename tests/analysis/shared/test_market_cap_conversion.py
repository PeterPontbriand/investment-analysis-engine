"""Market capitalization with a price in Canadian or US dollars and a filing in the other: the converted price.

Every price, count and rate here is synthetic: the numbers are chosen so the arithmetic is exact, and none is a real
quote or a real Bank of Canada rate.
"""

import math
from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any

import pytest

from investment_analysis_engine.analysis.shared.market_cap import (
    ListingCheck,
    MarketCapEvidence,
    PriceConversion,
    ShareCountBasis,
    compute_market_cap,
)
from investment_analysis_engine.analysis.shared.metric_evidence import InputUnavailable
from investment_analysis_engine.analysis.shared.metric_inputs import MarketCapInputs, resolve_market_cap_inputs
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.data.exchange_rate import ExchangeRate, ExchangeRates, RateFailure
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.market_data import SplitEvent
from investment_analysis_engine.data.sec_edgar.cover_listing import ListingEvidence, ListingResolution, SecurityKind
from investment_analysis_engine.data.sec_edgar.financial_facts import AnchorYearEnd
from tests.analysis.shared._issuer_inputs import synthetic
from tests.analysis.shared._metric_input_rig import LIVE_NOW, FactsStub, SplitStub, synthetic_history
from tests.data.test_exchange_rate import Source

_AFFIRMED = ListingCheck(affirmed=True, accession="0000000000-26-000001")
_READ_AT = datetime(2026, 3, 5, 12, 0, tzinfo=UTC)
_RATE = ExchangeRate("FXUSDCAD", date(2025, 12, 30), 1.25, _READ_AT)
"""A synthetic rate of 1.25 Canadian dollars per US dollar, dated the day before the price."""


def _cap(**changes: Any) -> MarketCapEvidence:
    arguments: dict[str, Any] = {
        "year_end": date(2025, 12, 31),
        "form": "10-K",
        "filing_currency": "USD",
        "quote_currency": "CAD",
        "listing_check": _AFFIRMED,
        "share_count": synthetic("common_shares_outstanding", 1_000.0),
        "share_count_basis": ShareCountBasis.YEAR_END,
        "share_count_filing_date": date(2026, 2, 10),
        "price": 25.0,
        "price_date": date(2025, 12, 31),
        "split_events": (),
        "adjustment_date": date(2026, 3, 5),
        "anchor_stale": False,
        "boundary": date(2026, 3, 5),
        "exchange_rate": _RATE,
    }
    arguments.update(changes)
    return compute_market_cap(**arguments)


def _ok(evidence: MarketCapEvidence) -> float:
    assert evidence.result.status is MetricStatus.OK
    assert evidence.result.value is not None
    assert math.isfinite(evidence.result.value)
    return evidence.result.value


def _refused_by_currency(evidence: MarketCapEvidence) -> str:
    assert evidence.result.status is MetricStatus.UNAVAILABLE
    assert evidence.result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert evidence.result.reason is not None
    return evidence.result.reason


# --- the pure function ---------------------------------------------------------------------------------------------


def test_a_canadian_price_with_a_us_dollar_filing_is_divided_by_the_rate() -> None:
    evidence = _cap()
    assert _ok(evidence) == pytest.approx(1_000.0 * 25.0 / 1.25)
    assert (evidence.price, evidence.quote_currency, evidence.filing_currency) == (25.0, "CAD", "USD")
    assert evidence.conversion is not None
    assert evidence.conversion.converted_price == pytest.approx(20.0)
    assert replace(evidence.conversion, converted_price=None) == PriceConversion(
        target_currency="USD",
        rate=1.25,
        rate_date=date(2025, 12, 30),
        usable_from=date(2025, 12, 31),
        fetched_at=_READ_AT,
    )
    assert (evidence.conversion.source, evidence.conversion.series) == ("bank_of_canada", "FXUSDCAD")
    assert evidence.conversion.label == "indicative daily average"


def test_a_us_dollar_price_with_a_canadian_filing_is_multiplied_by_the_rate() -> None:
    evidence = _cap(filing_currency="CAD", quote_currency="USD", price=20.0)
    assert _ok(evidence) == pytest.approx(1_000.0 * 20.0 * 1.25)
    assert evidence.conversion is not None
    assert evidence.conversion.target_currency == "CAD"
    assert evidence.conversion.converted_price == pytest.approx(25.0)


def test_the_count_is_scaled_by_its_splits_before_the_converted_price_multiplies_it() -> None:
    evidence = _cap(split_events=(SplitEvent(date(2026, 3, 1), 2.0),))
    assert evidence.scaled_share_count == 2_000.0
    assert _ok(evidence) == pytest.approx(2_000.0 * 20.0)


@pytest.mark.parametrize(
    ("failure", "words"),
    [
        (RateFailure.UNAVAILABLE, "no Bank of Canada exchange rate could be read"),
        (RateFailure.STALE, "more than 7 days old"),
    ],
)
def test_a_missing_or_stale_rate_refuses_the_market_cap_and_records_why(failure: RateFailure, words: str) -> None:
    evidence = _cap(exchange_rate=failure)
    assert words in _refused_by_currency(evidence)
    assert evidence.conversion == PriceConversion(target_currency="USD", failure=failure)
    assert evidence.price is None  # the refusal comes before the price is taken


def test_a_convertible_pair_without_a_rate_looked_up_is_refused_as_before() -> None:
    evidence = _cap(exchange_rate=None)
    assert "no conversion between them was made" in _refused_by_currency(evidence)
    assert evidence.conversion is None


@pytest.mark.parametrize(("filing", "quote"), [("EUR", "USD"), ("USD", "GBP"), (None, "CAD"), ("CAD", None)])
def test_a_pair_other_than_canadian_and_us_dollars_is_never_converted(filing: str | None, quote: str | None) -> None:
    evidence = _cap(filing_currency=filing, quote_currency=quote)
    _refused_by_currency(evidence)
    assert evidence.conversion is None


def test_a_same_currency_price_needs_no_conversion_even_when_a_rate_is_given() -> None:
    evidence = _cap(quote_currency="USD", price=20.0)
    assert _ok(evidence) == 20_000.0
    assert evidence.conversion is None


def test_an_unavailable_price_needs_no_rate_and_keeps_its_own_reason() -> None:
    no_price = InputUnavailable(ReasonCode.NOT_AVAILABLE_AS_OF, "no session before the boundary")
    evidence = _cap(price=no_price, price_date=None, exchange_rate=None)
    assert evidence.result.reason_code is ReasonCode.NOT_AVAILABLE_AS_OF
    assert evidence.conversion is None


def test_a_conversion_is_either_made_or_failed() -> None:
    with pytest.raises(ValueError, match="requires its rate"):
        PriceConversion(target_currency="USD")
    with pytest.raises(ValueError, match="carries no rate"):
        PriceConversion(target_currency="USD", rate=1.25, failure=RateFailure.STALE)


# --- the assembly reads the rate through the resolver --------------------------------------------------------------

_ACCESSION = "0000000000-26-000001"
_ANCHOR = AnchorYearEnd(date(2025, 12, 31), _ACCESSION, "10-K", date(2026, 2, 10), {_ACCESSION: date(2026, 2, 10)})
_AS_OF = datetime.combine(date(2026, 3, 4), time.max, tzinfo=UTC)  # a date-only boundary
_PUBLISHED = {date(2026, 3, 2): 1.30, date(2026, 3, 3): 1.25, date(2026, 3, 4): 9.99}
"""Synthetic rates; the one dated on the price's own day is absurd, so using it would show."""


class _Affirming:
    """A cover-listing capability that affirms every ticker as a share."""

    def resolve_cover_listing(self, request: Any) -> ListingResolution:
        return ListingResolution(
            evidence=ListingEvidence(
                ticker=request.ticker,
                kind=SecurityKind.SHARE,
                title="Common Stock, no par value",
                cik="0000000001",
                accession=_ACCESSION,
                form="10-K",
                accepted_at=datetime(2026, 2, 10, 21, 0, tzinfo=UTC),
                source_url="https://www.sec.gov/Archives/edgar/data/1/000000000026000001/R1.htm",
                retrieved_at=LIVE_NOW,
            )
        )


def _inputs(
    source: Source | None,
    *,
    currency: str = "CAD",
    as_of: datetime | None = _AS_OF,
    quote: tuple[float, str, datetime] | None = None,
) -> MarketCapInputs:
    stub = FactsStub(counts={"fiscal_year_end": (1_000.0, date(2025, 12, 31), _ACCESSION)}, quote=quote)
    rates = None if source is None else ExchangeRates(source, clock=lambda: LIVE_NOW)
    resolver = InputResolver(stub, clock=lambda: LIVE_NOW, exchange_rates=rates)
    closes = {date(2026, 3, 3): 25.0, date(2026, 3, 4): 26.0}
    result = resolve_market_cap_inputs(
        resolver,
        SplitStub(synthetic_history(closes, currency=currency)),
        _Affirming(),
        anchor=_ANCHOR,
        ticker="XMPL.TO",
        filing_currency="USD",
        quote_provider_id="yfinance",
        as_of=as_of,
        effective_as_of=as_of or LIVE_NOW,
        use_cache=False,
    )
    assert isinstance(result, MarketCapInputs)
    return result


def test_a_point_in_time_price_uses_the_rate_dated_before_its_session_and_never_a_later_one() -> None:
    inputs = _inputs(Source(_PUBLISHED))
    assert (inputs.price, inputs.price_date, inputs.quote_currency) == (26.0, date(2026, 3, 4), "CAD")
    assert isinstance(inputs.exchange_rate, ExchangeRate)
    assert (inputs.exchange_rate.rate_date, inputs.exchange_rate.value) == (date(2026, 3, 3), 1.25)
    evidence = inputs.market_cap()
    assert _ok(evidence) == pytest.approx(1_000.0 * 26.0 / 1.25)
    assert evidence.conversion is not None
    assert evidence.conversion.converted_price == pytest.approx(20.8)


def test_a_current_quote_uses_the_rate_dated_before_the_quotes_date() -> None:
    source = Source({date(2026, 10, 22): 1.20, date(2026, 10, 23): 1.25})
    inputs = _inputs(source, as_of=None, quote=(30.0, "CAD", LIVE_NOW))
    assert inputs.price_date == LIVE_NOW.date()
    assert isinstance(inputs.exchange_rate, ExchangeRate)
    assert inputs.exchange_rate.rate_date == date(2026, 10, 23)
    assert _ok(inputs.market_cap()) == pytest.approx(1_000.0 * 30.0 / 1.25)


def test_no_published_rate_gives_the_unavailable_failure() -> None:
    inputs = _inputs(Source({}))
    assert inputs.exchange_rate is RateFailure.UNAVAILABLE
    _refused_by_currency(inputs.market_cap())


def test_a_rate_more_than_seven_days_older_than_the_price_is_stale() -> None:
    inputs = _inputs(Source({date(2026, 2, 20): 1.25}))
    assert inputs.exchange_rate is RateFailure.STALE


def test_an_unreachable_source_with_nothing_stored_gives_the_unavailable_failure() -> None:
    inputs = _inputs(Source(fail=True))
    assert inputs.exchange_rate is RateFailure.UNAVAILABLE


def test_a_same_currency_price_asks_for_no_rate() -> None:
    source = Source(_PUBLISHED)
    inputs = _inputs(source, currency="USD")
    assert inputs.exchange_rate is None
    assert source.requests == []
    assert _ok(inputs.market_cap()) == 26_000.0


def test_a_resolver_without_exchange_rates_looks_up_none_and_the_market_cap_is_refused() -> None:
    inputs = _inputs(None)
    assert inputs.exchange_rate is None
    _refused_by_currency(inputs.market_cap())
