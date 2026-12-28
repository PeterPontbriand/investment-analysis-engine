"""The Market beta strategy's analysis-tool arguments, dependencies and handler."""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import Field, field_validator, model_validator

from investment_analysis_engine.strategies._shared.tool import tool_context
from investment_analysis_engine.strategies.market_beta.analyzer import (
    MarketBetaAnalyzer,
    MarketBetaConfig,
    MarketBetaResult,
)
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings
from investment_analysis_engine.strategies.market_beta.vocabulary import (
    MAX_PERIODS,
    MIN_MINIMUM_PERIODS,
    MIN_PERIODS,
    RETURN_CURRENCIES,
)
from investment_analysis_engine.tool_dispatch.analysis_tool_arguments import AnalysisToolArguments
from investment_analysis_engine.tool_dispatch.tool_runtime import ToolRuntime

_OMIT_TO_USE_CONFIGURED = "Omit to use the configured value."


class MarketBetaToolArguments(AnalysisToolArguments):
    """Validated arguments for the Market beta analysis."""

    periods: int | None = Field(default=None, ge=MIN_PERIODS, le=MAX_PERIODS, description=_OMIT_TO_USE_CONFIGURED)
    minimum_periods: int | None = Field(
        default=None, ge=MIN_MINIMUM_PERIODS, le=MAX_PERIODS, description=_OMIT_TO_USE_CONFIGURED
    )
    benchmark: str | None = Field(
        default=None, description="The benchmark ticker; omit for the default of the return currency."
    )
    return_currency: str | None = Field(
        default=None,
        description=f"{' or '.join(RETURN_CURRENCIES)}; omit for the instrument's quote currency.",
    )

    @field_validator("benchmark", "return_currency")
    @classmethod
    def _normalize(cls, value: str | None) -> str | None:
        """Return the value trimmed and in upper case; reject an empty one."""
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("must not be empty.")
        return normalized

    @model_validator(mode="after")
    def _require_supported_currency(self) -> MarketBetaToolArguments:
        """Require a return currency the Bank of Canada rate converts."""
        if self.return_currency is not None and self.return_currency not in RETURN_CURRENCIES:
            raise ValueError(f"return_currency must be {' or '.join(RETURN_CURRENCIES)}.")
        return self


@dataclass(frozen=True)
class MarketBetaToolDependencies:
    """The injected Market beta analyzer and the configured values that fill omitted arguments."""

    analyzer: MarketBetaAnalyzer
    settings: MarketBetaSettings


class MarketBetaToolHandler:
    """Bind the Market beta analyzer and the shared runtime to the analysis tool."""

    def __init__(self, dependencies: MarketBetaToolDependencies, runtime: ToolRuntime) -> None:
        """Retain the injected analyzer and shared runtime."""
        self._dependencies = dependencies
        self._runtime = runtime

    def __call__(self, **raw_arguments: object) -> MarketBetaResult:
        """Validate the arguments and run one Market beta analysis."""
        arguments = MarketBetaToolArguments.model_validate(raw_arguments)
        configured = self._dependencies.settings
        config = MarketBetaConfig(
            periods=configured.periods if arguments.periods is None else arguments.periods,
            minimum_periods=(
                configured.minimum_periods if arguments.minimum_periods is None else arguments.minimum_periods
            ),
            benchmark=arguments.benchmark,
            return_currency=arguments.return_currency,
        )
        context = tool_context(self._runtime, arguments)
        return self._dependencies.analyzer.run_analysis(ticker=arguments.ticker, context=context, config=config)
