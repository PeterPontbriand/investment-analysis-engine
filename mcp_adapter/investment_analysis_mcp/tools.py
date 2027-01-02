"""The adapter's tools: one for each chosen API operation, offered by the scopes the adapter's client holds.

A tool answers the engine's document as compact JSON text. In the data-use mode ``withhold`` the adapter first replaces
each value marked ``personal_use_only`` with null, and a second text says which ones. An engine failure reaches the
host as a tool error that carries the engine's failure document, so its ``reason_code`` reaches the model. A call that
changes the investor's records runs only after the investor confirms it. A tool that reads or returns the investor's
watchlists, saved runs or portfolio analyses is offered only when the investor turned that on.
"""

import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

import httpx2
from mcp import types
from mcp.server import ServerRequestContext

from investment_analysis_mcp.adapter_failures import AdapterFailureCode, failure_document
from investment_analysis_mcp.confirmation import Answer, Asked, confirm
from investment_analysis_mcp.connection import START_SERVICE_HINT, Connection
from investment_analysis_mcp.data_use import CHANGE_HINT, DataUse, withhold_personal_use
from investment_analysis_mcp.engine_client import EngineAnswer
from investment_analysis_mcp.operations import Operation, operations
from investment_analysis_mcp.records import RECORDS_HINT, RecordsAccess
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


def offered_tool_names(
    scopes: frozenset[Scope], *, can_confirm: bool, records: RecordsAccess = RecordsAccess.HIDE
) -> tuple[str, ...]:
    """Return the names of the tools the adapter offers with ``scopes``, in a fixed order.

    A tool that always changes the investor's records is offered only when the adapter can ask the investor to
    confirm. A tool that changes them only on request is offered either way, and refuses that request without a
    confirmation. A tool that reads or returns the investor's own records is offered only when ``records`` is
    ``share``.
    """
    return tuple(
        name
        for name, rule in TOOL_RULES.items()
        if rule.scope in scopes
        and (can_confirm or rule.change is not Change.RECORDS)
        and (records is RecordsAccess.SHARE or not rule.records)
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


def list_tools(
    scopes: frozenset[Scope], *, can_confirm: bool, records: RecordsAccess = RecordsAccess.HIDE
) -> list[types.Tool]:
    """Return the tool definitions the adapter offers with ``scopes``."""
    table = operations()
    names = offered_tool_names(scopes, can_confirm=can_confirm, records=records)
    return [tool_definition(table[name], TOOL_RULES[name]) for name in names]


def _text_result(text: str, *, is_error: bool) -> types.CallToolResult:
    """Return a tool result that holds one text."""
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=is_error)


def adapter_failure(code: AdapterFailureCode, reason: str) -> types.CallToolResult:
    """Return the tool error of one adapter failure."""
    return _text_result(failure_document(code, reason), is_error=True)


def withheld_note(paths: Sequence[str]) -> str:
    """Return the text that tells the model which values the adapter withheld, and why."""
    return (
        f"The adapter replaced {len(paths)} values with null: {', '.join(paths)}. The data provider's terms allow "
        f"these values for personal use only, and the data-use mode is withhold. {CHANGE_HINT}"
    )


def _engine_result(
    reply: EngineAnswer, *, name: str, data_use: DataUse, offered: Sequence[str]
) -> types.CallToolResult:
    """Return the engine's answer as a tool result, without personal-use data in the mode ``withhold``.

    A document too long to answer gets ``document_too_long``; a document that is personal-use data as a whole gets
    ``personal_use_data_withheld``.
    """
    document, is_error = reply.document, not reply.succeeded
    withheld: list[str] = []
    if document is not None and not is_error and data_use is DataUse.WITHHOLD:
        withholding = withhold_personal_use(document)
        if withholding.document is None:
            return adapter_failure(
                AdapterFailureCode.PERSONAL_USE_DATA_WITHHELD,
                "The data provider's terms allow this document for personal use only, and the data-use mode is "
                f"withhold. {CHANGE_HINT}",
            )
        withheld = withholding.withheld
    body = json.dumps(document, ensure_ascii=False, separators=(",", ":")) if document is not None else reply.text
    if len(body) > MAX_DOCUMENT_CHARACTERS:
        shorter = [tool for tool in SHORTER_TOOLS if tool != name and tool in offered]
        reason = f"The document has {len(body)} characters; a tool answers at most {MAX_DOCUMENT_CHARACTERS}."
        if shorter:
            reason = f"{reason} Use {' or '.join(shorter)} for a shorter form."
        return adapter_failure(AdapterFailureCode.DOCUMENT_TOO_LONG, reason)
    result = _text_result(body, is_error=is_error)
    if withheld:
        result.content.append(types.TextContent(type="text", text=withheld_note(withheld)))
    return result


def confirmation_message(name: str, arguments: Mapping[str, Any]) -> str:
    """Return what the confirmation form tells the investor about one call."""
    given = json.dumps(dict(arguments), ensure_ascii=False, sort_keys=True)
    return (
        f"The assistant asks to run {name} on the investment analysis engine with {given}. This changes your "
        "investment records. Allow it?"
    )


async def call_tool(  # noqa: PLR0911 - each return is one documented outcome of a call
    context: ServerRequestContext[Any],
    connection: Connection,
    params: types.CallToolRequestParams,
    *,
    offered: Sequence[str],
) -> types.CallToolResult | types.InputRequiredResult:
    """Call one tool and return its result, or the result that asks the host for the investor's confirmation.

    Args:
        context: The context of the tool call, through which the adapter asks for a confirmation.
        connection: The adapter's link to the engine.
        params: The tool call, as the host sends it.
        offered: The names of the tools the adapter offers to this host.
    """
    name, arguments = params.name, params.arguments
    rule = TOOL_RULES.get(name)
    if rule is not None and rule.records and connection.records is RecordsAccess.HIDE:
        return adapter_failure(
            AdapterFailureCode.RECORDS_HIDDEN,
            f"The tool {name} reads or returns the investor's own records, which the adapter does not share with "
            f"an MCP host by default. {RECORDS_HINT}",
        )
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
        answer = await confirm(context, params, confirmation_message(name, given))
        if isinstance(answer, Asked):
            return answer.result
        if answer is Answer.UNAVAILABLE:
            return adapter_failure(
                AdapterFailureCode.CONFIRMATION_UNAVAILABLE,
                "This call would change the investor's records, and the host cannot ask the investor to confirm it. "
                "Call it again without save, or make the change in the desktop application or on the command line.",
            )
        if answer is Answer.DECLINED:
            return adapter_failure(
                AdapterFailureCode.CONFIRMATION_DECLINED,
                "The investor did not confirm this change, so the adapter did not make it. Do not call it again "
                "unless the investor asks for it.",
            )
    try:
        reply = await connection.client.call(operation, given)
    except httpx2.TransportError:
        return adapter_failure(
            AdapterFailureCode.SERVICE_NOT_RUNNING, f"The engine service stopped answering. {START_SERVICE_HINT}"
        )
    return _engine_result(reply, name=name, data_use=connection.data_use, offered=offered)
