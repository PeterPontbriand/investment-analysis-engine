"""Shared valuation-presentation primitives: price comparison, margin, and EPS-basis display.

Strategy-neutral by design, matching `investment_analysis_engine/analysis/shared/financial_resolution.py` on the
calculation side — every reference-value-vs-current-price screen (Graham Number, Graham Growth
Value today; NCAV, EPV, reverse DCF later) presents the same price-relationship evidence the same
way. General evidence display (status/heading prose, identity/profile lines and payloads,
diagnostics, source/freshness labels, resolved-input detail/payload, and display-name lookups)
lives in the narrower-scoped `investment_analysis_engine/reporting/evidence_presentation.py` instead — those concerns
apply to every strategy, not only ones that compare a reference value against a current price.
"""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Final

from investment_analysis_engine.analysis.shared.financial_resolution import PriceComparison
from investment_analysis_engine.analysis.shared.market_cap import PriceConversion
from investment_analysis_engine.analysis.shared.quote_conversion import (
    CONVERSION_LABEL_NOTE,
    CONVERSION_ORIGINAL_CURRENCY_NOTE,
    CONVERSION_ORIGINAL_QUOTE_NOTE,
    CONVERSION_RATE_DATE_NOTE,
    CONVERSION_RATE_NOTE,
    CONVERSION_SOURCE_NOTE,
)
from investment_analysis_engine.analysis.shared.quote_split_adjustment import (
    SHARE_BASIS_CHANGED,
    SHARE_BASIS_MIXED,
    SPLIT_EVENT_NOTE,
    SPLIT_HISTORY_UNAVAILABLE,
    SPLIT_ORIGINAL_QUOTE_NOTE,
)
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.exchange_rate import RateFailure
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.financial.quote_freshness import evaluate_quote_freshness
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.sec_edgar.security_unit import LINKED_LISTING_MAPPING_ID
from investment_analysis_engine.reporting.evidence_presentation import basis_display_name
from investment_analysis_engine.reporting.listing_venue_text import cover_venue_text
from investment_analysis_engine.reporting.presentation import (
    format_date,
    format_money,
    format_number,
    format_utc_minute,
)

# ---------------------------------------------------------------------------
# Failure / status prose
# ---------------------------------------------------------------------------


def public_quote_reason(status: CalculationStatus) -> str:
    """Return a stable investor-facing explanation for optional quote failure."""
    if status is CalculationStatus.PROVIDER_ERROR:
        return "The configured quote provider could not complete the request."
    if status is CalculationStatus.INPUT_UNAVAILABLE:
        return "No eligible current quote was available from the configured quote source."
    return "The current quote could not be used for price comparison."


# ---------------------------------------------------------------------------
# EPS-basis display
# ---------------------------------------------------------------------------


def eps_basis_label(value: ResolvedInput) -> str:
    """Describe EPS basis, preserving whether retained evidence is diluted EPS."""
    if value.basis == "three_year_average":
        qualifier = " diluted" if uses_diluted_eps(value) else ""
        return f"3-year average{qualifier} EPS"
    if value.basis is not None:
        return f"{basis_display_name(value.basis)} EPS"
    return "EPS basis unspecified"


def uses_diluted_eps(value: ResolvedInput) -> bool:
    """Return whether all retained provider-field evidence identifies diluted EPS."""
    fields: list[str] = []
    if value.provider_field is not None:
        fields.append(value.provider_field)
    if value.lineage is not None:
        fields.extend(component.provider_field for component in value.lineage.components if component.provider_field)
    return bool(fields) and all("diluted" in field.lower() for field in fields)


# ---------------------------------------------------------------------------
# Quote warnings / payload
# ---------------------------------------------------------------------------


def quote_warnings(status: CalculationStatus | None, _reason: str | None) -> list[str]:
    """Warn when a current-quote attempt did not return OK."""
    if status is None:
        return []
    return ["Current quote unavailable; price comparison omitted."]


# ---------------------------------------------------------------------------
# Price-relationship comparison
# ---------------------------------------------------------------------------


def investor_comparison_evidence(comparison: PriceComparison | None) -> list[str]:
    """Render share-unit evidence backing a price comparison, when available."""
    if comparison is None or comparison.reason == "calculation_unavailable":
        return []
    lines = ["", "Evidence and assumptions", f"Share-unit comparison: {comparison.reason.replace('_', ' ')}"]
    resolution = comparison.security_unit_resolution
    if resolution is not None and resolution.provenance is not None:
        linked = resolution.provenance.mapping_id == LINKED_LISTING_MAPPING_ID
        for document in resolution.provenance.documents:
            venue = cover_venue_text(document.listing_venue)
            if venue is not None and linked:
                lines.append(
                    f"The filing lists {venue} for the company's US listing; this quote comes from a linked listing "
                    "of the same share class on another exchange."
                )
            elif venue is not None:
                lines.append(f"Filing lists {venue}; current venue not independently verified.")
            lines.append(f"Filing accepted {format_date(document.available_at)}: {document.url}")
    return lines


