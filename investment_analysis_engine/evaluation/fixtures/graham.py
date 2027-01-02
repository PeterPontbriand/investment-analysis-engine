"""Deterministic Graham financial-facts provider for evaluation and tests.

Provides a small, internally coherent synthetic dataset sufficient to exercise
both Graham methods and the resolver/assembly contracts without network access.

The provider IDs are the production ones (SEC EDGAR for company facts and the
precedence cache, yfinance for the quote), so the strategies run unchanged against
the fixture; the fixture holds no AAA yield, which the strategy takes as an override. Field identifiers,
values, and series names are **synthetic fixture
identifiers** and do NOT represent verified production-provider capabilities.
Production-provider evidence belongs to Slice E1.

The provider satisfies the ``FinancialFactsProvider`` protocol:
    - ``fetch_facts(request) -> tuple[ProviderFact, ...]``
    - Empty tuple = fact unavailable.
    - ``FinancialProviderError`` = operational provider failure.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from typing import Final

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.cache import InMemoryResolvedInputCache, ResolvedInputCacheKey
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
    FinancialUnit,
    ProviderFact,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind, ResolvedInput, SourceKind
from investment_analysis_engine.data.financial.resolver import DEFAULT_CACHE_SCHEMA_VERSION
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_PROVIDER_ID,
    AnchorYearEnd,
    AnchorYearEndRequest,
    AnchorYearEndResolution,
    AnchorYearEndUnavailableReason,
)
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID

GRAHAM_FACTS_FIXTURE_ID: Final = "graham_facts"
GRAHAM_PRECEDENCE_CACHE_FIXTURE_ID: Final = "graham_precedence_cache"

# ---------------------------------------------------------------------------
# Synthetic identity constants (NOT production mappings)
# ---------------------------------------------------------------------------

SECURITY_ID: str = "SYNTH"
CURRENCY: str = "USD"

# Synthetic field identifiers
FIELD_ANNUAL_EPS: str = "fx_annual_eps"
FIELD_BVPS: str = "fx_bvps"
FIELD_QUOTE: str = "fx_quote"

# ---------------------------------------------------------------------------
# Fixed UTC timestamps
# ---------------------------------------------------------------------------

NOW = datetime(2025, 7, 1, 12, 0, tzinfo=UTC)
"""The fixed "current time" injected into the resolver clock."""

# Fiscal-year EPS periods
FY2022_START = datetime(2021, 7, 1, tzinfo=UTC)
FY2022_END = datetime(2022, 6, 30, tzinfo=UTC)
FY2022_AVAIL = datetime(2022, 9, 15, tzinfo=UTC)

FY2023_START = datetime(2022, 7, 1, tzinfo=UTC)
FY2023_END = datetime(2023, 6, 30, tzinfo=UTC)
FY2023_AVAIL = datetime(2023, 9, 14, tzinfo=UTC)

FY2024_START = datetime(2023, 7, 1, tzinfo=UTC)
FY2024_END = datetime(2024, 6, 30, tzinfo=UTC)
FY2024_AVAIL = datetime(2024, 9, 13, tzinfo=UTC)

FY2025_START = datetime(2024, 7, 1, tzinfo=UTC)
FY2025_END = datetime(2025, 6, 30, tzinfo=UTC)

# BVPS: the balance sheet of the same annual report as the latest EPS year, so both inputs come from one filing
BVPS_PERIOD_END = FY2024_END
BVPS_AVAIL = FY2024_AVAIL

# Quote
QUOTE_OBSERVED = datetime(2025, 6, 30, 16, 0, tzinfo=UTC)
QUOTE_AVAIL = datetime(2025, 6, 30, 16, 0, tzinfo=UTC)

# All happy-path retrieved_at (>= available_at per correction #1)
RETRIEVED_AT = datetime(2025, 6, 30, 17, 0, tzinfo=UTC)

# Adverse: future-published (available_at > NOW)
FUTURE_AVAIL = datetime(2025, 8, 1, tzinfo=UTC)
# retrieved_at >= available_at (temporal coherence)
FUTURE_RETRIEVED_AT = datetime(2025, 8, 1, 12, 0, tzinfo=UTC)

# ---------------------------------------------------------------------------
# Synthetic values (realistic, internally coherent)
# ---------------------------------------------------------------------------

EPS_FY2022: float = 2.10
EPS_FY2023: float = 3.40
EPS_FY2024: float = 4.20
EPS_FY2025: float = 4.80
BVPS_VALUE: float = 18.50
QUOTE_VALUE: float = 52.30
AAA_YIELD_VALUE: float = 4.15

# Golden expectation assumptions and precedence inputs
GOLDEN_EXPECTED_GROWTH: Final = 6.5
GOLDEN_GROWTH_BASE_PE: Final = 8.5
GOLDEN_GROWTH_MULTIPLIER: Final = 2.0
GOLDEN_BASELINE_AAA_YIELD: Final = 4.4
GOLDEN_PRECEDENCE_EPS_OVERRIDE: Final = 5.0
GOLDEN_PRECEDENCE_BVPS_CACHE: Final = 20.0
GOLDEN_HISTORICAL_AS_OF: Final = datetime(2024, 8, 1, 12, 0, tzinfo=UTC)


def precedence_bvps_cache() -> InMemoryResolvedInputCache:
    """Build the explicit reviewed cache evidence used by Golden case GRN-04."""
    cache = InMemoryResolvedInputCache(clock=lambda: NOW)
    cached_bvps = ResolvedInput(
        field_name=FinancialField.BVPS,
        value=GOLDEN_PRECEDENCE_BVPS_CACHE,
        source_kind=SourceKind.PROVIDER,
        resolved_at=NOW,
        units="currency_per_share",
        currency=CURRENCY,
        provider_id=SEC_PROVIDER_ID,
        provider_field=FIELD_BVPS,
        available_at=BVPS_AVAIL,
        as_of=NOW,
        retrieved_at=RETRIEVED_AT,
        observation_period_end=BVPS_PERIOD_END,
    )
    cache.put(
        ResolvedInputCacheKey(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=SECURITY_ID,
            field_name=FinancialField.BVPS,
            basis=None,
            provider_id=SEC_PROVIDER_ID,
            analysis_as_of=NOW,
            schema_version=DEFAULT_CACHE_SCHEMA_VERSION,
        ),
        cached_bvps,
    )
    return cache


@dataclass(frozen=True)
class _SyntheticAnnualReport:
    """One synthetic annual report of the fixture issuer: its fiscal year-end and when it was filed."""

    year_end: date
    filed: datetime
    accession: str


_ANNUAL_REPORTS: Final = (
    _SyntheticAnnualReport(FY2024_END.date(), FY2024_AVAIL, "0000000001-24-000001"),
    _SyntheticAnnualReport(FY2023_END.date(), FY2023_AVAIL, "0000000001-23-000001"),
    _SyntheticAnnualReport(FY2022_END.date(), FY2022_AVAIL, "0000000001-22-000001"),
)
"""The synthetic annual reports, newest first. Each fiscal year's EPS and book value come from its report."""

