"""The price lookup: the current price, or the price as of a date, of one ticker, with no analysis.

The lookup is a shared capability, not a strategy: it computes nothing and no analyzer calls it. It reuses what the
engine already has. A current price is the provider's current quote, resolved through the financial-fact resolver, so it
reads and writes the same quote cache that analyses use and follows the same quote freshness policy. A price as of a
date is the split-adjusted close of the last session on or before that date, read from the split-adjusted history that
market capitalization uses and stored in the same historical cache. A price that cannot be found is an item with a
reason code, never zero, and one ticker's failure never stops the others.

A current price has no date: the provider gives no market time for it, and the day it was retrieved is not the day it
belongs to. A price as of a date is read only from sessions dated before the UTC day on which the provider gave the
history, because the row of that day can hold the latest trade of a session that has not ended. The currency is the
code the provider writes, in its own case, such as ``GBp`` for pence; no price is converted.

Requests for the same price that arrive together in one process share one provider call, and the process counts its
provider calls, its requests to the provider and its cache hits so that the service status can show them. No price is
written to a log.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_codes import provider_reason_code
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.financial.quote_freshness import (
    QuoteFreshnessEvidence,
    QuoteFreshnessPolicy,
    evaluate_quote_freshness,
)
from investment_analysis_engine.data.financial.resolver import InputResolutionResult
from investment_analysis_engine.data.market_data import (
    NoEligibleObservationsError,
    SplitAdjustedHistory,
    SplitHistoryEndsBeforeRequestError,
    split_adjusted_close_on_or_before,
)

AS_OF_LOOKBACK_DAYS: Final = 14
"""How many days before the requested date the history of an as-of price starts.

A ticker with no session in these days has no price as of the date, so a close from long before the date is never
shown as the price on it. Fourteen days cover every weekend and exchange holiday run.
"""

MAX_PRICE_TICKERS: Final = 50
"""The most tickers one price request may name."""

PRICE_LOOKUP_WORKERS: Final = 4
"""The most lookups of one price request that run at once.

The shared Yahoo Finance request limiter still spaces their requests to the provider, so more lookups at once never
means more requests per second; the pool lets the wait for one answer overlap the wait for another.
"""


class PriceKind(StrEnum):
    """Which price a price request asks for: one kind for each request."""

    CURRENT = "current"
    AS_OF = "as_of"


class PriceReasonCode(StrEnum):
    """Why a price item has no price, or, for ``earlier_session``, why its date is not the requested date."""

    PROVIDER_ERROR = "provider_error"
    PROVIDER_UNREACHABLE = "provider_unreachable"
    PROVIDER_RATE_LIMITED = "provider_rate_limited"
    PROVIDER_UNEXPECTED_RESPONSE = "provider_unexpected_response"
    PROVIDER_NO_DATA = "provider_no_data"
    QUOTE_TIMING_UNUSABLE = "quote_timing_unusable"
    NOT_AVAILABLE_AS_OF = "not_available_as_of"
    EARLIER_SESSION = "earlier_session"


PRICE_REASON_CODE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        PriceReasonCode.PROVIDER_ERROR.value: "status-provider-error",
        PriceReasonCode.PROVIDER_UNREACHABLE.value: "provider-unreachable",
        PriceReasonCode.PROVIDER_RATE_LIMITED.value: "provider-rate-limited",
        PriceReasonCode.PROVIDER_UNEXPECTED_RESPONSE.value: "provider-unexpected-response",
        PriceReasonCode.PROVIDER_NO_DATA.value: "provider-no-data",
        PriceReasonCode.QUOTE_TIMING_UNUSABLE.value: "reason-quote-timing-unusable",
        PriceReasonCode.NOT_AVAILABLE_AS_OF.value: "reason-not-available-as-of",
        PriceReasonCode.EARLIER_SESSION.value: "price-earlier-session",
    }
)
"""The glossary term that explains each price reason code; a code shared with another set keeps that set's term."""


