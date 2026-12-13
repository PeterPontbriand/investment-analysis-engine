"""The engine's API operations, as `scripts/generate_operations.py` wrote them from its OpenAPI description."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib import resources
from typing import Any, Final

OPERATIONS_FILE_NAME: Final = "operations.json"
"""The generated table, shipped inside the package."""


@dataclass(frozen=True)
class Operation:
    """One operation of the engine's API and the input a tool takes for it."""

    name: str
    method: str
    path: str
    summary: str
    path_parameters: tuple[str, ...]
    query_parameters: tuple[str, ...]
    body_parameters: tuple[str, ...] | None
    input_schema: Mapping[str, Any]


def _operation(entry: Mapping[str, Any]) -> Operation:
    """Return the operation of one table entry."""
    body = entry["body_parameters"]
    return Operation(
        name=entry["name"],
        method=entry["method"],
        path=entry["path"],
        summary=entry["summary"],
        path_parameters=tuple(entry["path_parameters"]),
        query_parameters=tuple(entry["query_parameters"]),
        body_parameters=None if body is None else tuple(body),
        input_schema=entry["input_schema"],
    )


@cache
def operations() -> Mapping[str, Operation]:
    """Return every operation of the engine's API, keyed by its ``operationId``."""
    text = resources.files("investment_analysis_mcp").joinpath(OPERATIONS_FILE_NAME).read_text(encoding="utf-8")
    table = json.loads(text)
    return {entry["name"]: _operation(entry) for entry in table["operations"]}
