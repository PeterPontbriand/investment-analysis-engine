"""The investor's confirmation of a call that changes the investor's records.

The adapter asks the host to show the investor a yes/no form (MCP elicitation) and acts only when the investor accepts
and ticks the box. Up to protocol 2025-11-25 the adapter sends the form as a request while the call waits. From
protocol 2026-07-28 the call answers "input required" with the form, and the host calls again with the investor's
answer. Either way, any answer other than an accepted "yes" is a refusal, and a host that cannot show the form gets
none of the tools that need it.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Final

from mcp import types
from mcp.server import ServerRequestContext
from mcp.shared.exceptions import MCPError

CONFIRMATION_KEY: Final = "confirm"
"""The key of the confirmation form, in the form's schema and in the input request."""

CONFIRMATION_SCHEMA: Final[dict[str, Any]] = {
    "type": "object",
    "properties": {
        CONFIRMATION_KEY: {
            "type": "boolean",
            "title": "Make this change",
            "description": "Tick to let the assistant make this change to your investment records.",
        }
    },
    "required": [CONFIRMATION_KEY],
}
"""The form the host shows the investor: one box to tick."""

ACCEPT: Final = "accept"
"""The elicitation action of an investor who answered the form."""


class Answer(StrEnum):
    """What the investor answered."""

    CONFIRMED = "confirmed"
    """The investor accepted the form and ticked the box."""

    DECLINED = "declined"
    """The investor declined, cancelled, or did not tick the box."""

    UNAVAILABLE = "unavailable"
    """The host cannot show the form."""


@dataclass(frozen=True)
class Asked:
    """The call must answer "input required" with the form, and act when the host calls again with the answer.

    Attributes:
        result: The result that asks the host for the investor's answer.
    """

    result: types.InputRequiredResult


def call_fingerprint(name: str, arguments: Mapping[str, Any]) -> str:
    """Return a fixed text that names one call: the tool and its arguments.

    The adapter sends it with the form and accepts an answer only for the call it asked about.
    """
    text = json.dumps({"tool": name, "arguments": arguments}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def can_confirm(context: ServerRequestContext[Any]) -> bool:
    """Return whether the host declares that it can show a form to the investor."""
    capabilities = context.session.client_capabilities
    return capabilities is not None and capabilities.elicitation is not None


def _answer(response: object) -> Answer:
    """Return what one elicitation response means."""
    if not isinstance(response, types.ElicitResult) or response.action != ACCEPT:
        return Answer.DECLINED
    content = response.content or {}
    return Answer.CONFIRMED if content.get(CONFIRMATION_KEY) is True else Answer.DECLINED


async def confirm(
    context: ServerRequestContext[Any],
    params: types.CallToolRequestParams,
    message: str,
) -> Answer | Asked:
    """Ask the investor to confirm one call, and return the answer, or the result that asks for it.

    Args:
        context: The context of the tool call.
        params: The tool call, with the investor's answer when the host calls again.
        message: What the form tells the investor about the change.
    """
    if not can_confirm(context):
        return Answer.UNAVAILABLE
    fingerprint = call_fingerprint(params.name, params.arguments or {})
    if context.session.can_send_request:
        try:
            result = await context.session.elicit_form(message, CONFIRMATION_SCHEMA)
        except MCPError:
            return Answer.UNAVAILABLE
        return _answer(result)
    responses = params.input_responses or {}
    if CONFIRMATION_KEY in responses:
        if params.request_state != fingerprint:
            return Answer.DECLINED
        return _answer(responses[CONFIRMATION_KEY])
    request = types.ElicitRequest(
        params=types.ElicitRequestFormParams(message=message, requested_schema=CONFIRMATION_SCHEMA)
    )
    return Asked(types.InputRequiredResult(input_requests={CONFIRMATION_KEY: request}, request_state=fingerprint))


__all__ = ["CONFIRMATION_SCHEMA", "Answer", "Asked", "call_fingerprint", "can_confirm", "confirm"]
