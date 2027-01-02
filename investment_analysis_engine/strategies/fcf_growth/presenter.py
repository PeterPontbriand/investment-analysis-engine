"""Investor-facing presentation for free-cash-flow and earnings growth."""

from __future__ import annotations

from datetime import date
from typing import Final

from investment_analysis_engine.analysis.shared.market_cap import ListingCheck, MarketCapEvidence
from investment_analysis_engine.analysis.shared.split_adjustment import AdjustmentWindow
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_failure_of
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, profile_identity_resolution
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_CONTINUING_OPERATING_CASH_FLOW_FIELD,
    SEC_OTHER_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD,
    SEC_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD,
)
from investment_analysis_engine.data.security_identity import SecurityIdentityResolution, security_display_label
from investment_analysis_engine.reporting.documents.shared_parts import (
    ExplainedMetricResultPart,
    ExplanationPart,
    LeftOutYearPart,
    anchor_filing_part,
    identity_diagnostic_parts,
    instrument_kind_part_of,
    profile_diagnostic_parts,
    security_identity_part,
    trace_parts,
)
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.explanations import (
    company_name,
    explained_metric_part,
    explanation_lines,
    explanation_part,
)
from investment_analysis_engine.reporting.input_provenance import input_detail_lines, investor_value
from investment_analysis_engine.reporting.listing_venue_text import identity_venue_text
from investment_analysis_engine.reporting.presentation import (
    PresentationMode,
    format_date,
    format_datetime,
    format_money,
)
from investment_analysis_engine.reporting.valuation_presentation import price_conversion_lines
from investment_analysis_engine.strategies.fcf_growth.envelope import (
    DOCUMENT_SCHEMA_VERSION,
    FCFDocument,
    FCFForwardEvidencePart,
    FCFMarketCapPart,
    FCFObservationPart,
    FCFPolicyPart,
)
from investment_analysis_engine.strategies.fcf_growth.explanations import (
    EPS_CAGR,
    EXPLANATIONS,
    FCF_CAGR,
    FCF_PER_SHARE_CAGR,
    FCF_YIELD,
    explanation_case,
)
from investment_analysis_engine.strategies.fcf_growth.models import FCFEarningsGrowthResult
from investment_analysis_engine.strategies.fcf_growth.vocabulary import (
    ANALYSIS_ID,
    METHOD_ID,
    Classification,
    FCFClassificationBasis,
    ForwardEvidenceStatus,
    TrendClassification,
)

_LIMITATION = (
    "Historical financial strength does not establish market opportunity, scarcity, durability of moat, "
    "or an investment recommendation."
)


_INTANGIBLES_LIMITATION = (
    "Capital expenditures include purchases of intangible assets, which the filer reports together with property "
    "and equipment, so free cash flow may be lower than with property and equipment alone."
)


_BROADER_CAPITAL_EXPENDITURES = frozenset(
    {SEC_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD, SEC_OTHER_PRODUCTIVE_ASSETS_CAPITAL_EXPENDITURES_FIELD}
)


def _limitations(result: FCFEarningsGrowthResult) -> tuple[str, ...]:
    """Return the limitations: the standing one, and one for each broader or narrower figure a year rests on."""
    found = [_LIMITATION]
    years = result.annual_observations
    if any(item.normalized_capital_expenditures.provider_field in _BROADER_CAPITAL_EXPENDITURES for item in years):
        found.append(_INTANGIBLES_LIMITATION)
    continuing = [
        str(item.fiscal_year)
        for item in years
        if item.operating_cash_flow.provider_field == SEC_CONTINUING_OPERATING_CASH_FLOW_FIELD
    ]
    if continuing:
        found.append(
            f"Operating cash flow for {', '.join(continuing)} is that of continuing operations only, because the "
            "company's filings state no total for the year."
        )
    return tuple(found)


_TREND_LABELS = {
    TrendClassification.BOTH_GROWING: "Both free cash flow and diluted EPS increased over the measured period.",
    TrendClassification.FCF_GROWING_EARNINGS_NOT: "Free cash flow increased, but diluted EPS did not.",
    TrendClassification.EARNINGS_GROWING_FCF_NOT: "Diluted EPS increased, but free cash flow did not.",
    TrendClassification.NEITHER_GROWING: "Neither free cash flow nor diluted EPS increased.",
    TrendClassification.INSUFFICIENT_OR_NONMEANINGFUL_GROWTH: (
        "Growth is insufficient or mathematically nonmeaningful for this screen."
    ),
}

