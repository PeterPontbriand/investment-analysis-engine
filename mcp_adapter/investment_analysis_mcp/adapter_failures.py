"""The adapter's own failure codes and documents.

The engine's failures reach the host unchanged. These codes are only for what the adapter itself cannot do. They are
the adapter's codes, not values of the engine's ``FailureReasonCode``.
"""

import json
from enum import StrEnum
from typing import Final

ADAPTER_FAILURE_VERSION: Final = 1
"""The shape version of the adapter's failure document."""


class AdapterFailureCode(StrEnum):
    """Why the adapter answers a tool call without the engine's document."""

    SERVICE_NOT_RUNNING = "service_not_running"
    """No engine service answers on this computer."""

    ADAPTER_NOT_SET_UP = "adapter_not_set_up"
    """The adapter has no token, or the engine no longer knows its client."""

    ENGINE_NOT_SUPPORTED = "engine_not_supported"
    """The engine does not serve the API version the adapter speaks."""

    CONFIRMATION_DECLINED = "confirmation_declined"
    """The investor did not confirm the change, so the adapter did not make it."""

    CONFIRMATION_UNAVAILABLE = "confirmation_unavailable"
    """The call would change the investor's records, and the adapter cannot ask the investor to confirm it."""

    DOCUMENT_TOO_LONG = "document_too_long"
    """The engine's document is longer than a tool may answer."""

    PERSONAL_USE_DATA_WITHHELD = "personal_use_data_withheld"
    """The whole document is data whose terms allow personal use only, and the data-use mode is ``withhold``."""

    RECORDS_HIDDEN = "records_hidden"
    """The tool reads or returns the investor's own records, and the records setting is ``hide``."""

    INVALID_TOOL_INPUT = "invalid_tool_input"
    """The host left out an input the tool needs, or gave one it does not take. The engine checks every value."""

    UNKNOWN_TOOL = "unknown_tool"
    """The host called a tool the adapter does not offer."""


def failure_document(code: AdapterFailureCode, reason: str) -> str:
    """Return the JSON text of one adapter failure."""
    document = {
        "schema_version": ADAPTER_FAILURE_VERSION,
        "status": "error",
        "source": "adapter",
        "reason_code": code.value,
        "reason": reason,
    }
    return json.dumps(document, ensure_ascii=False)
