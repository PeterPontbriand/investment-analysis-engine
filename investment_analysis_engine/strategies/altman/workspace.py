"""The Altman Z-Score strategy's workspace adapter.

It composes the instrument profile, calls the analyzer and captures the evidence.
"""

from dataclasses import dataclass
from datetime import datetime

from investment_analysis_engine.core.failure_classification import provider_failure_of
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.data.instrument_profile_cache import InstrumentProfileResolver
from investment_analysis_engine.strategies._shared.profile import compose_production_profile
from investment_analysis_engine.strategies.altman.analyzer import AltmanAnalyzer, AltmanResult
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.workspace.capture import ExecutionCapture


@dataclass(frozen=True)
class AltmanCapture:
    """The captured evidence of one Altman Z-Score execution."""

    result: AltmanResult
    profile: InstrumentProfile


def execute_altman(  # noqa: PLR0913
    analyzer: AltmanAnalyzer,
    ticker: str,
    selection: AltmanSelection,
    *,
    executed_at: datetime,
    provider: object,
    profile_cache: InstrumentProfileResolver | None = None,
) -> AltmanCapture:
    """Compose the profile and run the analyzer for ``selection``.

    Args:
        analyzer: A borrowed, already-composed analyzer.
        ticker: The normalized target ticker.
        selection: The validated selection: the boundary and the cache choice.
        executed_at: The run's single reading of the current time, taken once by the caller.
        provider: The provider used as both the primary and the Yahoo identity candidate of the profile.
        profile_cache: When supplied, resolves the profile through the durable profile cache instead of composing live.

    Returns:
        The captured native result and its profile.
    """
    profile = compose_production_profile(
        ticker, primary_provider=provider, yahoo_provider=provider, profile_cache=profile_cache
    )
    context = selection.to_analysis_context(executed_at=executed_at, instrument_profile=profile)
    return AltmanCapture(result=analyzer.run_analysis(ticker, context), profile=profile)


def from_altman_capture(capture: AltmanCapture) -> ExecutionCapture:
    """Normalize a Altman Z-Score capture.

    It passes the evidence, profile, native status and recorded provider failure.
    """
    return ExecutionCapture(
        native_evidence=capture.result,
        profile=capture.profile,
        native_status=capture.result.execution_status,
        provider_failure=provider_failure_of((capture.result.provider_failure,)),
    )