_CLASSIFICATION_BASIS_LABELS = {
    FCFClassificationBasis.TOTAL_FCF: "Total company free cash flow",
    FCFClassificationBasis.FCF_PER_SHARE: "Free cash flow per diluted share",
}


def screen_word(classification: Classification) -> str:
    """Return the word the concise output's ``Screen:`` line uses for a classification, such as ``PASS``."""
    return classification.value.upper()


def _metric(metric: MetricResult) -> str:
    if metric.status is MetricStatus.OK and metric.value is not None:
        return f"{metric.value:+.2f}%"
    if metric.status is MetricStatus.NOT_APPLICABLE:
        return f"not applicable — {metric.reason or 'This metric does not apply.'}"
    return f"unavailable — {metric.reason or 'No meaningful value is available.'}"


def _period_line(result: FCFEarningsGrowthResult) -> str:
    if (
        result.period_start is None
        or result.period_end is None
        or result.selected_horizon_years is None
        or not result.annual_observations
    ):
        return "Period: unavailable"
    fallback = "; automatic fallback used" if result.used_horizon_fallback else ""
    first_fiscal_year = result.annual_observations[0].fiscal_year
    last_fiscal_year = result.annual_observations[-1].fiscal_year
    return (
        f"Period: FY{first_fiscal_year}–FY{last_fiscal_year} "
        f"({result.selected_horizon_years} elapsed years; "
        f"{result.selected_observation_count} annual observations{fallback})"
    )


def _source_summary(result: FCFEarningsGrowthResult) -> str:
    providers = sorted(
        {
            provider_display_name(item.provider_id)
            for observation in result.annual_observations
            for item in (
                observation.operating_cash_flow,
                observation.normalized_capital_expenditures,
                observation.diluted_eps,
                observation.weighted_average_diluted_shares,
            )
            if item is not None and item.provider_id is not None
        }
    )
    provider_text = ", ".join(providers) if providers else "unavailable"
    latest = max(
        (
            item.available_at
            for observation in result.annual_observations
            for item in (
                observation.operating_cash_flow,
                observation.normalized_capital_expenditures,
                observation.diluted_eps,
                observation.weighted_average_diluted_shares,
            )
            if item is not None and item.available_at is not None
        ),
        default=None,
    )
    return f"Source: {provider_text}; latest evidence available {format_date(latest)}"


def _concise(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
) -> list[str]:
    lines = [
        f"{security_display_label(result.ticker, identity_resolution)} — Free Cash Flow & Earnings Growth",
        "",
        f"Screen: {screen_word(result.classification)}",
        f"Classification basis: {_CLASSIFICATION_BASIS_LABELS[result.policy.classification_basis]}",
    ]
    if result.classification_reason:
        lines.append(f"Reason: {result.classification_reason}")
    lines.extend(explanation_lines(_explanation(result, profile)))
    lines.append(_period_line(result))
    if result.annual_observations:
        latest = result.annual_observations[-1]
        latest_fcf = format_money(latest.free_cash_flow.value, latest.free_cash_flow.currency)
        lines.append(f"Free cash flow (FY{latest.fiscal_year}): {latest_fcf}")
        if latest.free_cash_flow_per_diluted_share is not None:
            latest_per_share = format_money(
                latest.free_cash_flow_per_diluted_share.value,
                latest.free_cash_flow_per_diluted_share.currency,
            )
            lines.append(f"FCF per diluted share (FY{latest.fiscal_year}): {latest_per_share}")
    lines.extend(
        (
            f"Free cash flow CAGR: {_metric(result.fcf_cagr)}",
            f"FCF per diluted share CAGR: {_metric(result.fcf_per_share_cagr)}",
            f"Diluted EPS CAGR: {_metric(result.eps_cagr)}",
            f"Trend: {_trend_label(result)}",
        )
    )
    if result.fcf_yield.status is MetricStatus.OK:
        lines.append(f"FCF yield: {_metric(result.fcf_yield)}")
    if (
        result.forward_evidence.status is not ForwardEvidenceStatus.UNAVAILABLE
        or result.policy.forward_policy.value != "display_only"
    ):
        lines.append(
            f"Forward EPS: {result.forward_evidence.status.value.replace('_', ' ')} "
            f"({result.policy.forward_policy.value.replace('_', ' ')})"
        )
    lines.append(_source_summary(result))
    explained = _figure_explanation_lines(result, profile)
    if explained:
        lines.extend(["", *explained, ""])
    lines.extend(f"Warning: {warning}" for warning in result.warnings)
    lines.extend(f"Limitation: {limitation}" for limitation in _limitations(result))
    return lines


