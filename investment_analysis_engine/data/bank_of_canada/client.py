"""Read the Bank of Canada's daily exchange rates through its Valet service.

One request asks for a range of dates of one series. Only the series name and the dates are sent, with a generic client
name: nothing about the user. A day without a rate (a weekend or a holiday) is simply absent from the answer.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Final

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.bank_of_canada.certificates import TRUSTED_CHAIN_PEM
from investment_analysis_engine.data.exchange_rate import BANK_OF_CANADA_PROVIDER_ID
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.http_json import JsonFetcher, fetch_json_trusting

_OBSERVATIONS_URL: Final = (
    "https://www.bankofcanada.ca/valet/observations/{series}/json?start_date={start}&end_date={end}"
)
_DEFAULT_FETCHER: Final = fetch_json_trusting(TRUSTED_CHAIN_PEM)
_HEADERS: Final = {"User-Agent": "investment-analysis-engine", "Accept": "application/json"}


def _unexpected(message: str) -> FinancialProviderError:
    """Return the failure for an answer that does not have the documented shape."""
    return FinancialProviderError(
        f"The Bank of Canada's answer was not in the expected form: {message}.",
        kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
        provider_id=BANK_OF_CANADA_PROVIDER_ID,
    )


def _observation(series: str, entry: object) -> tuple[date, float]:
    """Return the date and rate of one observation, or raise when it is not in the documented shape."""
    if not isinstance(entry, Mapping):
        raise _unexpected("an observation was not an object")
    day, cell = entry.get("d"), entry.get(series)
    if not isinstance(day, str) or not isinstance(cell, Mapping) or not isinstance(cell.get("v"), str):
        raise _unexpected("an observation has no date or no value")
    try:
        value = float(cell["v"])
        parsed = date.fromisoformat(day)
    except ValueError as exc:
        raise _unexpected("an observation has a date or value that cannot be read") from exc
    if not math.isfinite(value) or value <= 0:
        raise _unexpected("an observation has a rate that is not positive")
    return parsed, value


class BankOfCanadaClient:
    """Read daily exchange rates from the Bank of Canada, without a key."""

    def __init__(self, *, fetcher: JsonFetcher = _DEFAULT_FETCHER) -> None:
        """Take the transport; the default makes real requests."""
        self._fetch = fetcher

    def fetch(self, series: str, start: date, end: date) -> Sequence[tuple[date, float]]:
        """Return the (date, rate) pairs of ``series`` from ``start`` to ``end``, oldest first.

        Raises:
            FinancialProviderError: If the Bank of Canada cannot be reached, refuses the request, or answers in
                another shape, or an observation falls outside the dates asked.
        """
        url = _OBSERVATIONS_URL.format(series=series, start=start.isoformat(), end=end.isoformat())
        answer = self._fetch(
            url,
            headers=_HEADERS,
            not_found=ProviderFailureKind.UNEXPECTED_RESPONSE,
            provider_id=BANK_OF_CANADA_PROVIDER_ID,
        )
        if not isinstance(answer, Mapping) or not isinstance(answer.get("observations"), list):
            raise _unexpected("it holds no list of observations")
        rates = sorted(_observation(series, entry) for entry in answer["observations"])
        if any(day < start or day > end for day, _ in rates):
            raise _unexpected("an observation lies outside the dates asked")
        return rates


__all__ = ["BankOfCanadaClient"]
