"""The Portfolio beta source over Market beta: what a holding's Market beta run gives the portfolio calculation.

The prices and rates are the synthetic fixtures of the Market beta tests.
"""

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.evaluation.fixtures.market_beta import (
    BETA_AS_OF,
    BETA_BENCHMARK,
    BETA_EXACT_FIXTURE_ID,
    BETA_INSTRUMENT,
    BETA_SHORT_HISTORY_FIXTURE_ID,
    BETA_SHORT_INSTRUMENT,
    FixtureBetaMarketData,
    FixtureRateSource,
    fixture_frames,
)
from investment_analysis_engine.strategies.market_beta.analyzer import (
    DefaultBenchmarks,
    MarketBetaAnalyzer,
    MarketBetaConfig,
    MarketBetaResult,
)
from investment_analysis_engine.strategies.portfolio_beta.application import outcome_of
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import PortfolioBetaReason

CONFIG = MarketBetaConfig(periods=24, minimum_periods=12, benchmark=BETA_BENCHMARK, return_currency="USD")


def _market_beta(ticker: str, fixture_id: str, *, without: tuple[str, ...] = ()) -> MarketBetaResult:
    frames = {name: frame for name, frame in fixture_frames(fixture_id).items() if name not in without}
    analyzer = MarketBetaAnalyzer(
        market_data_provider=FixtureBetaMarketData(frames),
        exchange_rates=ExchangeRates(FixtureRateSource(), clock=lambda: BETA_AS_OF),
        default_benchmarks=DefaultBenchmarks(usd=BETA_BENCHMARK, cad="XIC.TO"),
    )
    context = AnalysisContext(as_of=BETA_AS_OF, executed_at=BETA_AS_OF, use_cache=True)
    return analyzer.run_analysis(ticker, context, CONFIG)


def test_a_holding_with_a_beta_gives_its_pairs_and_the_provider_evidence() -> None:
    result = _market_beta(BETA_INSTRUMENT, BETA_EXACT_FIXTURE_ID)
    outcome = outcome_of(BETA_INSTRUMENT, result)
    assert outcome.reason is None
    assert outcome.pairs == result.pairs
    assert len(outcome.pairs) == 24
    assert outcome.market_data is not None
    assert outcome.market_data.provider_id == "fixture_market"
    assert outcome.market_data.currency == "USD"
    assert outcome.market_data.price_adjustment == "adjusted"
    assert outcome.converted is False


def test_a_holding_with_too_short_a_history_gives_its_reason() -> None:
    result = _market_beta(BETA_SHORT_INSTRUMENT, BETA_SHORT_HISTORY_FIXTURE_ID)
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    outcome = outcome_of(BETA_SHORT_INSTRUMENT, result)
    assert outcome.pairs == ()
    assert outcome.reason is PortfolioBetaReason.INSUFFICIENT_HISTORY
    assert outcome.status is CalculationStatus.INPUT_UNAVAILABLE
    assert outcome.benchmark_failed is False
    assert outcome.message == result.reason


def test_a_benchmark_that_cannot_be_read_is_marked_as_the_benchmark_failing() -> None:
    result = _market_beta(BETA_INSTRUMENT, BETA_EXACT_FIXTURE_ID, without=(BETA_BENCHMARK,))
    outcome = outcome_of(BETA_INSTRUMENT, result)
    assert outcome.benchmark_failed is True
    assert outcome.reason is PortfolioBetaReason.PROVIDER_NO_DATA
    assert outcome.status is CalculationStatus.INPUT_UNAVAILABLE


def test_a_holding_whose_prices_cannot_be_read_is_not_the_benchmark_failing() -> None:
    result = _market_beta(BETA_INSTRUMENT, BETA_EXACT_FIXTURE_ID, without=(BETA_INSTRUMENT,))
    outcome = outcome_of(BETA_INSTRUMENT, result)
    assert outcome.benchmark_failed is False
    assert outcome.reason is PortfolioBetaReason.PROVIDER_NO_DATA
