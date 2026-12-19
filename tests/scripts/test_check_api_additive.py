"""Tests for the additive-change checker, on small API descriptions written for each rule."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from scripts.check_api_additive import compare_documents, main
from scripts.repository_root import REPOSITORY_ROOT

Document = dict[str, Any]


def _document() -> Document:
    """Return a small description with one operation that has a parameter, a request body and a response."""
    return {
        "openapi": "3.1.0",
        "paths": {
            "/v1/things": {
                "post": {
                    "parameters": [{"name": "limit", "in": "query", "required": False, "schema": {"type": "integer"}}],
                    "requestBody": {
                        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Input"}}}
                    },
                    "responses": {
                        "200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Output"}}}},
                        "404": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/Output"}}}},
                    },
                }
            }
        },
        "components": {
            "schemas": {
                "Input": {
                    "type": "object",
                    "properties": {"name": {"type": "string", "maxLength": 10}, "mode": {"enum": ["a", "b"]}},
                    "required": ["name"],
                },
                "Output": {
                    "type": "object",
                    "properties": {
                        "schema_version": {"const": 1, "type": "integer"},
                        "id": {"type": "string"},
                        "note": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                        "next": {"anyOf": [{"$ref": "#/components/schemas/Output"}, {"type": "null"}]},
                    },
                    "required": ["schema_version", "id"],
                },
            }
        },
    }


def _problems(change: Any) -> list[str]:
    """Apply ``change`` to a copy of the description and return the problems it causes."""
    new = copy.deepcopy(_document())
    change(new)
    return compare_documents(_document(), new)


def _schemas(document: Document) -> Document:
    """Return the component schemas of ``document``."""
    schemas: Document = document["components"]["schemas"]
    return schemas


def _operation(document: Document) -> Document:
    """Return the one operation of ``document``."""
    operation: Document = document["paths"]["/v1/things"]["post"]
    return operation


def test_an_unchanged_description_is_additive() -> None:
    assert compare_documents(_document(), _document()) == []


def test_new_paths_optional_inputs_and_response_properties_are_additive() -> None:
    def change(new: Document) -> None:
        new["paths"]["/v1/other"] = {"get": {"responses": {"200": {}}}}
        _operation(new)["parameters"].append({"name": "after", "in": "query", "schema": {"type": "integer"}})
        _operation(new)["responses"]["409"] = {}
        _schemas(new)["Input"]["properties"]["extra"] = {"type": "string"}
        _schemas(new)["Input"]["properties"]["mode"]["enum"].append("c")
        _schemas(new)["Output"]["properties"]["added"] = {"type": "string", "description": "New."}
        _schemas(new)["Output"]["properties"]["note"]["anyOf"].append({"type": "integer"})
        _schemas(new)["Output"]["properties"]["id"]["description"] = "Now described."

    assert _problems(change) == []


def test_a_schema_version_may_rise_but_other_constants_may_not() -> None:
    def rise(new: Document) -> None:
        _schemas(new)["Output"]["properties"]["schema_version"]["const"] = 2

    def fall(new: Document) -> None:
        _schemas(new)["Output"]["properties"]["schema_version"]["const"] = 0

    assert _problems(rise) == []
    assert any("constant changed" in problem for problem in _problems(fall))


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        (lambda new: new["paths"].pop("/v1/things"), "the path is gone"),
        (lambda new: new["paths"]["/v1/things"].pop("post"), "the operation is gone"),
        (lambda new: _operation(new)["responses"].pop("404"), "the 404 response is gone"),
        (lambda new: _operation(new)["parameters"].clear(), "the parameter is gone"),
        (lambda new: _operation(new)["parameters"][0].update(required=True), "became required"),
        (
            lambda new: _operation(new)["parameters"].append(
                {"name": "must", "in": "query", "required": True, "schema": {"type": "string"}}
            ),
            "a new parameter is required",
        ),
        (lambda new: _operation(new)["parameters"][0]["schema"].update(type="string"), "the type changed"),
        (lambda new: _operation(new).pop("requestBody"), "the request body is gone"),
        (lambda new: _schemas(new)["Input"]["properties"].pop("name"), "the property name is gone"),
        (lambda new: _schemas(new)["Input"]["required"].append("mode"), "the property mode became required"),
        (lambda new: _schemas(new)["Input"]["properties"]["name"].update(maxLength=5), "maxLength"),
        (lambda new: _schemas(new)["Input"]["properties"]["name"].update(pattern="^a"), "the pattern changed"),
        (lambda new: _schemas(new)["Input"]["properties"]["mode"]["enum"].remove("b"), "enum values are gone"),
        (lambda new: _schemas(new)["Output"]["properties"].pop("id"), "the property id is gone"),
        (lambda new: _schemas(new)["Output"]["required"].remove("id"), "no longer always present"),
        (lambda new: _schemas(new)["Output"]["properties"]["id"].update(type="integer"), "the type changed"),
        (
            lambda new: _schemas(new)["Output"]["properties"]["note"].update(anyOf=[{"type": "integer"}]),
            "a form of the value is gone",
        ),
    ],
)
def test_a_change_that_is_not_additive_is_reported(change: Any, fragment: str) -> None:
    problems = _problems(change)

    assert problems
    assert any(fragment in problem for problem in problems), problems


def test_a_schema_that_refers_to_itself_is_compared_once() -> None:
    def change(new: Document) -> None:
        _schemas(new)["Output"]["properties"]["next"]["anyOf"][0] = {"$ref": "#/components/schemas/Output"}

    assert _problems(change) == []


def test_the_command_passes_without_a_baseline_and_fails_on_a_change(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    current = tmp_path / "current.json"
    baseline = tmp_path / "baseline.json"
    current.write_text(json.dumps(_document(), ensure_ascii=False), encoding="utf-8")

    assert main(["--baseline", str(baseline), "--current", str(current)]) == 0
    assert "nothing to compare with" in capsys.readouterr().out

    baseline.write_text(json.dumps(_document(), ensure_ascii=False), encoding="utf-8")
    assert main(["--baseline", str(baseline), "--current", str(current)]) == 0

    changed = _document()
    _schemas(changed)["Output"]["properties"].pop("id")
    current.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    assert main(["--baseline", str(baseline), "--current", str(current)]) == 1
    assert "the property id is gone" in capsys.readouterr().err

    current.write_text("not json", encoding="utf-8")
    assert main(["--baseline", str(baseline), "--current", str(current)]) == 2


def test_the_published_description_is_additive_to_the_committed_baseline() -> None:
    baseline = REPOSITORY_ROOT / "schemas" / "openapi.baseline.json"
    if not baseline.is_file():
        pytest.skip("the baseline is committed at the first release candidate")
    current = json.loads((REPOSITORY_ROOT / "schemas" / "openapi.json").read_text(encoding="utf-8"))

    assert compare_documents(json.loads(baseline.read_text(encoding="utf-8")), current) == []
