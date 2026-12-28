"""Parts that more than one strategy ``--json`` document contains.

A strategy document is one typed model in the strategy's own ``envelope.py``. The sections that several
strategies write the same way live here once: the security identity and instrument kind, a diagnostics entry,
a metric result, the conversion of a market price, and the Graham family's resolved input, quote and price
comparison. A section only one strategy writes (FCF Growth's resolved input is wider than the Graham one) stays with
that strategy.

Every field is required. An absent value is an explicit ``null``, never an omitted key, so a reader can tell "absent"
from "not written" and the generated schema lists every key. Instants are
:data:`~investment_analysis_engine.reporting.documents.timestamp.DocumentTimestamp`, which spells them as
``datetime.isoformat()`` does.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, WithJsonSchema

from investment_analysis_engine.analysis.shared.anchor_filing import AnchorFilingEvidence
from investment_analysis_engine.analysis.shared.financial_resolution import PriceComparison, PriceComparisonStatus
from investment_analysis_engine.analysis.shared.market_cap import PriceConversion
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_element import ProviderFailureInput
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureRecord
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.exchange_rate import RateFailure
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessStatus
from investment_analysis_engine.data.financial.resolution_trace import ResolutionTrace
from investment_analysis_engine.data.instrument_profile import (
    InstrumentKind,
    InstrumentKindEvidence,
    InstrumentProfile,
    InstrumentProfileDiagnostic,
)
from investment_analysis_engine.data.listing_venue import (
    ListingVenue,
    ListingVenueReading,
    VenueSource,
    read_identity_listing_venue,
    read_listing_venue,
)
from investment_analysis_engine.data.security_identity import IdentityResolutionStatus, SecurityIdentityResolution
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import (
    ACCESSION_TEXT,
    AVAILABLE_AT_TEXT,
    BASIS_TEXT,
    CACHE_SCHEMA_VERSION_TEXT,
    CURRENCY_TEXT,
    DIAGNOSTIC_FIELD_NAME_TEXT,
    DIAGNOSTIC_OUTCOME_TEXT,
    DIAGNOSTIC_STAGE_TEXT,
    FIELD_NAME_TEXT,
    INPUT_AS_OF_TEXT,
    INPUT_NOTES_TEXT,
    METRIC_REASON_TEXT,
    OBSERVED_AT_TEXT,
    PERIOD_END_TEXT,
    PERIOD_START_TEXT,
    PROVIDER_FIELD_TEXT,
    PROVIDER_ID_TEXT,
    RETRIEVED_AT_TEXT,
    TICKER_TEXT,
    TRANSFORMATION_TEXT,
    UNITS_TEXT,
)
from investment_analysis_engine.reporting.documents.timestamp import DocumentAsOf, DocumentTimestamp

JsonNumber = Annotated[
    int | float,
    WithJsonSchema({"type": "number", "description": "A finite number, written as the source value was."}),
]
"""A number written exactly as its source holds it: an integer stays ``5``, a float stays ``5.0``.

