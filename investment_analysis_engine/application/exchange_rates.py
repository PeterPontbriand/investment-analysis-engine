"""The exchange-rate operation: the newest published rate, or the published rates of a range of days, of the one series.

The operation composes the shared rate reader (:class:`~investment_analysis_engine.data.exchange_rate.ExchangeRates`)
over the workspace's stored rates and read spans. It reads from the Bank of Canada only the days no stored span covers,
keeps what it reads, saves no run and needs no SEC identity.
"""

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Final

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import (
    LOOKBACK,
    MAX_RATE_AGE,
    PUBLICATION_DELAY,
    USD_CAD_SERIES,
    ExchangeRates,
    RateFailure,
    RateSource,
)
from investment_analysis_engine.data.exchange_rate_lookup import ExchangeRateLookup
from investment_analysis_engine.data.repositories.exchange_rates import SQLiteExchangeRateRepository

MAX_RANGE_DAYS: Final = 3653
"""The most days a range may span, start to end inclusive: ten years and the leap days between."""


def _check_range(start: date | None, end: date | None, today: date) -> None:
    """Refuse a half-given range, a reversed range, a range that is too long and an end in the future.

    Raises:
        InvalidParameterError: If a parameter breaks a rule.
    """
    if (start is None) != (end is None):
        raise InvalidParameterError("Give both start and end, or neither.", parameters=("start", "end"))
    if start is None or end is None:
        return
    if end > today:
        raise InvalidParameterError(
            f"end must not be later than today ({today.isoformat()} in UTC).", parameters=("end",)
        )
    if start > end:
        raise InvalidParameterError("start must not be later than end.", parameters=("start", "end"))
    if (end - start).days + 1 > MAX_RANGE_DAYS:
        raise InvalidParameterError(
            f"A range may span at most {MAX_RANGE_DAYS} days; {(end - start).days + 1} were asked.",
            parameters=("start", "end"),
        )


def look_up_exchange_rates(
    context: ApplicationContext,
    *,
    start: date | None = None,
    end: date | None = None,
    clock: Callable[[], datetime] = utc_now,
    source: RateSource | None = None,
) -> ExchangeRateLookup:
    """Return the newest published rate of the series, or with ``start`` and ``end`` every rate of that range.

    The newest rate is the newest dated before today in UTC, looked for in the last ``LOOKBACK`` days. Its failure is
    ``RateFailure.STALE`` when it is dated more than ``MAX_RATE_AGE`` before today and ``RateFailure.UNAVAILABLE`` when
    none is found. For a range, a day with no published rate is absent, and a range before the series began is not an
    error. If the Bank of Canada cannot be read for some days, the answer holds the stored rates and its failure is
    ``RateFailure.UNAVAILABLE``.

    Args:
        context: What the operation needs from its caller.
        start: The first day of a range, or ``None`` for the newest rate.
        end: The last day of a range, no later than today in UTC, or ``None`` for the newest rate.
        clock: The time source of the lookup.
        source: Where rates are read from; ``None`` for the Bank of Canada.

    Raises:
        InvalidParameterError: If a parameter breaks a rule.
        DatabaseError: If the database is missing, busy or not at the expected revision.
    """
    evaluated_at = clock()
    today = evaluated_at.astimezone(UTC).date()
    _check_range(start, end, today)
    with open_database(context) as database:
        reader = ExchangeRates(
            BankOfCanadaClient() if source is None else source, SQLiteExchangeRateRepository(database), clock=clock
        )
        if start is not None and end is not None:
            found = reader.rates_between(USD_CAD_SERIES, start, end)
            return ExchangeRateLookup(USD_CAD_SERIES, evaluated_at, start, end, found.rates, found.failure)
        found = reader.rates_between(USD_CAD_SERIES, today - LOOKBACK, today - PUBLICATION_DELAY)
    newest = found.rates[-1:]
    failure = found.failure
    if failure is None:
        if not newest:
            failure = RateFailure.UNAVAILABLE
        elif newest[0].rate_date < today - MAX_RATE_AGE:
            failure = RateFailure.STALE
    return ExchangeRateLookup(USD_CAD_SERIES, evaluated_at, None, None, newest, failure)


__all__ = ["MAX_RANGE_DAYS", "look_up_exchange_rates"]
