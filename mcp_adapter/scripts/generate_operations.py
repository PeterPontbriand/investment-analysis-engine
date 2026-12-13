"""Generate the MCP adapter's operation table from the engine's OpenAPI description.

The table holds one entry for each operation of ``schemas/openapi.json``: its method, path, summary, the names of its
path, query and body inputs, and one JSON Schema that joins them as a tool's input. The adapter chooses its tools from
this table, so a tool's input is always the operation's input.

Usage, from the repository root:

    python mcp_adapter/scripts/generate_operations.py          # write the table
    python mcp_adapter/scripts/generate_operations.py --check  # exit 1 when the table is out of date

The script uses the standard library only, so it runs with any Python 3.12 or later.
"""

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

REPOSITORY_ROOT: Final = Path(__file__).resolve().parents[2]
OPENAPI_PATH: Final = REPOSITORY_ROOT / "schemas" / "openapi.json"
TABLE_PATH: Final = REPOSITORY_ROOT / "mcp_adapter" / "investment_analysis_mcp" / "operations.json"
METHODS: Final = ("get", "post", "put", "patch", "delete")
COMPONENT_PREFIX: Final = "#/components/schemas/"
DEFINITION_PREFIX: Final = "#/$defs/"


class GenerationError(Exception):
    """The OpenAPI description cannot be turned into tool inputs."""


def _rewrite_references(node: Any, found: set[str]) -> Any:
    """Return ``node`` with component references pointing at ``$defs``, and record each component it names."""
    if isinstance(node, dict):
        rewritten: dict[str, Any] = {}
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str) and value.startswith(COMPONENT_PREFIX):
                name = value.removeprefix(COMPONENT_PREFIX)
                found.add(name)
                rewritten[key] = DEFINITION_PREFIX + name
            else:
                rewritten[key] = _rewrite_references(value, found)
        return rewritten
    if isinstance(node, list):
        return [_rewrite_references(item, found) for item in node]
    return node


def _definitions(names: set[str], components: Mapping[str, Any]) -> dict[str, Any]:
    """Return every component that ``names`` reaches, rewritten, keyed by name."""
    definitions: dict[str, Any] = {}
    pending = sorted(names)
    while pending:
        name = pending.pop()
        if name in definitions:
            continue
        if name not in components:
            raise GenerationError(f"The description names a missing component {name}.")
        reached: set[str] = set()
        definitions[name] = _rewrite_references(components[name], reached)
        pending.extend(sorted(reached - definitions.keys()))
    return dict(sorted(definitions.items()))


def _body_schema(operation: Mapping[str, Any], components: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """Return the object schema of an operation's JSON body, or ``None`` when it takes no body."""
    body = operation.get("requestBody")
    if body is None:
        return None
    schema: Mapping[str, Any] = body["content"]["application/json"]["schema"]
    reference = schema.get("$ref", "")
    if reference.startswith(COMPONENT_PREFIX):
        schema = components[reference.removeprefix(COMPONENT_PREFIX)]
    if schema.get("type") != "object":
        raise GenerationError(f"The body of {operation['operationId']} is not an object.")
    return schema


def _operation_entry(
    method: str, path: str, operation: Mapping[str, Any], components: Mapping[str, Any]
) -> dict[str, Any]:
    """Return the table entry of one operation."""
    name = operation["operationId"]
    properties: dict[str, Any] = {}
    required: list[str] = []
    path_parameters: list[str] = []
    query_parameters: list[str] = []
    found: set[str] = set()
    for parameter in operation.get("parameters", []):
        parameter_name = parameter["name"]
        schema = dict(_rewrite_references(parameter["schema"], found))
        if "description" in parameter:
            schema["description"] = parameter["description"]
        properties[parameter_name] = schema
        if parameter["in"] == "path":
            path_parameters.append(parameter_name)
        elif parameter["in"] == "query":
            query_parameters.append(parameter_name)
        else:
            raise GenerationError(f"{name} has a parameter in {parameter['in']}, which a tool cannot pass.")
        if parameter.get("required", False):
            required.append(parameter_name)
    body_parameters: list[str] | None = None
    body = _body_schema(operation, components)
    if body is not None:
        body_parameters = []
        for property_name, property_schema in body.get("properties", {}).items():
            if property_name in properties:
                raise GenerationError(f"{name} uses {property_name} both as a parameter and in its body.")
            properties[property_name] = _rewrite_references(property_schema, found)
            body_parameters.append(property_name)
        if operation["requestBody"].get("required", False):
            required.extend(field for field in body.get("required", []) if field not in required)
    input_schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        input_schema["required"] = required
    if found:
        input_schema["$defs"] = _definitions(found, components)
    return {
        "name": name,
        "method": method.upper(),
        "path": path,
        "summary": operation.get("summary", ""),
        "path_parameters": path_parameters,
        "query_parameters": query_parameters,
        "body_parameters": body_parameters,
        "input_schema": input_schema,
    }


def build_table(description: Mapping[str, Any]) -> dict[str, Any]:
    """Return the operation table of an OpenAPI description."""
    components = description.get("components", {}).get("schemas", {})
    operations: list[dict[str, Any]] = []
    for path, path_item in description["paths"].items():
        for method in METHODS:
            if method in path_item:
                operations.append(_operation_entry(method, path, path_item[method], components))
    operations.sort(key=lambda entry: entry["name"])
    names = [entry["name"] for entry in operations]
    if len(names) != len(set(names)):
        raise GenerationError("Two operations share an operationId.")
    return {"schema_version": 1, "api_version": description["info"]["version"], "operations": operations}


def render(table: Mapping[str, Any]) -> str:
    """Return the table as the text the file holds."""
    return json.dumps(table, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the table, or with ``--check`` report whether the committed table is current."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 when the committed table is out of date")
    arguments = parser.parse_args(argv)
    text = render(build_table(json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))))
    if arguments.check:
        current = TABLE_PATH.read_text(encoding="utf-8") if TABLE_PATH.exists() else ""
        if current != text:
            sys.stderr.write(f"{TABLE_PATH.relative_to(REPOSITORY_ROOT)} is out of date. Run {Path(__file__).name}.\n")
            return 1
        return 0
    TABLE_PATH.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
