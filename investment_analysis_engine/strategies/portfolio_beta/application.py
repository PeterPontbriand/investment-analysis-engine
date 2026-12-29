"""The Portfolio beta strategy's application functions.

They are its settings, the source that reads each holding's month pairs through Market beta, the composition of the
analyzer and the run function. The portfolio strategy never reads prices itself: each holding runs through Market
beta's own analyzer, so the point-in-time, currency and provenance rules are not repeated.
"""

import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress, HoldingRunner
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import build_yfinance_client, production_historical_client
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.strategies.market_beta.analyzer import (
    BENCHMARK_PRICES,
    MarketBetaConfig,
    MarketBetaResult,
)
from investment_analysis_engine.strategies.market_beta.application import compose_market_beta, market_beta_settings
from investment_analysis_engine.strategies.portfolio_beta.analyzer import (
    CollectedReturns,
    DefaultBenchmarks,
    HoldingOutcome,
    PortfolioBetaAnalyzer,
    PortfolioBetaConfig,
    PortfolioBetaResult,
    ReturnsRequest,
)
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategies.portfolio_beta.settings import PortfolioBetaSettings
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import SETTINGS_ALIAS, PortfolioBetaReason

_REASON_OF_CODE = {
    ReasonCode.INSUFFICIENT_HISTORY: PortfolioBetaReason.INSUFFICIENT_HISTORY,
    ReasonCode.INCOMPATIBLE_CURRENCY: PortfolioBetaReason.INCOMPATIBLE_CURRENCY,
    ReasonCode.PROVIDER_NO_DATA: PortfolioBetaReason.PROVIDER_NO_DATA,
    ReasonCode.PROVIDER_ERROR: PortfolioBetaReason.PROVIDER_ERROR,
    ReasonCode.NONPOSITIVE_DENOMINATOR: PortfolioBetaReason.NONPOSITIVE_DENOMINATOR,
}
"""The reason of a holding's Market beta run that the portfolio result names; any other code is an invalid request."""

WORKERS = 2
"""How many holdings run at once, as for a refresh: the providers share one request limiter."""


def portfolio_beta_settings(context: ApplicationContext) -> PortfolioBetaSettings:
    """Return Portfolio beta's validated settings from the context's settings folder, loaded once per folder."""
    return load_component_settings(SETTINGS_ALIAS, PortfolioBetaSettings, context.settings.config_dir)


def outcome_of(ticker: str, result: MarketBetaResult) -> HoldingOutcome:
    """Return what the portfolio calculation takes from one holding's Market beta result.

    A holding is usable when its run has month pairs and no provider failure and either has a beta or failed only
    because the benchmark's returns do not vary, which the portfolio reports for the whole run.
    """
    leg = result.instrument
    data = None if leg is None else leg.market_data
    provider_id = None if data is None else data.provider_id
    price_currency = None if data is None else data.currency
    price_adjustment = None if data is None else data.price_adjustment
    converted = leg is not None and leg.converted
    flat_benchmark = result.reason_code is ReasonCode.NONPOSITIVE_DENOMINATOR
    usable = result.execution_status is CalculationStatus.OK or flat_benchmark
    if result.input_failure is None and result.pairs and usable:
        return HoldingOutcome(
            ticker=ticker,
            pairs=result.pairs,
            provider_id=provider_id,
            price_currency=price_currency,
            price_adjustment=price_adjustment,
            converted=converted,
        )
    assert result.reason_code is not None  # a run that is not ok has a reason
    failure = result.input_failure
    return HoldingOutcome(
        ticker=ticker,
        pairs=(),
        reason=_REASON_OF_CODE.get(result.reason_code, PortfolioBetaReason.INVALID_REQUEST),
        message=result.reason or f"The beta of {ticker} could not be calculated.",
        benchmark_failed=failure is not None and failure.input_name == BENCHMARK_PRICES,
        status=result.execution_status,
        provider_id=provider_id,
        price_currency=price_currency,
        price_adjustment=price_adjustment,
        converted=converted,
    )


