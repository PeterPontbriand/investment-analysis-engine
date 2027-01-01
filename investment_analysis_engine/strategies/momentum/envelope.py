"""The Momentum ``--json`` document: its version and typed model.

The identifiers and enumerations the document writes are read from the strategy's ``vocabulary.py``, the one place
they are declared; this module imports nothing else from the package.
The same model backs a direct command and a ``runs show`` replay, which write the same document.
"""

from datetime import date
from typing import ClassVar, Final

from pydantic import Field

from investment_analysis_engine.core.constants import TrendStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_fields import CACHE_SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.shared_parts import DocumentPart, ExplanationPart, MetricResultPart
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.strategies.momentum.vocabulary import (
    AnalysisId,
    CrossoverState,
    MethodId,
    MomentumRSIMethod,
    PriceBasis,
    TrendRelationship,
)

DOCUMENT_SCHEMA_VERSION: Final = 17


class MomentumResultPart(DocumentPart):
    """The computed trend and metrics; each metric is null when the available history cannot support it.

    ``trend`` is the verdict (``UNKNOWN`` when the history cannot support both moving averages), never the
    document's ``status``. The document's ``status`` is ``input_unavailable`` for an ``UNKNOWN`` trend.
    """

    trend: TrendStatus
    current_price: float = Field(description="The latest closing price in the history, in the price currency.")
    price_basis: PriceBasis
    short_sma: float | None = Field(
        description=(
            "The short simple moving average of the price, in the price currency; null when the history is too short."
        )
    )
    long_sma: float | None = Field(
        description=(
            "The long simple moving average of the price, in the price currency; null when the history is too short."
        )
    )
    sma_spread: float | None = Field(
        description=("The short average minus the long average, in the price currency; null when either is null.")
    )
    sma_spread_percent: float | None = Field(
        description="The spread as a percent of the long average; null when the spread is null."
    )
    trend_relationship: TrendRelationship | None
    crossover_signal: float | None = Field(
        description=(
            "The change in the trend at the latest price: 1.0 when the short average crossed "
            "above the long average, -1.0 when it crossed below, 0.0 when it did not cross; null "
            "when it cannot be told."
        )
    )
    crossover_result: MetricResultPart | None
    crossover_state: CrossoverState | None
    rsi: MetricResultPart


class MomentumParametersPart(DocumentPart):
    """The windows and period the analysis used."""

    short_window: int = Field(description="The number of trading days of the short moving average.")
    long_window: int = Field(description="The number of trading days of the long moving average.")
    rsi_period: int = Field(description="The number of trading days of the relative strength index.")
    rsi_method: MomentumRSIMethod = Field(
        description="How the relative strength index averaged gains and losses: Wilder's method or Cutler's."
    )


class MomentumSourcePart(DocumentPart):
    """What the historical market data said about itself; every field is null when it said nothing."""

    provider: str | None = Field(
        description=("The identifier of the data source that gave the history; null when it said nothing.")
    )
    data_as_of: date | None = Field(
        description="The date of the latest price in the history, as YYYY-MM-DD; null when not known."
    )
    interval: str | None = Field(description="The length of one price bar, such as `1d`; null when not known.")
    observation_count: int | None = Field(description="The number of price bars in the history; null when not known.")
    currency: str | None = Field(description="The ISO 4217 currency code of the prices; null when not known.")
    price_adjustment: str | None = Field(
        description="How the prices are adjusted, such as for splits only; null when not known."
    )


class MomentumDataResolutionPart(DocumentPart):
    """Where the historical series came from at execution time."""

    source_kind: SourceKind
    retrieved_at: DocumentTimestamp | None = Field(
        description=(
            "When the engine read the price history from its source, as an ISO 8601 UTC "
            "timestamp; null when it was not read."
        )
    )
    cached_at: DocumentTimestamp | None = Field(
        description=(
            "When the price history was stored in the cache, as an ISO 8601 UTC timestamp; null "
            "when it was not read from the cache."
        )
    )
    resolved_at: DocumentTimestamp
    cache_schema_version: int | None = Field(description=CACHE_SCHEMA_VERSION_TEXT)


class MomentumBody(DocumentPart):
    """The keys only the Momentum document writes.

    ``result`` is null when no calculation ran; ``reason`` then says why, and ``reason_code`` names the cause where a
    code fits. For an ``UNKNOWN`` trend the result is present and ``reason`` explains the status.
    """

    reason_code: ReasonCode | None
    reason: str | None = Field(
        description=(
            "Why the run has no result, or why the trend is unknown, in words for an investor; null otherwise."
        )
    )
    explanation: ExplanationPart | None
    result: MomentumResultPart | None
    parameters: MomentumParametersPart
    source: MomentumSourcePart
    data_resolution: MomentumDataResolutionPart | None


class MomentumDocument(StrategyDocumentTail, MomentumBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Momentum document, as ``momentum --json`` and ``runs show --json`` write it.

    The shared header and tail come from :mod:`investment_analysis_engine.reporting.documents.strategy_document`.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "reason": ("source",),
            "explanation": ("source",),
            "result": ("source",),
            "source": (),
        },
        no_provider_data=frozenset({"reason_code", "parameters", "data_resolution"}),
        headline={"trend": ("result",), "rsi": ("result",)},
    )
    """The result is computed from the price history the source names."""


__all__ = [
    "DOCUMENT_SCHEMA_VERSION",
    "MomentumBody",
    "MomentumDataResolutionPart",
    "MomentumDocument",
    "MomentumParametersPart",
    "MomentumResultPart",
    "MomentumSourcePart",
]
