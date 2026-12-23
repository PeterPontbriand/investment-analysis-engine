"""Monthly simple returns from a daily close series, and the pairing of two such series by calendar month.

A month's price is the close of its last trading day. The return of a month is the simple return from the previous
calendar month's close to its own, so a return exists only when both calendar months have a usable close. A month with
no usable close breaks the chain: the return into it and the return out of it are both missing, and a gap never becomes
a return across two months.

A month is complete only when its last calendar day is before the analysis boundary's date. A later or partial month is
left out, so a past analysis never reads a month that was not over (see ``month_is_complete``).

The functions are pure: dated closes in, typed results with explicit reason codes out. A close that is not a finite
positive number is never used, and no result holds NaN or infinity.
"""

import calendar
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class MissingReturnReason(StrEnum):
    """Why a calendar month has no return."""

    NO_CLOSE = "no_close"
    INVALID_CLOSE = "invalid_close"
    CONFLICTING_CLOSES = "conflicting_closes"
    NO_PRIOR_MONTH_CLOSE = "no_prior_month_close"


MISSING_RETURN_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {reason.value: f"missing-return-{reason.value.replace('_', '-')}" for reason in MissingReturnReason}
)
"""The glossary term that explains each reason a calendar month has no return."""


@dataclass(frozen=True, order=True)
class CalendarMonth:
    """A calendar month, ordered by time.

    Attributes:
        year: The calendar year.
        month: The month number, 1 to 12.
    """

    year: int
    month: int

    def __post_init__(self) -> None:
        """Reject a month number outside 1 to 12."""
        if not 1 <= self.month <= 12:
            raise ValueError(f"month must be 1 to 12, got {self.month}")

    @classmethod
    def of(cls, day: date) -> "CalendarMonth":
        """Return the calendar month that contains ``day``."""
        return cls(day.year, day.month)

    @property
    def last_day(self) -> date:
        """The last calendar day of the month."""
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    def next(self) -> "CalendarMonth":
        """Return the following calendar month."""
        if self.month == 12:
            return CalendarMonth(self.year + 1, 1)
        return CalendarMonth(self.year, self.month + 1)

    def previous(self) -> "CalendarMonth":
        """Return the preceding calendar month."""
        if self.month == 1:
            return CalendarMonth(self.year - 1, 12)
        return CalendarMonth(self.year, self.month - 1)


@dataclass(frozen=True)
class DailyClose:
    """One dated close of a daily series.

    Attributes:
        day: The trading day.
        close: The close of that day, in the series' currency.
    """

    day: date
    close: float


@dataclass(frozen=True)
class MonthEndClose:
    """The close of a calendar month's last trading day.

    Attributes:
        month: The calendar month.
        day: The last trading day of that month in the series.
        close: The close of that day.
    """

    month: CalendarMonth
    day: date
    close: float


@dataclass(frozen=True)
class MonthlyReturn:
    """The simple return into a calendar month.

    Attributes:
        month: The month the return ends in.
        value: The simple return from the previous month's close to this month's close (0.05 is 5 percent).
        start_day: The trading day of the previous month's close.
        end_day: The trading day of this month's close.
    """

    month: CalendarMonth
    value: float
    start_day: date
    end_day: date


@dataclass(frozen=True)
class MissingReturn:
    """A calendar month between the first and the last used month that has no return.

    Attributes:
        month: The calendar month.
        reason: Why it has no return.
    """

    month: CalendarMonth
    reason: MissingReturnReason


@dataclass(frozen=True)
class MonthlyReturns:
    """The monthly returns of one series.

    Attributes:
        returns: The returns in month order.
        missing: Every month from the first month with a close to the last complete month that has no return, in month
            order.
        first_month: The first complete month with a usable close, or None when there is none.
        last_month: The last complete month in the range, or None when there is none.
        dropped_incomplete: The months left out because their last calendar day is not before the boundary's date.
    """

    returns: tuple[MonthlyReturn, ...]
    missing: tuple[MissingReturn, ...]
    first_month: CalendarMonth | None
    last_month: CalendarMonth | None
    dropped_incomplete: tuple[CalendarMonth, ...]


@dataclass(frozen=True)
class ReturnPair:
    """The returns of two series for the same calendar month.

    Attributes:
        month: The calendar month.
        first: The return of the first series.
        second: The return of the second series.
    """

    month: CalendarMonth
    first: float
    second: float


@dataclass(frozen=True)
class PairedReturns:
    """The calendar months in which both series have a return.

    Attributes:
        pairs: The paired returns in month order.
        unpaired: The months in which exactly one series has a return, in month order.
    """

    pairs: tuple[ReturnPair, ...]
    unpaired: tuple[CalendarMonth, ...]


