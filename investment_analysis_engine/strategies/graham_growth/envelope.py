"""The Graham Growth ``--json`` document: its version and typed model.

The identifiers and enumerations the document writes are read from the strategy's ``vocabulary.py``, the one place
they are declared; this module imports nothing else from the package.
The same model backs a direct command and a ``runs show`` replay, which write the same document.
"""

from typing import ClassVar, Final, Self

from pydantic import model_validator

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_parts import (
    DocumentPart,
    ExplanationPart,
    LeftOutYearPart,
    PriceComparisonPart,
    QuotePart,
    ResolvedInputPart,
)
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.strategies.graham_growth.vocabulary import AnalysisId, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 17


class GrahamGrowthResultPart(DocumentPart):
    """The computed value; null unless the calculation succeeded."""

    growth_value: float | None
    margin_of_safety_percent: float | None


class GrahamGrowthInputsPart(DocumentPart):
    """The inputs the method needs, each null when it could not be resolved."""

    eps: ResolvedInputPart | None
    expected_growth: ResolvedInputPart | None
    current_aaa_yield: ResolvedInputPart | None
    current_price: ResolvedInputPart | None


class GrahamGrowthAssumptionsPart(DocumentPart):
    """The method assumptions the calculation used."""

    base_pe: float
    growth_multiplier: float
    baseline_aaa_yield: float


class GrahamGrowthBody(DocumentPart):
    """The keys only the Graham Growth document writes."""

    price_comparison: PriceComparisonPart | None
    reason_code: ReasonCode | None
    reason: str | None
    explanation: ExplanationPart | None
    result: GrahamGrowthResultPart
    inputs: GrahamGrowthInputsPart
    left_out_years: tuple[LeftOutYearPart, ...]
    method_assumptions: GrahamGrowthAssumptionsPart
    quote: QuotePart


class GrahamGrowthDocument(StrategyDocumentTail, GrahamGrowthBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Graham Growth document, version 12, as ``graham-growth --json`` and ``runs show --json`` write it.

    The shared header and tail come from :mod:`investment_analysis_engine.reporting.documents.strategy_document`.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "price_comparison": ("result.growth_value", "inputs.current_price"),
            "reason": ("inputs",),
            "explanation": ("inputs",),
            "result.growth_value": ("inputs.eps", "inputs.expected_growth", "inputs.current_aaa_yield"),
            "result.margin_of_safety_percent": ("result.growth_value", "inputs.current_price"),
            "inputs": (),
            "left_out_years": (SEC_PROVIDER_ID,),
        },
        no_provider_data=frozenset({"reason_code", "method_assumptions", "quote"}),
        headline={
            "intrinsic_value": ("result.growth_value",),
            "margin_of_safety": ("result.margin_of_safety_percent", "price_comparison"),
        },
    )
    """The intrinsic value is computed from earnings, growth and the bond yield; its margin also takes the price."""

    @model_validator(mode="after")
    def _check_reason_code_follows_status(self) -> Self:
        """Require ``reason_code`` to be null exactly when ``status`` is ``ok``."""
        if (self.reason_code is None) is (self.status is not CalculationStatus.OK):
            raise ValueError("reason_code is null exactly when status is ok.")
        return self


__all__ = [
    "DOCUMENT_SCHEMA_VERSION",
    "GrahamGrowthAssumptionsPart",
    "GrahamGrowthBody",
    "GrahamGrowthDocument",
    "GrahamGrowthInputsPart",
    "GrahamGrowthResultPart",
]
