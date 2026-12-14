"""The specimen's ``--json`` document: its version and typed model."""

from typing import ClassVar, Final

from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_parts import DocumentPart, ExplanationPart
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from tests.specimen.vocabulary import AnalysisId, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 4


class SpecimenResultPart(DocumentPart):
    """The computed value, its input and the multiplier applied."""

    value: float
    multiplier: float
    scaled: float


class SpecimenBody(DocumentPart):
    """The keys only the specimen document writes."""

    explanation: ExplanationPart | None
    result: SpecimenResultPart


class SpecimenDocument(StrategyDocumentTail, SpecimenBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The specimen document, as ``specimen-test --json`` and a replay write it."""

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={"explanation": ("result",), "result": ()},
        headline={"scaled": ("result",)},
    )
    """The specimen holds no provider data; the result names none, and the explanation is about the result."""
