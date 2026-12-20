"""The price lookup operation: the current prices, or the prices as of a date, of a list of tickers, with no analysis.

The operation composes the shared price lookup (:mod:`investment_analysis_engine.data.price_lookup`) over the
workspace's caches: the quote cache that analyses read and write, and the historical cache that holds the split-adjusted
history. It stores no record of its own and saves no run. It needs no SEC identity, because only the price provider is
asked.
"""

from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.providers import production_financial_cache, production_historical_client
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessPolicy
from investment_analysis_engine.data.financial.resolver import InputResolutionResult, InputResolver
from investment_analysis_engine.data.instrument_profile_cache import read_stored_profile
from investment_analysis_engine.data.market_data import SplitAdjustedHistory
from investment_analysis_engine.data.price_lookup import (
    MAX_PRICE_TICKERS,
    ListingVenueEvidence,
    PricedTicker,
    PriceKind,
    PriceLookup,
    PriceLookupResult,
)
from investment_analysis_engine.data.repositories.instrument_profiles import SQLiteInstrumentProfileRepository
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID, YFinanceClient
from investment_analysis_engine.data.yfinance.financial_facts import YFinanceFinancialFactsAdapter

PRICE_PROVIDER_ID = YFINANCE_PROVIDER_ID
"""The provider the price lookup asks: the engine's one price source."""


def _tickers(values: Sequence[str]) -> tuple[str, ...]:
    """Return the requested tickers, trimmed and upper-cased, in the order given.

    Raises:
        InvalidParameterError: If no ticker is given, more than ``MAX_PRICE_TICKERS`` are, one is blank or one is
            given twice.
    """
    if not values:
        raise InvalidParameterError("Name at least one ticker.", parameters=("tickers",))
    if len(values) > MAX_PRICE_TICKERS:
        raise InvalidParameterError(
            f"Name at most {MAX_PRICE_TICKERS} tickers in one request; {len(values)} were given.",
            parameters=("tickers",),
        )
    try:
        tickers = tuple(normalize_ticker(value) for value in values)
    except ValueError:
        raise InvalidParameterError("A ticker must not be empty.", parameters=("tickers",)) from None
    repeated = sorted({ticker for ticker in tickers if tickers.count(ticker) > 1})
    if repeated:
        raise InvalidParameterError(
            f"Name each ticker once; {', '.join(repeated)} is given more than once.", parameters=("tickers",)
        )
    return tickers


def _check_request(as_of: date | None, max_age_seconds: float | None, today: date) -> None:
    """Refuse a date in the future, and a maximum age for an as-of request.

    Raises:
        InvalidParameterError: If a parameter breaks a rule.
    """
    if as_of is not None and as_of > today:
        raise InvalidParameterError(
            f"as_of must not be later than today ({today.isoformat()} in UTC).", parameters=("as_of",)
        )
    if max_age_seconds is not None and as_of is not None:
        raise InvalidParameterError(
            "max_age_seconds applies to current prices only; leave it out when as_of is given.",
            parameters=("max_age_seconds",),
        )
    if max_age_seconds is not None and max_age_seconds < 0:
        raise InvalidParameterError("max_age_seconds must not be negative.", parameters=("max_age_seconds",))


def _venue(repository: SQLiteInstrumentProfileRepository, ticker: str) -> ListingVenueEvidence | None:
    """Return the listing venue of the ticker's stored instrument profile, or ``None``; no provider is asked."""
    stored = read_stored_profile(repository, ticker)
    identity = None if stored is None else stored.profile.identity
    if identity is None or identity.listing_venue is None:
        return None
    return ListingVenueEvidence(identity.provider_id, identity.listing_venue)


@contextmanager
def _price_lookup(
    context: ApplicationContext, policy: QuoteFreshnessPolicy, clock: Callable[[], datetime]
) -> Iterator[PriceLookup]:
    """Compose the price lookup over the workspace's quote cache and historical cache."""
    client = YFinanceClient(clock=clock)
    with (
        production_financial_cache(context, use_cache=True, clock=clock) as cache,
        production_historical_client(context, client, use_cache=True, clock=clock) as history,
    ):
        resolver = InputResolver(
            YFinanceFinancialFactsAdapter(client=client, clock=clock),
            cache=cache,
            clock=clock,
            quote_freshness_policy=policy,
        )

        def current_quote(ticker: str, *, cache_reads: bool) -> InputResolutionResult:
            request = FinancialFactRequest(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=ticker,
                field_name=FinancialField.CURRENT_PRICE,
                provider_id=PRICE_PROVIDER_ID,
            )
            if cache_reads:
                return resolver.resolve(request, use_cache=True)
            with InputResolver.cache_reads_suspended():
                return resolver.resolve(request, use_cache=True)

        def split_history(ticker: str, start: date, as_of: date) -> SplitAdjustedHistory:
            return history.fetch_split_adjusted_history(
                ticker, start.isoformat(), use_cache=True, as_of=as_of, reuse_finished_days=True
            )

        yield PriceLookup(
            provider_id=PRICE_PROVIDER_ID,
            current_quote=current_quote,
            split_history=split_history,
            freshness_policy=policy,
            clock=clock,
        )


def look_up_prices(
    context: ApplicationContext,
    tickers: Sequence[str],
    *,
    as_of: date | None = None,
    max_age_seconds: float | None = None,
    clock: Callable[[], datetime] = utc_now,
) -> PriceLookupResult:
    """Return the current price of each ticker, or with ``as_of`` the price as of that date.

    A current price is the provider's current quote, reused from the quote cache while the quote freshness policy
    (``quote_cache_ttl_seconds``) allows, or while it is younger than ``max_age_seconds`` when that is shorter. A price
    as of a date is the split-adjusted close of the last session on or before the date. A ticker whose price cannot be
    found has an item with a reason code; it never fails the request.

    Args:
        context: What the operation needs from its caller.
        tickers: The tickers as the caller has them; each is trimmed and upper-cased.
        as_of: The date of an as-of request; ``None`` for current prices.
        max_age_seconds: For current prices, the oldest a reused price may be, in seconds; ``None`` for the policy's
            own limit.
        clock: The time source of the lookup.

    Raises:
        InvalidParameterError: If a ticker or a parameter breaks a rule.
        DatabaseError: If the database is missing, busy or not at the expected revision.
    """
    normalized = _tickers(tickers)
    evaluated_at = clock()
    _check_request(as_of, max_age_seconds, evaluated_at.astimezone(UTC).date())
    policy = QuoteFreshnessPolicy(timedelta(seconds=context.settings.quote_cache_ttl_seconds))
    with open_database(context) as database:
        profiles = SQLiteInstrumentProfileRepository(database)
        venues = {ticker: _venue(profiles, ticker) for ticker in normalized}
    with _price_lookup(context, policy, clock) as lookup:
        items = tuple(
            lookup.current(ticker, max_age_seconds=max_age_seconds) if as_of is None else lookup.as_of(ticker, as_of)
            for ticker in normalized
        )
    limit = policy.max_retrieval_age
    if max_age_seconds is not None:
        limit = min(limit, timedelta(seconds=max_age_seconds))
    return PriceLookupResult(
        kind=PriceKind.CURRENT if as_of is None else PriceKind.AS_OF,
        as_of=as_of,
        evaluated_at=evaluated_at,
        max_retrieval_age=limit,
        items=tuple(PricedTicker(item, venues[ticker]) for ticker, item in zip(normalized, items, strict=True)),
    )


__all__ = ["PRICE_PROVIDER_ID", "look_up_prices"]
