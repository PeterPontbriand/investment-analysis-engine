"""The OpenAPI 3.1 description of the local API, built from the API's route table.

Every response is declared for each status code. The engine serves the description at ``GET /v1/openapi.json``, and
``scripts/generate_openapi.py`` writes the same text to ``schemas/openapi.json``, with sorted keys, two-space indent
and a trailing line feed.
"""

import json
from functools import cache
from typing import Any

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from investment_analysis_engine.api.documents import API_VERSIONS, AnalysisDocument, installed_engine_version
from investment_analysis_engine.api.routes import ROUTES, RouteSpec
from investment_analysis_engine.api.selection_forms import SelectionFormDocument
from investment_analysis_engine.application.selections import selection_schema
from investment_analysis_engine.strategy_wiring import STRATEGIES

SCOPE_EXTENSION = "x-ian-scope"
"""The operation field that names the client scope a caller must hold, as in the scopes table of the API guide."""

STATUS_DESCRIPTIONS = {
    200: "The document.",
    201: "The document of what was created.",
    202: "The refresh job was accepted; its document says where it is and the Location header names its URL.",
    400: "A rejected parameter, or a Host or Origin the server does not allow.",
    401: "No valid bearer token.",
    403: "The token does not grant the permission the endpoint needs.",
    404: (
        "No such resource or workspace, or, for a request that asks a data provider, no data provider has data for it."
    ),
    409: (
        "The stored data or the setup refuses the request: a name already in use, an entry this version cannot read, "
        "an empty watchlist to refresh, a refresh job already running, a setup the request needs that is missing, or "
        "no room for another user."
    ),
    405: "The endpoint does not accept this method.",
    429: "A data provider asked the engine to wait before asking again.",
    500: "An unexpected failure.",
    502: (
        "No data provider gave a usable answer: none could be reached, or one answered in a form the engine does "
        "not read."
    ),
    503: "The database is busy.",
}
"""What each status means, in the words of the description."""


COMMON_RESPONSE_HEADERS = {
    "Content-Language": "The tag of the locale the engine's text is in.",
    "Vary": "Names Accept-Language, and also Origin for a request from an allowed origin.",
    "Cache-Control": "no-store",
    "IAN-Workspace": "The name of the workspace the request used: default, or the one the request header named.",
    "IAN-Workspace-Kind": "The kind of that workspace: user, or sample.",
}
"""The headers every response of every operation carries, with their descriptions."""


def _reference(key_map: dict[Any, Any], models: tuple[type[BaseModel], ...]) -> dict[str, Any]:
    """Return the schema of a response: a reference, or any one of several references."""
    references = [key_map[(model, "serialization")] for model in models]
    return references[0] if len(references) == 1 else {"anyOf": references}


