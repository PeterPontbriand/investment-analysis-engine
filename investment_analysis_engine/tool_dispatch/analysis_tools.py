"""Registration of the production analysis tools on an existing dispatcher.

The caller supplies a mapping from tool to bound handler, so deterministic fixture composition and live production
composition use the same registration. The mapping must match ``ToolName`` in both directions.
"""

from __future__ import annotations

from collections.abc import Mapping

from investment_analysis_engine.core.strategy_errors import undeclared
from investment_analysis_engine.tool_dispatch.dispatcher import AsyncToolDispatcher
from investment_analysis_engine.tool_dispatch.tool_names import ToolName
from investment_analysis_engine.tool_dispatch.tool_runtime import AnalysisToolHandler


def register_analysis_tools(
    dispatcher: AsyncToolDispatcher,
    handlers: Mapping[ToolName, AnalysisToolHandler[object]],
) -> None:
    """Register one injected handler for every approved analysis tool.

    The mapping is checked against ``ToolName`` in both directions before anything is registered, so a
    tool without a handler, or a handler for no tool, can never leave the dispatcher partly populated.

    Args:
        dispatcher: Existing dispatcher that receives the handlers, in ``ToolName`` declaration order.
        handlers: One bound handler per approved tool.

    Raises:
        UndeclaredStrategyError: If a ``ToolName`` member has no handler, or a handler is keyed by no member.
    """
    for tool in ToolName:
        if tool not in handlers:
            raise undeclared("handler for tool", tool, handlers)
    for tool in handlers:
        if tool not in ToolName:
            raise undeclared("handler key", tool, ToolName)
    for tool in ToolName:
        dispatcher.register_tool(tool.value, handlers[tool])
