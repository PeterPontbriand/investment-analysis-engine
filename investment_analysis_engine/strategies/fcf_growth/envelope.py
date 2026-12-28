"""The FCF Growth ``--json`` document: its version and typed model.

The identifiers and enumerations the document writes are read from the strategy's ``vocabulary.py``, the one place
they are declared; this module imports nothing else from the package.
The same model backs a direct command and a ``runs show`` replay.

The document is the complete result plus the presentation fields (the shared header and tail, and
``result_schema_version``). Its resolved inputs are wider than the Graham family's: they carry the annual-fact
fields (fiscal year, period kind, accounting scope, capital-expenditure sign, provider fact id), so the model is this
strategy's own.
"""

from __future__ import annotations

from datetime import date
from typing import ClassVar, Final

from pydantic import Field

from investment_analysis_engine.analysis.shared.market_cap import ShareCountBasis
from investment_analysis_engine.analysis.shared.split_adjustment import AdjustmentWindow
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.provenance import (
    AccountingScope,
    CapitalExpenditureSign,
    PeriodKind,
    SourceKind,
)
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_fields import (
    AVAILABLE_AT_TEXT,
    BASIS_TEXT,
    CACHE_SCHEMA_VERSION_TEXT,
    CURRENCY_TEXT,
    FIELD_NAME_TEXT,
    FILING_CURRENCY_TEXT,
    INPUT_AS_OF_TEXT,
    INPUT_NOTES_TEXT,
    LEFT_OUT_YEARS_TEXT,
    METHOD_VERSION_TEXT,
    OBSERVED_AT_TEXT,
    PERIOD_END_TEXT,
    PERIOD_START_TEXT,
    PRICE_DATE_TEXT,
    PROVIDER_FIELD_TEXT,
    PROVIDER_ID_TEXT,
    QUOTE_CURRENCY_TEXT,
    RESULT_SCHEMA_VERSION_TEXT,
    RETRIEVED_AT_TEXT,
    SHARE_PRICE_TEXT,
    TRANSFORMATION_TEXT,
    UNITS_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import (
    DocumentPart,
    ExplainedMetricResultPart,
    ExplanationPart,
    JsonNumber,
    LeftOutYearPart,
    MetricResultPart,
    PriceConversionPart,
)
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.reporting.documents.timestamp import DocumentAsOf, DocumentTimestamp
from investment_analysis_engine.strategies.fcf_growth.vocabulary import (
    AnalysisId,
    Classification,
    FCFClassificationBasis,
    ForwardEvidenceStatus,
    ForwardPolicy,
    HistoricalHorizon,
    MethodId,
    TrendClassification,
)

DOCUMENT_SCHEMA_VERSION: Final = 19


class FCFResolvedInputPart(DocumentPart):
    """One resolved input with its full provenance, including the annual-fact fields."""

    field_name: str = Field(description=FIELD_NAME_TEXT)
    value: JsonNumber
    source_kind: SourceKind
    resolved_at: DocumentTimestamp
    origin_source_kind: SourceKind | None
    basis: str | None = Field(description=BASIS_TEXT)
    units: str | None = Field(description=UNITS_TEXT)
    currency: str | None = Field(description=CURRENCY_TEXT)
    provider_id: str | None = Field(description=PROVIDER_ID_TEXT)
    provider_field: str | None = Field(description=PROVIDER_FIELD_TEXT)
    observation_period_start: DocumentTimestamp | None = Field(description=PERIOD_START_TEXT)
    observation_period_end: DocumentTimestamp | None = Field(description=PERIOD_END_TEXT)
    observed_at: DocumentTimestamp | None = Field(description=OBSERVED_AT_TEXT)
    available_at: DocumentTimestamp | None = Field(description=AVAILABLE_AT_TEXT)
    as_of: DocumentAsOf | None = Field(description=INPUT_AS_OF_TEXT)
    retrieved_at: DocumentTimestamp | None = Field(description=RETRIEVED_AT_TEXT)
    cache_schema_version: int | None = Field(description=CACHE_SCHEMA_VERSION_TEXT)
    lineage: FCFLineagePart | None
    notes: tuple[str, ...] = Field(description=INPUT_NOTES_TEXT)
    fiscal_year: int | None = Field(
        description=("The fiscal year the value belongs to, as a four-digit year; null when it belongs to none.")
    )
    period_kind: PeriodKind | None
    accounting_scope: AccountingScope | None
    capital_expenditure_sign: CapitalExpenditureSign | None
    provider_fact_id: str | None = Field(
        description="The identifier of the fact at the data source; null when it has none."
    )


class FCFLineagePart(DocumentPart):
    """How a derived input was composed from other inputs."""

    transformation: str = Field(description=TRANSFORMATION_TEXT)
    components: tuple[FCFResolvedInputPart, ...] = Field(description="The inputs the calculation combined.")


FCFResolvedInputPart.model_rebuild()
FCFLineagePart.model_rebuild()


class FCFPolicyPart(DocumentPart):
    """The investor-selected controls of the run."""

    historical_horizon: HistoricalHorizon
    classification_basis: FCFClassificationBasis
    forward_policy: ForwardPolicy


class FCFObservationPart(DocumentPart):
    """One completed fiscal year with every component preserved."""

    fiscal_year: int = Field(description="The fiscal year of the observation, as a four-digit year.")
    period_start: DocumentTimestamp
    period_end: DocumentTimestamp
    operating_cash_flow: FCFResolvedInputPart
    normalized_capital_expenditures: FCFResolvedInputPart
    free_cash_flow: FCFResolvedInputPart
    diluted_eps: FCFResolvedInputPart
    weighted_average_diluted_shares: FCFResolvedInputPart | None
    free_cash_flow_per_diluted_share: FCFResolvedInputPart | None


class FCFForwardEvidencePart(DocumentPart):
    """The analyst-consensus forward evidence for the next two fiscal years."""

    status: ForwardEvidenceStatus
    latest_actual_eps: FCFResolvedInputPart | None
    fy1_consensus_eps: FCFResolvedInputPart | None
    fy2_consensus_eps: FCFResolvedInputPart | None
    actual_to_fy1_growth: MetricResultPart
    fy1_to_fy2_growth: MetricResultPart
    confirms_positive_growth: bool | None = Field(
        description=(
            "True when the forward estimate confirms positive growth, false when it does not; "
            "null when no estimate was read."
        )
    )


class FCFProviderAdjustmentPart(DocumentPart):
    """One provider split adjustment that scaled the share count: its ex-date, ratio and the window it fell in."""

    ex_date: date = Field(description="The ex-date of the split, as YYYY-MM-DD.")
    ratio: float = Field(description="The number of new shares for each old share (2.0 for a two-for-one split).")
    window: AdjustmentWindow


class FCFListingRenamePart(DocumentPart):
    """The two covers that show one share line renamed, with the symbols as filed."""

    anchor_accession: str = Field(description="The accession number of the anchor annual filing.")
    anchor_form: str = Field(description="The SEC form type of the anchor annual filing.")
    anchor_symbol: str = Field(description="The ticker the anchor annual filing names.")
    latest_accession: str = Field(
        description="The accession number of the latest filing that names a different ticker."
    )
    latest_form: str = Field(description="The SEC form type of the latest filing.")
    latest_symbol: str = Field(description="The ticker the latest filing names.")


class FCFListingCheckPart(DocumentPart):
    """The listing check's outcome: affirmed with the accession read, or refused with its code and reason."""

    affirmed: bool = Field(
        description=("True when the filer's own filings confirm that the ticker is a listing of the filer.")
    )
    accession: str | None = Field(
        description=("The accession number of the filing that confirms or denies the listing; null when none was read.")
    )
    reason_code: ReasonCode | None
    reason: str | None = Field(
        description="Why the listing was not confirmed, in words for an investor; null when it was."
    )
    rename: FCFListingRenamePart | None
    linked_us_ticker: str | None = Field(
        description=("The US ticker of the same company when the ticker is a Canadian listing; null otherwise.")
    )


class FCFMarketCapPart(DocumentPart):
    """Market capitalization at the boundary with the share count, price and splits behind it."""

    result: MetricResultPart
    share_count: FCFResolvedInputPart | None
    share_count_basis: ShareCountBasis | None
    share_count_date: date | None = Field(
        description="The date the share count describes, as YYYY-MM-DD; null when not known."
    )
    share_count_filing_date: date | None = Field(
        description=("The date the filing with the share count was made, as YYYY-MM-DD; null when not known.")
    )
    scaled_share_count: float | None = Field(
        description=("The share count after the adjustments for splits since its date; null when not known.")
    )
    provider_adjustments: tuple[FCFProviderAdjustmentPart, ...] = Field(
        description="The split adjustments applied to the share count, oldest first."
    )
    price: float | None = Field(description=SHARE_PRICE_TEXT)
    price_date: date | None = Field(description=PRICE_DATE_TEXT)
    form: str | None = Field(description="The SEC form type of the filing with the share count; null when not known.")
    filing_currency: str | None = Field(description=FILING_CURRENCY_TEXT)
    quote_currency: str | None = Field(description=QUOTE_CURRENCY_TEXT)
    listing_check: FCFListingCheckPart | None
    conversion: PriceConversionPart | None


class FCFBody(DocumentPart):
    """The keys only the FCF Growth document writes."""

    result_schema_version: int = Field(description=RESULT_SCHEMA_VERSION_TEXT)
    method_version: int = Field(description=METHOD_VERSION_TEXT)
    policy: FCFPolicyPart
    classification: Classification
    classification_reason_code: ReasonCode | None
    classification_reason: str | None = Field(
        description=("Why the company has its growth class, in words for an investor; null when it has none.")
    )
    explanation: ExplanationPart | None
    selected_horizon_years: int | None = Field(
        description="The number of years the growth rate covers; null when no rate was found."
    )
    selected_observation_count: int = Field(description="The number of annual observations the growth rate used.")
    used_horizon_fallback: bool = Field(
        description=("True when the method used a shorter horizon than the preferred one because data was missing.")
    )
    period_start: DocumentTimestamp | None = Field(
        description=(
            "The start of the first period the observations cover, as an ISO 8601 UTC timestamp; null when none."
        )
    )
    period_end: DocumentTimestamp | None = Field(
        description=("The end of the last period the observations cover, as an ISO 8601 UTC timestamp; null when none.")
    )
    annual_observations: tuple[FCFObservationPart, ...] = Field(
        description="The annual free cash flow observations, oldest first."
    )
    left_out_years: tuple[LeftOutYearPart, ...] = Field(description=LEFT_OUT_YEARS_TEXT)
    fcf_cagr: ExplainedMetricResultPart
    fcf_per_share_cagr: ExplainedMetricResultPart
    eps_cagr: ExplainedMetricResultPart
    trend_classification: TrendClassification
    market_capitalization: FCFMarketCapPart | None
    fcf_yield: ExplainedMetricResultPart
    forward_evidence: FCFForwardEvidencePart


class FCFDocument(StrategyDocumentTail, FCFBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The FCF Growth document, as ``fcf-growth --json`` and ``runs show --json`` write it.

    The shared header and tail come from :mod:`investment_analysis_engine.reporting.documents.strategy_document`.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "classification": ("annual_observations",),
            "classification_reason": ("annual_observations", "market_capitalization", "forward_evidence"),
            "explanation": ("annual_observations", "market_capitalization", "forward_evidence"),
            "period_start": ("annual_observations",),
            "period_end": ("annual_observations",),
            "annual_observations": (),
            "left_out_years": (SEC_PROVIDER_ID,),
            "fcf_cagr": ("annual_observations",),
            "fcf_per_share_cagr": ("annual_observations",),
            "eps_cagr": ("annual_observations",),
            "trend_classification": ("annual_observations",),
            "market_capitalization": (YFINANCE_PROVIDER_ID,),
            "fcf_yield": ("annual_observations", "market_capitalization"),
            "forward_evidence": (),
        },
        no_provider_data=frozenset(
            {
                "result_schema_version",
                "method_version",
                "policy",
                "classification_reason_code",
                "selected_horizon_years",
                "selected_observation_count",
                "used_horizon_fallback",
            }
        ),
        headline={
            "fcf_cagr": ("fcf_cagr",),
            "eps_cagr": ("eps_cagr",),
            "classification": ("classification",),
        },
    )
    """The growth rates come from the annual observations; the market capitalization takes the quoted price, which
    the part does not name a provider for."""


__all__ = [
    "DOCUMENT_SCHEMA_VERSION",
    "FCFBody",
    "FCFDocument",
    "FCFForwardEvidencePart",
    "FCFLineagePart",
    "FCFListingCheckPart",
    "FCFListingRenamePart",
    "FCFMarketCapPart",
    "FCFObservationPart",
    "FCFPolicyPart",
    "FCFProviderAdjustmentPart",
    "FCFResolvedInputPart",
]
