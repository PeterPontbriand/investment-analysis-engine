"""The Market beta strategy's application functions.

They are its settings, the composition of the analyzer and the run function. The run function returns the run with the
means to present it as a document and as text, so no caller needs the strategy's presentation. A refresh job is a run
too.
"""

from collections.abc import Callable
from datetime import datetime

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.failures import stored_configuration
from investment_analysis_engine.application.providers import build_yfinance_client, production_historical_client
from investment_analysis_engine.application.strategy_run import StrategyRun
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.instrument_profile import profile_identity_resolution
from investment_analysis_engine.data.instrument_profile_cache import InstrumentProfileResolver
from investment_analysis_engine.data.market_data import MarketDataProvider
from investment_analysis_engine.reporting.replay_inputs import TextPresentationMode
from investment_analysis_engine.strategies.market_beta.analyzer import DefaultBenchmarks, MarketBetaAnalyzer
from investment_analysis_engine.strategies.market_beta.envelope import MarketBetaDocument
from investment_analysis_engine.strategies.market_beta.presenter import build_market_beta_document, render_market_beta
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings
from investment_analysis_engine.strategies.market_beta.vocabulary import SETTINGS_ALIAS
from investment_analysis_engine.strategies.market_beta.workspace import execute_market_beta, from_market_beta_capture


def market_beta_settings(context: ApplicationContext) -> MarketBetaSettings:
    """Return Market beta's validated settings from the context's settings folder, loaded once per folder."""
    return load_component_settings(SETTINGS_ALIAS, MarketBetaSettings, context.settings.config_dir)


def compose_market_beta(
    context: ApplicationContext, historical_client: MarketDataProvider, *, clock: Callable[[], datetime]
) -> MarketBetaAnalyzer:
    """Compose the Market beta analyzer over the run's borrowed historical client.

    The Bank of Canada rates are read through the workspace's rate store, as a converted quote's are, so a rate is read
    once. The default benchmarks come from the strategy's settings.

    Args:
        context: The application context, whose settings give the defaults and the rate store.
        historical_client: The cached daily price history client of the run.
        clock: Returns the run's single reading of the current time, never the ``--as-of`` boundary.
    """
    settings = market_beta_settings(context)
    return MarketBetaAnalyzer(
        market_data_provider=historical_client,
        exchange_rates=ExchangeRates(BankOfCanadaClient(), context.exchange_rates, clock=clock),
        default_benchmarks=DefaultBenchmarks(usd=settings.usd_benchmark, cad=settings.cad_benchmark),
    )


def run(
    context: ApplicationContext,
    ticker: str,
    selection: MarketBetaSelection,
    /,
    *,
    executed_at: datetime,
    profile_cache: InstrumentProfileResolver | None,
) -> StrategyRun:
    """Run the Market beta analysis once and return it with its presentation.

    Args:
        context: The application context, whose settings give the providers, the caches and the defaults.
        ticker: The target ticker.
        selection: The validated selection.
        executed_at: The run's own execution clock, distinct from the requested boundary.
        profile_cache: The durable profile cache, or ``None`` to compose the profile live.

    Returns:
        The normalized capture with the document and the text of the run.
    """
    config = stored_configuration(selection.to_market_beta_config)
    data_client = build_yfinance_client(context)
    with production_historical_client(
        context, data_client, use_cache=selection.use_cache, clock=lambda: executed_at
    ) as historical_client:
        analyzer = compose_market_beta(context, historical_client, clock=lambda: executed_at)
        capture = execute_market_beta(
            analyzer,
            ticker,
            selection,
            config=config,
            executed_at=executed_at,
            provider=data_client,
            profile_cache=profile_cache,
        )
    result = capture.result
    profile = capture.profile
    identity_resolution = profile_identity_resolution(profile)

    def document(element: tuple[ProviderCheckItem, ...] | None) -> MarketBetaDocument:
        return build_market_beta_document(result, identity_resolution, profile, element)

    def render_text(element: tuple[ProviderCheckItem, ...] | None, mode: TextPresentationMode) -> str:
        return render_market_beta(result, mode, identity_resolution, profile, element)

    execution = from_market_beta_capture(capture)
    return StrategyRun(execution=execution, document=document, render_text=render_text)


__all__ = ["compose_market_beta", "market_beta_settings", "run"]
