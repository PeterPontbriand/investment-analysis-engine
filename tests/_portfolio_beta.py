"""Synthetic portfolios for the Portfolio beta tests: month pairs, a rate source and a run of the analyzer.

Every return and rate here is a synthetic number made by this file.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.shared.beta_regression import BetaReturnPair
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.market_data import MarketDataContext
from investment_analysis_engine.strategies.portfolio_beta.analyzer import (
    CollectedReturns,
    DefaultBenchmarks,
    HoldingOutcome,
    PortfolioBetaAnalyzer,
    PortfolioBetaConfig,
    PortfolioBetaResult,
    ReturnsRequest,
    window_months,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import PortfolioBetaReason

AS_OF = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)
CONFIG = PortfolioBetaConfig(periods=24, minimum_periods=12)
FIRST, LAST = window_months(AS_OF, CONFIG.periods)
MONTHS = [FIRST]
while MONTHS[-1] < LAST:
    MONTHS.append(MONTHS[-1].next())
BENCHMARK_RETURNS = [0.02 * ((index * 7) % 11 - 5) / 5 for index in range(len(MONTHS))]
NOISE = [0.004 * ((index * 5) % 7 - 3) for index in range(len(MONTHS))]
RATE = 1.25


class FakeSource:
    """Returns the prepared outcome of each ticker and records what it was asked."""

    def __init__(self, outcomes: Mapping[str, HoldingOutcome], *, stopped: bool = False) -> None:
        self.outcomes = outcomes
        self.stopped = stopped
        self.asked: list[tuple[tuple[str, ...], ReturnsRequest]] = []

    def collect(self, tickers: Sequence[str], request: ReturnsRequest, context: AnalysisContext) -> CollectedReturns:
        del context
        self.asked.append((tuple(tickers), request))
        return CollectedReturns({ticker: self.outcomes[ticker] for ticker in tickers}, self.stopped)


class FakeRateSource:
    """Gives the same rate for every day, or fails when told to."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available

    def fetch(self, series: str, start: date, end: date) -> list[tuple[date, float]]:
        del series
        if not self.available:
            return []
        return [(start + timedelta(days=offset), RATE) for offset in range((end - start).days + 1)]


def fake_rates(*, available: bool = True) -> ExchangeRates:
    return ExchangeRates(FakeRateSource(available=available), clock=lambda: AS_OF)


def outcome(
    ticker: str, beta: float, *, months: Sequence[CalendarMonth] | None = None, noise: float = 1.0
) -> HoldingOutcome:
    chosen = list(MONTHS if months is None else months)
    pairs = tuple(
        BetaReturnPair(
            month,
            beta * BENCHMARK_RETURNS[MONTHS.index(month)] + noise * NOISE[MONTHS.index(month)],
            BENCHMARK_RETURNS[MONTHS.index(month)],
        )
        for month in chosen
    )
    return HoldingOutcome(
        ticker=ticker,
        pairs=pairs,
        market_data=MarketDataContext(provider_id="fixture", currency="USD", price_adjustment="adjusted"),
    )


def failed(
    ticker: str, reason: PortfolioBetaReason, status: CalculationStatus, *, benchmark: bool = False
) -> HoldingOutcome:
    return HoldingOutcome(
        ticker=ticker, pairs=(), reason=reason, message=f"{ticker} failed.", status=status, benchmark_failed=benchmark
    )


def portfolio_of(
    lines: list[dict[str, object]], cash: list[dict[str, str]] | None = None, currency: str = "USD"
) -> PortfolioInput:
    return PortfolioInput.model_validate({"return_currency": currency, "lines": lines, "cash": cash or []})


def line(reference: str, ticker: str | None, value: str, currency: str = "USD", **extra: object) -> dict[str, object]:
    return {"reference": reference, "ticker": ticker, "value": value, "currency": currency, **extra}


def run_portfolio(
    portfolio: PortfolioInput,
    outcomes: Mapping[str, HoldingOutcome],
    *,
    config: PortfolioBetaConfig = CONFIG,
    rates: ExchangeRates | None = None,
    source: FakeSource | None = None,
) -> PortfolioBetaResult:
    analyzer = PortfolioBetaAnalyzer(
        returns=source or FakeSource(outcomes),
        exchange_rates=rates if rates is not None else fake_rates(),
        default_benchmarks=DefaultBenchmarks(usd="SPY", cad="XIC.TO"),
    )
    context = AnalysisContext(as_of=AS_OF, executed_at=AS_OF, use_cache=True)
    return analyzer.run_analysis(portfolio, context, config)