def _input_details(label: str, value: ResolvedInput) -> list[str]:
    return [f"  {line}" for line in input_detail_lines(label, value)]


def _trend_label(result: FCFEarningsGrowthResult) -> str:
    label = _TREND_LABELS[result.trend_classification]
    if result.policy.classification_basis is FCFClassificationBasis.FCF_PER_SHARE:
        return label.replace("free cash flow", "free cash flow per diluted share").replace(
            "Free cash flow", "Free cash flow per diluted share"
        )
    return label


def _technical_details(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    instrument_profile: InstrumentProfile | None,
) -> list[str]:
    lines = [*_concise(result, identity_resolution, instrument_profile), "", "Details"]
    lines.append(f"FCF yield: {_metric(result.fcf_yield)}")
    lines.append(f"Forward EPS: {_metric(result.forward_evidence.actual_to_fy1_growth)}")
    lines.extend(_market_cap_detail_lines(result.market_capitalization))
    lines.extend(_identity_detail_lines(identity_resolution))
    lines.extend(_kind_detail_lines(instrument_profile))
    for observation in result.annual_observations:
        period_start = format_date(observation.period_start)
        period_end = format_date(observation.period_end)
        lines.append(f"FY{observation.fiscal_year} ({period_start} to {period_end})")
        lines.extend(_input_details("Operating cash flow", observation.operating_cash_flow))
        lines.extend(_input_details("Normalized capital expenditures", observation.normalized_capital_expenditures))
        lines.extend(_input_details("Diluted EPS", observation.diluted_eps))
        if observation.weighted_average_diluted_shares is not None:
            lines.extend(_input_details("Weighted-average diluted shares", observation.weighted_average_diluted_shares))
        derived_fcf = format_money(observation.free_cash_flow.value, observation.free_cash_flow.currency)
        lines.append(f"  Derived free cash flow: {derived_fcf}")
        if observation.free_cash_flow.lineage is not None:
            lines.append(f"    derivation: {observation.free_cash_flow.lineage.transformation}")
        if observation.free_cash_flow_per_diluted_share is not None:
            derived_per_share = format_money(
                observation.free_cash_flow_per_diluted_share.value,
                observation.free_cash_flow_per_diluted_share.currency,
            )
            lines.append(f"  Derived FCF per diluted share: {derived_per_share}")
            if observation.free_cash_flow_per_diluted_share.lineage is not None:
                lines.append(f"    derivation: {observation.free_cash_flow_per_diluted_share.lineage.transformation}")
    return lines


def _details(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    instrument_profile: InstrumentProfile | None,
) -> list[str]:
    lines = [
        *_concise(result, identity_resolution, instrument_profile),
        "",
        "Details — annual calculation inputs",
        "-----------------------------------",
    ]
    lines.append("Fiscal year | Operating cash flow | Capital expenditures | Free cash flow | Diluted EPS | FCF/share")
    for item in result.annual_observations:
        values = [
            investor_value(value)
            for value in (
                item.operating_cash_flow,
                item.normalized_capital_expenditures,
                item.free_cash_flow,
                item.diluted_eps,
            )
        ]
        per_share = (
            investor_value(item.free_cash_flow_per_diluted_share)
            if item.free_cash_flow_per_diluted_share
            else "unavailable"
        )
        lines.append(f"{item.fiscal_year} | {' | '.join(values)} | {per_share}")
        if item.weighted_average_diluted_shares is not None:
            lines.append(f"  Weighted-average diluted shares: {investor_value(item.weighted_average_diluted_shares)}")
    lines.extend(_market_cap_detail_lines(result.market_capitalization))
    lines.extend(
        [
            "Free cash flow = operating cash flow − normalized capital expenditures.",
            "FCF per diluted share = free cash flow / weighted-average diluted shares.",
            "CAGR = (ending value / starting value) raised to 1 / elapsed years, minus 1.",
            "Growth rates use unrounded inputs. Nonpositive or missing bases retain explicit unavailable reasons.",
            f"FCF yield: {_metric(result.fcf_yield)}",
            f"Forward EPS: {_metric(result.forward_evidence.actual_to_fy1_growth)}",
            "Full annual source fields, derivations and retrieval history: --diagnostics or --json.",
        ]
    )
    if instrument_profile and instrument_profile.kind_evidence:
        lines.append(_kind_detail_lines(instrument_profile)[0])
    return lines


