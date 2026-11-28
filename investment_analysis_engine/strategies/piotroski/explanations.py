"""What the Piotroski F-Score says when a run has no number: its inputs, its cases and the case a stored run is."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.facts import FINANCIAL_FIELD_LABELS, FinancialField
from investment_analysis_engine.reporting.explanations import (
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.reporting.provider_messages import input_label
from investment_analysis_engine.strategies.piotroski.analyzer import PiotroskiResult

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
        }
    ),
)


def explanation_case(result: PiotroskiResult) -> ExplanationCase | None:
    """Return the case of a run that has no number, or ``None`` for ``ok`` and ``invalid_input``.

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
