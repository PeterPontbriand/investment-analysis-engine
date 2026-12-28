"""The Market beta strategy's fixture composition for the evaluation tier."""

from datetime import UTC
from typing import Final

from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.evaluation.fixture_context import FixtureContext, FixtureRequirement, selected_variant
from investment_analysis_engine.evaluation.fixtures.market_beta import (
    BETA_FIXTURE_IDS,
    BETA_MINIMUM_PERIODS,
    BETA_PERIODS,
    GOLDEN_BETA_SETTINGS,
    FixtureBetaMarketData,
    FixtureRateSource,
    fixture_frames,
)
from investment_analysis_engine.strategies.market_beta.analyzer import DefaultBenchmarks, MarketBetaAnalyzer
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.market_beta.tool import MarketBetaToolDependencies

FIXTURE_IDS: Final = BETA_FIXTURE_IDS
_LABEL: Final = "Market beta price"

REQUIREMENT: Final = FixtureRequirement(FIXTURE_IDS, _LABEL, etf_profile_exempt=False)
"""Market beta needs a selected price fixture; an ETF profile does not stand in for price history."""

SAMPLE_SELECTION: Final = MarketBetaSelection(periods=BETA_PERIODS, minimum_periods=BETA_MINIMUM_PERIODS)
"""A valid persisted selection with the months the reviewed Market beta cases use."""


def compose(context: FixtureContext) -> MarketBetaToolDependencies:
    """Build the strategy's dependencies from the selected synthetic price fixture and the synthetic rates.

    The rates are read through an in-memory store whose clock is the case's clock, so the run reads only rates that the
    boundary allows.
    """
    fixture_id = selected_variant(context.fixture_ids, FIXTURE_IDS, label=_LABEL)
    settings = GOLDEN_BETA_SETTINGS
    return MarketBetaToolDependencies(
        analyzer=MarketBetaAnalyzer(
            market_data_provider=FixtureBetaMarketData(fixture_frames(fixture_id)),
            exchange_rates=ExchangeRates(FixtureRateSource(), clock=lambda: context.clock_at.astimezone(UTC)),
            default_benchmarks=DefaultBenchmarks(usd=settings.usd_benchmark, cad=settings.cad_benchmark),
        ),
        settings=settings,
    )


__all__ = ["FIXTURE_IDS", "REQUIREMENT", "SAMPLE_SELECTION", "compose"]
