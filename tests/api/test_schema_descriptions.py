"""Every property, parameter and request field in the published schemas has a description."""

import json
from typing import Any, Final

from investment_analysis_engine.api.openapi import openapi_description
from scripts.repository_root import REPOSITORY_ROOT

SCHEMAS_FOLDER: Final = REPOSITORY_ROOT / "schemas"


def _described(prop: dict[str, Any], named: dict[str, dict[str, Any]]) -> bool:
    """Return whether a property has a description of its own, or refers only to schemas that have one."""
    if prop.get("description"):
        return True
    refs = [prop["$ref"]] if "$ref" in prop else []
    refs += [part["$ref"] for part in [*prop.get("allOf", []), *prop.get("anyOf", [])] if "$ref" in part]
    return bool(refs) and all(named.get(ref.rsplit("/", 1)[-1], {}).get("description") for ref in refs)


def _undescribed(named: dict[str, dict[str, Any]], where: str) -> list[str]:
    """Return ``where.Schema.property`` for each property of ``named`` that has no description."""
    return [
        f"{where}.{schema_name}.{prop_name}"
        for schema_name, schema in named.items()
        for prop_name, prop in (schema.get("properties") or {}).items()
        if not _described(prop, named)
    ]


def test_every_openapi_property_has_a_description() -> None:
    """A property of a document or request body says what it holds, in its own text or in its schema's text."""
    components = openapi_description()["components"]["schemas"]

    assert _undescribed(components, "openapi") == []


def test_every_openapi_parameter_has_a_description() -> None:
    """Each query and path parameter of every operation says what it holds."""
    missing = [
        f"{method.upper()} {path} {parameter['name']}"
        for path, item in openapi_description()["paths"].items()
        for method, operation in item.items()
        for parameter in operation.get("parameters", [])
        if not parameter.get("description")
    ]

    assert missing == []


def test_every_document_schema_file_property_has_a_description() -> None:
    """Each property in a ``schemas/*.schema.json`` file, in its definitions too, has a description."""
    missing: list[str] = []
    for path in sorted(SCHEMAS_FOLDER.glob("*.schema.json")):
        schema = json.loads(path.read_text(encoding="utf-8"))
        named = {**schema.get("$defs", {}), "(root)": schema}
        missing += _undescribed(named, path.name)

    assert missing == []
