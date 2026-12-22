"""The Altman Z-Score strategy's application functions: its run function.

The application tier pairs these with the Altman core bundle; nothing here registers itself. The run function composes
the dependencies of one run, runs it through :func:`execute_altman`, and returns it with the means to present it as a
document and as text, so a caller never needs Altman's presentation.

The SEC adapter is built once. It serves the analyzer's resolver through the production provider, is the analyzer's
as-filed SIC source, and supplies the share counts and the cover listing of the classic Z's market capitalization. The
market capitalization converts a price in Canadian or US dollars into the other with the Bank of Canada's rates, kept
in the run's rate store.
"""

from datetime import datetime, timedelta

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import (
    build_sec_edgar_adapter,
    build_yfinance_client,
    build_yfinance_quotes,
    production_financial_cache,
    production_historical_client,
)
from investment_analysis_engine.application.strategy_run import StrategyRun
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.financial.production import ProductionFinancialFactsProvider
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessPolicy
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.instrument_profile import profile_identity_resolution
from investment_analysis_engine.data.instrument_profile_cache import InstrumentProfileResolver
from investment_analysis_engine.reporting.replay_inputs import TextPresentationMode
from investment_analysis_engine.strategies.altman.analyzer import AltmanAnalyzer, MarketCapDependencies
from investment_analysis_engine.strategies.altman.envelope import AltmanDocument
from investment_analysis_engine.strategies.altman.presenter import build_altman_document, render_altman
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.altman.workspace import execute_altman, from_altman_capture


def run(
    context: ApplicationContext,
    ticker: str,
    selection: AltmanSelection,
    /,
    *,
    executed_at: datetime,
    profile_cache: InstrumentProfileResolver | None,
) -> StrategyRun:
    """Run the Altman Z-Score once with a freshly composed, run-scoped analyzer and return it with its presentation.

    Args:
        context: The application context, whose settings give the providers and the caches.
        ticker: The target ticker.
        selection: The validated selection: the boundary and the cache choice.
        executed_at: The run's own execution clock.
        profile_cache: The durable profile cache, or ``None`` to compose the profile live.

    Returns:
        The normalized capture with the document and the text of the run.
    """
    with (
        production_financial_cache(context, use_cache=selection.use_cache, clock=lambda: executed_at) as cache,
        production_historical_client(
            context, build_yfinance_client(context), use_cache=selection.use_cache, clock=lambda: executed_at
        ) as historical_client,
    ):
        adapter = build_sec_edgar_adapter(context)
        provider = ProductionFinancialFactsProvider(sec_edgar=adapter, yfinance=build_yfinance_quotes(context))
        analyzer = AltmanAnalyzer(
            InputResolver(provider, clock=lambda: executed_at),
            adapter,
            MarketCapDependencies(
                resolver=InputResolver(
                    provider,
                    cache=cache,
                    clock=lambda: executed_at,
                    quote_freshness_policy=QuoteFreshnessPolicy(
                        timedelta(seconds=context.settings.quote_cache_ttl_seconds)
                    ),
                    exchange_rates=ExchangeRates(
                        BankOfCanadaClient(), context.exchange_rates, clock=lambda: executed_at
                    ),
                ),
                split_history=historical_client,
                listing=provider,
            ),
        )
        capture = execute_altman(
            analyzer, ticker, selection, executed_at=executed_at, provider=provider, profile_cache=profile_cache
        )
    result = capture.result
    profile = capture.profile
    identity_resolution = profile_identity_resolution(profile)

    def document(element: tuple[ProviderCheckItem, ...] | None) -> AltmanDocument:
        return build_altman_document(result, identity_resolution, profile, element)

    def render_text(element: tuple[ProviderCheckItem, ...] | None, mode: TextPresentationMode) -> str:
        return render_altman(result, mode, identity_resolution, profile, element)

    return StrategyRun(execution=from_altman_capture(capture), document=document, render_text=render_text)


__all__ = ["run"]