@dataclass(frozen=True)
class PriceItem:
    """One ticker's price, or why it has none.

    Attributes:
        ticker: The ticker, trimmed and upper-cased.
        provider_id: The provider asked for the price.
        price: The price in ``quote_currency``; ``None`` when unavailable.
        quote_currency: The currency of the price, exactly as the provider writes it (``GBp`` is pence, not pounds);
            ``None`` when unknown.
        price_date: For an as-of price, the session the close belongs to. ``None`` for a current price, whose market
            time the provider does not give, and when unavailable.
        observed_at: When the market observed the price, if the provider says; ``None`` otherwise.
        retrieved_at: When the provider gave the response the price comes from, however long ago.
        source: Whether the price came from the cache or from a provider call; ``None`` when no response was used.
        freshness: The quote freshness of a current price; ``None`` for an as-of price or an unavailable one that
            never reached a response.
        reason_code: Why the price is unavailable, or ``earlier_session`` for an as-of price from an earlier session.
        reason: The same in words, for people.
    """

    ticker: str
    provider_id: str
    price: float | None = None
    quote_currency: str | None = None
    price_date: date | None = None
    observed_at: datetime | None = None
    retrieved_at: datetime | None = None
    source: SourceKind | None = None
    freshness: QuoteFreshnessEvidence | None = None
    reason_code: PriceReasonCode | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        """Require a reason for every unavailable item."""
        if self.price is None and (self.reason_code is None or not self.reason):
            raise ValueError("An unavailable price item needs a reason code and a reason.")


@dataclass(frozen=True)
class ListingVenueEvidence:
    """The listing venue the stored instrument profile of a ticker names, with the provider that gave it."""

    provider_id: str
    provider_value: str


@dataclass(frozen=True)
class PricedTicker:
    """One ticker's price item, with the listing venue of its stored instrument profile, if one is stored."""

    item: PriceItem
    listing_venue: ListingVenueEvidence | None


@dataclass(frozen=True)
class PriceLookupResult:
    """The answer to one price request.

    Attributes:
        kind: Whether the items hold current prices or prices as of a date.
        as_of: The requested date of an as-of request; ``None`` for current prices.
        evaluated_at: When the request was answered.
        max_retrieval_age: How old a current price may be and still be reused: the freshness policy, or a shorter
            age the request asked for.
        items: One item for each requested ticker, in the order of the request.
    """

    kind: PriceKind
    as_of: date | None
    evaluated_at: datetime
    max_retrieval_age: timedelta
    items: tuple[PricedTicker, ...]


class CurrentQuoteResolver(Protocol):
    """Resolves the current quote of a ticker, reading and writing the quote cache."""

    def __call__(self, ticker: str, *, cache_reads: bool) -> InputResolutionResult:
        """Return the current quote; ``cache_reads`` false asks the provider even when the cache holds one."""
        ...


class SplitHistorySource(Protocol):
    """Gives the split-adjusted history an as-of price is read from."""

    def __call__(self, ticker: str, start: date, as_of: date, quote_currency: str | None) -> SplitAdjustedHistory:
        """Return the history from ``start``, reused from the cache when it still holds every session to ``as_of``.

        ``quote_currency``, when the caller already knows the listing's currency, is the currency of a history that is
        fetched, and spares the provider a request for it.
        """
        ...


class KnownCurrency(Protocol):
    """Gives the currency of a ticker that the engine already holds, without a request to the provider."""

    def __call__(self, ticker: str) -> str | None:
        """Return the currency from the stored instrument profile or a cached quote; ``None`` when neither holds it."""
        ...


def _no_known_currency(ticker: str) -> str | None:  # noqa: ARG001 - the default knows no currency
    """Know no currency, so that every as-of lookup takes the currency of the history."""
    return None


@dataclass(frozen=True)
class PriceLookupCountsSnapshot:
    """The counts of the price lookups of this process at one moment.

    Attributes:
        provider_calls: The prices that were asked of a provider, including the lookups that failed.
        cache_hits: The prices that were reused from the cache.
        shared_requests: The requests that shared a lookup that was already running.
        provider_requests: The requests that were sent to a provider. An as-of price can need two: the history and
            the currency.
    """

    provider_calls: int
    cache_hits: int
    shared_requests: int
    provider_requests: int


class PriceLookupCounts:
    """The provider calls, requests, cache hits and shared requests of the price lookups in this process."""

    def __init__(self) -> None:
        """Start every count at zero."""
        self._lock = threading.Lock()
        self._provider_calls = 0
        self._cache_hits = 0
        self._shared_requests = 0
        self._provider_requests = 0

    def count(
        self, *, provider_calls: int = 0, cache_hits: int = 0, shared_requests: int = 0, provider_requests: int = 0
    ) -> None:
        """Add to the counts."""
        with self._lock:
            self._provider_calls += provider_calls
            self._cache_hits += cache_hits
            self._shared_requests += shared_requests
            self._provider_requests += provider_requests

    def count_provider_request(self) -> None:
        """Add one request sent to a provider; the price lookup's provider client calls it before each request."""
        self.count(provider_requests=1)

    def snapshot(self) -> PriceLookupCountsSnapshot:
        """Return the counts."""
        with self._lock:
            return PriceLookupCountsSnapshot(
                self._provider_calls, self._cache_hits, self._shared_requests, self._provider_requests
            )


