"""The Altman Z-Score strategy's ``--json`` document.

It holds the document version and the typed model. The document is the complete result plus the shared header and
tail: the model, the variables with their operands, the score and zone, the market capitalization of the classic Z,
the industry class and the failure that stopped a run.
"""

from datetime import date
from typing import Final

from investment_analysis_engine.analysis.shared.applicability import IndustryClass
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.reporting.documents.shared_parts import (
    DocumentPart,
    ExplanationPart,
    MetricResultPart,
    PriceConversionPart,
    ResolvedInputPart,
)
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.strategies.altman.vocabulary import AltmanModel, AltmanZone, AnalysisId, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 2


class AltmanOperandPart(DocumentPart):
    """One input a variable used, under the name the calculation gives it, with its provenance."""

    name: str
    input: ResolvedInputPart


class AltmanVariablePart(DocumentPart):
    """One variable of the score: its ratio and the operands and notes behind it."""

    name: str
    label: str
    ratio: MetricResultPart
    operands: tuple[AltmanOperandPart, ...]
    diagnostics: tuple[str, ...]


class AltmanMarketCapPart(DocumentPart):
    """The market capitalization the classic Z used, with the price, the currencies and the conversion behind it."""

    result: MetricResultPart
    price: float | None
    price_date: date | None
    filing_currency: str | None
    quote_currency: str | None
    conversion: PriceConversionPart | None


class AltmanUnavailablePart(DocumentPart):
    """Why a value is unavailable."""

    reason_code: ReasonCode
    reason: str


class AltmanInputFailurePart(DocumentPart):
    """The input whose provider failure stopped the assembly, and the explanation."""

    input_name: str
    reason: str


class AltmanBody(DocumentPart):
    """The keys only the Altman Z-Score document writes.

    ``explanation`` is null exactly when the run's status is ``ok`` or ``invalid_input``.
    """

    result_schema_version: int
    method_version: int
    reason_code: ReasonCode | None
    reason: str | None
    explanation: ExplanationPart | None
    industry_class: IndustryClass | None
    industry_class_unknown: AltmanUnavailablePart | None
    model: AltmanModel | None
    score: MetricResultPart | None
    zone: AltmanZone | None
    variables: tuple[AltmanVariablePart, ...]
    market_capitalization: AltmanMarketCapPart | None
    input_failure: AltmanInputFailurePart | None


class AltmanDocument(StrategyDocumentTail, AltmanBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Altman Z-Score document.

    ``altman --json`` and a replay write it.
    """
