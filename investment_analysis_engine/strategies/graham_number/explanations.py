"""What the Graham Number says when a run has no result: its inputs, its cases and the case a stored run is."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.resolution_trace import ResolutionOutcome
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.reporting.explanations import (
    CaseTexts,
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputAssembly

ANCHOR_FILING: Final = "anchor_filing"
EPS: Final = "eps"
BVPS: Final = "bvps"

_ANCHOR_FAILURE_INPUT: Final = "anchor_year_end"
_BVPS_PARTS: Final = frozenset(
    {
        "stockholders_equity",
        "common_shares_outstanding",
        "preferred_shares_outstanding",
        "preferred_equity",
        "preference_capital",
        "ordinary_shares_outstanding",
        "intangible_assets",
    }
)
_PREFERRED_SHARES: Final = "preferred_shares_outstanding"
_PREFERRED_EQUITY: Final = "preferred_equity"
_INTANGIBLES: Final = "intangible_assets"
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
                    "The Graham Number reads earnings and book value from the company's latest annual report filed by "
                    "the analysis date, so it first needs that report."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            EPS: InputTexts(
                label="earnings per share",
                needs=(
                    "The Graham Number needs earnings per share: the average of diluted earnings per share over the "
                    "last three fiscal years."
                ),
                you_can=_INPUT_YOU_CAN.format(what="earnings per share"),
                source_id="sec_edgar",
            ),
            BVPS: InputTexts(
                label="book value per share",
                needs=(
                    "The Graham Number needs book value per share: stockholders' equity, less any preferred stock, "
                    "goodwill and other intangible assets, divided by the common share count."
                ),
                you_can=_INPUT_YOU_CAN.format(what="book value per share"),
                source_id="sec_edgar",
            ),
        }
    ),
    general_needs="The Graham Number values an operating company from its earnings per share and book value per share.",
    cases=MappingProxyType(
        {
            (BVPS, _PREFERRED_SHARES, ReasonCode.MISSING_FACT): CaseTexts(
                found="SEC EDGAR gave no preferred share count for {company} that this analysis can use.",
                why_no_number=(
                    "A company with no preferred stock often does not report the count at all, but a missing count "
                    "can also hide preferred stock that should be subtracted. Assuming zero could overstate book "
                    "value, so the Graham Number is not calculated."
                ),
                you_can=None,
            ),
            (BVPS, _PREFERRED_EQUITY, ReasonCode.INCOMPATIBLE_SCOPE): CaseTexts(
                found=(
                    "{company} has preferred shares, and this application could not establish their amount from the "
                    "annual report."
                ),
                why_no_number=(
                    "Book value per common share is what is left after the preferred shares are subtracted. A wrong "
                    "amount would give a wrong value, so the Graham Number is not calculated."
                ),
                you_can=None,
            ),
            (BVPS, _INTANGIBLES, ReasonCode.INCOMPATIBLE_SCOPE): CaseTexts(
                found=(
                    "The annual report of {company} gives amounts for goodwill or other intangible assets that this "
                    "application cannot use."
                ),
                why_no_number=(
                    "The Graham Number subtracts goodwill and other intangible assets from book value. A wrong amount "
                    "would give a wrong value, so the Graham Number is not calculated."
                ),
                you_can=None,
            ),
            (BVPS, None, ReasonCode.UNSUPPORTED_MAPPING): CaseTexts(
                found=(
                    "{company} reports under IFRS, and this application can read its book value per share only when "
                    "the annual report states the company's ordinary share capital and share count and its equity "
                    "adds up exactly. {company}'s does not."
                ),
                why_no_number=(
                    "A wrong line would give a wrong value, so the application calculates nothing rather than guess "
                    "whether preference shares are part of equity."
                ),
                you_can=None,
            ),
            (None, None, ReasonCode.NONPOSITIVE_INPUT): CaseTexts(
                found=None,
                why_no_number=(
                    "The Graham Number is the square root of 22.5 times earnings per share times book value per "
                    "share, so both must be positive. A company with losses is outside what the method values, and so "
                    "is one whose equity is negative once goodwill and other intangible assets are subtracted."
                ),
                you_can=None,
            ),
        }
    ),
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, None),
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.NONPOSITIVE_INPUT, EPS),
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.NONPOSITIVE_INPUT, BVPS),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.OVERRIDE_ONLY, None),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, name)
                for code in _FILING_INPUT_CODES
                for name in (ANCHOR_FILING, EPS, BVPS)
            ),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.UNSUPPORTED_MAPPING, BVPS),
            *(
                DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name)
                for name in (ANCHOR_FILING, EPS, BVPS)
            ),
        }
    ),
)


def explanation_case(
    *,
    ticker: str,
    status: CalculationStatus,
    reason_code: ReasonCode | None,
    assembly: GrahamNumberInputAssembly,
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
    part = _bvps_part(assembly) if input_name == BVPS else None
    return ExplanationCase(
        status=status,
        reason_code=reason_code,
        input=input_name,
        part=part,
        provider_kind=failure.kind if failure is not None else None,
        source_id=failure.provider_id if failure is not None else None,
        company=company_name(profile, ticker),
    )


def _input_of(  # noqa: PLR0911
    reason_code: ReasonCode | None, assembly: GrahamNumberInputAssembly
) -> str | None:
    """Return the catalogue key of the input to blame, or ``None`` when no input is."""
    if reason_code in _NO_INPUT_CODES:
        return None
    failure = assembly.provider_failure
    if failure is not None and failure.input is not None:
        if failure.input == _ANCHOR_FAILURE_INPUT:
            return ANCHOR_FILING
        if failure.input in (EPS, BVPS):
            return failure.input
    if reason_code is ReasonCode.NONPOSITIVE_INPUT:
        return EPS if assembly.eps is not None and assembly.eps.value <= 0 else BVPS
    if assembly.eps is None:
        has_eps_event = any(event.field_name == EPS for event in assembly.resolution_trace.events)
        return EPS if has_eps_event else ANCHOR_FILING
    if assembly.bvps is None:
        return BVPS
    return None


def _bvps_part(assembly: GrahamNumberInputAssembly) -> str | None:
    """Return the book value component of the last trace event that was not a success, else ``None``."""
    for event in reversed(assembly.resolution_trace.events):
        if event.field_name in _BVPS_PARTS and event.outcome is not ResolutionOutcome.SUCCESS:
            return event.field_name
    return None
