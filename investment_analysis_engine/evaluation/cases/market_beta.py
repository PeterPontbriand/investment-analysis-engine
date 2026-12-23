"""The reviewed Market beta Golden-Suite cases.

Every case reads the synthetic histories of ``evaluation/fixtures/market_beta.py`` over the 24 months from 2023-01 to
2024-12. The expected values were worked out independently of the strategy's code, from the fixture's return tables
alone, in three ways that agree to at least 13 significant digits: exact rational arithmetic with ``fractions.Fraction``
(the sums ``Sxx``, ``Syy`` and ``Sxy`` of the formulas in ``docs/user/FINANCE_MATH.md``), Python's
``statistics.linear_regression`` and ``statistics.correlation``, and ``numpy.polyfit`` with its covariance matrix for
the standard error. The exact values are given beside each number.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.evaluation.fixtures.market_beta import (
    BETA_AS_OF,
    BETA_BROKEN_CHAIN_FIXTURE_ID,
    BETA_CAD_INSTRUMENT,
    BETA_CONVERTED_FIXTURE_ID,
    BETA_EXACT_FIXTURE_ID,
    BETA_INSTRUMENT,
    BETA_MINIMUM_PERIODS,
    BETA_NOISY_FIXTURE_ID,
    BETA_PERIODS,
    BETA_SHORT_HISTORY_FIXTURE_ID,
    BETA_SHORT_INSTRUMENT,
)
from investment_analysis_engine.evaluation.models import (
    Case,
    DomainOutcomeExpectation,
    Expectation,
    NumericalExpectation,
)
from investment_analysis_engine.strategies.market_beta.tool import MarketBetaToolArguments
from investment_analysis_engine.tool_dispatch.tool_names import ToolName

_TOLERANCE: Final = 1e-9

NOISY_BETA: Final = 20856 / 18575
"""The noisy case's beta: ``Sxy / Sxx = (869/90000) / (743/86400)``."""
NOISY_R_SQUARED: Final = 0.9174026215417005
"""The noisy case's R-squared: ``Sxy² / (Sxx · Syy)`` with ``Syy = 8863/750000``."""
NOISY_STANDARD_ERROR: Final = 0.071828037163641
"""The noisy case's standard error of beta: ``sqrt((Syy - beta · Sxy) / 22 / Sxx)``."""


def _close(path: str, value: float) -> NumericalExpectation:
    return NumericalExpectation(field_path=path, expected_value=value, absolute_tolerance=_TOLERANCE)


def _noisy_statistics() -> tuple[NumericalExpectation, ...]:
    return (
        _close("statistics.beta.value", NOISY_BETA),
        _close("statistics.adjusted_beta.value", 0.67 * NOISY_BETA + 0.33),
        _close("statistics.correlation.value", NOISY_R_SQUARED**0.5),
        _close("statistics.r_squared.value", NOISY_R_SQUARED),
        _close("statistics.standard_error.value", NOISY_STANDARD_ERROR),
    )


MARKET_BETA_EXACT_CASE: Final = Case(
    case_id="BETA-01",
    description=(
        "Proves the least-squares slope on a series built so that beta is exactly known: the instrument's monthly "
        "return is 1.5 times the benchmark's plus 0.2 percent in every month."
    ),
    task="Measure the market beta of the supplied instrument against its default benchmark over 24 months.",
    tool=ToolName.ANALYZE_MARKET_BETA,
    fixture_ids=(BETA_EXACT_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(
            _close("statistics.beta.value", 1.5),
            _close("statistics.adjusted_beta.value", 1.335),
            _close("statistics.correlation.value", 1.0),
            _close("statistics.r_squared.value", 1.0),
            _close("statistics.standard_error.value", 0.0),
            _close("statistics.pair_count", 24.0),
        ),
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),
            DomainOutcomeExpectation(field_path="benchmark", expected_value="SPY"),
            DomainOutcomeExpectation(field_path="benchmark_is_default", expected_value=True),
            DomainOutcomeExpectation(field_path="return_currency", expected_value="USD"),
        ),
    ),
    tags=("exact", "market_beta", "success"),
)

MARKET_BETA_NOISY_CASE: Final = Case(
    case_id="BETA-02",
    description=(
        "Proves beta, adjusted beta, correlation, R-squared and the standard error on a noisy series whose expected "
        "values were computed independently of the strategy."
    ),
    task="Measure the market beta of the supplied noisy instrument against its default benchmark over 24 months.",
    tool=ToolName.ANALYZE_MARKET_BETA,
    fixture_ids=(BETA_NOISY_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(*_noisy_statistics(), _close("statistics.pair_count", 24.0)),
        domain_outcome_expectations=(DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),),
    ),
    tags=("market_beta", "noisy", "success"),
)

