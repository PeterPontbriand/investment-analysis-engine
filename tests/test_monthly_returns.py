"""Tests for the monthly returns of a daily close series. Every close here is a synthetic number."""

import math
from datetime import date

import pytest

from investment_analysis_engine.analysis.shared.monthly_returns import (
    CalendarMonth,
    DailyClose,
    MissingReturn,
    MissingReturnReason,
    month_end_closes,
    month_is_complete,
    monthly_returns,
    pair_monthly_returns,
)

BOUNDARY = date(2024, 6, 15)


def _close(day: date, value: float) -> DailyClose:
    return DailyClose(day, value)


def test_month_end_is_last_trading_day() -> None:
    closes = [_close(date(2024, 1, 30), 10.0), _close(date(2024, 1, 31), 11.0), _close(date(2024, 2, 28), 12.0)]
    result = month_end_closes(reversed(closes), BOUNDARY)
    assert [(item.month, item.day, item.close) for item in result] == [
        (CalendarMonth(2024, 1), date(2024, 1, 31), 11.0),
        (CalendarMonth(2024, 2), date(2024, 2, 28), 12.0),
    ]


def test_simple_returns_between_consecutive_months() -> None:
    closes = [_close(date(2024, 1, 31), 100.0), _close(date(2024, 2, 29), 110.0), _close(date(2024, 3, 28), 99.0)]
    result = monthly_returns(closes, BOUNDARY)
    assert [item.month for item in result.returns] == [CalendarMonth(2024, 2), CalendarMonth(2024, 3)]
    assert result.returns[0].value == pytest.approx(0.10)
    assert result.returns[1].value == pytest.approx(-0.10)
    assert result.returns[0].start_day == date(2024, 1, 31)
    assert result.missing == ()
    assert (result.first_month, result.last_month) == (CalendarMonth(2024, 1), CalendarMonth(2024, 3))


def test_missing_month_breaks_chain() -> None:
    closes = [_close(date(2024, 1, 31), 100.0), _close(date(2024, 3, 28), 110.0), _close(date(2024, 4, 30), 121.0)]
    result = monthly_returns(closes, BOUNDARY)
    assert [item.month for item in result.returns] == [CalendarMonth(2024, 4)]
    assert result.missing == (
        MissingReturn(CalendarMonth(2024, 2), MissingReturnReason.NO_CLOSE),
        MissingReturn(CalendarMonth(2024, 3), MissingReturnReason.NO_PRIOR_MONTH_CLOSE),
    )


def test_boundary_drops_month_not_yet_over() -> None:
    closes = [_close(date(2024, 4, 30), 100.0), _close(date(2024, 5, 31), 110.0), _close(date(2024, 6, 14), 150.0)]
    result = monthly_returns(closes, BOUNDARY)
    assert result.last_month == CalendarMonth(2024, 5)
    assert result.dropped_incomplete == (CalendarMonth(2024, 6),)
    assert len(result.returns) == 1


def test_boundary_on_last_day_of_month_excludes_that_month() -> None:
    assert not month_is_complete(CalendarMonth(2024, 5), date(2024, 5, 31))
    assert month_is_complete(CalendarMonth(2024, 5), date(2024, 6, 1))


def test_invalid_close_is_never_used() -> None:
    closes = [
        _close(date(2024, 1, 31), 100.0),
        _close(date(2024, 2, 29), math.nan),
        _close(date(2024, 3, 28), 110.0),
        _close(date(2024, 4, 30), -1.0),
    ]
    result = monthly_returns(closes, BOUNDARY)
    assert result.returns == ()
    assert [item.reason for item in result.missing] == [
        MissingReturnReason.INVALID_CLOSE,
        MissingReturnReason.NO_PRIOR_MONTH_CLOSE,
        MissingReturnReason.INVALID_CLOSE,
    ]
    assert all(math.isfinite(item.close) for item in month_end_closes(closes, BOUNDARY))


def test_conflicting_closes_on_last_day_break_chain() -> None:
    closes = [_close(date(2024, 1, 31), 100.0), _close(date(2024, 2, 29), 1.0), _close(date(2024, 2, 29), 2.0)]
    result = monthly_returns(closes, BOUNDARY)
    assert result.missing == (MissingReturn(CalendarMonth(2024, 2), MissingReturnReason.CONFLICTING_CLOSES),)


def test_duplicate_equal_closes_are_one_observation() -> None:
    closes = [_close(date(2024, 1, 31), 100.0), _close(date(2024, 2, 29), 105.0), _close(date(2024, 2, 29), 105.0)]
    assert len(monthly_returns(closes, BOUNDARY).returns) == 1


def test_year_change_and_empty_series() -> None:
    closes = [_close(date(2023, 12, 29), 100.0), _close(date(2024, 1, 31), 120.0)]
    assert monthly_returns(closes, BOUNDARY).returns[0].month == CalendarMonth(2024, 1)
    empty = monthly_returns([], BOUNDARY)
    assert (empty.returns, empty.first_month, empty.last_month) == ((), None, None)
    late = monthly_returns([_close(date(2024, 6, 3), 1.0)], BOUNDARY)
    assert late.dropped_incomplete == (CalendarMonth(2024, 6),)
    assert late.first_month is None


def test_pairing_uses_calendar_month_not_date() -> None:
    first = monthly_returns(
        [_close(date(2024, 1, 31), 100.0), _close(date(2024, 2, 29), 110.0), _close(date(2024, 3, 28), 121.0)],
        BOUNDARY,
    )
    second = monthly_returns(
        [_close(date(2024, 1, 30), 50.0), _close(date(2024, 2, 28), 55.0), _close(date(2024, 4, 30), 60.0)],
        BOUNDARY,
    )
    paired = pair_monthly_returns(first, second)
    assert [pair.month for pair in paired.pairs] == [CalendarMonth(2024, 2)]
    assert paired.pairs[0].first == pytest.approx(0.10)
    assert paired.pairs[0].second == pytest.approx(0.10)
    assert paired.unpaired == (CalendarMonth(2024, 3),)


def test_invalid_month_number_is_rejected() -> None:
    with pytest.raises(ValueError, match="month must be"):
        CalendarMonth(2024, 13)
    assert CalendarMonth(2024, 1).previous() == CalendarMonth(2023, 12)
