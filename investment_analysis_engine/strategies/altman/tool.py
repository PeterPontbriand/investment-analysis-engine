"""The Altman Z-Score strategy's analysis-tool arguments, dependencies and handler."""

from __future__ import annotations

from dataclasses import dataclass

from investment_analysis_engine.strategies._shared.tool import tool_context
from investment_analysis_engine.strategies.altman.analyzer import AltmanAnalyzer, AltmanResult
from investment_analysis_engine.tool_dispatch.analysis_tool_arguments import AnalysisToolArguments
from investment_analysis_engine.tool_dispatch.tool_runtime import ToolRuntime


class AltmanToolArguments(AnalysisToolArguments):
    """Validated arguments for the Altman Z-Score analysis."""


@dataclass(frozen=True)
class AltmanToolDependencies:
    """The injected Altman Z-Score analyzer."""

    analyzer: AltmanAnalyzer


class AltmanToolHandler:
    """Bind the Altman Z-Score analyzer and the shared runtime to the analysis tool."""

    def __init__(self, dependencies: AltmanToolDependencies, runtime: ToolRuntime) -> None:
        """Retain the injected analyzer and shared runtime."""
        self._dependencies = dependencies
        self._runtime = runtime

    def __call__(self, **raw_arguments: object) -> AltmanResult:
        """Validate the arguments and run one Altman Z-Score analysis."""
        arguments = AltmanToolArguments.model_validate(raw_arguments)
        context = tool_context(self._runtime, arguments)
        return self._dependencies.analyzer.run_analysis(ticker=arguments.ticker, context=context)
