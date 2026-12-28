"""The Piotroski F-Score strategy's ``--json`` document.

It holds the document version and the typed model. The document is the complete result plus the shared header and
tail: the nine tests with their ratios and operands, the score, the industry class and the failure
that stopped a run. The identifiers and enumerations it writes come from the strategy's ``vocabulary.py`` and the
calculation.
"""

from datetime import date
from typing import ClassVar, Final

from pydantic import Field

from investment_analysis_engine.analysis.shared.applicability import IndustryClass
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_fields import (
    ACCESSION_TEXT,
    INPUT_FAILURE_NAME_TEXT,
    METHOD_VERSION_TEXT,
    RESULT_SCHEMA_VERSION_TEXT,
    UNAVAILABLE_REASON_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import (
    DocumentPart,
    ExplanationPart,
    MetricResultPart,
    ResolvedInputPart,
)
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.strategies.piotroski.vocabulary import AnalysisId, CheckOutcome, Completeness, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 9


class PiotroskiOperandPart(DocumentPart):
    """One input a test used, under the name the test gives it, with its provenance."""

    name: str = Field(description="The name the test gives the input, such as `net_income`.")
    input: ResolvedInputPart


class PiotroskiRatioPart(DocumentPart):
    """One ratio a test compared, under the name the test gives it."""

    name: str = Field(description="The name the test gives the ratio, such as `return_on_assets`.")
    result: MetricResultPart


class PiotroskiTestPart(DocumentPart):
    """One of the nine tests: its outcome, the ratios and operands behind it, and why it is unavailable."""

    number: int = Field(description="The number of the test, from 1 to 9.")
    name: str = Field(description="What the test checks, in words for an investor.")
    group: str = Field(description="The group the test belongs to, such as `Efficiency`.")
    outcome: CheckOutcome
    ratios: tuple[PiotroskiRatioPart, ...] = Field(description="The ratios the test compared.")
    operands: tuple[PiotroskiOperandPart, ...] = Field(
        description="The inputs the test used, each with where it came from."
    )
    diagnostics: tuple[str, ...] = Field(description="Notes about how the test was run, in order.")
    reason_code: ReasonCode | None
    reason: str | None = Field(description="Why the test is unavailable, in words for an investor; null when it ran.")
    explanation: ExplanationPart | None


class PiotroskiSourceFilingPart(DocumentPart):
    """A filing an operand came from and its filing date."""

    accession: str = Field(description=ACCESSION_TEXT)
    filing_date: date = Field(description="The day the filing was made, as YYYY-MM-DD.")


class PiotroskiUnavailablePart(DocumentPart):
    """Why a value is unavailable."""

    reason_code: ReasonCode
    reason: str = Field(description=UNAVAILABLE_REASON_TEXT)


class PiotroskiInputFailurePart(DocumentPart):
    """The input whose provider failure stopped the assembly, and the explanation."""

    input_name: str = Field(description=INPUT_FAILURE_NAME_TEXT)
    reason: str = Field(description="What the data source reported, in words for an investor.")


class PiotroskiBody(DocumentPart):
    """The keys only the Piotroski F-Score document writes."""

    result_schema_version: int = Field(description=RESULT_SCHEMA_VERSION_TEXT)
    method_version: int = Field(description=METHOD_VERSION_TEXT)
    reason_code: ReasonCode | None
    reason: str | None = Field(description="Why the run has no score, in words for an investor; null when it has one.")
    explanation: ExplanationPart | None
    industry_class: IndustryClass | None
    industry_class_unknown: PiotroskiUnavailablePart | None
    source_filings: tuple[PiotroskiSourceFilingPart, ...] = Field(description="The filings the inputs came from.")
    taxonomy: str | None = Field(
        description="The accounting standard of the filings, such as `us-gaap`; null when not known."
    )
    score: MetricResultPart | None
    completeness: Completeness | None
    available_count: int | None = Field(description="The number of tests that could be run; null when no test ran.")
    unavailable_tests: tuple[int, ...] = Field(description="The numbers of the tests that could not be run.")
    tests: tuple[PiotroskiTestPart, ...] = Field(description="The nine tests, in order of their numbers.")
    input_failure: PiotroskiInputFailurePart | None


class PiotroskiDocument(StrategyDocumentTail, PiotroskiBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Piotroski F-Score document, version 1.

    ``piotroski --json`` and a replay write it.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "reason": ("tests",),
            "explanation": ("tests",),
            "industry_class": (SEC_PROVIDER_ID,),
            "source_filings": (SEC_PROVIDER_ID,),
            "taxonomy": (SEC_PROVIDER_ID,),
            "score": ("tests",),
            "tests": (),
        },
        no_provider_data=frozenset(
            {
                "result_schema_version",
                "method_version",
                "reason_code",
                "industry_class_unknown",
                "completeness",
                "available_count",
                "unavailable_tests",
                "input_failure",
            }
        ),
        headline={"score": ("score",), "completeness": ("tests",)},
    )
    """The score is computed from the tests, and the tests from the filings they name."""