_WINDOW_LABELS = {
    AdjustmentWindow.COUNT_TO_PRICE: "between the share count and the price",
    AdjustmentWindow.PRICE_TO_ADJUSTMENT: "after the price, undoing the provider's adjustment of the close",
}


def _day(value: date | None) -> str:
    """Format an optional calendar date."""
    return "unavailable" if value is None else value.isoformat()


def _listing_detail(check: ListingCheck | None) -> str:
    """Describe the listing check: the accession or accessions of the cover or covers it read, or why it refused."""
    if check is None:
        return "not performed"
    if check.rename is not None:
        rename = check.rename
        return (
            f"affirmed; {rename.anchor_symbol} on {rename.anchor_form} {rename.anchor_accession}, "
            f"renamed {rename.latest_symbol} on {rename.latest_form} {rename.latest_accession}"
        )
    if check.affirmed and check.linked_us_ticker is not None:
        return f"affirmed on {check.accession} as {check.linked_us_ticker}, the linked US listing"
    if check.affirmed:
        return f"affirmed on {check.accession}"
    return f"refused — {check.reason}"


def _market_cap_detail_lines(market_cap: MarketCapEvidence | None) -> list[str]:
    """Return the market-capitalization evidence the details view shows, or nothing when none was resolved."""
    if market_cap is None:
        return []
    lines = [f"Market capitalization: {_market_cap_value(market_cap)}"]
    if market_cap.share_count is not None:
        basis = (market_cap.share_count_basis.value if market_cap.share_count_basis else "unknown").replace("_", " ")
        lines.append(
            f"  Share count: {market_cap.share_count.value:,.0f} ({basis}, dated {_day(market_cap.share_count_date)}; "
            f"source filed {_day(market_cap.share_count_filing_date)})"
        )
    if market_cap.scaled_share_count is not None:
        lines.append(f"  Share count on the price's basis: {market_cap.scaled_share_count:,.0f}")
    if market_cap.provider_adjustments:
        lines.append("  Split adjustments in the price history applied:")
        lines.extend(
            f"    {_day(item.ex_date)} ×{item.ratio:g} ({_WINDOW_LABELS[item.window]})"
            for item in market_cap.provider_adjustments
        )
    elif market_cap.scaled_share_count is not None:
        lines.append("  Split adjustments in the price history applied: none")
    if market_cap.price is not None:
        lines.append(
            f"  Price: {format_money(market_cap.price, market_cap.quote_currency)} "
            f"(split-adjusted close, {_day(market_cap.price_date)})"
        )
    filing, quote = market_cap.filing_currency or "unknown", market_cap.quote_currency or "unknown"
    lines.append(f"  Currencies: filing {filing}, quote {quote}")
    lines.extend(
        f"  {line}"
        for line in price_conversion_lines(market_cap.conversion, market_cap.price, market_cap.quote_currency)
    )
    lines.append(f"  Listing check: {_listing_detail(market_cap.listing_check)}")
    return lines


def _market_cap_value(market_cap: MarketCapEvidence) -> str:
    """Return the market capitalization as a money amount, or why it is unavailable."""
    return _metric_money(market_cap.result, market_cap.filing_currency)


def _metric_money(metric: MetricResult, currency: str | None) -> str:
    if metric.status is MetricStatus.OK and metric.value is not None:
        return format_money(metric.value, currency)
    return f"unavailable — {metric.reason or 'No meaningful value is available.'}"


