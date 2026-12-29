"""The Portfolio beta strategy's strict codec for its evidence."""

from pydantic import BaseModel, ConfigDict, model_validator

from investment_analysis_engine.analysis.run_models import (
    StrictJsonMapping,
    decode_with_native_identifiers,
    snapshot_by_revalidation,
)
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaResult
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    ANALYSIS_ID,
    METHOD_ID,
    METHOD_VERSION,
    RESULT_SCHEMA_VERSION,
)


class _PortfolioBetaEvidence(BaseModel):
    """Fixed native result schema, independent of presentation and codec versions."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    result: PortfolioBetaResult

    @model_validator(mode="after")
    def _validate_context(self) -> "_PortfolioBetaEvidence":
        result = self.result
        for stamp in (result.requested_as_of, result.effective_as_of):
            if stamp is not None and stamp.utcoffset() is None:
                raise ValueError("Portfolio beta result timestamps must be timezone-aware.")
        return self


def encode_portfolio_beta(evidence: PortfolioBetaResult) -> StrictJsonMapping:
    """Capture a detached finite JSON snapshot of ``evidence``, revalidating it by decoding the snapshot."""
    return snapshot_by_revalidation(_PortfolioBetaEvidence(result=evidence), decode_portfolio_beta)


def decode_portfolio_beta(payload: StrictJsonMapping) -> PortfolioBetaResult:
    """Reconstruct the evidence without any calculation, rejecting an unknown, missing or ill-typed key."""
    return decode_with_native_identifiers(
        _PortfolioBetaEvidence,
        payload,
        label="Portfolio beta",
        identifiers={"strategy_id": ANALYSIS_ID, "method_id": METHOD_ID},
        versions={"method_version": METHOD_VERSION, "schema_version": RESULT_SCHEMA_VERSION},
    ).result


def portfolio_beta_native_status(result: PortfolioBetaResult, /) -> CalculationStatus:
    """Return the status the strategy reports; the shared rule maps it to an outcome."""
    return result.execution_status
