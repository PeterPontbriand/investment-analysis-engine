"""What Market beta says when a run has no result: its inputs, its cases and the case a stored run is."""

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID
from investment_analysis_engine.reporting.explanations import (
    CaseTexts,
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.strategies.market_beta.analyzer import (
    BENCHMARK_PRICES,
    INSTRUMENT_PRICES,
    MarketBetaResult,
)

RETURN_CURRENCY: Final = "return_currency"
"""The catalogue key of the currency the returns are measured in."""

MONTH_PAIRS: Final = "month_pairs"
"""The catalogue key of the months in which both series have a return."""

_PRICE_INPUTS: Final = (INSTRUMENT_PRICES, BENCHMARK_PRICES)

EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            INSTRUMENT_PRICES: InputTexts(
                label="price history",
                needs=(
                    "Market beta compares the monthly returns of the investment with those of a benchmark, so it needs "
                    "the investment's daily price history over the months of the window."
                ),
                you_can=None,
                source_id=YFINANCE_PROVIDER_ID,
            ),
            BENCHMARK_PRICES: InputTexts(
                label="benchmark price history",
                needs=(
                    "Market beta compares the monthly returns of the investment with those of a benchmark, so it needs "
                    "the benchmark's daily price history over the months of the window."
                ),
                you_can="Check the benchmark ticker, or leave the benchmark empty to use the default.",
                source_id=YFINANCE_PROVIDER_ID,
            ),
            RETURN_CURRENCY: InputTexts(
                label="return currency",
                needs=(
                    "Market beta measures the returns of the investment and of the benchmark in one currency, so it "
                    "needs both price histories in that currency, or a Bank of Canada exchange rate to convert them."
                ),
                you_can=None,
                source_id=None,
            ),
            MONTH_PAIRS: InputTexts(
                label="monthly returns",
                needs=(
                    "Market beta is the slope of the investment's monthly returns against the benchmark's, so it needs "
                    "enough months in which both have a return."
                ),
                you_can=None,
                source_id=None,
            ),
        }
    ),
    general_needs=(
        "Market beta measures how strongly an investment's monthly returns have moved with those of a market benchmark."
    ),
    cases=MappingProxyType(
        {
            (RETURN_CURRENCY, None, ReasonCode.INCOMPATIBLE_CURRENCY): CaseTexts(
                found=(
                    "The returns of {company} could not all be measured in one currency: a price history is in a "
                    "currency that is not converted, no exchange rate could be read, or no benchmark is set for the "
                    "currency."
                ),
                why_no_number=(
                    "Returns in two currencies would mix the investment's movement with the exchange rate's."
                ),
                you_can=(
                    "Choose US or Canadian dollars as the return currency, choose a benchmark quoted in the same "
                    "currency as the investment, or run the analysis again later if the exchange rate could not be "
                    "read."
                ),
            ),
            (MONTH_PAIRS, None, ReasonCode.INSUFFICIENT_HISTORY): CaseTexts(
                found=("Too few months in the window have a monthly return for both {company} and the benchmark."),
                why_no_number="A beta from a few months would mostly measure chance.",
                you_can=(
                    "Choose a smaller minimum number of months, a longer window, or a later analysis date; a recent "
                    "listing gains a month of history each month."
                ),
            ),
            (MONTH_PAIRS, None, ReasonCode.NONPOSITIVE_DENOMINATOR): CaseTexts(
                found="The benchmark's monthly returns did not vary over the window.",
                why_no_number="A slope cannot be measured against a series that does not move.",
                you_can="Choose another benchmark.",
            ),
            (MONTH_PAIRS, None, ReasonCode.INVALID_REQUEST): CaseTexts(
                found="The monthly returns are too large for the calculation to give a finite number.",
                why_no_number="A value outside the range of numbers would not be a usable beta.",
                you_can="Check the price history for errors.",
            ),
        }
    ),
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INCOMPATIBLE_CURRENCY, RETURN_CURRENCY),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INSUFFICIENT_HISTORY, MONTH_PAIRS),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.NONPOSITIVE_DENOMINATOR, MONTH_PAIRS),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INVALID_REQUEST, MONTH_PAIRS),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.PROVIDER_NO_DATA, name)
                for name in _PRICE_INPUTS
            ),
            *(
                DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name)
                for name in _PRICE_INPUTS
            ),
        }
    ),
)
"""The catalogue: the two price histories, the return currency and the month pairs, and every case a run can give."""


def explanation_case(result: MarketBetaResult) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the status, the reason code and the stored input failure.
    """
    status = result.execution_status
    if status in (CalculationStatus.OK, CalculationStatus.INVALID_INPUT):
        return None
    failure = result.provider_failure
    return ExplanationCase(
        status=status,
        reason_code=result.reason_code,
        input=_input_of(result),
        part=None,
        provider_kind=failure.kind if failure is not None else None,
        source_id=failure.provider_id if failure is not None else None,
        company=company_name(result.instrument_profile, result.ticker),
    )


def _input_of(result: MarketBetaResult) -> str:
    """Return the catalogue key of the input to blame."""
    if result.input_failure is not None:
        return result.input_failure.input_name
    if result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY:
        return RETURN_CURRENCY
    return MONTH_PAIRS
