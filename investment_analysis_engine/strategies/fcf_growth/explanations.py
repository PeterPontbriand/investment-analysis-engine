"""What FCF Growth says when a run has no result: its inputs, its cases and the case a stored run is."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.resolution_trace import ResolutionOutcome
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.reporting.explanations import (
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.strategies.fcf_growth.models import FCFEarningsGrowthResult

OPERATING_CASH_FLOW: Final = "operating_cash_flow"
CAPITAL_EXPENDITURES: Final = "capital_expenditures"
EPS: Final = "eps"
WEIGHTED_AVERAGE_DILUTED_SHARES: Final = "weighted_average_diluted_shares"
ANNUAL_HISTORY: Final = "annual_history"

_FIELDS: Final = (OPERATING_CASH_FLOW, CAPITAL_EXPENDITURES, EPS, WEIGHTED_AVERAGE_DILUTED_SHARES)
_FAILED_OUTCOMES: Final = frozenset(
    {ResolutionOutcome.UNAVAILABLE, ResolutionOutcome.REJECTED, ResolutionOutcome.INVALID}
)
_FIELD_CODES: Final = (
    ReasonCode.MISSING_FACT,
    ReasonCode.PROVIDER_NO_DATA,
    ReasonCode.NOT_AVAILABLE_AS_OF,
    ReasonCode.AMBIGUOUS_FACT,
    ReasonCode.EARLIER_BASIS,
    ReasonCode.INCOMPATIBLE_PERIOD,
    ReasonCode.INCOMPATIBLE_UNITS,
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.INCOMPATIBLE_SCOPE,
)
_HISTORY_CODES: Final = (
    ReasonCode.INSUFFICIENT_HISTORY,
    ReasonCode.NON_CONTIGUOUS_HISTORY,
    ReasonCode.EARLIER_BASIS,
    ReasonCode.INCOMPATIBLE_SCOPE,
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.AMBIGUOUS_FACT,
)

_SPAN_SUFFIX: Final = "for each year of the span."

EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            OPERATING_CASH_FLOW: InputTexts(
                label="operating cash flow",
                needs=(
                    "Free cash flow is operating cash flow less capital expenditures, so the analysis needs operating "
                    f"cash flow {_SPAN_SUFFIX}"
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            CAPITAL_EXPENDITURES: InputTexts(
                label="capital expenditures",
                needs=(
                    "Free cash flow is operating cash flow less capital expenditures, so the analysis needs capital "
                    f"expenditures {_SPAN_SUFFIX}"
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            EPS: InputTexts(
                label="diluted earnings per share",
                needs=(
                    "The analysis compares free cash flow growth with earnings growth, so it needs diluted earnings "
                    f"per share {_SPAN_SUFFIX}"
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            WEIGHTED_AVERAGE_DILUTED_SHARES: InputTexts(
                label="diluted share count",
                needs=f"Free cash flow per share needs the weighted average diluted share count {_SPAN_SUFFIX}",
                you_can=None,
                source_id="sec_edgar",
            ),
            ANNUAL_HISTORY: InputTexts(
                label="annual history",
                needs=(
                    "The analysis needs consecutive fiscal years in which free cash flow and earnings line up, as many "
                    "as the span in its settings."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
        }
    ),
    general_needs="FCF Growth measures how a company's free cash flow and earnings grew over recent fiscal years.",
    cases=MappingProxyType({}),
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, None),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, name)
                for code in _FIELD_CODES
                for name in _FIELDS
            ),
            *(DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, ANNUAL_HISTORY) for code in _HISTORY_CODES),
            *(DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name) for name in _FIELDS),
        }
    ),
)


def explanation_case(result: FCFEarningsGrowthResult, profile: InstrumentProfile | None) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the execution status, the classification reason code, the stored data-source
    failure and the resolver's trace events by input name.
    """
    status = result.execution_status
    if status in (CalculationStatus.OK, CalculationStatus.INVALID_INPUT):
        return None
    reason_code = result.classification_reason_code
    if status is CalculationStatus.PROVIDER_ERROR and reason_code is None:
        reason_code = ReasonCode.PROVIDER_ERROR
    failure = result.provider_failure
    return ExplanationCase(
        status=status,
        reason_code=reason_code,
        input=None if reason_code is ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE else _input_of(result),
        part=None,
        provider_kind=failure.kind if failure is not None else None,
        source_id=failure.provider_id if failure is not None else None,
        company=company_name(profile, result.ticker),
    )


def _input_of(result: FCFEarningsGrowthResult) -> str:
    """Return the catalogue key of the input to blame."""
    failure = result.provider_failure
    if failure is not None and failure.input in _FIELDS:
        assert failure.input is not None
        return failure.input
    for event in reversed(result.diagnostics.events):
        if event.outcome in _FAILED_OUTCOMES and event.field_name in _FIELDS:
            return event.field_name
    return ANNUAL_HISTORY