class SharedRequests:
    """Lets requests for the same price that arrive together share one lookup.

    The first request for a key runs the lookup; a request for the same key that arrives while it runs waits for its
    answer. The key is forgotten when the lookup ends, so a later request looks the price up again through the cache.
    """

    def __init__(self) -> None:
        """Start with no lookup running."""
        self._lock = threading.Lock()
        self._running: dict[tuple[object, ...], Future[PriceItem]] = {}

    def run(self, key: tuple[object, ...], lookup: Callable[[], PriceItem]) -> tuple[PriceItem, bool]:
        """Return the item of ``key`` and whether it was shared with a lookup that was already running."""
        with self._lock:
            running = self._running.get(key)
            if running is None:
                future: Future[PriceItem] = Future()
                self._running[key] = future
        if running is not None:
            return running.result(), True
        try:
            item = lookup()
        except BaseException as error:
            future.set_exception(error)
            raise
        else:
            future.set_result(item)
            return item, False
        finally:
            with self._lock:
                del self._running[key]


PRICE_LOOKUP_COUNTS: Final = PriceLookupCounts()
"""The counts of this process, which the service status reports."""

SHARED_PRICE_REQUESTS: Final = SharedRequests()
"""The price lookups running in this process, which requests for the same price share."""


def _provider_code(error: DataFetchError) -> PriceReasonCode:
    """Return the price reason code of a provider failure."""
    return PriceReasonCode(provider_reason_code(error.kind).value)