def _diagnostics(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    instrument_profile: InstrumentProfile | None,
) -> list[str]:
    lines = [
        *_technical_details(result, identity_resolution, instrument_profile),
        "",
        "Diagnostics",
        f"Execution status: {result.execution_status.value}",
    ]
    if not result.diagnostics.events:
        lines.append("No execution trace was retained.")
    else:
        lines.extend(
            f"- {event.field_name}: {event.stage.value}/{event.outcome.value} — {event.message}"
            for event in result.diagnostics.events
        )
    if instrument_profile is not None:
        lines.extend(
            f"- {item.capability.value}: {item.provider_id}/{item.status.value} — {item.message}"
            for item in instrument_profile.diagnostics
        )
    elif identity_resolution is not None:
        lines.append(
            f"- security_identity: provider/{identity_resolution.status.value} — {identity_resolution.message}"
        )
    return lines


def _identity_detail_lines(resolution: SecurityIdentityResolution | None) -> list[str]:
    """Describe current identity metadata separately from historical facts."""
    if resolution is None or resolution.identity is None:
        return ["Instrument identity: unavailable"]
    identity = resolution.identity
    venue = identity_venue_text(identity.provider_id, identity.listing_venue)
    return [
        f"Instrument name: {identity.instrument_name or 'unavailable'}",
        f"Current listing venue: {venue or 'not supplied by selected identity provider'}",
        f"Identity provider: {provider_display_name(identity.provider_id)}",
        f"Identity resolved: {format_datetime(identity.resolved_at)} (current descriptive metadata)",
    ]


def _kind_detail_lines(profile: InstrumentProfile | None) -> list[str]:
    """Describe current provider-backed instrument classification."""
    if profile is None or profile.kind_evidence is None:
        return ["Instrument kind: unavailable"]
    evidence = profile.kind_evidence
    return [
        f"Instrument kind: {evidence.kind.value if evidence.kind is not None else 'unreviewed'}",
        f"Kind provider value: {evidence.provider_value}",
        f"Kind provider: {provider_display_name(evidence.provider_id)}",
        f"Kind resolved: {format_datetime(evidence.resolved_at)} (current classification metadata)",
    ]


_FIGURE_LABELS: Final = {
    FCF_CAGR: "Free cash flow CAGR",
    FCF_PER_SHARE_CAGR: "FCF per diluted share CAGR",
    EPS_CAGR: "Diluted EPS CAGR",
    FCF_YIELD: "FCF yield",
}
"""The figures that can have no value in a scored run, by catalogue key, with their text labels."""


def _figure_metric(result: FCFEarningsGrowthResult, key: str) -> MetricResult:
    """Return the figure of the catalogue key."""
    if key == FCF_CAGR:
        return result.fcf_cagr
    if key == FCF_PER_SHARE_CAGR:
        return result.fcf_per_share_cagr
    if key == EPS_CAGR:
        return result.eps_cagr
    return result.fcf_yield


def _figure(result: FCFEarningsGrowthResult, profile: InstrumentProfile | None, key: str) -> ExplainedMetricResultPart:
    """Return the document part of a figure, with its explanation when it has no value inside a scored run.

    A run that has no result carries the explanation of the whole run, so its figures carry none.
    """
    return explained_metric_part(
        _figure_metric(result, key),
        key,
        company_name(profile, result.ticker),
        EXPLANATIONS,
        explain_unavailable=result.execution_status is CalculationStatus.OK,
    )


def _figure_explanation_lines(result: FCFEarningsGrowthResult, profile: InstrumentProfile | None) -> list[str]:
    """Return the block that explains the figures with no value inside a scored run, or nothing when all have one."""
    if result.execution_status is not CalculationStatus.OK:
        return []
    block: list[str] = []
    for key, label in _FIGURE_LABELS.items():
        shown = explanation_lines(_figure(result, profile, key).explanation)
        if shown:
            block.extend([label, *(f"  {line}" for line in shown)])
    return ["Why some figures have no result", *block] if block else []


def _explanation(result: FCFEarningsGrowthResult, profile: InstrumentProfile | None) -> ExplanationPart | None:
    """Return the explanation of a run that has no result, built from its stored structure."""
    return explanation_part(explanation_case(result, profile), EXPLANATIONS)


