"""The group routes on the loopback server: the scope each needs and what each does."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group import GROUP_FILE_NAME, require_group
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from tests.api._support import HOST, PORT

CREDENTIAL = "credential-0123456789"


@contextmanager
def _service(settings: ProjectSettings) -> Iterator[TestClient]:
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


def _token(client: TestClient, scopes: list[str]) -> dict[str, str]:
    response = client.post(
        "/v1/clients",
        json={"name": "App", "scopes": scopes},
        headers={"Authorization": f"Bearer {CREDENTIAL}"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}


@pytest.fixture
def admin(isolated_cli_settings: ProjectSettings) -> Iterator[tuple[TestClient, dict[str, str]]]:
    with _service(isolated_cli_settings) as client:
        yield client, _token(client, ["read", "engine_admin"])


def test_a_new_engine_has_no_group_and_a_listening_state_of_off(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin

    body = client.get("/v1/group", headers=headers).json()

    assert body["in_group"] is False
    assert (body["group_id"], body["membership"], body["members"], body["host"]) == (None, None, [], None)
    assert body["listening"] == {"state": "off", "address": None, "port": 49327, "detail": None}


def test_creating_a_group_shows_it_once_and_refuses_a_second(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin

    created = client.post("/v1/group", json={"name": "pi"}, headers=headers)
    second = client.post("/v1/group", headers=headers)

    assert created.status_code == 201
    body = created.json()
    assert (body["in_group"], body["membership"], body["engine_name"]) == (True, "created", "pi")
    assert len(body["certificate_fingerprint"]) == 64
    assert second.status_code == 409
    assert second.json()["reason_code"] == "configuration_error"


def test_a_pairing_code_needs_a_group_and_is_shown_once(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin
    missing = client.post("/v1/group/pairing-codes", headers=headers)
    client.post("/v1/group", headers=headers)

    opened = client.post("/v1/group/pairing-codes", headers=headers)
    status = client.get("/v1/group", headers=headers).json()

    assert (missing.status_code, missing.json()["reason_code"]) == (404, "group_not_found")
    assert opened.status_code == 201
    code = opened.json()["code"]
    assert len(code) == 19
    assert code.count("-") == 3
    assert status["pairing_open"] is True
    assert code not in str(status)
    expires = datetime.fromisoformat(opened.json()["expires_at"])
    assert timedelta(minutes=9) < expires - datetime.now(UTC) <= timedelta(minutes=10)


def test_listening_takes_a_private_address_only(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin
    client.post("/v1/group", headers=headers)

    refused = client.put("/v1/group/listening", json={"address": "8.8.8.8"}, headers=headers)
    set_ = client.put("/v1/group/listening", json={"address": "192.168.1.20", "port": 50001}, headers=headers)
    off = client.put("/v1/group/listening", json={"address": None}, headers=headers)

    assert (refused.status_code, refused.json()["reason_code"]) == (400, "invalid_parameter")
    assert set_.json()["listening"] == {"state": "configured", "address": "192.168.1.20", "port": 50001, "detail": None}
    assert off.json()["listening"]["state"] == "off"


def test_a_member_is_removed_and_an_unknown_one_is_not_found(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin
    client.post("/v1/group", headers=headers)

    missing = client.delete("/v1/group/members/00000000-0000-0000-0000-000000000001", headers=headers)
    invalid = client.delete("/v1/group/members/not-a-uuid", headers=headers)

    assert (missing.status_code, missing.json()["reason_code"]) == (404, "group_not_found")
    assert (invalid.status_code, invalid.json()["reason_code"]) == (400, "invalid_parameter")


def test_leaving_removes_the_group(
    admin: tuple[TestClient, dict[str, str]], isolated_cli_settings: ProjectSettings
) -> None:
    client, headers = admin
    client.post("/v1/group", headers=headers)

    left = client.post("/v1/group/leave", headers=headers)

    assert left.status_code == 200
    assert left.json()["in_group"] is False
    assert not (isolated_cli_settings.config_dir / GROUP_FILE_NAME).exists()
    assert client.post("/v1/group/leave", headers=headers).status_code == 404


def test_a_client_without_engine_admin_may_read_but_not_change(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with _service(isolated_cli_settings) as client:
        reader = _token(client, ["read"])
        for method, path in (
            ("POST", "/v1/group"),
            ("POST", "/v1/group/leave"),
            ("POST", "/v1/group/pairing-codes"),
            ("PUT", "/v1/group/listening"),
        ):
            sent: dict[str, Any] = {"json": {"address": None}} if method == "PUT" else {}
            response = client.request(method, path, headers=reader, **sent)
            assert (response.status_code, response.json()["reason_code"]) == (403, "scope_not_granted"), path
        assert client.get("/v1/group", headers=reader).status_code == 200


def test_the_administrator_credential_opens_no_group_route(isolated_cli_settings: ProjectSettings) -> None:
    with _service(isolated_cli_settings) as client:
        response = client.get("/v1/group", headers={"Authorization": f"Bearer {CREDENTIAL}"})

    assert (response.status_code, response.json()["reason_code"]) == (403, "scope_not_granted")


def test_the_group_document_holds_no_secret(
    admin: tuple[TestClient, dict[str, str]], isolated_cli_settings: ProjectSettings
) -> None:
    client, headers = admin
    client.post("/v1/group", headers=headers)
    assert require_group(isolated_cli_settings.config_dir).host is None

    body = client.get("/v1/group", headers=headers).text

    for secret in ("PRIVATE KEY", "token_hash", "credential"):
        assert secret not in body


def test_joining_an_address_where_nothing_listens_is_pairing_failed(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin

    response = client.post(
        "/v1/group/join", json={"address": "127.0.0.1", "code": "A" * 16, "port": 9}, headers=headers
    )

    assert (response.status_code, response.json()["reason_code"]) == (403, "pairing_failed")
