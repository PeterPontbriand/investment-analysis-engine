"""Investor-facing presentation for the Graham Growth Value strategy."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime

from investment_analysis_engine.analysis.shared.anchor_filing import (
    filing_source_warnings,
    per_ordinary_share_warnings,
    stale_anchor_warnings,
)
from investment_analysis_engine.analysis.shared.financial_resolution import PriceComparison
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_failure_of
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, profile_identity_resolution
from investment_analysis_engine.data.security_identity import SecurityIdentityResolution
from investment_analysis_engine.reporting.documents.shared_parts import (
    ExplanationPart,
    LeftOutYearPart,
    anchor_filing_part,
    identity_diagnostic_parts,
    instrument_kind_part_of,
    price_comparison_part,
    profile_diagnostic_parts,
    quote_part,
    resolved_input_part,
    security_identity_part,
    trace_parts,
)
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.evidence_presentation import (
    analysis_heading,
    common_currency,
    diagnostic_lines,
    effective_status_and_reason,
    identity_detail_lines,
    input_line,
    kind_detail_lines,
    override_warnings,
    profile_diagnostic_lines,
    result_heading,
    source_summary,
    status_label,
    validate_presentation_as_of,
    validate_ticker,
)
from investment_analysis_engine.reporting.explanations import explanation_lines, explanation_part
from investment_analysis_engine.reporting.input_provenance import investor_input_lines
from investment_analysis_engine.reporting.presentation import PresentationMode, format_money, format_number
from investment_analysis_engine.reporting.valuation_presentation import (
    comparison_details,
    comparison_lines,
    investor_comparison_evidence,
    public_quote_reason,
    quote_warnings,
    validate_margin,
)
from investment_analysis_engine.strategies._graham.outcome import served_reason_code
from investment_analysis_engine.strategies.graham_growth.calculation import (
    GrahamGrowthValueResult,
    GrowthValueInputAssembly,
)
from investment_analysis_engine.strategies.graham_growth.envelope import (
    DOCUMENT_SCHEMA_VERSION,
    GrahamGrowthAssumptionsPart,
    GrahamGrowthDocument,
    GrahamGrowthInputsPart,
    GrahamGrowthResultPart,
)
from investment_analysis_engine.strategies.graham_growth.explanations import EXPLANATIONS, explanation_case
from investment_analysis_engine.strategies.graham_growth.vocabulary import ANALYSIS_ID, METHOD_ID

_GROWTH_LIMITATION = (
    "The Graham growth value is forecast-dependent and sensitive to the "
    "user-supplied growth assumption; it is not an investment recommendation."
)


@dataclass(frozen=True)
class GrahamGrowthPresentation:
    """Presentation context for one completed/attempted Graham growth analysis."""

    ticker: str
    assembly: GrowthValueInputAssembly
    result: GrahamGrowthValueResult | None
    base_pe: float
    growth_multiplier: float
    baseline_aaa_yield: float
    effective_as_of: datetime
    as_of: datetime | None = None
    margin_of_safety_percent: float | None = None
    identity_resolution: SecurityIdentityResolution | None = None
    instrument_profile: InstrumentProfile | None = None
    price_comparison: PriceComparison | None = None
    provider_check: tuple[ProviderCheckItem, ...] | None = None
    """What the provider check found, written to the document; a replay passes none."""

    def __post_init__(self) -> None:
        """Validate presentation-only coherence without performing finance math."""
        if self.identity_resolution is None and self.instrument_profile is not None:
            object.__setattr__(self, "identity_resolution", profile_identity_resolution(self.instrument_profile))
        validate_ticker(self.ticker)
        validate_margin(self.margin_of_safety_percent, self.assembly.current_price)
        if self.price_comparison is not None and self.price_comparison.percent != self.margin_of_safety_percent:
            raise ValueError("Comparison and legacy percentage disagree.")
        validate_presentation_as_of(
            self.as_of,
            self.assembly.eps,
            self.assembly.expected_growth,
            self.assembly.current_aaa_yield,
            self.assembly.current_price,
        )
        for name, value in (
            ("base_pe", self.base_pe),
            ("growth_multiplier", self.growth_multiplier),
            ("baseline_aaa_yield", self.baseline_aaa_yield),
        ):
            if not math.isfinite(value):
                msg = f"{name} must be finite for presentation (received {value!r})."
                raise ValueError(msg)
        if (
            self.result is not None
            and self.result.status is CalculationStatus.OK
            and self.assembly.status is not CalculationStatus.OK
        ):
            msg = "An OK Graham growth result cannot accompany a non-OK input assembly."
            raise ValueError(msg)


def growth_with_public_quote_reason(assembly: GrowthValueInputAssembly) -> GrowthValueInputAssembly:
    """Classify optional quote failures while preserving raw resolver trace events."""
    if assembly.quote_status is None:
        return assembly
    return replace(assembly, quote_reason=public_quote_reason(assembly.quote_status))


def render_graham_growth(
    presentation: GrahamGrowthPresentation,
    mode: PresentationMode = PresentationMode.CONCISE,
) -> str:
    """Render a Graham growth-value analysis using the approved investor grammar."""
    if mode is PresentationMode.JSON:
        return strategy_document_json(build_graham_growth_document(presentation))

    lines = _growth_concise_lines(presentation)
    if mode is PresentationMode.DETAILS:
        if presentation.result is None:
            status, reason = effective_status_and_reason(
                presentation.assembly.status, presentation.assembly.reason, None, None
            )
            lines = [
                analysis_heading(
                    presentation.ticker,
                    "Graham Growth Value",
                    presentation.as_of,
                    presentation.identity_resolution,
                ),
                f"Status: {status_label(status)}",
                f"Reason: {reason or 'No reason was retained.'}",
            ]
            lines.extend(explanation_lines(_growth_explanation(presentation)))
        lines.extend(_growth_detail_lines(presentation))
    elif mode is PresentationMode.DIAGNOSTICS:
        lines.extend(_growth_technical_lines(presentation))
        lines.extend(
            diagnostic_lines(
                presentation.assembly.resolution_trace,
                presentation.assembly.quote_status,
                presentation.assembly.quote_reason,
            )
        )
        lines.extend(profile_diagnostic_lines(presentation.instrument_profile, presentation.identity_resolution))
        lines.extend(comparison_details(presentation.price_comparison))
    return "\n".join(lines)


def _growth_concise_lines(p: GrahamGrowthPresentation) -> list[str]:
    status, reason = effective_status_and_reason(
        p.assembly.status,
        p.assembly.reason,
        p.result.status if p.result else None,
        p.result.reason if p.result else None,
    )
    result_ok = p.result is not None and p.result.status is CalculationStatus.OK

    if result_ok:
        assert p.result is not None
        assert p.result.growth_value is not None
        currency = common_currency(p.assembly.eps)
        lines = [
            result_heading(
                p.ticker,
                "Graham Growth Value",
                p.as_of,
                format_money(p.result.growth_value, currency),
                p.identity_resolution,
            )
        ]
    else:
        lines = [
            analysis_heading(p.ticker, "Graham Growth Value", p.as_of, p.identity_resolution),
            f"Status: {status_label(status)}",
        ]
        if reason:
            lines.append(f"Reason: {reason}")
        lines.extend(explanation_lines(_growth_explanation(p)))

    growth = p.assembly.expected_growth
    if growth is not None:
        lines.append(f"Expected growth assumption: {format_number(growth.value)} percentage points")

    if result_ok:
        assert p.result is not None
        lines.extend(
            comparison_lines(
                p.assembly.current_price,
                p.margin_of_safety_percent,
                comparison=p.price_comparison,
                reference_value=p.result.growth_value,
                valuation_currency=common_currency(p.assembly.eps),
                reference_label="Graham growth value",
            )
        )

    lines.append("")
    lines.append(f"Sources / freshness: {source_summary((p.assembly.eps, p.assembly.current_aaa_yield))}")
    lines.extend(_growth_warning_lines(p))
    lines.append(f"Limitation: {_GROWTH_LIMITATION}")
    return lines


def _growth_technical_lines(p: GrahamGrowthPresentation) -> list[str]:
    lines = ["", "Details", "-------"]
    lines.extend(identity_detail_lines(p.identity_resolution))
    lines.extend(kind_detail_lines(p.instrument_profile))
    lines.extend(comparison_details(p.price_comparison))
    lines.extend(input_line("EPS", p.assembly.eps))
    lines.extend(input_line("Expected growth", p.assembly.expected_growth))
    lines.extend(input_line("Current AAA yield", p.assembly.current_aaa_yield))
    lines.extend(input_line("Current price", p.assembly.current_price))
    lines.extend(
        [
            "Method assumptions:",
            f"  base_pe: {format_number(p.base_pe)}",
            f"  growth_multiplier: {format_number(p.growth_multiplier)}",
            f"  baseline_aaa_yield: {format_number(p.baseline_aaa_yield)} percentage points",
        ]
    )
    return lines


def _growth_detail_lines(p: GrahamGrowthPresentation) -> list[str]:
    lines = ["", "Details — calculation inputs", "----------------------------"]
    if p.instrument_profile and p.instrument_profile.kind_evidence:
        lines.append(kind_detail_lines(p.instrument_profile)[0])
    for label, value in (
        ("Diluted EPS", p.assembly.eps),
        ("Expected annual growth", p.assembly.expected_growth),
        ("AAA bond yield", p.assembly.current_aaa_yield),
    ):
        lines.extend(investor_input_lines(label, value))
    lines.extend(
        [
            f"Growth Value = EPS × ({format_number(p.base_pe)} + {format_number(p.growth_multiplier)} × growth) "
            f"× {format_number(p.baseline_aaa_yield)} / AAA yield.",
            "Growth and yield use percentage points (5 means 5%). Growth is an assumption, not a forecast guarantee.",
            "Calculated using unrounded inputs; displayed inputs are rounded.",
        ]
    )
    lines.extend(investor_comparison_evidence(p.price_comparison))
    lines.append("Full source fields, assumptions and retrieval history: --diagnostics or --json.")
    return lines


def _growth_warnings(p: GrahamGrowthPresentation) -> list[str]:
    warnings = list(stale_anchor_warnings(p.assembly.anchor_filing, p.effective_as_of))
    warnings.extend(filing_source_warnings(p.assembly.eps))
    if p.assembly.eps is not None:
        warnings.extend(per_ordinary_share_warnings(p.assembly.anchor_filing))
    warnings.extend(override_warnings((p.assembly.eps,)))
    if (
        p.result is not None
        and p.result.status is CalculationStatus.OK
        and p.result.growth_value is not None
        and p.result.growth_value <= 0
    ):
        warnings.append("The Graham growth value is non-positive; percentage price comparison is omitted.")
    aaa_yield = p.assembly.current_aaa_yield
    if aaa_yield is not None and aaa_yield.source_kind is SourceKind.OVERRIDE:
        warnings.append("AAA yield is user-supplied rather than provider-verified.")
    warnings.extend(override_warnings((p.assembly.current_price,)))
    warnings.extend(quote_warnings(p.assembly.quote_status, p.assembly.quote_reason))
    return warnings


def _growth_warning_lines(p: GrahamGrowthPresentation) -> list[str]:
    return [f"Warning: {warning}" for warning in _growth_warnings(p)]


def _growth_explanation(p: GrahamGrowthPresentation) -> ExplanationPart | None:
    """Return the explanation of a run that has no result, built from its stored structure."""
    status, _ = effective_status_and_reason(
        p.assembly.status,
        p.assembly.reason,
        p.result.status if p.result else None,
        p.result.reason if p.result else None,
    )
    reason_code = (
        p.assembly.reason_code
        if p.result is None
        else served_reason_code(p.assembly.status, p.assembly.reason_code, p.result.status, p.result.reason_code)
    )
    case = explanation_case(
        ticker=p.ticker.upper(),
        status=status,
        reason_code=reason_code,
        assembly=p.assembly,
        profile=p.instrument_profile,
    )
    return explanation_part(case, EXPLANATIONS)


def build_graham_growth_document(p: GrahamGrowthPresentation) -> GrahamGrowthDocument:
    """Build the typed Graham Growth document, which the JSON mode writes and a replay returns.

    Validation of the model is the output boundary.
    """
    status, reason = effective_status_and_reason(
        p.assembly.status,
        p.assembly.reason,
        p.result.status if p.result else None,
        p.result.reason if p.result else None,
    )
    reason_code = (
        p.assembly.reason_code
        if p.result is None
        else served_reason_code(p.assembly.status, p.assembly.reason_code, p.result.status, p.result.reason_code)
    )
    result_value = p.result.growth_value if p.result is not None and p.result.status is CalculationStatus.OK else None
    return GrahamGrowthDocument(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        analysis=ANALYSIS_ID,
        method=METHOD_ID,
        ticker=p.ticker.upper(),
        status=status,
        provider_failure=provider_failure_of((p.assembly.provider_failure,)),
        provider_check=p.provider_check,
        requested_as_of=p.as_of,
        effective_as_of=p.effective_as_of,
        anchor_filing=anchor_filing_part(p.assembly.anchor_filing),
        security_identity=security_identity_part(p.ticker, p.identity_resolution),
        instrument_kind=instrument_kind_part_of(p.instrument_profile),
        price_comparison=price_comparison_part(p.price_comparison),
        reason_code=reason_code,
        reason=reason,
        explanation=_growth_explanation(p),
        result=GrahamGrowthResultPart(growth_value=result_value, margin_of_safety_percent=p.margin_of_safety_percent),
        inputs=GrahamGrowthInputsPart(
            eps=resolved_input_part(p.assembly.eps),
            expected_growth=resolved_input_part(p.assembly.expected_growth),
            current_aaa_yield=resolved_input_part(p.assembly.current_aaa_yield),
            current_price=resolved_input_part(p.assembly.current_price),
        ),
        left_out_years=tuple(
            LeftOutYearPart.model_validate(item, from_attributes=True) for item in p.assembly.left_out_years
        ),
        method_assumptions=GrahamGrowthAssumptionsPart(
            base_pe=p.base_pe, growth_multiplier=p.growth_multiplier, baseline_aaa_yield=p.baseline_aaa_yield
        ),
        quote=quote_part(
            p.assembly.current_price,
            p.assembly.quote_status,
            p.assembly.quote_reason,
            p.assembly.quote_provider_failure,
        ),
        warnings=tuple(_growth_warnings(p)),
        limitations=(_GROWTH_LIMITATION,),
        diagnostics=(
            *trace_parts(p.assembly.resolution_trace),
            *profile_diagnostic_parts(p.instrument_profile),
            *identity_diagnostic_parts(p.instrument_profile, p.identity_resolution),
        ),
    )


__all__ = [
    "GrahamGrowthPresentation",
    "growth_with_public_quote_reason",
    "render_graham_growth",
]
