"""The production resolver composition the two Graham strategies share, for the application tier.

Both Graham strategies resolve company facts through the SEC-backed production provider, one quote-freshness policy
and one source of exchange rates for converting a quote, so their resolvers are built by the same function. Each
strategy's own ``application`` module calls it with its resolver class, so this module imports no strategy.
"""

from collections.abc import Callable
from datetime import datetime, timedelta

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import build_sec_production_provider
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.financial.cache import InMemoryResolvedInputCache, ResolvedInputCacheProtocol
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessPolicy
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.market_data import DatedSplitAdjustedHistoryProvider


def build_graham_resolver[ResolverT: InputResolver](
    context: ApplicationContext,
    *,
    resolver_type: type[ResolverT],
    clock: Callable[[], datetime],
    split_history: DatedSplitAdjustedHistoryProvider | None = None,
    cache: ResolvedInputCacheProtocol | None = None,
) -> ResolverT:
    """Build only the production provider capabilities needed by this invocation.

    ``clock`` must resolve to the run's own ``executed_at`` — the sole source for the resolver's quote-freshness
    evaluation. It is never fed a point-in-time boundary. ``split_history`` gives the stock splits since a filing, which
    a price comparison needs.
    """
    return resolver_type(
        build_sec_production_provider(context),
        cache=cache if cache is not None else InMemoryResolvedInputCache(clock=clock),
        clock=clock,
        quote_freshness_policy=QuoteFreshnessPolicy(timedelta(seconds=context.settings.quote_cache_ttl_seconds)),
        exchange_rates=ExchangeRates(BankOfCanadaClient(), context.exchange_rates, clock=clock),
        split_history=split_history,
    )
