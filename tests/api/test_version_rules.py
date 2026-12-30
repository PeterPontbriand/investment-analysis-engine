"""The rules that let applications released on their own schedules meet engines of other versions."""

import dataclasses
import json
from collections.abc import Iterator

import pytest

from investment_analysis_engine.api import openapi
from investment_analysis_engine.api.client_header import parse_client
from investment_analysis_engine.api.documents import FEATURES
from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.config import ProjectSettings
from scripts.generate_openapi import OPENAPI_FILE
from tests.api._support import AUTH, client_for


@pytest.fixture
def fresh_description() -> Iterator[None]:
    """Build the description again for this test, and again for the next one."""
    openapi.openapi_description.cache_clear()
    yield
    openapi.openapi_description.cache_clear()


def test_the_features_are_sorted_unique_names_and_the_description_lists_them(
    isolated_cli_settings: ProjectSettings,
) -> None:
    assert list(FEATURES) == sorted(set(FEATURES))
    with client_for(isolated_cli_settings) as client:
        features = client.get("/v1/info", headers=AUTH).json()["features"]
    assert features == list(FEATURES)


def test_the_features_are_pinned_so_that_a_change_to_them_is_deliberate() -> None:
    assert FEATURES == (
        "client_tokens",
        "diagnostics",
        "durable_runs",
        "exchange_rates",
        "idle_stop",
        "license_classes",
        "listing_match",
        "openapi",
        "portfolio_analyses",
        "prices",
        "refresh_queue",
        "refresh_records",
        "request_ids",
        "run_record",
        "schedules",
        "service",
        "service_status",
        "users",
        "workspaces",
    )


def test_the_engine_serves_the_description_the_repository_holds(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/openapi.json", headers=AUTH)
        unauthenticated = client.get("/v1/openapi.json")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    assert response.json() == json.loads(OPENAPI_FILE.read_text(encoding="utf-8"))
    assert unauthenticated.status_code == 401
    route = next(item for item in ROUTES if item.operation_id == "get_openapi")
    assert route.scope.value == "read"


def test_the_description_names_the_openapi_endpoint_and_the_workspace_and_client_headers() -> None:
    description = openapi.openapi_description()
    assert "/v1/openapi.json" in description["paths"]
    assert "IAN-Client" in description["info"]["description"]
    assert "IAN-Workspace" in description["info"]["description"]


def test_no_route_is_deprecated_yet() -> None:
    assert [route.operation_id for route in ROUTES if route.deprecated] == []
    assert not any(
        "deprecated" in operation
        for methods in openapi.openapi_description()["paths"].values()
        for operation in methods.values()
    )


@pytest.mark.usefixtures("fresh_description")
def test_a_deprecated_route_is_marked_in_the_description(monkeypatch: pytest.MonkeyPatch) -> None:
    marked = tuple(
        dataclasses.replace(route, deprecated=True) if route.operation_id == "get_info" else route for route in ROUTES
    )
    monkeypatch.setattr(openapi, "ROUTES", marked)

    paths = openapi.openapi_description()["paths"]

    assert paths["/v1/info"]["get"]["deprecated"] is True
    assert "deprecated" not in paths["/v1/strategies"]["get"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("desktop/1.2.0", ("desktop", "1.2.0")),
        ("  assistant/0.3.0-rc.1+build5 ", ("assistant", "0.3.0-rc.1+build5")),
        ("a/b", ("a", "b")),
        (None, None),
        ("", None),
        ("desktop", None),
        ("desktop/", None),
        ("/1.0", None),
        ("desk top/1", None),
        ("desktop/1/2", None),
        ("x" * 65 + "/1", None),
    ],
)
def test_a_client_header_is_read_when_it_has_the_form_and_ignored_otherwise(
    value: str | None, expected: tuple[str, str] | None
) -> None:
    assert parse_client(value) == expected


@pytest.mark.parametrize("value", ["desktop/1.2.0", "not a client", "", "a/b/c"])
def test_no_value_of_the_client_header_makes_the_engine_refuse_a_request(
    isolated_cli_settings: ProjectSettings, value: str
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/info", headers={**AUTH, "IAN-Client": value})
    assert response.status_code == 200


def test_the_client_header_is_logged_at_debug_level(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    with (
        caplog.at_level("DEBUG", logger="investment_analysis_engine.api.client_header"),
        client_for(isolated_cli_settings) as client,
    ):
        client.get("/v1/info", headers={**AUTH, "IAN-Client": "desktop/1.2.0"})
        client.get("/v1/info", headers={**AUTH, "IAN-Client": "garbage"})
    messages = [record.getMessage() for record in caplog.records if record.name.endswith("client_header")]
    assert messages == ["A request came from the client desktop, version 1.2.0."]
