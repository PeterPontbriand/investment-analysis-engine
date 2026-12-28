"""The exchange-rate operation, with a fake source of synthetic rates.

Every rate here is made up for a weekday; none is a value the Bank of Canada published.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.exchange_rates import MAX_RANGE_DAYS, look_up_exchange_rates
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.exchange_rate import RateFailure
from investment_analysis_engine.data.financial.facts import FinancialProviderError

NOW = datetime(2026, 12, 23, 15, 0, tzinfo=UTC)  # a Wednesday
TODAY = NOW.date()


def synthetic_rate(day: date) -> float:
    """Return a made-up rate for ``day``: 1.30 plus a hundredth for each day of the month."""
    return round(1.30 + day.day / 100, 4)


class Source:
    """A rate source with a synthetic rate for each weekday not later than ``last_published``."""

    def __init__(self, *, last_published: date = TODAY, fail: bool = False) -> None:
        """Publish up to ``last_published``, or fail every request."""
        self.last_published = last_published
        self.fail = fail
        self.requests: list[tuple[str, date, date]] = []

    def fetch(self, series: str, start: date, end: date) -> Sequence[tuple[date, float]]:
        self.requests.append((series, start, end))
        if self.fail:
            raise FinancialProviderError(
                "unreachable", kind=ProviderFailureKind.UNREACHABLE, provider_id="bank_of_canada"
            )
        days = (start + timedelta(days=offset) for offset in range((end - start).days + 1))
        return [(day, synthetic_rate(day)) for day in days if day.weekday() < 5 and day <= self.last_published]  # noqa: PLR2004


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    return ApplicationContext(settings=isolated_cli_settings)


def test_the_newest_rate_is_the_newest_dated_before_today(context: ApplicationContext) -> None:
    result = look_up_exchange_rates(context, clock=lambda: NOW, source=Source())

    assert [rate.rate_date for rate in result.rates] == [date(2026, 12, 22)]
    assert result.rates[0].value == synthetic_rate(date(2026, 12, 22))
    assert (result.range_start, result.range_end, result.failure) == (None, None, None)


def test_a_range_lists_the_published_days_oldest_first_and_skips_weekends(context: ApplicationContext) -> None:
    result = look_up_exchange_rates(
        context, start=date(2026, 12, 11), end=date(2026, 12, 15), clock=lambda: NOW, source=Source()
    )

    assert [rate.rate_date for rate in result.rates] == [date(2026, 12, 11), date(2026, 12, 14), date(2026, 12, 15)]
    assert result.failure is None


def test_a_second_request_for_the_same_range_reads_nothing(context: ApplicationContext) -> None:
    source = Source()
    for _ in range(2):
        look_up_exchange_rates(
            context, start=date(2026, 12, 7), end=date(2026, 12, 11), clock=lambda: NOW, source=source
        )

    assert source.requests == [("FXUSDCAD", date(2026, 12, 7), date(2026, 12, 11))]


def test_a_failed_read_keeps_the_stored_rates_and_says_unavailable(context: ApplicationContext) -> None:
    look_up_exchange_rates(context, start=date(2026, 12, 7), end=date(2026, 12, 8), clock=lambda: NOW, source=Source())

    result = look_up_exchange_rates(
        context, start=date(2026, 12, 7), end=date(2026, 12, 11), clock=lambda: NOW, source=Source(fail=True)
    )

    assert [rate.rate_date for rate in result.rates] == [date(2026, 12, 7), date(2026, 12, 8)]
    assert result.failure is RateFailure.UNAVAILABLE


def test_a_range_before_the_series_began_starts_at_the_first_published_rate(context: ApplicationContext) -> None:
    result = look_up_exchange_rates(
        context, start=date(2016, 12, 28), end=date(2017, 1, 4), clock=lambda: NOW, source=Source()
    )

    assert [rate.rate_date for rate in result.rates][0] == date(2016, 12, 28)
    assert result.failure is None


def test_no_rate_at_all_is_unavailable(context: ApplicationContext) -> None:
    result = look_up_exchange_rates(context, clock=lambda: NOW, source=Source(fail=True))

    assert result.rates == ()
    assert result.failure is RateFailure.UNAVAILABLE


def test_a_newest_rate_more_than_seven_days_old_is_stale(context: ApplicationContext) -> None:
    result = look_up_exchange_rates(context, clock=lambda: NOW, source=Source(last_published=date(2026, 12, 11)))

    assert [rate.rate_date for rate in result.rates] == [date(2026, 12, 11)]
    assert result.failure is RateFailure.STALE


@pytest.mark.parametrize(
    ("start", "end", "parameters"),
    [
        (date(2026, 12, 1), None, ("start", "end")),
        (None, date(2026, 12, 1), ("start", "end")),
        (date(2026, 12, 8), date(2026, 12, 7), ("start", "end")),
        (date(2026, 12, 1), TODAY + timedelta(days=1), ("end",)),
        (date(2016, 1, 1), date(2026, 12, 1), ("start", "end")),
    ],
)
def test_a_parameter_that_breaks_a_rule_is_refused_before_any_read(
    context: ApplicationContext, start: date | None, end: date | None, parameters: tuple[str, ...]
) -> None:
    source = Source()
    with pytest.raises(InvalidParameterError) as raised:
        look_up_exchange_rates(context, start=start, end=end, clock=lambda: NOW, source=source)

    assert tuple(raised.value.parameters) == parameters
    assert source.requests == []


def test_a_range_of_the_longest_length_is_allowed(context: ApplicationContext) -> None:
    end = date(2026, 12, 1)
    start = end - timedelta(days=MAX_RANGE_DAYS - 1)

    result = look_up_exchange_rates(context, start=start, end=end, clock=lambda: NOW, source=Source())

    assert result.failure is None
    assert result.rates[0].rate_date >= start