def _document(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
    provider_check: tuple[ProviderCheckItem, ...] | None,
) -> FCFDocument:
    """Build the typed FCF Growth document; validation of the model is the output boundary.

    Nested result values are read from the result's own attributes, so the model is checked against the result
    field by field.
    """
    return FCFDocument(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        analysis=ANALYSIS_ID,
        method=METHOD_ID,
        ticker=result.ticker,
        status=result.execution_status,
        provider_failure=provider_failure_of((result.provider_failure,)),
        provider_check=provider_check,
        requested_as_of=result.requested_as_of,
        effective_as_of=result.effective_as_of,
        anchor_filing=anchor_filing_part(result.anchor_filing),
        security_identity=security_identity_part(result.ticker, identity_resolution),
        instrument_kind=instrument_kind_part_of(profile),
        result_schema_version=result.schema_version,
        method_version=result.method_version,
        policy=FCFPolicyPart.model_validate(result.policy, from_attributes=True),
        classification=result.classification,
        classification_reason_code=result.classification_reason_code,
        classification_reason=result.classification_reason,
        explanation=_explanation(result, profile),
        selected_horizon_years=result.selected_horizon_years,
        selected_observation_count=result.selected_observation_count,
        used_horizon_fallback=result.used_horizon_fallback,
        period_start=result.period_start,
        period_end=result.period_end,
        annual_observations=tuple(
            FCFObservationPart.model_validate(item, from_attributes=True) for item in result.annual_observations
        ),
        left_out_years=tuple(
            LeftOutYearPart.model_validate(item, from_attributes=True) for item in result.left_out_years
        ),
        fcf_cagr=_figure(result, profile, FCF_CAGR),
        fcf_per_share_cagr=_figure(result, profile, FCF_PER_SHARE_CAGR),
        eps_cagr=_figure(result, profile, EPS_CAGR),
        trend_classification=result.trend_classification,
        market_capitalization=(
            None
            if result.market_capitalization is None
            else FCFMarketCapPart.model_validate(result.market_capitalization, from_attributes=True)
        ),
        fcf_yield=_figure(result, profile, FCF_YIELD),
        forward_evidence=FCFForwardEvidencePart.model_validate(result.forward_evidence, from_attributes=True),
        warnings=result.warnings,
        limitations=_limitations(result),
        diagnostics=(
            *trace_parts(result.diagnostics),
            *profile_diagnostic_parts(profile),
            *identity_diagnostic_parts(profile, identity_resolution),
        ),
    )


def _profile_and_identity(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None,
    instrument_profile: InstrumentProfile | None,
) -> tuple[InstrumentProfile | None, SecurityIdentityResolution | None]:
    """Return the profile shown and the identity resolution shown, each given or derived as the presenter does."""
    profile = instrument_profile or result.instrument_profile
    resolved_identity = (
        identity_resolution
        if identity_resolution is not None or profile is None
        else profile_identity_resolution(profile)
    )
    return profile, resolved_identity


def build_fcf_growth_document(
    result: FCFEarningsGrowthResult,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> FCFDocument:
    """Build the typed FCF Growth document, which the JSON mode writes and a replay returns.

    ``provider_check`` is what the provider check found; a replay passes none.
    """
    profile, resolved_identity = _profile_and_identity(result, identity_resolution, instrument_profile)
    return _document(result, resolved_identity, profile, provider_check)


def render_fcf_earnings_growth(
    result: FCFEarningsGrowthResult,
    mode: PresentationMode,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> str:
    """Render one canonical result without recalculation or reclassification.

    ``provider_check`` is what the provider check found; only the JSON document carries it, and a replay passes none.
    """
    if mode is PresentationMode.JSON:
        return strategy_document_json(
            build_fcf_growth_document(result, identity_resolution, instrument_profile, provider_check)
        )
    profile, resolved_identity = _profile_and_identity(result, identity_resolution, instrument_profile)
    if mode is PresentationMode.DETAILS:
        return "\n".join(_details(result, resolved_identity, profile))
    if mode is PresentationMode.DIAGNOSTICS:
        return "\n".join(_diagnostics(result, resolved_identity, profile))
    return "\n".join(_concise(result, resolved_identity, profile))
