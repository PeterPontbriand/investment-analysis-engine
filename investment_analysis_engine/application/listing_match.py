"""The listing match operation: whether two tickers are listings of one instrument.

The operation asks OpenFIGI once, about both tickers, through the shared OpenFIGI request limiter. It opens no database,
stores nothing and needs no SEC identity.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Final

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import openfigi_request_limiter
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.listing_match import ListingIdentitySource, ListingMatchResult, match_listings
from investment_analysis_engine.data.openfigi.client import OpenFigiClient

MAX_SLOT_WAIT_SECONDS: Final = 5.0
"""The longest a request waits for its turn before the answer is that the source is busy."""


def look_up_listing_match(
    context: ApplicationContext,
    first: str,
    second: str,
    *,
    clock: Callable[[], datetime] = utc_now,
    source: ListingIdentitySource | None = None,
) -> ListingMatchResult:
    """Return whether two tickers are listings of one instrument.

    Args:
        context: What the operation needs from its caller.
        first: One ticker, trimmed and upper-cased here.
        second: The other ticker.
        clock: The time source of the answer.
        source: The identifier service; ``None`` for OpenFIGI.

    Raises:
        InvalidParameterError: If a ticker is blank or both are the same ticker.
    """
    try:
        one, other = normalize_ticker(first), normalize_ticker(second)
    except ValueError:
        raise InvalidParameterError("A ticker must not be empty.", parameters=("first", "second")) from None
    if one == other:
        raise InvalidParameterError("Name two different tickers.", parameters=("first", "second"))
    limiter = openfigi_request_limiter(context)
    return match_listings(
        one,
        other,
        source=OpenFigiClient() if source is None else source,
        acquire=lambda: limiter.try_wait_for_slot(MAX_SLOT_WAIT_SECONDS),
        clock=clock,
    )


__all__ = ["MAX_SLOT_WAIT_SECONDS", "look_up_listing_match"]