A plain ``float`` field turns an integer into a float (``5`` into ``5.0``), which would change the bytes of a
document. Only a resolved input's ``value`` is typed this way, because a caller may construct one from an integer.
"""


class DocumentPart(BaseModel):
    """The base of every part: frozen, no undeclared keys, no NaN or infinity."""

    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class ExplanationPart(DocumentPart):
    """Why a run, or a test or metric inside a run, has no result: what is needed, what was found, why, what to do.

    It is built from stored structure only. A part is null where there is nothing to say.
    """

    needs: str | None = Field(description="What the analysis needs, in words for an investor.")
    found: str | None = Field(description="What the data source gave this analysis, never what the filings contain.")
    why_no_number: str | None = Field(description="Why giving no result is the right outcome.")
    you_can: str | None = Field(description="What the investor can do, or null when nothing can be done.")
    term: Literal["unavailable-by-design"] = Field(description="The glossary term that explains the four parts.")


class ListingVenuePart(DocumentPart):
    """A listing venue: the provider's own wording and the reviewed code it maps to.

    The code is null when no reviewed table lists the provider's wording; the wording is always served.
    """

    code: ListingVenue | None
    provider_value: str = Field(description="The venue as the data source wrote it.")


class SecurityIdentityPart(DocumentPart):
    """The identity snapshot a run retains; every descriptive field is null when the provider returned none."""

    ticker: str = Field(description=TICKER_TEXT)
    instrument_name: str | None = outside_text("The instrument's name as the data provider wrote it; null when none.")
    listing_venue: ListingVenuePart | None
    issuer_identifier: str | None = Field(
        description=("The identifier of the issuer, such as an SEC CIK number; null when the data source gave none.")
    )
    instrument_identifier: str | None = Field(
        description=("The identifier of the instrument, such as a FIGI; null when the data source gave none.")
    )
    provider_id: str | None = Field(description=PROVIDER_ID_TEXT)
    resolved_at: DocumentTimestamp | None = Field(
        description=("When the identity was resolved, as an ISO 8601 UTC timestamp; null when it was not.")
    )


class InstrumentKindPart(DocumentPart):
    """The instrument-kind evidence a provider returned: the raw provider value and the reviewed kind it maps to."""

    kind: InstrumentKind | None
    provider_value: str = Field(description="The kind as the data source wrote it.")
    provider_id: str = Field(description=PROVIDER_ID_TEXT)
    resolved_at: DocumentTimestamp


class AnchorFilingPart(DocumentPart):
    """The anchor annual filing, the date its next annual report was due and whether it is stale at the boundary."""

    year_end: date = Field(description="The last day of the fiscal year the filing covers, as YYYY-MM-DD.")
    form: str = Field(description="The SEC form type of the filing, such as `10-K`.")
    accession: str = Field(description=ACCESSION_TEXT)
    filing_date: date | None = Field(description="The day the filing was made, as YYYY-MM-DD; null when not known.")
    next_report_due: date = Field(description="The day the next annual report is due, as YYYY-MM-DD.")
    stale: bool = Field(
        description=("True when that due day had passed at the boundary and no newer annual filing was found.")
    )


class LeftOutYearPart(DocumentPart):
    """One fiscal year of one field left out of a series, with the reason."""

    field: str = Field(description="The name of the field the year was left out of.")
    fiscal_year: int = Field(description="The fiscal year left out, as a four-digit year.")
    period_end: date = Field(description="The last day of the period, as YYYY-MM-DD.")
    reason_code: ReasonCode
    reason: str = Field(description="Why the year was left out, in words for an investor.")


class DiagnosticPart(DocumentPart):
    """One diagnostics entry that names no provider: a resolver event or the legacy identity entry."""

    field_name: str = Field(description=DIAGNOSTIC_FIELD_NAME_TEXT)
    stage: str = Field(description=DIAGNOSTIC_STAGE_TEXT)
    outcome: str = Field(description=DIAGNOSTIC_OUTCOME_TEXT)
    message: str = outside_text("The diagnostic message; it can quote a data provider.")


class ProviderDiagnosticPart(DocumentPart):
    """One diagnostics entry for an instrument-profile capability, which names the provider consulted."""

    field_name: str = Field(description="The capability the data source was asked for.")
    stage: str = Field(description=DIAGNOSTIC_STAGE_TEXT)
    outcome: str = Field(description=DIAGNOSTIC_OUTCOME_TEXT)
    message: str = outside_text("The diagnostic message; it can quote the data provider named in provider_id.")
    provider_id: str = Field(description=PROVIDER_ID_TEXT)


class MetricResultPart(DocumentPart):
    """One metric: its status, its value when the status is ok, and the reason it has none otherwise."""

    status: MetricStatus
    value: float | None = Field(description="The value of the metric; null when it has none.")
    reason_code: ReasonCode | None
    reason: str | None = Field(description=METRIC_REASON_TEXT)


class ExplainedMetricResultPart(MetricResultPart):
    """One metric with the explanation of why it has no value; the explanation is null when it has a value."""

    explanation: ExplanationPart | None


class PriceConversionPart(DocumentPart):
    """The conversion of a market price into the filing currency, or why a needed conversion could not be made."""

    target_currency: str = Field(description="The filing currency the price is converted into.")
    source: str = Field(description="The provider of the rate: `bank_of_canada`.")
    series: str = Field(description="The rate's series: Canadian dollars per one US dollar.")
    label: str = Field(description="How the rate is described: an indicative daily average.")
    rate: float | None = Field(description="The rate used, or null when the conversion could not be made.")
    rate_date: date | None = Field(description="The date the rate describes.")
    usable_from: date | None = Field(description="The first day a price may use the rate: the day after its date.")
    fetched_at: DocumentTimestamp | None = Field(description="When the engine read the rate.")
    converted_price: float | None = Field(
        description="The price in the filing currency, or null when no price or no rate was available."
    )
    failure: RateFailure | None = Field(
        description="Why a needed conversion could not be made, or null when it was made."
    )


def price_conversion_part(conversion: PriceConversion | None) -> PriceConversionPart | None:
    """Return the document part of a market price's conversion, or ``None`` when no conversion was needed."""
    if conversion is None:
        return None
    return PriceConversionPart.model_validate(conversion, from_attributes=True)