class PriceLookup:
    """Looks up the current price or the as-of price of tickers through injected sources.

    Args:
        provider_id: The provider that gives the prices.
        current_quote: Resolves a current quote through the quote cache.
        split_history: Gives the split-adjusted history of an as-of price.
        freshness_policy: The quote freshness policy that decides how long a current price is reused.
        clock: The aware clock of the lookup.
        known_currency: Gives the currency the engine already holds for a ticker, so that an as-of lookup does not
            ask the provider for it.
        counts: Where the provider calls and cache hits are counted.
        shared: Where requests for the same price share one lookup.
    """

    def __init__(  # noqa: PLR0913
        self,
        *,
        provider_id: str,
        current_quote: CurrentQuoteResolver,
        split_history: SplitHistorySource,
        freshness_policy: QuoteFreshnessPolicy,
        clock: Callable[[], datetime],
        known_currency: KnownCurrency = _no_known_currency,
        counts: PriceLookupCounts = PRICE_LOOKUP_COUNTS,
        shared: SharedRequests = SHARED_PRICE_REQUESTS,
    ) -> None:
        """Keep the injected sources."""
        self._provider_id = provider_id
        self._current_quote = current_quote
        self._split_history = split_history
        self._policy = freshness_policy
        self._clock = clock
        self._known_currency = known_currency
        self._counts = counts
        self._shared = shared

    def current(self, ticker: str, *, max_age_seconds: float | None) -> PriceItem:
        """Return the current price of ``ticker``.

        A stored quote is reused while the freshness policy allows. ``max_age_seconds`` can only narrow that: a stored
        quote older than it is fetched again.
        """
        key = (PriceKind.CURRENT, self._provider_id, ticker, max_age_seconds)
        return self._shared_lookup(key, lambda: self._current(ticker, max_age_seconds))

    def as_of(self, ticker: str, day: date) -> PriceItem:
        """Return the split-adjusted close of ``ticker`` on the last finished session on or before ``day``.

        A session dated on or after the UTC day on which the provider gave the history is not finished for this rule.
        """
        key = (PriceKind.AS_OF, self._provider_id, ticker, day)
        return self._shared_lookup(key, lambda: self._as_of(ticker, day))

    def _shared_lookup(self, key: tuple[object, ...], lookup: Callable[[], PriceItem]) -> PriceItem:
        item, shared = self._shared.run(key, lookup)
        if shared:
            self._counts.count(shared_requests=1)
        return item

    def _count(self, source: SourceKind | None) -> None:
        if source is SourceKind.CACHE:
            self._counts.count(cache_hits=1)
        else:
            self._counts.count(provider_calls=1)

    def _current(self, ticker: str, max_age_seconds: float | None) -> PriceItem:
        result = self._current_quote(ticker, cache_reads=True)
        held = result.resolved_input
        if (
            held is not None
            and held.source_kind is SourceKind.CACHE
            and max_age_seconds is not None
            and (held.retrieved_at is None or (self._clock() - held.retrieved_at).total_seconds() > max_age_seconds)
        ):
            result = self._current_quote(ticker, cache_reads=False)
            held = result.resolved_input
        if held is None:
            self._counts.count(provider_calls=1)
            return self._unavailable_current(ticker, result)
        self._count(held.source_kind)
        freshness = result.quote_freshness or evaluate_quote_freshness(held, now=self._clock(), policy=self._policy)
        return PriceItem(
            ticker=ticker,
            provider_id=held.provider_id or self._provider_id,
            price=held.value,
            quote_currency=held.currency,
            price_date=None,
            observed_at=freshness.market_observed_at,
            retrieved_at=held.retrieved_at,
            source=held.source_kind,
            freshness=freshness,
        )

    def _unavailable_current(self, ticker: str, result: InputResolutionResult) -> PriceItem:
        reason = result.reason or "The provider gave no current price."
        if result.status is CalculationStatus.PROVIDER_ERROR:
            failure = result.provider_failure
            code = (
                PriceReasonCode.PROVIDER_ERROR
                if failure is None
                else PriceReasonCode(provider_reason_code(failure.kind).value)
            )
        elif result.reason_code is ReasonCode.QUOTE_TIMING_UNUSABLE:
            code = PriceReasonCode.QUOTE_TIMING_UNUSABLE
        else:
            code = PriceReasonCode.PROVIDER_NO_DATA
        return PriceItem(
            ticker=ticker,
            provider_id=self._provider_id,
            freshness=result.quote_freshness,
            reason_code=code,
            reason=reason,
        )

    def _as_of(self, ticker: str, day: date) -> PriceItem:
        start = day - timedelta(days=AS_OF_LOOKBACK_DAYS)
        known = self._known_currency(ticker)
        try:
            history = self._split_history(ticker, start, day, known)
        except DataFetchError as error:
            self._counts.count(provider_calls=1)
            return PriceItem(
                ticker=ticker, provider_id=self._provider_id, reason_code=_provider_code(error), reason=str(error)
            )
        resolution = history.resolution
        source = None if resolution is None else resolution.source_kind
        self._count(source)
        currency = known if known is not None else history.context.currency
        retrieved_at = None if resolution is None else resolution.retrieved_at
        retrieval_day = history.adjustment_date if retrieved_at is None else retrieved_at.astimezone(UTC).date()
        last_finished = retrieval_day - timedelta(days=1)
        try:
            session, close = split_adjusted_close_on_or_before(history, min(day, last_finished))
        except (SplitHistoryEndsBeforeRequestError, NoEligibleObservationsError):
            return PriceItem(
                ticker=ticker,
                provider_id=self._provider_id,
                quote_currency=currency,
                retrieved_at=retrieved_at,
                source=source,
                reason_code=PriceReasonCode.NOT_AVAILABLE_AS_OF,
                reason=f"The provider has no close in the {AS_OF_LOOKBACK_DAYS} days up to {day.isoformat()}.",
            )
        earlier = session < day
        if day <= last_finished:
            reason = (
                f"The provider has no close on {day.isoformat()}, so the price is the close of {session.isoformat()}."
            )
        else:
            reason = (
                f"The session of {day.isoformat()} may not have ended when the provider gave its history, so the price "
                f"is the close of {session.isoformat()}, the last finished session."
            )
        return PriceItem(
            ticker=ticker,
            provider_id=self._provider_id,
            price=close,
            quote_currency=currency,
            price_date=session,
            retrieved_at=retrieved_at,
            source=source,
            reason_code=PriceReasonCode.EARLIER_SESSION if earlier else None,
            reason=reason if earlier else None,
        )


__all__ = [
    "AS_OF_LOOKBACK_DAYS",
    "MAX_PRICE_TICKERS",
    "PRICE_LOOKUP_COUNTS",
    "PRICE_LOOKUP_WORKERS",
    "PRICE_REASON_CODE_TERMS",
    "SHARED_PRICE_REQUESTS",
    "CurrentQuoteResolver",
    "KnownCurrency",
    "ListingVenueEvidence",
    "PriceItem",
    "PriceKind",
    "PriceLookup",
    "PriceLookupCounts",
    "PriceLookupCountsSnapshot",
    "PriceLookupResult",
    "PriceReasonCode",
    "PricedTicker",
    "SharedRequests",
    "SplitHistorySource",
]
