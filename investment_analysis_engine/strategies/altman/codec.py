"""The Altman Z-Score strategy's strict codec for its evidence."""

from pydantic import BaseModel, ConfigDict, model_validator

from investment_analysis_engine.analysis.run_models import (
    StrictJsonMapping,
    decode_with_native_identifiers,
    snapshot_by_revalidation,
)
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.tickers import is_normalized_ticker
from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.vocabulary import (
    ANALYSIS_ID,
    METHOD_ID,
    METHOD_VERSION,
    RESULT_SCHEMA_VERSION,
)


class _AltmanEvidence(BaseModel):
    """Fixed native result schema, independent of presentation and codec versions."""

    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    result: AltmanResult

    @model_validator(mode="after")
    def _validate_context(self) -> "_AltmanEvidence":
        result = self.result
        if not is_normalized_ticker(result.ticker):
            raise ValueError("Altman evidence requires a normalized ticker.")
        for stamp in (result.requested_as_of, result.effective_as_of):
            if stamp is not None and stamp.utcoffset() is None:
                raise ValueError("Altman result timestamps must be timezone-aware.")
        return self


def encode_altman(evidence: AltmanResult) -> StrictJsonMapping:
    """Capture a detached finite JSON snapshot of ``evidence``, revalidating it by decoding the snapshot."""
    return snapshot_by_revalidation(_AltmanEvidence(result=evidence), decode_altman)


def decode_altman(payload: StrictJsonMapping) -> AltmanResult:
    """Reconstruct the evidence without any calculation, rejecting an unknown, missing or ill-typed key."""
    return decode_with_native_identifiers(
        _AltmanEvidence,
        payload,
        label="Altman",
        identifiers={"strategy_id": ANALYSIS_ID, "method_id": METHOD_ID},
        versions={"method_version": METHOD_VERSION, "schema_version": RESULT_SCHEMA_VERSION},
    ).result


def altman_native_status(result: AltmanResult, /) -> CalculationStatus:
    """Return the status the strategy reports; the shared rule maps it to an outcome."""
    return result.execution_status


def altman_ticker(result: AltmanResult, /) -> str:
    """Return the ticker the evidence is about, which must equal its run envelope's ticker."""
    return result.ticker