class QuotePart(DocumentPart):
    """The optional current-quote attempt: ``ok``, ``not_attempted`` or the status of the failed lookup."""

    status: str = Field(description="`ok`, `not_attempted`, or the status of the failed lookup.")
    reason: str | None = Field(
        description="Why no quote is available, in words for an investor; null when there is one."
    )
    provider_failure: ProviderFailureInput | None


class ResolvedInputPart(DocumentPart):
    """One method input and where it came from, as the Graham documents write it."""

    field_name: str = Field(description=FIELD_NAME_TEXT)
    value: JsonNumber
    source_kind: SourceKind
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
    resolved_at: DocumentTimestamp
    cache_schema_version: int | None = Field(description=CACHE_SCHEMA_VERSION_TEXT)
    notes: tuple[str, ...] = Field(description=INPUT_NOTES_TEXT)
    lineage: LineagePart | None


class LineagePart(DocumentPart):
    """How a derived input was composed from other inputs."""

    transformation: str = Field(description=TRANSFORMATION_TEXT)
    components: tuple[ResolvedInputPart, ...] = Field(description="The inputs the calculation combined.")


class QuoteFreshnessPart(DocumentPart):
    """How recent the quote behind a price comparison was."""

    status: QuoteFreshnessStatus = Field(description="Whether the quote was recent enough to compare with the value.")
    evaluated_at: DocumentTimestamp
    retrieved_at: DocumentTimestamp | None = Field(
        description=("When the engine read the quote, as an ISO 8601 UTC timestamp; null when no quote was read.")
    )
    retrieval_age_seconds: float | None = Field(
        description=("The age of the quote when it was checked, in seconds; null when no quote was read.")
    )
    max_retrieval_age_seconds: float = Field(
        description="The greatest age, in seconds, at which a quote counts as recent."
    )
    market_observed_at: DocumentTimestamp | None = Field(
        description=("When the market produced the quote, as an ISO 8601 UTC timestamp; null when not known.")
    )


class SecurityUnitEvidencePart(DocumentPart):
    """The evidence relating the filing's share unit to the quoted one."""

    ticker: str = Field(description=TICKER_TEXT)
    filing_unit_kind: str = Field(description="The kind of unit the filing counts shares in, such as a common share.")
    quoted_unit_kind: str = Field(description="The kind of unit the price is quoted for, such as a depositary receipt.")
    underlying_shares_per_quoted_unit: float | None = Field(
        description="The number of filing shares behind one quoted unit; null when not known."
    )
    provider_id: str = Field(description=PROVIDER_ID_TEXT)
    source: str = Field(description="Where the evidence came from.")


class SecurityUnitDocumentPart(DocumentPart):
    """One filing document that supports the share-unit evidence."""

    accession: str = Field(description=ACCESSION_TEXT)
    url: str = Field(description="The address of the filing document.")
    context_ids: tuple[str, ...] = Field(
        description="The identifiers of the filing contexts that support the evidence."
    )
    available_at: DocumentTimestamp
    retrieved_at: DocumentTimestamp
    listing_venue: ListingVenuePart | None


class SecurityUnitProvenancePart(DocumentPart):
    """The reviewed single-class inference behind the share-unit evidence."""

    mapping_id: str = Field(description="The identifier of the reviewed mapping the inference used.")
    cik: str = Field(description="The SEC CIK number of the filer, as a string of digits.")
    class_title: str = Field(description="The title of the share class the inference found in the filing.")
    documents: tuple[SecurityUnitDocumentPart, ...] = Field(
        description="The filing documents that support the inference."
    )


class PriceComparisonPart(DocumentPart):
    """The relationship between a method's value and the current price, with the evidence behind it."""

    status: PriceComparisonStatus = Field(
        description=("`available` when the price relationship could be calculated, `unavailable` when it could not.")
    )
    reason: str = Field(description="Why the relationship is available or unavailable, in words for an investor.")
    percent: float | None = Field(
        description=(
            "The margin of safety in percent, (value - price) / value x 100: positive when the "
            "price is below the value; null when unavailable."
        )
    )
    quote_freshness: QuoteFreshnessPart | None
    security_unit_evidence: SecurityUnitEvidencePart | None
    provenance: SecurityUnitProvenancePart | None


ResolvedInputPart.model_rebuild()
LineagePart.model_rebuild()

DiagnosticEntry = DiagnosticPart | ProviderDiagnosticPart
"""A diagnostics entry: the shape without a provider, or the shape with one."""


