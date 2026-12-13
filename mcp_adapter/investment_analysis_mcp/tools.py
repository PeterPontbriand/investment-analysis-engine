"""The adapter's tools: one for each chosen API operation, offered by the scopes the adapter's client holds.

A tool answers the engine's document as compact JSON text, unchanged. An engine failure reaches the host as a tool
error that carries the engine's failure document, so its ``reason_code`` reaches the model.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

import httpx2
from mcp import types

from investment_analysis_mcp.adapter_failures import AdapterFailureCode, failure_document
from investment_analysis_mcp.connection import START_SERVICE_HINT, Connection
from investment_analysis_mcp.operations import Operation, operations
from investment_analysis_mcp.tool_selection import TOOL_RULES, Change, Scope, ToolRule

MAX_DOCUMENT_CHARACTERS: Final = 60_000
"""The longest document text a tool answers. A longer one gets ``document_too_long``."""

SHORTER_TOOLS: Final = ("get_run_overview", "get_run_text")
"""The tools that answer a shorter form of a saved run."""


def needs_confirmation(rule: ToolRule, arguments: Mapping[str, Any]) -> bool:
    """Return whether a call changes the investor's records, so that the investor must confirm it first."""
    if rule.change is Change.RECORDS:
        return True
    if rule.change is Change.RECORDS_WHEN_SAVED:
        return arguments.get("save") is True
    return False


def offered_tool_names(scopes: frozenset[Scope], *, can_confirm: bool) -> tuple[str, ...]:
    """Return the names of the tools the adapter offers with ``scopes``, in a fixed order.

    A tool that always changes the investor's records is offered only when the adapter can ask the investor to
    confirm. A tool that changes them only on request is offered either way, and refuses that request without a
    confirmation.
    """
    return tuple(
        name
        for name, rule in TOOL_RULES.items()
        if rule.scope in scopes and (can_confirm or rule.change is not Change.RECORDS)
    )


def input_problem(operation: Operation, arguments: Mapping[str, Any]) -> str | None:
    """Return why ``arguments`` cannot form a request to ``operation``, or ``None`` when they can.

    The adapter checks only the names: a required input that is missing, and an input the tool does not take. The
    engine checks every value and answers its own failure.
    """
    properties = operation.input_schema.get("properties", {})
    unknown = sorted(set(arguments) - set(properties))
    if unknown:
        return f"The tool {operation.name} takes no input named {', '.join(unknown)}."
    missing = [field for field in operation.input_schema.get("required", []) if arguments.get(field) is None]
    if missing:
        return f"The tool {operation.name} needs the input {', '.join(missing)}."
    return None


def tool_definition(operation: Operation, rule: ToolRule) -> types.Tool:
    """Return the MCP tool that calls ``operation``."""
    read_only = rule.change is Change.NOTHING
    annotations = types.ToolAnnotations(
        read_only_hint=read_only,
        destructive_hint=None if read_only else rule.destructive,
        open_world_hint=rule.change is Change.CACHE or operation.name == "analyze",
    )
    return types.Tool(
        name=operation.name,
        description=operation.summary,
        input_schema=dict(operation.input_schema),
        annotations=annotations,
    )


def list_tools(scopes: frozenset[Scope], *, can_confirm: bool) -> list[types.Tool]:
    """Return the tool definitions the adapter offers with ``scopes``."""
    table = operations()
    return [
        tool_definition(table[name], TOOL_RULES[name]) for name in offered_tool_names(scopes, can_confirm=can_confirm)
    ]


def _text_result(text: str, *, is_error: bool) -> types.CallToolResult:
    """Return a tool result that holds one text."""
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=is_error)


def adapter_failure(code: AdapterFailureCode, reason: str) -> types.CallToolResult:
    """Return the tool error of one adapter failure."""
    return _text_result(failure_document(code, reason), is_error=True)


def _engine_result(document: Any, text: str, *, is_error: bool, name: str) -> types.CallToolResult:
    """Return the engine's answer as a tool result, or ``document_too_long`` when it is too long to answer."""
    body = json.dumps(document, ensure_ascii=False, separators=(",", ":")) if document is not None else text
    if len(body) > MAX_DOCUMENT_CHARACTERS:
        shorter = [tool for tool in SHORTER_TOOLS if tool != name]
        return adapter_failure(
            AdapterFailureCode.DOCUMENT_TOO_LONG,
            f"The document has {len(body)} characters; a tool answers at most {MAX_DOCUMENT_CHARACTERS}. "
            f"Use {' or '.join(shorter)} for a shorter form.",
        )
    return _text_result(body, is_error=is_error)


async def call_tool(
    connection: Connection, name: str, arguments: Mapping[str, Any] | None, *, offered: Sequence[str]
) -> types.CallToolResult:
    """Call one tool and return its result.

    Args:
        connection: The adapter's link to the engine.
        name: The tool's name.
        arguments: The tool's input, as the host sends it.
        offered: The names of the tools the adapter offers in this session.
    """
    if name not in offered:
        return adapter_failure(AdapterFailureCode.UNKNOWN_TOOL, f"The adapter offers no tool named {name}.")
    if connection.problem is not None or connection.client is None:
        problem = connection.problem
        code = problem.code if problem is not None else AdapterFailureCode.SERVICE_NOT_RUNNING
        reason = problem.reason if problem is not None else START_SERVICE_HINT
        return adapter_failure(code, reason)
    given = dict(arguments or {})
    operation = operations()[name]
    problem_text = input_problem(operation, given)
    if problem_text is not None:
        return adapter_failure(AdapterFailureCode.INVALID_TOOL_INPUT, problem_text)
    if needs_confirmation(TOOL_RULES[name], given):
        return adapter_failure(
            AdapterFailureCode.CONFIRMATION_UNAVAILABLE,
            "This call would change the investor's records, and the adapter cannot ask the investor to confirm it. "
            "Call it again without save, or make the change in the desktop application or on the command line.",
        )
    try:
        answer = await connection.client.call(operation, given)
    except httpx2.TransportError:
        return adapter_failure(
            AdapterFailureCode.SERVICE_NOT_RUNNING, f"The engine service stopped answering. {START_SERVICE_HINT}"
        )
    return _engine_result(answer.document, answer.text, is_error=not answer.succeeded, name=name)
