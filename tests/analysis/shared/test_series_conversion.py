"""Verify a dated series of closes is converted with the rate that was known on each close's day."""

from datetime import UTC, date, datetime

import pytest

from investment_analysis_engine.analysis.shared.series_conversion import DatedClose, convert_series
from investment_analysis_engine.data.exchange_rate import ExchangeRates, RateFailure
from tests.data.test_exchange_rate import Source

# Synthetic rates, not Bank of Canada values. 2026-08-29 and 2026-08-30 fall on a weekend.
SYNTHETIC = {
    date(2026, 8, 27): 1.30,
    date(2026, 8, 28): 1.40,
    date(2026, 9, 1): 1.50,
    date(2026, 9, 2): 1.60,
}
NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
LATE = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _rates(source: Source | None = None) -> ExchangeRates:
    return ExchangeRates(source or Source(SYNTHETIC), clock=lambda: NOW)


def test_a_close_uses_the_rate_of_its_own_day() -> None:
    result = convert_series([DatedClose(date(2026, 9, 1), 100.0)], "USD", "CAD", _rates(), LATE)
    (close,) = result.closes
    assert close.value == pytest.approx(150.0)
    assert close.rate is not None
    assert close.rate.rate_date == date(2026, 9, 1)
    assert close.failure is None


def test_a_cad_close_is_divided_by_the_rate() -> None:
    result = convert_series([DatedClose(date(2026, 9, 2), 160.0)], "CAD", "USD", _rates(), LATE)
    assert result.closes[0].value == pytest.approx(100.0)


def test_a_weekend_close_uses_the_newest_earlier_rate() -> None:
    result = convert_series([DatedClose(date(2026, 8, 30), 100.0)], "USD", "CAD", _rates(), LATE)
    assert result.closes[0].value == pytest.approx(140.0)
    assert result.closes[0].rate is not None
    assert result.closes[0].rate.rate_date == date(2026, 8, 28)


def test_a_boundary_hides_a_rate_published_later() -> None:
    # The rate dated 2026-09-02 is known from 2026-09-03. A boundary on 2026-09-02 cannot use it.
    boundary = datetime(2026, 9, 2, 20, 0, tzinfo=UTC)
    result = convert_series([DatedClose(date(2026, 9, 2), 100.0)], "USD", "CAD", _rates(), boundary)
    assert result.closes[0].rate is not None
    assert result.closes[0].rate.rate_date == date(2026, 9, 1)
    assert result.closes[0].value == pytest.approx(150.0)


def test_a_boundary_the_next_day_allows_the_rate() -> None:
    boundary = datetime(2026, 9, 3, 14, 0, tzinfo=UTC)
    result = convert_series([DatedClose(date(2026, 9, 2), 100.0)], "USD", "CAD", _rates(), boundary)
    assert result.closes[0].value == pytest.approx(160.0)


def test_a_rate_more_than_seven_days_old_is_stale() -> None:
    result = convert_series([DatedClose(date(2026, 9, 12), 100.0)], "USD", "CAD", _rates(), LATE)
    assert result.closes[0].value is None
    assert result.closes[0].failure is RateFailure.STALE
    assert [close.day for close in result.failures] == [date(2026, 9, 12)]


def test_a_close_before_any_rate_is_unavailable() -> None:
    result = convert_series([DatedClose(date(2016, 12, 30), 100.0)], "USD", "CAD", _rates(Source({})), LATE)
    assert result.closes[0].failure is RateFailure.UNAVAILABLE
    assert result.closes[0].value is None


def test_a_source_failure_makes_missing_rates_unavailable() -> None:
    result = convert_series([DatedClose(date(2026, 9, 1), 100.0)], "USD", "CAD", _rates(Source(fail=True)), LATE)
    assert result.closes[0].failure is RateFailure.UNAVAILABLE


def test_the_same_currency_needs_no_rate() -> None:
    source = Source(SYNTHETIC)
    result = convert_series([DatedClose(date(2026, 9, 1), 100.0)], "USD", "USD", _rates(source), LATE)
    assert (result.closes[0].value, result.closes[0].rate, result.closes[0].failure) == (100.0, None, None)
    assert source.requests == []


@pytest.mark.parametrize(("source", "target"), [("USD", "EUR"), ("GBp", "USD"), (None, "USD"), ("CAD", None)])
def test_any_other_pair_is_unavailable_without_a_request(source: str | None, target: str | None) -> None:
    fake = Source(SYNTHETIC)
    result = convert_series([DatedClose(date(2026, 9, 1), 100.0)], source, target, _rates(fake), LATE)
    assert result.closes[0].failure is RateFailure.UNAVAILABLE
    assert fake.requests == []


def test_no_source_of_rates_is_unavailable() -> None:
    result = convert_series([DatedClose(date(2026, 9, 1), 100.0)], "USD", "CAD", None, LATE)
    assert result.closes[0].failure is RateFailure.UNAVAILABLE


def test_one_range_is_read_for_a_whole_series_and_order_is_kept() -> None:
    source = Source(SYNTHETIC)
    closes = [DatedClose(date(2026, 9, 2), 10.0), DatedClose(date(2026, 8, 28), 10.0)]
    result = convert_series(closes, "USD", "CAD", _rates(source), LATE)
    assert [close.value for close in result.closes] == pytest.approx([16.0, 14.0])
    assert len(source.requests) == 1


def test_an_empty_series_converts_to_nothing() -> None:
    assert convert_series([], "USD", "CAD", _rates(), LATE).closes == ()


def test_a_boundary_without_a_time_zone_is_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        convert_series([], "USD", "CAD", _rates(), datetime(2026, 9, 3))


def test_a_close_must_be_finite() -> None:
    with pytest.raises(ValueError, match="finite"):
        DatedClose(date(2026, 9, 1), float("nan"))
