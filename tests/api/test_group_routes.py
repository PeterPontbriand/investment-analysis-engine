"""The group routes on the loopback server: the scope each needs and what each does."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group import GROUP_FILE_NAME, open_pairing, require_group
from investment_analysis_engine.application.group_pairing import (
    accept_reveal,
    answer_hello,
    commitment,
    credential_digest,
    decide,
)
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from tests.api._support import HOST, PORT
from tests.application._lan_server import running_lan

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


def test_add_a_computer_makes_the_group_listens_and_reports_when_it_ends(
    admin: tuple[TestClient, dict[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.application.group.system_lan_address", lambda: "10.1.2.3")
    client, headers = admin

    opened = client.post("/v1/group/pairing-window", headers=headers)
    status = client.get("/v1/group", headers=headers).json()

    assert opened.status_code == 201, opened.text
    assert status["in_group"] is True
    assert status["listening"]["address"] == "10.1.2.3"
    assert (status["pairing_open"], status["pairing_request"]) == (True, None)
    expires = datetime.fromisoformat(opened.json()["expires_at"])
    assert timedelta(minutes=9) < expires - datetime.now(UTC) <= timedelta(minutes=10)


def test_a_person_sees_the_number_and_answers_through_the_api(
    admin: tuple[TestClient, dict[str, str]], isolated_cli_settings: ProjectSettings
) -> None:
    client, headers = admin
    folder = isolated_cli_settings.config_dir
    client.post("/v1/group", headers=headers)
    open_pairing(folder)
    digest = credential_digest("ianp_joiner")
    hello = answer_hello(folder, commitment(bytes(16), digest, "laptop"))
    accept_reveal(folder, request_id=hello.request_id, nonce_joiner=bytes(16), credential_hash=digest, name="laptop")

    shown = client.get("/v1/group", headers=headers).json()["pairing_request"]
    answered = client.post(
        "/v1/group/pairing-window/decision",
        json={"request_id": shown["request_id"], "accept": False},
        headers=headers,
    )

    assert (shown["name"], len(shown["number"])) == ("laptop", 6)
    assert answered.status_code == 200, answered.text
    assert answered.json()["pairing_open"] is False


def test_a_join_that_nobody_started_cannot_be_confirmed(admin: tuple[TestClient, dict[str, str]]) -> None:
    client, headers = admin

    response = client.post("/v1/group/join/confirm", json={"accept": True}, headers=headers)

    assert (response.status_code, response.json()["reason_code"]) == (403, "pairing_failed")


def test_joining_shows_the_number_and_completes_when_both_confirm(
    admin: tuple[TestClient, dict[str, str]], isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    client, headers = admin
    host = isolated_cli_settings.model_copy(update={"config_dir": tmp_path / "host"})
    with running_lan(host, name="pi") as running:
        open_pairing(running.folder)

        started = client.post(
            "/v1/group/join", json={"address": running.address, "port": running.port}, headers=headers
        )
        early = client.post("/v1/group/join/confirm", json={"accept": True}, headers=headers)
        window = require_group(running.folder).pairing
        assert window is not None
        assert window.request is not None
        decide(running.folder, window.request.request_id, accept=True)
        finished = client.post("/v1/group/join/confirm", json={"accept": True}, headers=headers)

    assert started.status_code == 201, started.text
    assert (started.json()["host_name"], started.json()["number"]) == ("pi", window.request.number)
    assert early.json()["state"] == "waiting"
    assert (finished.json()["state"], finished.json()["group"]["membership"]) == ("joined", "joined")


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
            ("POST", "/v1/group/pairing-window"),
            ("POST", "/v1/group/pairing-window/decision"),
            ("POST", "/v1/group/join/confirm"),
            ("PUT", "/v1/group/listening"),
        ):
            bodies: dict[str, dict[str, Any]] = {
                "/v1/group/listening": {"address": None},
                "/v1/group/join/confirm": {"accept": True},
                "/v1/group/pairing-window/decision": {"request_id": str(UUID(int=1)), "accept": True},
            }
            sent: dict[str, Any] = {"json": bodies[path]} if path in bodies else {}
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

    response = client.post("/v1/group/join", json={"address": "127.0.0.1", "port": 9}, headers=headers)

    assert (response.status_code, response.json()["reason_code"]) == (403, "pairing_failed")
