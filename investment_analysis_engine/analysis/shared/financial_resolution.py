"""Strategy-neutral financial resolution and security-evidence primitives."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Final, Literal, get_args

from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind, ResolvedInput, SourceKind
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessEvidence
from investment_analysis_engine.data.financial.resolver import InputResolutionResult, InputResolver
from investment_analysis_engine.data.instrument_profile import InstrumentKind, InstrumentProfile
from investment_analysis_engine.data.security_unit import (
    SecurityUnitEvidence,
    SecurityUnitResolution,
    evaluate_security_unit_compatibility,
)

type PriceComparisonStatus = Literal["available", "unavailable"]
"""Whether a price relationship could be calculated."""


@dataclass(frozen=True)
class PriceComparison:
    """Calculated price relationship with a stable reason for every absence."""

    status: PriceComparisonStatus
    reason: str
    percent: float | None = None
    security_unit_resolution: SecurityUnitResolution | None = None
    quote_freshness: QuoteFreshnessEvidence | None = None

    def __post_init__(self) -> None:
        """Keep percentage and status consistent and finite."""
        if self.status not in get_args(PriceComparisonStatus.__value__):
            raise ValueError("Unknown price comparison status.")
        if (self.status == "available") != (self.percent is not None):
            raise ValueError("Price comparison status contradicts its percentage.")
        if self.percent is not None and not math.isfinite(self.percent):
            raise ValueError("Price comparison must be finite.")


def evaluate_price_comparison(  # noqa: PLR0911, PLR0913
    reference_value: float | None,
    current_price: ResolvedInput | None,
    *,
    valuation_currency: str | None = None,
    security_unit_evidence: SecurityUnitEvidence | None = None,
    require_security_unit_evidence: bool = False,
    security_unit_resolution: SecurityUnitResolution | None = None,
    conversion_failure: str | None = None,
) -> PriceComparison:
    """Preserve calculation/quote/currency precedence and typed unit failures.

    ``conversion_failure`` is the reason a needed currency conversion of the quote could not be made; it replaces the
    currency mismatch the unconverted quote would show.
    """

    def unavailable(reason: str) -> PriceComparison:
        return PriceComparison("unavailable", reason, security_unit_resolution=security_unit_resolution)

    if reference_value is None:
        return unavailable("calculation_unavailable")
    if current_price is None:
        return unavailable("missing_quote")
    if reference_value <= 0:
        return unavailable("nonpositive_reference")
    if valuation_currency and current_price.currency and valuation_currency != current_price.currency:
        return unavailable(conversion_failure or "currency_mismatch")
    if require_security_unit_evidence:
        if security_unit_resolution is not None and security_unit_resolution.evidence is None:
            return unavailable(security_unit_resolution.reason.value)
        compatibility = evaluate_security_unit_compatibility(
            security_unit_evidence, filing_currency=valuation_currency, quote_currency=current_price.currency
        )
        if not compatibility.is_compatible:
            return unavailable(compatibility.reason.value)
    margin = ((reference_value - current_price.value) / reference_value) * 100.0
    if not math.isfinite(margin):
        return unavailable("nonfinite_comparison")
    return PriceComparison("available", "compatible", margin, security_unit_resolution)


def resolve_normalized_eps(  # noqa: PLR0913
    resolver: InputResolver,
    *,
    security_subject_id: str,
    security_provider_id: str,
    eps_basis: str,
    eps_override: float | None,
    as_of: datetime | None,
    use_cache: bool,
) -> InputResolutionResult:
    """Resolve normalized EPS through the injected financial-fact resolver.

    Delegates to ``resolve_three_year_average_eps`` for the
    ``three_year_average`` basis, or the single-fact ``resolve`` for
    ``fiscal_year`` and any other single-observation basis.  An explicit
    override always bypasses cache/provider.
    """
    if eps_override is not None:
        # Override bypasses cache/provider; retain the selected basis.
        request = FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=security_subject_id,
            field_name=FinancialField.EPS,
            provider_id=security_provider_id,
            basis=eps_basis,
            as_of=as_of,
        )
        return resolver.resolve(request, override=eps_override, use_cache=use_cache)

    if eps_basis == "three_year_average":
        request = FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=security_subject_id,
            field_name=FinancialField.EPS,
            provider_id=security_provider_id,
            basis="fiscal_year",
            as_of=as_of,
            observation_count=3,
        )
        return resolver.resolve_three_year_average_eps(request, use_cache=use_cache)

    # Single-observation basis (fiscal_year, etc.)
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=security_subject_id,
        field_name=FinancialField.EPS,
        provider_id=security_provider_id,
        basis=eps_basis,
        as_of=as_of,
    )
    return resolver.resolve(request, use_cache=use_cache)


def resolve_optional_quote(  # noqa: PLR0913
    resolver: InputResolver,
    *,
    security_subject_id: str,
    security_provider_id: str,
    quote_override: float | None,
    as_of: datetime | None,
    use_cache: bool,
) -> InputResolutionResult:
    """Resolve a quote without changing the resolver outcome or caller policy."""
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=security_subject_id,
        field_name=FinancialField.CURRENT_PRICE,
        provider_id=security_provider_id,
        as_of=as_of,
    )
    return resolver.resolve(request, override=quote_override, use_cache=use_cache)


def validate_profile_ticker(ticker: str, profile: InstrumentProfile | None, *, mismatch_message: str) -> None:
    """Reject accidental reuse of evidence for another requested instrument."""
    if profile is not None and profile.ticker != normalize_ticker(ticker):
        raise ValueError(mismatch_message)


def is_known_etf(profile: InstrumentProfile | None) -> bool:
    """Return whether affirmative provider evidence classifies the instrument as an ETF."""
    return (
        profile is not None and profile.kind_evidence is not None and profile.kind_evidence.kind is InstrumentKind.ETF
    )


def has_provider_backed_evidence(*inputs: ResolvedInput | None) -> bool:
    """Return whether at least one security fact carries non-override provenance."""
    return any(value is not None and value.source_kind is not SourceKind.OVERRIDE for value in inputs)


def common_currency(*inputs: ResolvedInput | None) -> str | None:
    """Return one shared known currency, or None when inputs disagree or omit it."""
    currencies = {item.currency for item in inputs if item is not None and item.currency}
    return next(iter(currencies)) if len(currencies) == 1 else None


PRICE_COMPARISON_STATUS_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "available": "price-comparison-available",
        "unavailable": "price-comparison-unavailable",
    }
)
"""The glossary term that explains each price-comparison status."""