def listing_venue_part(reading: ListingVenueReading | None) -> ListingVenuePart | None:
    """Return the venue part for ``reading``, or ``None`` when the source gave no venue."""
    if reading is None:
        return None
    return ListingVenuePart(code=reading.code, provider_value=reading.provider_value)


def identity_listing_venue_part(provider_id: str | None, provider_value: str | None) -> ListingVenuePart | None:
    """Return the venue part of an identity's venue text, read with the table of the identity's provider."""
    return listing_venue_part(read_identity_listing_venue(provider_id, provider_value))


def filing_cover_venue_part(provider_value: str | None) -> ListingVenuePart | None:
    """Return the venue part of a filing cover's exchange text; a cover that states no exchange gives ``None``."""
    return listing_venue_part(read_listing_venue(VenueSource.FILING_COVER, provider_value))


def security_identity_part(ticker: str, resolution: SecurityIdentityResolution | None) -> SecurityIdentityPart:
    """Return the identity part for ``ticker``, taken from ``resolution`` when it resolved an identity.

    Raises:
        ValueError: If the ticker is blank, or the resolved identity is for another ticker.
    """
    identity = resolution.identity if resolution is not None else None
    normalized = normalize_ticker(ticker)
    if identity is not None and identity.ticker != normalized:
        raise ValueError("Security identity ticker does not match the presented analysis ticker.")
    return SecurityIdentityPart(
        ticker=normalized,
        instrument_name=identity.instrument_name if identity is not None else None,
        listing_venue=(
            identity_listing_venue_part(identity.provider_id, identity.listing_venue) if identity is not None else None
        ),
        issuer_identifier=identity.issuer_identifier if identity is not None else None,
        instrument_identifier=identity.instrument_identifier if identity is not None else None,
        provider_id=identity.provider_id if identity is not None else None,
        resolved_at=identity.resolved_at if identity is not None else None,
    )


def anchor_filing_part(evidence: AnchorFilingEvidence | None) -> AnchorFilingPart | None:
    """Return the anchor filing part for ``evidence``, or ``None`` for a strategy or a run that has none."""
    if evidence is None:
        return None
    return AnchorFilingPart(
        year_end=evidence.year_end,
        form=evidence.form,
        accession=evidence.accession,
        filing_date=evidence.filing_date,
        next_report_due=evidence.next_report_due,
        stale=evidence.stale,
    )


def instrument_kind_part(evidence: InstrumentKindEvidence | None) -> InstrumentKindPart | None:
    """Return the kind part for ``evidence``, or ``None`` when no provider returned any."""
    if evidence is None:
        return None
    return InstrumentKindPart(
        kind=evidence.kind,
        provider_value=evidence.provider_value,
        provider_id=evidence.provider_id,
        resolved_at=evidence.resolved_at,
    )


def instrument_kind_part_of(profile: InstrumentProfile | None) -> InstrumentKindPart | None:
    """Return the kind part for a profile's kind evidence, or ``None`` without a profile or evidence."""
    return instrument_kind_part(profile.kind_evidence if profile is not None else None)


def provider_diagnostic_part(item: InstrumentProfileDiagnostic) -> ProviderDiagnosticPart:
    """Return the diagnostics entry for one instrument-profile capability attempt."""
    return ProviderDiagnosticPart(
        field_name=item.capability.value,
        stage="provider",
        outcome=item.status.value,
        message=item.message,
        provider_id=item.provider_id,
    )


def profile_diagnostic_parts(profile: InstrumentProfile | None) -> list[DiagnosticEntry]:
    """Return one entry per profile capability attempt, in order; none without a profile."""
    if profile is None:
        return []
    return [provider_diagnostic_part(item) for item in profile.diagnostics]


def identity_diagnostic_parts(
    profile: InstrumentProfile | None, resolution: SecurityIdentityResolution | None
) -> list[DiagnosticEntry]:
    """Return the one legacy identity entry, only when there is no profile and the lookup did not resolve."""
    if profile is None and resolution is not None and resolution.status is not IdentityResolutionStatus.RESOLVED:
        return [
            DiagnosticPart(
                field_name="security_identity",
                stage="provider",
                outcome=resolution.status.value,
                message=resolution.message,
            )
        ]
    return []


def trace_parts(trace: ResolutionTrace) -> list[DiagnosticEntry]:
    """Return one entry per resolver event, in order."""
    return [
        DiagnosticPart(
            field_name=event.field_name, stage=event.stage.value, outcome=event.outcome.value, message=event.message
        )
        for event in trace.events
    ]


