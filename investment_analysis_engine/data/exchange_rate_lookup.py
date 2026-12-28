"""The answer of an exchange-rate lookup: the rates found and why they may be incomplete.

The application operation builds it and the exchange-rate document is built from it, so it lives below both.
"""

from dataclasses import dataclass
from datetime import date, datetime

from investment_analysis_engine.data.exchange_rate import ExchangeRate, RateFailure


@dataclass(frozen=True)
class ExchangeRateLookup:
    """The answer of the exchange-rate operation.

    ``range_start`` and ``range_end`` are ``None`` for the newest rate. ``failure`` is ``None`` when the rates are as
    complete as the source allows.
    """

    series: str
    evaluated_at: datetime
    range_start: date | None
    range_end: date | None
    rates: tuple[ExchangeRate, ...]
    failure: RateFailure | None


__all__ = ["ExchangeRateLookup"]
