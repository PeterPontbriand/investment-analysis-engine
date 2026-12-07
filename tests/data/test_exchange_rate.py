"""Verify which exchange rate a quote may use, and when the rates are read again."""

from collections.abc import Sequence
from datetime import UTC, date, datetime

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.exchange_rate import (
    USD_CAD_SERIES,
    ExchangeRate,
    ExchangeRates,
    InMemoryRateStore,
    RateFailure,
    RateUnavailableError,
)
from investment_analysis_engine.data.financial.facts import FinancialProviderError

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
# The rates of the captured week (2026-11-27 to 2026-12-04), as the Bank of Canada published them.
PUBLISHED = {
    date(2026, 11, 27): 1.4247,
    date(2026, 11, 30): 1.4275,
    date(2026, 12, 1): 1.4265,
    date(2026, 12, 2): 1.4235,
    date(2026, 12, 3): 1.4266,
    date(2026, 12, 4): 1.4213,
}


class Source:
    """A rate source that answers from a table and records each request."""

    def __init__(self, published: dict[date, float] | None = None, *, fail: bool = False) -> None:
        """Answer from ``published`` (the captured week by default), or fail every request."""
        self.published = PUBLISHED if published is None else published
        self.fail = fail
        self.requests: list[tuple[str, date, date]] = []

    def fetch(self, series: str, start: date, end: date) -> Sequence[tuple[date, float]]:
        self.requests.append((series, start, end))
        if self.fail:
            raise FinancialProviderError(
                "unreachable", kind=ProviderFailureKind.UNREACHABLE, provider_id="bank_of_canada"
            )
        return sorted((day, value) for day, value in self.published.items() if start <= day <= end)


def _rates(source: Source, store: InMemoryRateStore | None = None) -> ExchangeRates:
    return ExchangeRates(source, store, clock=lambda: NOW)


def test_a_quote_uses_the_rate_of_the_day_before() -> None:
    rate = _rates(Source()).rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert (rate.rate_date, rate.value) == (date(2026, 12, 3), 1.4266)
    assert rate.fetched_at == NOW
    assert rate.usable_from == date(2026, 12, 4)


def test_a_rate_is_never_used_on_the_day_it_describes() -> None:
    rate = _rates(Source()).rate_for(USD_CAD_SERIES, date(2026, 12, 3))
    assert rate.rate_date == date(2026, 12, 2)


def test_a_weekend_quote_uses_the_last_business_day() -> None:
    source = Source()
    rate = _rates(source).rate_for(USD_CAD_SERIES, date(2026, 12, 6))
    assert rate.rate_date == date(2026, 12, 4)


def test_a_stored_rate_of_the_day_before_asks_nothing() -> None:
    store = InMemoryRateStore()
    store.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), 1.4266, NOW)])
    source = Source()
    assert _rates(source, store).rate_for(USD_CAD_SERIES, date(2026, 12, 4)).value == 1.4266
    assert source.requests == []


def test_only_the_missing_days_are_requested_and_asked_once_for_a_day() -> None:
    store = InMemoryRateStore()
    store.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 12, 1), 1.4265, NOW)])
    source = Source()
    rates = _rates(source, store)
    assert rates.rate_for(USD_CAD_SERIES, date(2026, 12, 5)).rate_date == date(2026, 12, 4)
    assert source.requests == [(USD_CAD_SERIES, date(2026, 12, 2), date(2026, 12, 4))]
    rates.rate_for(USD_CAD_SERIES, date(2026, 12, 5))
    assert len(source.requests) == 1


def test_a_day_with_no_newer_rate_is_asked_once() -> None:
    source = Source()
    rates = _rates(source)
    rates.rate_for(USD_CAD_SERIES, date(2026, 12, 6))
    rates.rate_for(USD_CAD_SERIES, date(2026, 12, 6))
    assert len(source.requests) == 1


def test_an_empty_store_asks_for_two_weeks_back() -> None:
    source = Source()
    _rates(source).rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert source.requests == [(USD_CAD_SERIES, date(2026, 11, 20), date(2026, 12, 3))]


def test_a_rate_more_than_seven_days_old_is_stale() -> None:
    source = Source({date(2026, 11, 20): 1.4325})
    with pytest.raises(RateUnavailableError) as caught:
        _rates(source).rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert caught.value.failure is RateFailure.STALE


def test_a_rate_exactly_seven_days_old_is_used() -> None:
    source = Source({date(2026, 11, 27): 1.4247})
    assert _rates(source).rate_for(USD_CAD_SERIES, date(2026, 12, 4)).rate_date == date(2026, 11, 27)


def test_no_rate_at_all_is_unavailable() -> None:
    with pytest.raises(RateUnavailableError) as caught:
        _rates(Source({})).rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert caught.value.failure is RateFailure.UNAVAILABLE


def test_an_unreachable_source_leaves_the_store_to_decide() -> None:
    store = InMemoryRateStore()
    store.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 12, 4), 1.4213, NOW)])
    young = _rates(Source(fail=True), store).rate_for(USD_CAD_SERIES, date(2026, 12, 7))
    assert young.rate_date == date(2026, 12, 4)
    with pytest.raises(RateUnavailableError) as caught:
        _rates(Source(fail=True), InMemoryRateStore()).rate_for(USD_CAD_SERIES, date(2026, 12, 7))
    assert caught.value.failure is RateFailure.UNAVAILABLE
    with pytest.raises(RateUnavailableError) as stale:
        _rates(Source(fail=True), store).rate_for(USD_CAD_SERIES, date(2026, 12, 20))
    assert stale.value.failure is RateFailure.STALE


def test_a_failed_request_is_tried_again_for_the_same_day() -> None:
    source = Source(fail=True)
    rates = _rates(source)
    for _ in range(2):
        with pytest.raises(RateUnavailableError):
            rates.rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert len(source.requests) == 2


def test_a_failed_request_is_logged_with_its_kind(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level("WARNING"), pytest.raises(RateUnavailableError):
        _rates(Source(fail=True)).rate_for(USD_CAD_SERIES, date(2026, 12, 4))
    assert "FXUSDCAD could not be read (unreachable): unreachable" in caplog.text


def test_a_rate_must_be_positive_finite_and_aware() -> None:
    with pytest.raises(ValueError, match="positive finite"):
        ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), 0.0, NOW)
    with pytest.raises(ValueError, match="positive finite"):
        ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), float("nan"), NOW)
    with pytest.raises(ValueError, match="timezone-aware"):
        ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), 1.4, datetime(2026, 12, 6, 12, 0))  # noqa: DTZ001


def test_the_first_stored_rate_of_a_date_is_kept() -> None:
    store = InMemoryRateStore()
    store.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), 1.4266, NOW)])
    store.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 12, 3), 9.9999, NOW)])
    found = store.latest_before(USD_CAD_SERIES, date(2026, 12, 4))
    assert found is not None
    assert found.value == 1.4266
    assert store.latest_before(USD_CAD_SERIES, date(2026, 12, 3)) is None
