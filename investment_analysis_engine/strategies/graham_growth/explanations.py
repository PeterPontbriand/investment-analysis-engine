"""What the Graham Growth says when a run has no result: its inputs, its cases and the case a stored run is."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.reporting.explanations import (
    CaseTexts,
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.strategies.graham_growth.calculation import GrowthValueInputAssembly

ANCHOR_FILING: Final = "anchor_filing"
EPS: Final = "eps"
CURRENT_AAA_YIELD: Final = "current_aaa_yield"

_ANCHOR_FAILURE_INPUT: Final = "anchor_year_end"
_NO_INPUT_CODES: Final = frozenset({ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, ReasonCode.OVERRIDE_ONLY})
_FILING_INPUT_CODES: Final = (
    ReasonCode.MISSING_FACT,
    ReasonCode.PROVIDER_NO_DATA,
    ReasonCode.NOT_AVAILABLE_AS_OF,
    ReasonCode.INSUFFICIENT_HISTORY,
    ReasonCode.AMBIGUOUS_FACT,
    ReasonCode.EARLIER_BASIS,
    ReasonCode.INCOMPATIBLE_PERIOD,
    ReasonCode.INCOMPATIBLE_UNITS,
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.INCOMPATIBLE_SCOPE,
)
_INPUT_YOU_CAN: Final = "If you know the figure, enter {what} as an override and run the analysis again."

EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            ANCHOR_FILING: InputTexts(
                label="latest annual report",
                needs=(
                    "The formula reads earnings from the company's latest annual report filed by the analysis date, "
                    "so it first needs that report."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            EPS: InputTexts(
                label="earnings per share",
                needs=(
                    "Graham's growth formula starts from earnings per share, on the basis set in the strategy's "
                    "settings."
                ),
                you_can=_INPUT_YOU_CAN.format(what="earnings per share"),
                source_id="sec_edgar",
            ),
            CURRENT_AAA_YIELD: InputTexts(
                label="current AAA corporate bond yield",
                needs=(
                    "The formula scales the value by the ratio of a baseline AAA corporate bond yield to the current "
                    "one, so it needs the current yield."
                ),
                you_can="Enter the current AAA corporate bond yield and run the analysis again.",
                source_id=None,
            ),
        }
    ),
    general_needs=(
        "Graham's growth formula values an operating company from its earnings per share, an expected growth rate and "
        "the current AAA corporate bond yield."
    ),
    cases=MappingProxyType(
        {
            (CURRENT_AAA_YIELD, None, ReasonCode.MISSING_FACT): CaseTexts(
                found="No current AAA corporate bond yield was entered for this run.",
                why_no_number=(
                    "No data source for the yield is connected yet, and the formula is never run with an assumed yield."
                ),
                you_can=None,
            ),
        }
    ),
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, None),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.OVERRIDE_ONLY, None),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, name)
                for code in _FILING_INPUT_CODES
                for name in (ANCHOR_FILING, EPS)
            ),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.MISSING_FACT, CURRENT_AAA_YIELD),
            *(
                DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name)
                for name in (ANCHOR_FILING, EPS)
            ),
        }
    ),
)


def explanation_case(
    *,
    ticker: str,
    status: CalculationStatus,
    reason_code: ReasonCode | None,
    assembly: GrowthValueInputAssembly,
    profile: InstrumentProfile | None,
) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the status and reason code the document serves, the stored data-source failure,
    the stored inputs and the resolver's trace events by input name.
    """
    if status in (CalculationStatus.OK, CalculationStatus.INVALID_INPUT):
        return None
    failure = assembly.provider_failure
    if status is CalculationStatus.PROVIDER_ERROR and reason_code is None:
        reason_code = ReasonCode.PROVIDER_ERROR
    input_name = _input_of(reason_code, assembly)
    return ExplanationCase(
        status=status,
        reason_code=reason_code,
        input=input_name,
        part=None,
        provider_kind=failure.kind if failure is not None else None,
        source_id=failure.provider_id if failure is not None else None,
        company=company_name(profile, ticker),
    )


def _input_of(reason_code: ReasonCode | None, assembly: GrowthValueInputAssembly) -> str | None:
    """Return the catalogue key of the input to blame, or ``None`` when no input is."""
    if reason_code in _NO_INPUT_CODES:
        return None
    failure = assembly.provider_failure
    if failure is not None and failure.input is not None:
        if failure.input == _ANCHOR_FAILURE_INPUT:
            return ANCHOR_FILING
        if failure.input in (EPS, CURRENT_AAA_YIELD):
            return failure.input
    if assembly.eps is None:
        has_eps_event = any(event.field_name == EPS for event in assembly.resolution_trace.events)
        return EPS if has_eps_event else ANCHOR_FILING
    if assembly.current_aaa_yield is None:
        return CURRENT_AAA_YIELD
    return None