MARKET_BETA_CONVERTED_CASE: Final = Case(
    case_id="BETA-03",
    description=(
        "Proves the conversion of each month-end close with the rate of its own day: the instrument's Canadian-dollar "
        "closes are the noisy series times synthetic rates, so in US dollars its beta is the noisy case's."
    ),
    task="Measure the market beta of the supplied Canadian-dollar instrument in US dollars over 24 months.",
    tool=ToolName.ANALYZE_MARKET_BETA,
    fixture_ids=(BETA_CONVERTED_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(*_noisy_statistics(), _close("statistics.pair_count", 24.0)),
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),
            DomainOutcomeExpectation(field_path="return_currency", expected_value="USD"),
            DomainOutcomeExpectation(field_path="benchmark", expected_value="SPY"),
            DomainOutcomeExpectation(field_path="instrument.market_data.currency", expected_value="CAD"),
            DomainOutcomeExpectation(field_path="instrument.converted", expected_value=True),
            DomainOutcomeExpectation(field_path="benchmark_series.converted", expected_value=False),
        ),
    ),
    tags=("converted", "currency", "market_beta"),
)

MARKET_BETA_BROKEN_CHAIN_CASE: Final = Case(
    case_id="BETA-04",
    description=(
        "Proves that a month with no close breaks the chain: the returns into and out of 2023-10 are both missing, "
        "never one return across two months, and the beta uses the other 22 months."
    ),
    task="Measure the market beta of the supplied instrument whose history lacks one month.",
    tool=ToolName.ANALYZE_MARKET_BETA,
    fixture_ids=(BETA_BROKEN_CHAIN_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(
            _close("statistics.beta.value", 46821 / 42080),
            _close("statistics.r_squared.value", 0.925232267141015),
            _close("statistics.standard_error.value", 0.070726420209329),
            _close("statistics.pair_count", 22.0),
        ),
        domain_outcome_expectations=(DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),),
    ),
    tags=("broken_chain", "market_beta", "success"),
)

MARKET_BETA_SHORT_HISTORY_CASE: Final = Case(
    case_id="BETA-05",
    description=(
        "Proves that too few month pairs give no beta: a history that starts in 2024-03 has 9 monthly returns in the "
        "window, fewer than the minimum of 12."
    ),
    task="Measure the market beta of the supplied recently listed instrument.",
    tool=ToolName.ANALYZE_MARKET_BETA,
    fixture_ids=(BETA_SHORT_HISTORY_FIXTURE_ID,),
    expectation=Expectation(
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="input_unavailable"),
            DomainOutcomeExpectation(field_path="reason_code", expected_value="insufficient_history"),
            DomainOutcomeExpectation(field_path="statistics", expected_value=None),
        ),
    ),
    tags=("insufficient_history", "market_beta"),
)

MARKET_BETA_CASES: Final[tuple[Case, ...]] = (
    MARKET_BETA_EXACT_CASE,
    MARKET_BETA_NOISY_CASE,
    MARKET_BETA_CONVERTED_CASE,
    MARKET_BETA_BROKEN_CHAIN_CASE,
    MARKET_BETA_SHORT_HISTORY_CASE,
)


def _arguments(ticker: str, return_currency: str | None = None) -> MarketBetaToolArguments:
    return MarketBetaToolArguments(
        ticker=ticker,
        as_of=BETA_AS_OF,
        periods=BETA_PERIODS,
        minimum_periods=BETA_MINIMUM_PERIODS,
        return_currency=return_currency,
    )


MARKET_BETA_ARGUMENTS: Final[Mapping[str, MarketBetaToolArguments]] = MappingProxyType(
    {
        "BETA-01": _arguments(BETA_INSTRUMENT),
        "BETA-02": _arguments(BETA_INSTRUMENT),
        "BETA-03": _arguments(BETA_CAD_INSTRUMENT, return_currency="USD"),
        "BETA-04": _arguments(BETA_INSTRUMENT),
        "BETA-05": _arguments(BETA_SHORT_INSTRUMENT),
    }
)
"""The reviewed production arguments of each Market beta case, keyed by case id."""

__all__ = [
    "MARKET_BETA_ARGUMENTS",
    "MARKET_BETA_BROKEN_CHAIN_CASE",
    "MARKET_BETA_CASES",
    "MARKET_BETA_CONVERTED_CASE",
    "MARKET_BETA_EXACT_CASE",
    "MARKET_BETA_NOISY_CASE",
    "MARKET_BETA_SHORT_HISTORY_CASE",
]
