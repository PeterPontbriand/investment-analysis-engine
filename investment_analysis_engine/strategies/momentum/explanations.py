"""What Momentum says when a run has no result: its inputs, its cases and the case a stored run belongs to."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureRecord
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.reporting.explanations import (
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)

PRICE_HISTORY: Final = "price_history"

EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            PRICE_HISTORY: InputTexts(
                label="daily price history",
                needs=(
                    "Momentum compares a stock's recent prices with its longer-term trend, so it needs a daily price "
                    "history at least as long as the longest window in its settings."
                ),
                you_can=None,
                source_id="yfinance",
            )
        }
    ),
    general_needs="Momentum compares a stock's recent prices with its longer-term trend.",
    cases=MappingProxyType({}),
    declared=frozenset(
        {
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, PRICE_HISTORY)
                for code in (
                    ReasonCode.INSUFFICIENT_HISTORY,
                    ReasonCode.NOT_AVAILABLE_AS_OF,
                    ReasonCode.PROVIDER_NO_DATA,
                    None,
                )
            ),
            DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, PRICE_HISTORY),
        }
    ),
)


def explanation_case(
    *,
    ticker: str,
    status: CalculationStatus,
    reason_code: ReasonCode | None,
    provider_failure: ProviderFailureRecord | None,
    profile: InstrumentProfile | None,
) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the status, the reason code, the stored data-source failure and the stored
    instrument profile.
    """
    if status in (CalculationStatus.OK, CalculationStatus.INVALID_INPUT):
        return None
    if status is CalculationStatus.PROVIDER_ERROR and reason_code is None:
        reason_code = ReasonCode.PROVIDER_ERROR
    return ExplanationCase(
        status=status,
        reason_code=reason_code,
        input=PRICE_HISTORY,
        part=None,
        provider_kind=provider_failure.kind if provider_failure is not None else None,
        source_id=provider_failure.provider_id if provider_failure is not None else None,
        company=company_name(profile, ticker),
    )
