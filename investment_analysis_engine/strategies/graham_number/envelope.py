"""The Graham Number ``--json`` document: its version and typed model.

The identifiers and enumerations the document writes are read from the strategy's ``vocabulary.py``, the one place
they are declared; this module imports nothing else from the package.
The same model backs a direct command and a ``runs show`` replay, which write the same document.
"""

from typing import ClassVar, Final, Self

from pydantic import Field, model_validator

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_fields import LEFT_OUT_YEARS_TEXT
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
from investment_analysis_engine.strategies.graham_number.vocabulary import AnalysisId, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 17


class GrahamNumberResultPart(DocumentPart):
    """The computed ceiling; null unless the calculation succeeded."""

    maximum_indicated_price: float | None = Field(
        description=(
            "The highest price one share could have under the Graham number, in the filing "
            "currency; null when it cannot be computed."
        )
    )
    margin_of_safety_percent: float | None = Field(
        description=(
            "The margin of safety in percent, (number - price) / number x 100: positive when the "
            "price is below the number; null when there is no price."
        )
    )


class GrahamNumberInputsPart(DocumentPart):
    """The inputs the method needs, each null when it could not be resolved."""

    eps: ResolvedInputPart | None
    bvps: ResolvedInputPart | None
    current_price: ResolvedInputPart | None


class GrahamNumberBody(DocumentPart):
    """The keys only the Graham Number document writes."""

    price_comparison: PriceComparisonPart | None
    reason_code: ReasonCode | None
    reason: str | None = Field(description="Why the run has no value, in words for an investor; null when it has one.")
    explanation: ExplanationPart | None
    result: GrahamNumberResultPart
    inputs: GrahamNumberInputsPart
    left_out_years: tuple[LeftOutYearPart, ...] = Field(description=LEFT_OUT_YEARS_TEXT)
    quote: QuotePart


class GrahamNumberDocument(StrategyDocumentTail, GrahamNumberBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Graham Number document, as ``graham-number --json`` and ``runs show --json`` write it.

    The shared header and tail come from :mod:`investment_analysis_engine.reporting.documents.strategy_document`.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "price_comparison": ("result.maximum_indicated_price", "inputs.current_price"),
            "reason": ("inputs",),
            "explanation": ("inputs",),
            "result.maximum_indicated_price": ("inputs.eps", "inputs.bvps"),
            "result.margin_of_safety_percent": ("result.maximum_indicated_price", "inputs.current_price"),
            "inputs": (),
            "left_out_years": (SEC_PROVIDER_ID,),
        },
        no_provider_data=frozenset({"reason_code", "quote"}),
        headline={
            "maximum_indicated_price": ("result.maximum_indicated_price",),
            "margin_of_safety": ("result.margin_of_safety_percent", "price_comparison"),
        },
    )
    """The Graham Number is computed from earnings and book value; its margin of safety also takes the price."""

    @model_validator(mode="after")
    def _check_reason_code_follows_status(self) -> Self:
        """Require ``reason_code`` to be null exactly when ``status`` is ``ok``."""
        if (self.reason_code is None) is (self.status is not CalculationStatus.OK):
            raise ValueError("reason_code is null exactly when status is ok.")
        return self


__all__ = [
    "DOCUMENT_SCHEMA_VERSION",
    "GrahamNumberBody",
    "GrahamNumberDocument",
    "GrahamNumberInputsPart",
    "GrahamNumberResultPart",
]
