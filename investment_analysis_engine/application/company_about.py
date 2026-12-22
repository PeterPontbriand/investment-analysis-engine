"""The company-details operations: read the stored details of a ticker, and look them up with Yahoo.

Both operations return the same :class:`StoredCompanyAbout`. The read never contacts a data provider. The lookup
returns the stored details while they are younger than the instrument-profile freshness window and otherwise reads
Yahoo and replaces the stored row whole. The details are not evidence, so no analysis, run, strategy or refresh calls
either operation, and the lookup needs no SEC identity.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import ClassVar

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.providers import build_yfinance_client
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.repositories.company_about import (
    CompanyAboutRecord,
    SQLiteCompanyAboutRepository,
)
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID

StoredCompanyAbout = CompanyAboutRecord
"""The stored company details of a ticker, with when they were checked and which provider gave them."""


class CompanyAboutNotFoundError(ValueError):
    """No company details are stored for the ticker."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.COMPANY_ABOUT_NOT_FOUND


def _ticker(value: str) -> str:
    """Return ``value`` as a ticker, trimmed and upper-cased.

    Raises:
        InvalidParameterError: If ``value`` is blank.
    """
    try:
        return normalize_ticker(value)
    except ValueError:
        raise InvalidParameterError("ticker must not be empty.", parameters=("ticker",)) from None


def get_company_about(context: ApplicationContext, ticker: str) -> StoredCompanyAbout:
    """Return the stored company details of the ticker, however old they are; no provider is contacted.

    Details stored under another schema version count as absent.

    Args:
        context: What the operation needs from its caller.
        ticker: The ticker as the caller has it; it is trimmed and upper-cased.

    Raises:
        InvalidParameterError: If ``ticker`` is blank.
        CompanyAboutNotFoundError: If no details are stored for the ticker.
        DatabaseError: If the database is missing, busy or not at the expected revision.
    """
    normalized = _ticker(ticker)
    with open_database(context) as database:
        stored = SQLiteCompanyAboutRepository(database).get(normalized)
    if stored is None:
        raise CompanyAboutNotFoundError(f"No company details are stored for {normalized}.")
    return stored


def lookup_company_about(
    context: ApplicationContext, ticker: str, *, clock: Callable[[], datetime] = utc_now
) -> StoredCompanyAbout:
    """Return the company details of the ticker, looking them up when the stored ones are not fresh.

    Stored details are returned while they are younger than ``instrument_profile_ttl_seconds``, or always when that
    setting is ``None``. Otherwise Yahoo is read, and its details replace the stored row whole. A stale stored record
    is never returned in place of a failure, and a failed lookup leaves the stored record untouched.

    Args:
        context: What the operation needs from its caller.
        ticker: The ticker as the caller has it; it is trimmed and upper-cased.
        clock: The time source for the freshness check and for the time the details were checked.

    Raises:
        InvalidParameterError: If ``ticker`` is blank.
        DataFetchError: If Yahoo cannot give any of the details; ``no_data`` when it has none, else the kind the client
            classified.
        DatabaseError: If the database is missing, busy or not at the expected revision.
    """
    normalized = _ticker(ticker)
    seconds = context.settings.instrument_profile_ttl_seconds
    with open_database(context) as database:
        repository = SQLiteCompanyAboutRepository(database)
        stored = repository.get(normalized)
        if stored is not None and (seconds is None or clock() - stored.refreshed_at < timedelta(seconds=seconds)):
            return stored
        reading = build_yfinance_client(context, clock=clock).read_company_about(normalized)
        return repository.put(
            normalized, provider_id=YFINANCE_PROVIDER_ID, about=reading.about, refreshed_at=reading.resolved_at
        )


__all__ = [
    "CompanyAboutNotFoundError",
    "StoredCompanyAbout",
    "get_company_about",
    "lookup_company_about",
]
