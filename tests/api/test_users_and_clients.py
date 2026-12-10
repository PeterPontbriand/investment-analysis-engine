"""The user and client endpoints, the scope each route needs, the credential's limits and the IAN-Database header."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.service_store import STORE_FILE_NAME, load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.scopes import Scope
from tests.api._support import AUTH, HOST, PORT, TOKEN, client_for

CREDENTIAL = "credential-0123456789"
CREDENTIAL_AUTH = {"Authorization": f"Bearer {CREDENTIAL}"}


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


@contextmanager
def service_client_for(settings: ProjectSettings) -> Iterator[TestClient]:
    """Yield an in-process client of the API as the engine service builds it: the credential and client tokens."""
    load_store(settings.config_dir)
    app = create_app(
        context=ApplicationContext(settings=settings),
        token=CREDENTIAL,
        port=PORT,
        stop_server=lambda: None,
        clients=True,
    )
    with TestClient(app, base_url=f"http://{HOST}") as client:
        yield client


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient, scopes: list[str], *, name: str = "Desktop", **extra: Any) -> dict[str, Any]:
    response = client.post("/v1/clients", json={"name": name, "scopes": scopes, **extra}, headers=CREDENTIAL_AUTH)
    assert response.status_code == 201, response.text
    body = response.json()
    assert isinstance(body, dict)
    return body


def _failure(response: Any, status: int, code: str) -> None:
    assert (response.status_code, response.json()["reason_code"]) == (status, code)


def test_the_user_starts_without_a_name_and_setting_one_configures_the_sec_identity(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        before = client.get("/v1/users/me", headers=AUTH)
        stored = client.put("/v1/users/me", json={"name": "  Jane Doe ", "email": "jane@example.com"}, headers=AUTH)
        after = client.get("/v1/users/me", headers=AUTH)
        info = client.get("/v1/info", headers=AUTH).json()

    assert before.status_code == 200
    user_id = str(load_store(isolated_cli_settings.config_dir).administrator().user_id)
    assert before.json() == {
        "schema_version": 1,
        "user_id": user_id,
        "name": None,
        "email": None,
        "administrator": True,
        "sec_identity_configured": False,
    }
    expected = {
        "schema_version": 1,
        "user_id": user_id,
        "name": "Jane Doe",
        "email": "jane@example.com",
        "administrator": True,
        "sec_identity_configured": True,
    }
    assert (stored.status_code, stored.json()) == (200, expected)
    assert after.json() == expected
    assert info["sec_identity_configured"] is True


@pytest.mark.parametrize(
    "body",
    [
        {"name": "Jane Doe", "email": "not an email"},
        {"name": "", "email": "jane@example.com"},
        {"name": "Jane Doe"},
        {"name": "Jane Doe", "email": "jane@example.com", "identity": "Jane Doe jane@example.com"},
    ],
    ids=["bad email", "empty name", "no email", "extra field"],
)
def test_a_name_and_email_that_cannot_be_sent_are_refused(
    isolated_cli_settings: ProjectSettings, body: dict[str, str]
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.put("/v1/users/me", json=body, headers=AUTH)
        after = client.get("/v1/users/me", headers=AUTH).json()
    _failure(response, 400, "invalid_parameter")
    assert (after["name"], after["email"]) == (None, None)
    assert "not an email" not in response.text


def test_the_old_identity_endpoint_is_gone(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/sec-identity", headers=AUTH)
    _failure(response, 404, "endpoint_not_found")


def test_the_credential_registers_a_client_whose_token_is_shown_once_and_stored_as_a_hash(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with service_client_for(isolated_cli_settings) as client:
        registered = _register(client, ["read", "analyze", "read"], name="Desktop")
        token = registered["token"]
        listed = client.get("/v1/clients", headers=_bearer(token))

    assert token.startswith("ian_")
    document = registered["client"]
    assert (document["name"], document["scopes"], document["origin"]) == ("Desktop", ["read", "analyze"], None)
    assert listed.status_code == 200
    assert listed.json() == {"schema_version": 1, "clients": [document]}
    assert token not in listed.text
    stored = (isolated_cli_settings.config_dir / STORE_FILE_NAME).read_text(encoding="utf-8")
    assert token not in stored


def test_the_credential_opens_only_registration_the_description_and_the_stop(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with service_client_for(isolated_cli_settings) as client:
        info = client.get("/v1/info", headers=CREDENTIAL_AUTH)
        watchlists = client.get("/v1/watchlists", headers=CREDENTIAL_AUTH)
        user = client.get("/v1/users/me", headers=CREDENTIAL_AUTH)
        launch_token = client.get("/v1/info", headers=AUTH)

    assert info.status_code == 200
    _failure(watchlists, 403, "scope_not_granted")
    _failure(user, 403, "scope_not_granted")
    _failure(launch_token, 401, "not_authenticated")
    assert TOKEN not in watchlists.text


def test_a_client_uses_only_the_routes_of_its_scopes(isolated_cli_settings: ProjectSettings) -> None:
    with service_client_for(isolated_cli_settings) as client:
        reader = _bearer(_register(client, ["read"])["token"])
        editor = _bearer(_register(client, ["read", "edit"], name="Editor")["token"])
        read = client.get("/v1/watchlists", headers=reader)
        refused = client.post("/v1/watchlists", json={"name": "Core"}, headers=reader)
        created = client.post("/v1/watchlists", json={"name": "Core"}, headers=editor)
        stop = client.post("/v1/service/stop", headers=editor)
        unknown = client.get("/v1/watchlists", headers=_bearer("ian_" + "x" * 43))

    assert read.status_code == 200
    _failure(refused, 403, "scope_not_granted")
    assert "edit" in refused.json()["reason"]
    assert created.status_code == 201
    _failure(stop, 403, "scope_not_granted")
    _failure(unknown, 401, "not_authenticated")


def test_a_client_grants_only_scopes_it_holds_and_never_engine_admin_to_another_user(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with service_client_for(isolated_cli_settings) as client:
        admin = _bearer(_register(client, ["read", "admin"])["token"])
        escalation = client.post("/v1/clients", json={"name": "More", "scopes": ["read", "edit"]}, headers=admin)
        allowed = client.post("/v1/clients", json={"name": "Reader", "scopes": ["read"]}, headers=admin)
        empty = client.post("/v1/clients", json={"name": "None", "scopes": []}, headers=admin)
        unknown = client.post("/v1/clients", json={"name": "Odd", "scopes": ["write"]}, headers=admin)

    _failure(escalation, 403, "scope_not_granted")
    assert allowed.status_code == 201
    _failure(empty, 400, "invalid_parameter")
    _failure(unknown, 400, "invalid_parameter")


def test_scopes_change_and_a_removed_client_is_refused_at_once(isolated_cli_settings: ProjectSettings) -> None:
    with service_client_for(isolated_cli_settings) as client:
        admin = _bearer(_register(client, ["read", "admin"])["token"])
        target = _register(client, ["read"], name="Phone", origin="http://localhost:5173")
        target_id = target["client"]["client_id"]
        target_auth = _bearer(target["token"])
        changed = client.patch(f"/v1/clients/{target_id}", json={"scopes": ["read", "admin"]}, headers=admin)
        removed = client.delete(f"/v1/clients/{target_id}", headers=admin)
        after = client.get("/v1/watchlists", headers=target_auth)
        again = client.delete(f"/v1/clients/{target_id}", headers=admin)
        malformed = client.delete("/v1/clients/not-an-id", headers=admin)

    assert target["client"]["origin"] == "http://localhost:5173"
    assert (changed.status_code, changed.json()["scopes"]) == (200, ["read", "admin"])
    assert (removed.status_code, removed.json()["client_id"]) == (200, target_id)
    _failure(after, 401, "not_authenticated")
    _failure(again, 404, "client_not_found")
    _failure(malformed, 400, "invalid_parameter")


def test_a_registration_with_an_origin_that_is_not_one_is_refused(isolated_cli_settings: ProjectSettings) -> None:
    with service_client_for(isolated_cli_settings) as client:
        response = client.post(
            "/v1/clients",
            json={"name": "Page", "scopes": ["read"], "origin": "http://localhost:5173/path"},
            headers=CREDENTIAL_AUTH,
        )
    _failure(response, 400, "invalid_parameter")


def test_the_workspace_header_names_a_workspace_of_the_user_and_refuses_any_other(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        plain = client.get("/v1/watchlists", headers=AUTH)
        named = client.get("/v1/watchlists", headers={**AUTH, "IAN-Workspace": "default"})
        other = client.get("/v1/watchlists", headers={**AUTH, "IAN-Workspace": "archive"})
        unauthenticated = client.get("/v1/watchlists")

    assert (plain.status_code, named.status_code) == (200, 200)
    _failure(other, 404, "workspace_not_found")
    for response in (plain, named, other, unauthenticated):
        assert response.headers["ian-workspace"] == "default"
        assert response.headers["ian-workspace-kind"] == "user"


def test_every_route_names_the_scope_of_its_kind() -> None:
    by_scope = {route.operation_id: route.scope for route in ROUTES}
    # The diagnostic report holds the engine's log, so it needs the engine administrator's scope although it is a read.
    reads = {operation: scope for operation, scope in by_scope.items() if operation != "get_diagnostics"}
    assert all(scope is Scope.READ for operation, scope in reads.items() if operation.startswith(("get_", "list_")))
    assert {route.scope for route in ROUTES if route.method == "GET" and route.operation_id != "get_diagnostics"} == {
        Scope.READ
    }
    assert by_scope["get_diagnostics"] is Scope.ENGINE_ADMIN
    assert by_scope["stop_service"] is Scope.ENGINE_ADMIN
    assert by_scope["register_client"] is Scope.ADMIN
    assert by_scope["set_user"] is Scope.EDIT
    assert by_scope["start_refresh"] is Scope.ANALYZE
