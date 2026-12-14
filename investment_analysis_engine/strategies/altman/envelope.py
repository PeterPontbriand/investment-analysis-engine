"""The Altman Z-Score strategy's ``--json`` document.

It holds the document version and the typed model. The document is the complete result plus the shared header and
tail: the model, the variables with their operands, the score and zone, the market capitalization of the classic Z,
the industry class and the failure that stopped a run.
"""

from datetime import date
from typing import ClassVar, Final

from investment_analysis_engine.analysis.shared.applicability import IndustryClass
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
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

DOCUMENT_SCHEMA_VERSION: Final = 3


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

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "reason": ("variables", "market_capitalization"),
            "explanation": ("variables", "market_capitalization"),
            "industry_class": (SEC_PROVIDER_ID,),
            "model": ("industry_class",),
            "score": ("variables", "market_capitalization"),
            "zone": ("score",),
            "variables": (),
            "market_capitalization": (SEC_PROVIDER_ID, YFINANCE_PROVIDER_ID),
        },
        no_provider_data=frozenset(
            {"result_schema_version", "method_version", "reason_code", "industry_class_unknown", "input_failure"}
        ),
        headline={"score": ("score",), "zone": ("zone",), "model": ("model",)},
    )
    """The score is computed from the variables and the market capitalization, which takes the quoted price and the
    filed share count without naming their providers."""