def _rewrite_references(node: Any, prefix: str) -> Any:
    """Return ``node`` with every ``#/$defs/X`` reference pointing at the component ``<prefix>.X`` instead."""
    if isinstance(node, dict):
        return {
            key: (
                f"#/components/schemas/{prefix}.{value.removeprefix('#/$defs/')}"
                if key == "$ref" and isinstance(value, str) and value.startswith("#/$defs/")
                else _rewrite_references(value, prefix)
            )
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [_rewrite_references(item, prefix) for item in node]
    return node


def _refine(schemas: dict[str, Any], key_map: dict[Any, Any]) -> None:
    """Name, in the documents that hold a strategy's own document or selection, the schemas they may hold.

    The analysis document's ``document`` is any strategy's document, and the selection form's ``schema`` is any
    strategy's selection schema; each is declared as a free object in the model, so the description lists the
    alternatives. A selection schema is a component of its own, with its definitions beside it.
    """
    analysis = schemas[key_map[(AnalysisDocument, "serialization")]["$ref"].rsplit("/", 1)[1]]
    analysis["properties"]["document"] = {
        "anyOf": [key_map[(item.json_envelope, "serialization")] for item in STRATEGIES],
        "description": analysis["properties"]["document"]["description"],
    }
    alternatives: list[dict[str, str]] = []
    for item in STRATEGIES:
        schema = selection_schema(item)
        name = str(schema["title"])
        for definition, body in schema.pop("$defs", {}).items():
            schemas[f"{name}.{definition}"] = _rewrite_references(body, name)
        schemas[name] = _rewrite_references(schema, name)
        alternatives.append({"$ref": f"#/components/schemas/{name}"})
    form = schemas[key_map[(SelectionFormDocument, "serialization")]["$ref"].rsplit("/", 1)[1]]
    form["properties"]["schema"] = {"anyOf": alternatives, "description": form["properties"]["schema"]["description"]}


def _operation(route: RouteSpec, key_map: dict[Any, Any]) -> dict[str, Any]:
    """Return the OpenAPI operation of one route."""
    responses: dict[str, Any] = {}
    for status, models in route.responses:
        content = (
            {"application/octet-stream": {"schema": {"type": "string", "contentMediaType": "application/octet-stream"}}}
            if route.download and status == route.success_status
            else {"application/json": {"schema": _reference(key_map, models)}}
        )
        response: dict[str, Any] = {"description": STATUS_DESCRIPTIONS[status], "content": content}
        headers: dict[str, Any] = {
            name: {"description": description, "schema": {"type": "string"}}
            for name, description in COMMON_RESPONSE_HEADERS.items()
        }
        if status == 401:
            headers["WWW-Authenticate"] = {"description": "The challenge: Bearer.", "schema": {"type": "string"}}
        if status == route.success_status and route.location is not None:
            headers["Location"] = {"description": "The job's URL.", "schema": {"type": "string"}}
        response["headers"] = headers
        responses[str(status)] = response
    operation: dict[str, Any] = {
        "operationId": route.operation_id,
        "summary": route.summary,
        SCOPE_EXTENSION: route.scope.value,
        **({"security": []} if route.open else {}),
        "parameters": [
            {
                "name": item.name,
                "in": item.location,
                "required": item.required,
                "description": item.description,
                "schema": item.schema_dict(),
            }
            for item in route.parameters
        ],
        "responses": responses,
    }
    if route.deprecated:
        operation["deprecated"] = True
    if route.request is not None:
        operation["requestBody"] = {
            "required": not route.request_optional,
            "content": {"application/json": {"schema": key_map[(route.request, "validation")]}},
        }
    return operation


@cache
def openapi_description() -> dict[str, Any]:
    """Return the OpenAPI 3.1 description of every route in the table."""
    models = list(dict.fromkeys(model for route in ROUTES for _status, group in route.responses for model in group))
    requests = list(dict.fromkeys(route.request for route in ROUTES if route.request is not None))
    key_map, definitions = models_json_schema(
        [*((model, "serialization") for model in models), *((model, "validation") for model in requests)],
        ref_template="#/components/schemas/{model}",
    )
    schemas: dict[str, Any] = dict(definitions.get("$defs", {}))
    _refine(schemas, key_map)
    paths: dict[str, Any] = {}
    for route in ROUTES:
        paths.setdefault(route.path, {})[route.method.lower()] = _operation(route, key_map)
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "Investment Analysis Engine local API",
            "version": f"{installed_engine_version()} ({', '.join(API_VERSIONS)})",
            "description": (
                "The endpoints of `ian serve` and of the engine service. Every request carries a bearer token: the "
                "per-launch token of `ian serve`, or a registered client's token. A request may name its workspace "
                "in the IAN-Workspace header; without it the request uses the workspace default. A client may send "
                "an IAN-Client header, name/version, which the engine never refuses. A client must tolerate unknown "
                "fields, unknown values and a higher schema_version."
            ),
        },
        "servers": [{"url": "http://127.0.0.1:{port}", "variables": {"port": {"default": "0"}}}],
        "security": [{"bearerAuth": []}],
        "paths": paths,
        "components": {
            "securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}},
            "schemas": schemas,
        },
    }


def openapi_text() -> str:
    """Return the canonical text of the description: sorted keys, two-space indent, trailing line feed."""
    return json.dumps(openapi_description(), indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


__all__ = ["COMMON_RESPONSE_HEADERS", "STATUS_DESCRIPTIONS", "openapi_description", "openapi_text"]