def metric_result_part(metric: MetricResult) -> MetricResultPart:
    """Return the part for one metric result."""
    return MetricResultPart(
        status=metric.status, value=metric.value, reason_code=metric.reason_code, reason=metric.reason
    )


def resolved_input_part(value: ResolvedInput | None) -> ResolvedInputPart | None:
    """Return the part for one resolved input, with its lineage nested, or ``None`` for an absent input."""
    if value is None:
        return None
    lineage = (
        None
        if value.lineage is None
        else LineagePart(
            transformation=value.lineage.transformation,
            components=tuple(
                part for component in value.lineage.components if (part := resolved_input_part(component)) is not None
            ),
        )
    )
    return ResolvedInputPart(
        field_name=value.field_name,
        value=value.value,
        source_kind=value.source_kind,
        origin_source_kind=value.origin_source_kind,
        basis=value.basis,
        units=value.units,
        currency=value.currency,
        provider_id=value.provider_id,
        provider_field=value.provider_field,
        observation_period_start=value.observation_period_start,
        observation_period_end=value.observation_period_end,
        observed_at=value.observed_at,
        available_at=value.available_at,
        as_of=value.as_of,
        retrieved_at=value.retrieved_at,
        resolved_at=value.resolved_at,
        cache_schema_version=value.cache_schema_version,
        notes=value.notes,
        lineage=lineage,
    )


def quote_part(
    current_price: ResolvedInput | None,
    status: CalculationStatus | None,
    reason: str | None,
    failure: ProviderFailureRecord | None = None,
) -> QuotePart:
    """Return the quote-attempt part: the failed lookup's status, ``ok`` for a quote, else ``not_attempted``.

    ``failure`` is the kind and provider of a failed lookup whose adapter classified it.
    """
    if status is not None:
        element = (
            None
            if failure is None
            else ProviderFailureInput(input=failure.input, provider_id=failure.provider_id, kind=failure.kind)
        )
        return QuotePart(status=status.value, reason=reason, provider_failure=element)
    if current_price is not None:
        return QuotePart(status="ok", reason=None, provider_failure=None)
    return QuotePart(status="not_attempted", reason=None, provider_failure=None)


def price_comparison_part(comparison: PriceComparison | None) -> PriceComparisonPart | None:
    """Return the part for a price comparison, or ``None`` when none was made."""
    if comparison is None:
        return None
    resolution = comparison.security_unit_resolution
    evidence = resolution.evidence if resolution is not None else None
    provenance = resolution.provenance if resolution is not None else None
    freshness = comparison.quote_freshness
    return PriceComparisonPart(
        status=comparison.status,
        reason=comparison.reason,
        percent=comparison.percent,
        quote_freshness=None
        if freshness is None
        else QuoteFreshnessPart(
            status=freshness.status,
            evaluated_at=freshness.evaluated_at,
            retrieved_at=freshness.retrieved_at,
            retrieval_age_seconds=freshness.retrieval_age_seconds,
            max_retrieval_age_seconds=freshness.max_retrieval_age_seconds,
            market_observed_at=freshness.market_observed_at,
        ),
        security_unit_evidence=None
        if evidence is None
        else SecurityUnitEvidencePart(
            ticker=evidence.ticker,
            filing_unit_kind=evidence.filing_unit_kind.value,
            quoted_unit_kind=evidence.quoted_unit_kind.value,
            underlying_shares_per_quoted_unit=evidence.underlying_shares_per_quoted_unit,
            provider_id=evidence.provider_id,
            source=evidence.source,
        ),
        provenance=None
        if provenance is None
        else SecurityUnitProvenancePart(
            mapping_id=provenance.mapping_id,
            cik=provenance.cik,
            class_title=provenance.class_title,
            documents=tuple(
                SecurityUnitDocumentPart(
                    accession=item.accession,
                    url=item.url,
                    context_ids=item.context_ids,
                    available_at=item.available_at,
                    retrieved_at=item.retrieved_at,
                    listing_venue=filing_cover_venue_part(item.listing_venue),
                )
                for item in provenance.documents
            ),
        ),
    )


class UnreadableEntryDocument(DocumentPart):
    """The first entry of a watchlist that this version cannot read, and why."""

    entry_id: UUID = Field(
        description="The entry's stable ID, which DELETE /v1/watchlists/{watchlist_id}/entries/{entry_id} takes."
    )
    entry_number: int = Field(description="The 1-based position of the entry.")
    ticker: str = Field(description=TICKER_TEXT)
    method_id: str = Field(description="The method identifier as stored; this version may no longer declare it.")
    reason: str = Field(description="The state of the entry, in words for a person. It names no command.")