CONVERSION_FAILURE_REASONS: Final = frozenset({RateFailure.UNAVAILABLE.value, RateFailure.STALE.value})
"""The comparison reasons that say a needed currency conversion of the quote could not be made."""


def conversion_lines(current_price: ResolvedInput) -> list[str]:
    """Return the lines that say a quote was converted, with the rate, its date and its source; none if it was not."""
    notes = dict(note.split("=", 1) for note in current_price.notes if "=" in note)
    if CONVERSION_SOURCE_NOTE not in notes:
        return []
    original = format_money(float(notes[CONVERSION_ORIGINAL_QUOTE_NOTE]), notes[CONVERSION_ORIGINAL_CURRENCY_NOTE])
    converted = format_money(float(current_price.value), current_price.currency)
    return [
        f"Quote converted from {original} to {converted} at the Bank of Canada's "
        f"{notes[CONVERSION_LABEL_NOTE]} rate of "
        f"{float(notes[CONVERSION_RATE_NOTE]):.4f} Canadian dollars per US dollar, "
        f"dated {notes[CONVERSION_RATE_DATE_NOTE]}.",
        "Source: Bank of Canada. The rate is indicative and the converted quote is changed from the original.",
    ]


def split_lines(current_price: ResolvedInput) -> list[str]:
    """Return the line that says a quote was put on the share basis of the annual report; none if it was not."""
    notes = [note.split("=", 1) for note in current_price.notes if "=" in note]
    original = next((value for name, value in notes if name == SPLIT_ORIGINAL_QUOTE_NOTE), None)
    splits = [value.split(" ") for name, value in notes if name == SPLIT_EVENT_NOTE]
    if original is None or not splits:
        return []
    factor = math.prod(float(ratio) for _, ratio in splits)
    named = ", ".join(f"{day} ({split_ratio_text(float(ratio))})" for day, ratio in splits)
    return [
        f"Quote multiplied by {factor:g}, from {format_number(float(original))} to "
        f"{format_number(float(original) * factor)}, because the stock split after the annual report was filed: "
        f"{named}."
    ]


def split_ratio_text(ratio: float) -> str:
    """Return a split ratio in words, such as ``10-for-1`` or ``1-for-8``."""
    fraction = Fraction(ratio).limit_denominator(100)
    return f"{fraction.numerator}-for-{fraction.denominator}"


def price_conversion_lines(conversion: PriceConversion | None, price: float | None, currency: str | None) -> list[str]:
    """Return the lines that say a market price was converted, with the rate, its date and its source.

    ``price`` and ``currency`` are the price as quoted. Nothing is returned when no conversion was made.
    """
    if conversion is None or conversion.rate is None or price is None or conversion.converted_price is None:
        return []
    original = format_money(price, currency)
    converted = format_money(conversion.converted_price, conversion.target_currency)
    rate_date = conversion.rate_date.isoformat() if conversion.rate_date is not None else "an unknown date"
    return [
        f"Price converted from {original} to {converted} at the Bank of Canada's {conversion.label} rate of "
        f"{conversion.rate:.4f} Canadian dollars per US dollar, dated {rate_date}.",
        "Source: Bank of Canada. The rate is indicative and the converted price is changed from the original.",
    ]


def comparison_reason(reason: str) -> str:
    """Translate stable comparison decisions without exposing provider exceptions."""
    return {
        "missing_evidence": "share-unit evidence is missing; use --no-cache to refresh legacy inputs",
        "provider_unsupported": "share-unit evidence is unsupported by this provider",
        "provider_error": "share-unit evidence could not be retrieved",
        "unsupported_temporal_evidence": "historical share-unit evidence is unsupported",
        "source_mismatch": "filing and quoted instrument identities could not be matched",
        "ambiguous_class": "filing and quoted share classes could not be matched",
        "multi_class_ambiguity": "filing and quoted share classes could not be matched",
        "unsupported_evidence": "filing share-unit evidence is unsupported or inconsistent",
        "unknown_ratio": "the quoted-to-filing share ratio is unknown",
        "unsupported_unit_kind": "the quoted share unit is unsupported",
        "non_unit_ratio": "the quoted-to-filing share ratio is not 1:1",
        "currency_mismatch": "valuation and quote currencies differ",
        "exchange_rate_unavailable": (
            "no Bank of Canada exchange rate could be read, so the quote could not be converted"
        ),
        "exchange_rate_stale": (
            "the newest Bank of Canada exchange rate is more than 7 days old, so the quote was not converted"
        ),
        SPLIT_HISTORY_UNAVAILABLE: "the stock splits since the annual report could not be read",
        SHARE_BASIS_CHANGED: (
            "the share changed after the annual report, and the change is not an ordinary stock split; "
            "it may be a spin-off"
        ),
        SHARE_BASIS_MIXED: (
            "a stock split falls between the figures used, or after the report while one figure was entered by hand"
        ),
        "missing_quote": "no current quote",
        "nonpositive_reference": "the reference value is non-positive",
        "calculation_unavailable": "the reference calculation is unavailable",
        "nonfinite_comparison": "the price relationship is not finite",
    }.get(reason, "share-unit compatibility could not be established")


