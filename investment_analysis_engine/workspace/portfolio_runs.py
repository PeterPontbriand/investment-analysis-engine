"""The stored record of one portfolio analysis: the request, the choices made and the evidence.

A saved portfolio analysis is immutable and append-only, like an Analysis Run. Its envelope holds everything needed to
recompute the number by hand: the portfolio exactly as it was sent (every line, the cash and the return currency), the
selection the run used, and the strategy's own evidence, which the strategy's codec reads back without calculation.
The envelope knows no strategy: the evidence is strict JSON that the strategy that wrote it decodes.
"""

from datetime import datetime
from typing import ClassVar, Final, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.run_models import RunOutcome, StrictJsonMapping, _FrozenModel
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_codes import FailureReasonCode

PORTFOLIO_RUN_SCHEMA_VERSION: Final = 1
"""The portfolio run envelope version this code writes."""

SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS: Final = (1,)
"""Every portfolio run envelope version this code reads; a stored run of any other version is refused by version."""


class PortfolioAnalysisNotFoundError(ValueError):
    """No saved portfolio analysis has the requested ID."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.PORTFOLIO_ANALYSIS_NOT_FOUND


class PortfolioAnalysisRun(_FrozenModel):
    """The immutable record of one saved portfolio analysis.

    Attributes:
        portfolio_analysis_id: The ID the analysis was started with, which is the ID of its job.
        analysis_id: The strategy's analysis identifier.
        method_id: The strategy's method identifier.
        return_currency: The currency the analysis was measured in, ``USD`` or ``CAD``.
        portfolio: The request as it was sent, every field kept.
        requested_selection: The strategy's selection as run, as strict JSON; the strategy's selection class reads it.
        started_at: When the analysis began.
        completed_at: When it ended.
        requested_as_of: The point-in-time boundary the request named; ``None`` for none.
        run_schema_version: The version of this envelope.
        config_schema_version: The version of the strategy's selection.
        method_version: The version of the strategy's calculation.
        result_schema_version: The version of the strategy's result.
        evidence_codec_version: The version of the strategy's evidence encoding.
        outcome: The run outcome that the strategy's native status gives.
        native_status: The status the strategy reported.
        result_evidence: The strategy's evidence as strict JSON.
    """

    portfolio_analysis_id: UUID
    analysis_id: str = Field(min_length=1)
    method_id: str = Field(min_length=1)
    return_currency: Literal["USD", "CAD"]
    portfolio: PortfolioInput
    requested_selection: StrictJsonMapping
    started_at: AwareDatetime
    completed_at: AwareDatetime
    requested_as_of: AwareDatetime | None = None
    run_schema_version: Literal[1] = 1
    config_schema_version: int = Field(ge=1)
    method_version: int = Field(ge=1)
    result_schema_version: int = Field(ge=1)
    evidence_codec_version: int = Field(ge=1)
    outcome: RunOutcome
    native_status: CalculationStatus
    result_evidence: StrictJsonMapping

    @model_validator(mode="after")
    def _consistent(self) -> "PortfolioAnalysisRun":
        """Require the currency to match the portfolio's, the times to be in order and the outcome to fit the status."""
        if self.return_currency != self.portfolio.return_currency:
            raise ValueError("return_currency must equal the portfolio's return currency.")
        if self.completed_at < self.started_at:
            raise ValueError("completed_at must not precede started_at.")
        if RunOutcome.from_status(self.native_status) is not self.outcome:
            raise ValueError("outcome must be the outcome of native_status.")
        return self


class PortfolioAnalysisSummary(_FrozenModel):
    """One saved portfolio analysis as the list shows it: the indexed columns only, with no envelope decoded."""

    portfolio_analysis_id: UUID
    analysis_id: str
    method_id: str
    outcome: RunOutcome
    completed_at: datetime
    return_currency: str


class PortfolioAnalysisPage(_FrozenModel):
    """One page of saved portfolio analyses, newest first, and whether more follow it."""

    summaries: tuple[PortfolioAnalysisSummary, ...]
    has_more: bool


__all__ = [
    "PORTFOLIO_RUN_SCHEMA_VERSION",
    "SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS",
    "PortfolioAnalysisNotFoundError",
    "PortfolioAnalysisPage",
    "PortfolioAnalysisRun",
    "PortfolioAnalysisSummary",
]