def month_is_complete(month: CalendarMonth, boundary: date) -> bool:
    """Return whether ``month`` ended before the boundary's date.

    Args:
        month: The calendar month.
        boundary: The date of the analysis boundary.

    Returns:
        True when the month's last calendar day is before ``boundary``.
    """
    return month.last_day < boundary


def _is_usable(close: float) -> bool:
    """Return whether a close is a finite positive number."""
    return math.isfinite(close) and close > 0


def _month_end(closes: Iterable[DailyClose]) -> dict[CalendarMonth, MonthEndClose | MissingReturnReason]:
    """Return each month's last-day close, or the reason that month has none usable."""
    last_day: dict[CalendarMonth, date] = {}
    on_last_day: dict[CalendarMonth, list[float]] = {}
    for item in closes:
        month = CalendarMonth.of(item.day)
        if month not in last_day or item.day > last_day[month]:
            last_day[month] = item.day
            on_last_day[month] = [item.close]
        elif item.day == last_day[month]:
            on_last_day[month].append(item.close)
    found: dict[CalendarMonth, MonthEndClose | MissingReturnReason] = {}
    for month, day in last_day.items():
        values = set(on_last_day[month])
        if len(values) > 1:
            found[month] = MissingReturnReason.CONFLICTING_CLOSES
            continue
        value = next(iter(values))
        if not _is_usable(value):
            found[month] = MissingReturnReason.INVALID_CLOSE
            continue
        found[month] = MonthEndClose(month=month, day=day, close=value)
    return found


def month_end_closes(closes: Iterable[DailyClose], boundary: date) -> tuple[MonthEndClose, ...]:
    """Return the usable month-end closes of complete months, in month order.

    Args:
        closes: The daily closes, in any order.
        boundary: The date of the analysis boundary; a month whose last calendar day is not before it is left out.

    Returns:
        One close for each complete month whose last trading day has a usable close.
    """
    found = _month_end(closes)
    result: list[MonthEndClose] = []
    for month in sorted(found):
        item = found[month]
        if month_is_complete(month, boundary) and isinstance(item, MonthEndClose):
            result.append(item)
    return tuple(result)


def monthly_returns(closes: Iterable[DailyClose], boundary: date) -> MonthlyReturns:
    """Build the monthly simple returns of a daily series.

    Args:
        closes: The daily closes, in any order. Observations on or after the boundary's month end never count.
        boundary: The date of the analysis boundary. A month is used only when its last calendar day is before it.

    Returns:
        The returns, the months without a return and the incomplete months that were left out.
    """
    found = _month_end(closes)
    months = sorted(found)
    complete = [month for month in months if month_is_complete(month, boundary)]
    dropped = tuple(month for month in months if not month_is_complete(month, boundary))
    if not complete:
        return MonthlyReturns((), (), None, None, dropped)
    first, last = complete[0], complete[-1]
    returns: list[MonthlyReturn] = []
    missing: list[MissingReturn] = []
    month = first
    while month <= last:
        current = found.get(month)
        if isinstance(current, MonthEndClose):
            previous = found.get(month.previous()) if month != first else None
            if isinstance(previous, MonthEndClose):
                returns.append(
                    MonthlyReturn(
                        month=month,
                        value=current.close / previous.close - 1.0,
                        start_day=previous.day,
                        end_day=current.day,
                    )
                )
            elif month != first:
                missing.append(MissingReturn(month, MissingReturnReason.NO_PRIOR_MONTH_CLOSE))
        else:
            missing.append(MissingReturn(month, current or MissingReturnReason.NO_CLOSE))
        month = month.next()
    return MonthlyReturns(tuple(returns), tuple(missing), first, last, dropped)


def pair_monthly_returns(first: MonthlyReturns, second: MonthlyReturns) -> PairedReturns:
    """Pair two series' returns by calendar month.

    Each series uses its own last trading day of the month, so the two month-ends may fall on different days.

    Args:
        first: The returns of the first series.
        second: The returns of the second series.

    Returns:
        The months in which both series have a return, and the months in which only one has.
    """
    by_month = {item.month: item.value for item in second.returns}
    pairs = [
        ReturnPair(item.month, item.value, by_month[item.month]) for item in first.returns if item.month in by_month
    ]
    paired = {pair.month for pair in pairs}
    only = {item.month for item in first.returns} | set(by_month)
    return PairedReturns(tuple(pairs), tuple(sorted(only - paired)))