def comparison_details(comparison: PriceComparison | None) -> list[str]:
    """Render diagnostic-mode share-unit comparison evidence lines."""
    if comparison is None:
        return []
    lines = [f"Price comparison status: {comparison.status} ({comparison.reason})"]
    resolution = comparison.security_unit_resolution
    if resolution is not None and resolution.evidence is not None:
        evidence = resolution.evidence
        lines.extend(
            [
                f"Share-unit provider: {provider_display_name(evidence.provider_id)}",
                f"Filing unit: {evidence.filing_unit_kind.value}; quoted unit: {evidence.quoted_unit_kind.value}",
                f"Underlying shares per quoted unit: {evidence.underlying_shares_per_quoted_unit}",
            ]
        )
    if resolution is not None and resolution.provenance is not None:
        provenance = resolution.provenance
        lines.extend([f"Share-unit mapping: {provenance.mapping_id}", f"Share class: {provenance.class_title}"])
        for document in provenance.documents:
            venue = cover_venue_text(document.listing_venue)
            if venue is not None:
                lines.append(
                    f"Filing listing venue: {venue} (filing available {format_utc_minute(document.available_at)})"
                )
            lines.append(
                f"Share evidence: SEC EDGAR {document.accession}; "
                f"available {format_utc_minute(document.available_at)}; "
                f"retrieved {format_utc_minute(document.retrieved_at)}"
            )
            lines.append(f"Share contexts: {', '.join(document.context_ids)}")
    return lines


def comparison_lines(  # noqa: PLR0913
    current_price: ResolvedInput | None,
    margin_of_safety_percent: float | None,
    *,
    reference_value: float | None = None,
    valuation_currency: str | None = None,
    reference_label: str,
    comparison: PriceComparison | None = None,
) -> list[str]:
    """Render the concise-mode current-price/price-relationship lines."""
    if current_price is None:
        return ["Current price: unavailable", "Price comparison: unavailable (no current quote)"]

    label = "User-supplied price" if current_price.source_kind is SourceKind.OVERRIDE else "Latest available quote"
    lines = [f"{label}: {format_money(current_price.value, current_price.currency)}"]
    lines.extend(split_lines(current_price))
    lines.extend(conversion_lines(current_price))
    if current_price.source_kind is not SourceKind.OVERRIDE:
        lines.append(f"Quote retrieved: {format_utc_minute(current_price.retrieved_at)}")
        timing = comparison.quote_freshness if comparison is not None else None
        if timing is not None and timing.retrieval_age_seconds is not None:
            lines.append(f"Quote response age: {timing.retrieval_age_seconds:.0f} seconds")
        observed = (
            timing.market_observed_at
            if timing is not None
            else evaluate_quote_freshness(current_price, now=current_price.resolved_at).market_observed_at
        )
        if observed is None:
            lines.append("Market observation time not supplied.")
        else:
            lines.append(f"Market observation: {format_utc_minute(observed)}")
    if reference_value is not None and reference_value <= 0:
        lines.append(f"Price comparison: unavailable ({reference_label} is non-positive)")
    elif comparison is not None and comparison.reason in CONVERSION_FAILURE_REASONS:
        lines.append(f"Price comparison: unavailable ({comparison_reason(comparison.reason)})")
    elif (
        valuation_currency is not None
        and current_price.currency is not None
        and valuation_currency != current_price.currency
    ):
        lines.append("Price comparison: unavailable (valuation and quote currencies differ)")
    elif comparison is not None and comparison.status == "unavailable":
        lines.append(f"Price comparison: unavailable ({comparison_reason(comparison.reason)})")
    elif margin_of_safety_percent is None:
        lines.append("Price comparison: unavailable")
    elif margin_of_safety_percent >= 0:
        lines.append(f"Price relationship: {format_number(margin_of_safety_percent)}% below the {reference_label}")
    else:
        lines.append(f"Price relationship: {format_number(abs(margin_of_safety_percent))}% above the {reference_label}")
    return lines


# ---------------------------------------------------------------------------
# Margin validation
# ---------------------------------------------------------------------------


def validate_margin(
    margin_of_safety_percent: float | None,
    current_price: ResolvedInput | None,
) -> None:
    """Require a finite margin only when a current price backs it."""
    if margin_of_safety_percent is None:
        return
    if current_price is None:
        msg = "margin_of_safety_percent requires a resolved current price."
        raise ValueError(msg)
    if not math.isfinite(margin_of_safety_percent):
        msg = "margin_of_safety_percent must be finite."
        raise ValueError(msg)