@dataclass(frozen=True)
class MarketBetaHoldings:
    """The source of holding returns that runs Market beta for each ticker with the holding runner.

    Attributes:
        context: The application context, whose settings give the providers, the caches and the rate store.
        executed_at: The run's single reading of the current time.
        cancellation: Set to stop admitting holdings, or ``None`` when the run cannot be stopped.
        on_progress: Called once for each finished holding, or ``None``.
    """

    context: ApplicationContext
    executed_at: datetime
    cancellation: threading.Event | None = None
    on_progress: Callable[[HoldingProgress], None] | None = None

    def collect(self, tickers: Sequence[str], request: ReturnsRequest, context: AnalysisContext) -> CollectedReturns:
        """Run Market beta for each ticker, in the portfolio's return currency against its benchmark."""
        config = MarketBetaConfig(
            periods=request.periods,
            minimum_periods=request.minimum_periods,
            benchmark=request.benchmark,
            return_currency=request.return_currency,
        )

        def analyze(ticker: str) -> MarketBetaResult:
            data_client = build_yfinance_client(self.context)
            with production_historical_client(
                self.context, data_client, use_cache=context.use_cache, clock=lambda: self.executed_at
            ) as historical_client:
                analyzer = compose_market_beta(self.context, historical_client, clock=lambda: self.executed_at)
                return analyzer.run_analysis(
                    ticker,
                    AnalysisContext(as_of=context.as_of, executed_at=self.executed_at, use_cache=context.use_cache),
                    config,
                )

        run = HoldingRunner(analyze, workers=WORKERS).run(tickers, self.cancellation, self.on_progress)
        return CollectedReturns(
            outcomes={
                tickers[position]: outcome_of(tickers[position], result) for position, result in run.results.items()
            },
            stopped_early=run.stopped_early,
        )


def compose_portfolio_beta(
    context: ApplicationContext,
    returns: MarketBetaHoldings,
    *,
    clock: Callable[[], datetime],
) -> PortfolioBetaAnalyzer:
    """Compose the Portfolio beta analyzer over the Market beta holding source.

    The default benchmarks are Market beta's settings, because the benchmark is the same for a holding and for the
    portfolio.

    Args:
        context: The application context, whose settings give the defaults and the rate store.
        returns: The source of each holding's month pairs.
        clock: Returns the run's single reading of the current time, never the ``--as-of`` boundary.
    """
    market = market_beta_settings(context)
    return PortfolioBetaAnalyzer(
        returns=returns,
        exchange_rates=ExchangeRates(BankOfCanadaClient(), context.exchange_rates, clock=clock),
        default_benchmarks=DefaultBenchmarks(usd=market.usd_benchmark, cad=market.cad_benchmark),
    )


def run(  # noqa: PLR0913
    context: ApplicationContext,
    portfolio: PortfolioInput,
    selection: PortfolioBetaSelection,
    /,
    *,
    executed_at: datetime,
    cancellation: threading.Event | None = None,
    on_progress: Callable[[HoldingProgress], None] | None = None,
) -> PortfolioBetaResult:
    """Run the Portfolio beta analysis once and return its result.

    Args:
        context: The application context, whose settings give the providers, the caches and the defaults.
        portfolio: The snapshot of the holdings.
        selection: The validated selection.
        executed_at: The run's own execution clock, distinct from the requested boundary.
        cancellation: Set to stop reading holdings; the run then raises ``PortfolioAnalysisStopped``.
        on_progress: Called once for each finished holding.

    Raises:
        PortfolioAnalysisStopped: Cancellation stopped the reading of the holdings.
    """
    returns = MarketBetaHoldings(context, executed_at, cancellation, on_progress)
    analyzer = compose_portfolio_beta(context, returns, clock=lambda: executed_at)
    config: PortfolioBetaConfig = selection.to_portfolio_beta_config()
    return analyzer.run_analysis(portfolio, selection.to_analysis_context(executed_at), config)


__all__ = ["MarketBetaHoldings", "compose_portfolio_beta", "outcome_of", "portfolio_beta_settings", "run"]