# ---------------------------------------------------------------------------
# Adverse-case subject IDs
# ---------------------------------------------------------------------------

SUBJECT_MISSING: str = "MISSING"
SUBJECT_ERROR: str = "ERROR"
SUBJECT_FUTURE: str = "FUTURE"
SUBJECT_INCOMPATIBLE: str = "INCOMPATIBLE"
SUBJECT_MISSING_QUOTE: str = "MISSING_QUOTE"


# ---------------------------------------------------------------------------
# FixtureFinancialFactsProvider
# ---------------------------------------------------------------------------


class FixtureFinancialFactsProvider:
    """Deterministic fixture-backed ``FinancialFactsProvider``.

    Dispatches on ``request.subject_id`` to select scenario behavior:

    - ``SYNTH``: Happy-path synthetic data.
    - ``MISSING``: Returns empty tuple (fact unavailable).
    - ``ERROR``: Raises ``FinancialProviderError``.
    - ``FUTURE``: Returns a fact whose ``available_at`` is after ``NOW``.
    - ``INCOMPATIBLE``: Returns a fact with a mismatched basis (coherence failure).
    - ``MISSING_QUOTE``: Returns happy-path required facts but no current quote.

    All data is synthetic and deterministic. No network, filesystem, or
    wall-clock dependency.
    """

    def __init__(self, *, quote_retrieved_at: datetime = NOW) -> None:
        """Anchor synthetic current-quote responses to the injected evaluation clock."""
        self._quote_retrieved_at = quote_retrieved_at
        self._scope_as_of: datetime | None = None

    @contextmanager
    def analysis_scope(
        self,
        *,
        subject_id: str,  # noqa: ARG002
        provider_id: str,  # noqa: ARG002
        as_of: datetime | None,
    ) -> Iterator[None]:
        """Hold the analysis boundary for the anchor filing, as the production adapter's snapshot does."""
        self._scope_as_of = as_of
        try:
            yield
        finally:
            self._scope_as_of = None

    def resolve_anchor_year_end(
        self,
        request: AnchorYearEndRequest,  # noqa: ARG002
    ) -> AnchorYearEndResolution:
        """Return the newest synthetic annual report filed on or before the boundary, as the anchor.

        The boundary is the scope's ``as_of``, or the injected evaluation clock without one. Every subject has the
        same synthetic filings, so a scenario differs only in the facts it returns.
        """
        boundary = self._scope_as_of or self._quote_retrieved_at
        for report in _ANNUAL_REPORTS:
            if report.filed <= boundary:
                return AnchorYearEndResolution(
                    anchor=AnchorYearEnd(
                        year_end=report.year_end,
                        accession=report.accession,
                        form="10-K",
                        filing_date=report.filed.date(),
                        filing_dates={item.accession: item.filed.date() for item in _ANNUAL_REPORTS},
                    )
                )
        return AnchorYearEndResolution(
            reason=AnchorYearEndUnavailableReason.ACCEPTED_AFTER_BOUNDARY,
            message="Every annual filing of the synthetic issuer was accepted after the boundary.",
        )

    def fetch_facts(
        self,
        request: FinancialFactRequest,
        *,
        effective_as_of: datetime,  # noqa: ARG002
    ) -> tuple[ProviderFact, ...]:
        """Return provider observations for *request*.

        Dispatches based on subject_id to select the scenario.

        Raises:
            FinancialProviderError: If subject_id is ``ERROR``.
        """
        subject = request.subject_id

        if subject == SUBJECT_MISSING:
            return ()

        if subject == SUBJECT_ERROR:
            raise FinancialProviderError(
                "Simulated fixture provider operational failure.",
                kind=ProviderFailureKind.UNREACHABLE,
                provider_id=request.provider_id,
            )

        if subject == SUBJECT_FUTURE:
            return self._future_fact(request)

        if subject == SUBJECT_INCOMPATIBLE:
            return self._incompatible_fact(request)

        if subject == SUBJECT_MISSING_QUOTE:
            return self._missing_quote_facts(request)

        # Happy path
        return self._happy_path(request)

    def _missing_quote_facts(self, request: FinancialFactRequest) -> tuple[ProviderFact, ...]:
        """Return subject-correct required facts while omitting the optional quote."""
        if request.field_name is FinancialField.CURRENT_PRICE:
            return ()
        return tuple(replace(fact, subject_id=SUBJECT_MISSING_QUOTE) for fact in self._security_facts(request))

    # ------------------------------------------------------------------
    # Happy-path data
    # ------------------------------------------------------------------

    def _happy_path(self, request: FinancialFactRequest) -> tuple[ProviderFact, ...]:
        """Return the synthetic happy-path facts for the request."""
        return self._security_facts(request)

    def _security_facts(self, request: FinancialFactRequest) -> tuple[ProviderFact, ...]:
        """Return security-subject facts."""
        if request.field_name is FinancialField.EPS:
            if request.observation_count == 3:
                return self._annual_eps_facts()
            if request.basis != "fiscal_year":
                return ()
            # A single-year request gets the newest year that was public at the boundary.
            boundary = request.as_of or NOW
            public = [fact for fact in self._annual_eps_facts() if fact.available_at and fact.available_at <= boundary]
            return tuple(public[-1:])

        if request.field_name is FinancialField.BVPS:
            return (self._bvps_fact(),)

        if request.field_name is FinancialField.CURRENT_PRICE:
            return (self._quote_fact(),)

        # Unknown field for security subject
        return ()

    # ------------------------------------------------------------------
    # Individual fact constructors
    # ------------------------------------------------------------------

    def _annual_eps_facts(self) -> tuple[ProviderFact, ...]:
        """Three completed fiscal-year EPS observations."""
        return (
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=SECURITY_ID,
                field_name=FinancialField.EPS,
                value=EPS_FY2022,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                provider_id=SEC_PROVIDER_ID,
                provider_field=FIELD_ANNUAL_EPS,
                retrieved_at=RETRIEVED_AT,
                basis="fiscal_year",
                currency=CURRENCY,
                observation_period_start=FY2022_START,
                observation_period_end=FY2022_END,
                available_at=FY2022_AVAIL,
                notes=("fixture: FY2022 annual EPS",),
            ),
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=SECURITY_ID,
                field_name=FinancialField.EPS,
                value=EPS_FY2023,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                provider_id=SEC_PROVIDER_ID,
                provider_field=FIELD_ANNUAL_EPS,
                retrieved_at=RETRIEVED_AT,
                basis="fiscal_year",
                currency=CURRENCY,
                observation_period_start=FY2023_START,
                observation_period_end=FY2023_END,
                available_at=FY2023_AVAIL,
                notes=("fixture: FY2023 annual EPS",),
            ),
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=SECURITY_ID,
                field_name=FinancialField.EPS,
                value=EPS_FY2024,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                provider_id=SEC_PROVIDER_ID,
                provider_field=FIELD_ANNUAL_EPS,
                retrieved_at=RETRIEVED_AT,
                basis="fiscal_year",
                currency=CURRENCY,
                observation_period_start=FY2024_START,
                observation_period_end=FY2024_END,
                available_at=FY2024_AVAIL,
                notes=("fixture: FY2024 annual EPS",),
            ),
        )

    def _bvps_fact(self) -> ProviderFact:
        """Provider-reported BVPS."""
        return ProviderFact(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=SECURITY_ID,
            field_name=FinancialField.BVPS,
            value=BVPS_VALUE,
            units=FinancialUnit.CURRENCY_PER_SHARE,
            provider_id=SEC_PROVIDER_ID,
            provider_field=FIELD_BVPS,
            retrieved_at=RETRIEVED_AT,
            currency=CURRENCY,
            observation_period_end=BVPS_PERIOD_END,
            available_at=BVPS_AVAIL,
            notes=("fixture: book value per share",),
        )

    def _quote_fact(self) -> ProviderFact:
        """Point-in-time quote observation."""
        return ProviderFact(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=SECURITY_ID,
            field_name=FinancialField.CURRENT_PRICE,
            value=QUOTE_VALUE,
            units=FinancialUnit.CURRENCY_PER_SHARE,
            provider_id=YFINANCE_PROVIDER_ID,
            provider_field=FIELD_QUOTE,
            retrieved_at=self._quote_retrieved_at,
            currency=CURRENCY,
            observed_at=QUOTE_OBSERVED,
            available_at=QUOTE_AVAIL,
            notes=("fixture: point-in-time quote",),
        )

    # ------------------------------------------------------------------
    # Adverse-case facts
    # ------------------------------------------------------------------

    def _future_fact(self, request: FinancialFactRequest) -> tuple[ProviderFact, ...]:
        """Return a fact with available_at after NOW (temporally ineligible).

        All FUTURE facts use ``FUTURE_RETRIEVED_AT`` to ensure
        ``retrieved_at >= available_at`` (temporal coherence), even though
        the data is in the future relative to the resolver clock.
        """
        if request.field_name is FinancialField.EPS:
            return (
                ProviderFact(
                    subject_kind=FinancialSubjectKind.SECURITY,
                    subject_id=SUBJECT_FUTURE,
                    field_name=FinancialField.EPS,
                    value=EPS_FY2025,
                    units=FinancialUnit.CURRENCY_PER_SHARE,
                    provider_id=SEC_PROVIDER_ID,
                    provider_field=FIELD_ANNUAL_EPS,
                    retrieved_at=FUTURE_RETRIEVED_AT,
                    basis="fiscal_year",
                    currency=CURRENCY,
                    observation_period_start=FY2025_START,
                    observation_period_end=FY2025_END,
                    available_at=FUTURE_AVAIL,
                    notes=("fixture: future-published adverse case",),
                ),
            )
        if request.field_name is FinancialField.BVPS:
            return (
                ProviderFact(
                    subject_kind=FinancialSubjectKind.SECURITY,
                    subject_id=SUBJECT_FUTURE,
                    field_name=FinancialField.BVPS,
                    value=BVPS_VALUE,
                    units=FinancialUnit.CURRENCY_PER_SHARE,
                    provider_id=SEC_PROVIDER_ID,
                    provider_field=FIELD_BVPS,
                    retrieved_at=FUTURE_RETRIEVED_AT,
                    currency=CURRENCY,
                    observation_period_end=BVPS_PERIOD_END,
                    available_at=FUTURE_AVAIL,
                    notes=("fixture: future-published adverse case",),
                ),
            )
        # CURRENT_PRICE and other fields
        return (
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=SUBJECT_FUTURE,
                field_name=request.field_name,
                value=QUOTE_VALUE,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                provider_id=YFINANCE_PROVIDER_ID,
                provider_field=FIELD_QUOTE,
                retrieved_at=FUTURE_RETRIEVED_AT,
                currency=CURRENCY,
                observed_at=QUOTE_OBSERVED,
                available_at=FUTURE_AVAIL,
                notes=("fixture: future-published adverse case",),
            ),
        )

    def _incompatible_fact(self, request: FinancialFactRequest) -> tuple[ProviderFact, ...]:
        """Return a fact with a mismatched basis (coherence failure)."""
        # Return a fact whose basis is "mismatched_basis" while the request
        # asks for a different basis (or None). This triggers the resolver's
        # coherence check to reject it as PROVIDER_ERROR.
        requested_basis = request.basis
        if requested_basis is None:
            # If no basis requested, use a non-None basis to trigger mismatch
            mismatched = "mismatched_basis"
        else:
            # If a basis was requested, ensure we return something different
            mismatched = "mismatched_basis" if requested_basis != "mismatched_basis" else "other"
        return (
            ProviderFact(
                subject_kind=FinancialSubjectKind.SECURITY,
                subject_id=SUBJECT_INCOMPATIBLE,
                field_name=FinancialField.EPS,
                value=EPS_FY2024,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                provider_id=SEC_PROVIDER_ID,
                provider_field=FIELD_ANNUAL_EPS,
                retrieved_at=RETRIEVED_AT,
                basis=mismatched,
                currency=CURRENCY,
                observation_period_start=FY2024_START,
                observation_period_end=FY2024_END,
                available_at=FY2024_AVAIL,
                notes=("fixture: semantically incompatible basis",),
            ),
        )
