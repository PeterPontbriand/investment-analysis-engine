"""What the Piotroski F-Score says when a run has no result, or a test of a scored run has none.

It holds the strategy's inputs and cases, the case a stored run is, and the case an unavailable test is.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.facts import FINANCIAL_FIELD_LABELS, FinancialField
from investment_analysis_engine.reporting.documents.shared_parts import ExplanationPart
from investment_analysis_engine.reporting.explanations import (
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
    explanation_part,
)
from investment_analysis_engine.reporting.provider_messages import input_label
from investment_analysis_engine.strategies.piotroski.analyzer import PiotroskiResult
from investment_analysis_engine.strategies.piotroski.calculation import PiotroskiTestResult
from investment_analysis_engine.strategies.piotroski.vocabulary import CheckOutcome

ANCHOR_FILING: Final = "anchor_filing"
SCORE: Final = "score"

_ANCHOR_FAILURE_INPUT: Final = "anchor_year_end"
_SHARE_COUNT: Final = "common_shares_outstanding"
_READ_INPUTS: Final = (
    *(
        field.value
        for field in (
            FinancialField.TOTAL_ASSETS,
            FinancialField.CURRENT_ASSETS,
            FinancialField.CURRENT_LIABILITIES,
            FinancialField.SHORT_TERM_BORROWINGS,
            FinancialField.CURRENT_PORTION_OF_LONG_TERM_DEBT,
            FinancialField.NONCURRENT_LONG_TERM_DEBT,
            FinancialField.LEASE_LIABILITIES_AS_DEBT,
            FinancialField.LONG_TERM_DEBT_TOTAL,
            FinancialField.NET_INCOME,
            FinancialField.SALES,
            FinancialField.OPERATING_CASH_FLOW,
            FinancialField.GROSS_PROFIT,
            FinancialField.COST_OF_REVENUE,
            FinancialField.INTEREST_EXPENSE,
        )
    ),
    _SHARE_COUNT,
)
"""The inputs the analyzer reads, by the name an input failure stores."""


TEST_INPUT_PREFIX: Final = "test_"
"""The catalogue key of a test is this prefix and the test's number."""

_TESTS_READ: Final = {
    1: ("net income and total assets", "Test 1, Positive ROA, reads net income and total assets."),
    2: ("operating cash flow and total assets", "Test 2, Positive CFO, reads operating cash flow and total assets."),
    3: (
        "net income and total assets for two years",
        "Test 3, Improving ROA, compares the return on assets of two years, so it reads net income and total assets "
        "for each.",
    ),
    4: (
        "operating cash flow and net income",
        "Test 4, Cash exceeds income, compares operating cash flow with net income.",
    ),
    5: (
        "long-term debt and total assets for two years",
        "Test 5, Falling leverage, compares long-term debt with total assets in two years.",
    ),
    6: (
        "current assets and current liabilities for two years",
        "Test 6, Improving liquidity, compares current assets with current liabilities in two years.",
    ),
    7: ("the share count for two years", "Test 7, No dilution, compares the number of shares in two years."),
    8: (
        "gross profit and sales for two years",
        "Test 8, Improving margin, compares the gross margin of two years, so it reads gross profit and sales for "
        "each.",
    ),
    9: (
        "sales and total assets for two years",
        "Test 9, Improving turnover, compares sales with total assets in two years.",
    ),
}
_TEST_CODES: Final = (
    ReasonCode.MISSING_FACT,
    ReasonCode.AMBIGUOUS_FACT,
    ReasonCode.UNSUPPORTED_MAPPING,
    ReasonCode.NOT_AVAILABLE_AS_OF,
    ReasonCode.INCOMPATIBLE_SCOPE,
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.NONPOSITIVE_DENOMINATOR,
    ReasonCode.INVALID_REQUEST,
)
"""The reason codes an unavailable test carries, which every test declares."""


def input_of_test(number: int) -> str:
    """Return the catalogue key of test ``number``."""
    return f"{TEST_INPUT_PREFIX}{number}"


def _label(name: str) -> str:
    """Return the investor label of an input: its financial-field label, or the shared label of the name."""
    try:
        return FINANCIAL_FIELD_LABELS[FinancialField(name)]
    except (KeyError, ValueError):
        return input_label(name)


def _read_input(name: str) -> InputTexts:
    return InputTexts(
        label=_label(name),
        needs="The F-Score's tests read {input} from two consecutive annual reports.",
        you_can=None,
        source_id="sec_edgar",
    )


EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            ANCHOR_FILING: InputTexts(
                label="latest annual report",
                needs=(
                    "The F-Score's tests compare the company's latest annual report filed by the analysis date with "
                    "the one before, so it first needs that report."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            SCORE: InputTexts(
                label="tests",
                needs=(
                    "The F-Score needs enough of its nine tests to be decided for the score to compare with a full one."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            **{name: _read_input(name) for name in _READ_INPUTS},
            **{
                input_of_test(number): InputTexts(label=label, needs=needs, you_can=None, source_id="sec_edgar")
                for number, (label, needs) in _TESTS_READ.items()
            },
        }
    ),
    general_needs=(
        "The Piotroski F-Score adds up nine pass-or-fail tests that compare two consecutive years of a company's "
        "annual reports."
    ),
    cases=MappingProxyType({}),
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, None),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INSUFFICIENT_TESTS, SCORE),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.MISSING_FACT, ANCHOR_FILING),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.NOT_AVAILABLE_AS_OF, ANCHOR_FILING),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.PROVIDER_NO_DATA, name)
                for name in (ANCHOR_FILING, *_READ_INPUTS)
            ),
            *(
                DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name)
                for name in (ANCHOR_FILING, *_READ_INPUTS)
            ),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, input_of_test(number))
                for number in _TESTS_READ
                for code in _TEST_CODES
            ),
        }
    ),
)


def explanation_case(result: PiotroskiResult) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the status, the reason code, the stored input failure and whether an anchor
    filing was found.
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


def _input_of(result: PiotroskiResult) -> str | None:
    """Return the catalogue key of the input to blame, or ``None`` when no input is."""
    if result.execution_status is CalculationStatus.NOT_APPLICABLE:
        return None
    if result.input_failure is not None:
        name = result.input_failure.input_name
        return ANCHOR_FILING if name == _ANCHOR_FAILURE_INPUT else name
    if result.reason_code is ReasonCode.INSUFFICIENT_TESTS:
        return SCORE
    if result.anchor is None:
        return ANCHOR_FILING
    return None


def case_of_test(result: PiotroskiResult, test: PiotroskiTestResult) -> ExplanationCase | None:
    """Return the case of a test that is unavailable in a scored run, or ``None`` for a test that was decided.

    It reads stored structure only: the test's number and its reason code.
    """
    if test.outcome is not CheckOutcome.UNAVAILABLE:
        return None
    return ExplanationCase(
        status=CalculationStatus.INPUT_UNAVAILABLE,
        reason_code=test.reason_code,
        input=input_of_test(test.number),
        part=None,
        provider_kind=None,
        source_id=None,
        company=company_name(result.instrument_profile, result.ticker),
    )


def explanation_of_test(result: PiotroskiResult, test: PiotroskiTestResult) -> ExplanationPart | None:
    """Return the explanation of an unavailable test, or ``None`` for a test that was decided."""
    return explanation_part(case_of_test(result, test), EXPLANATIONS)
