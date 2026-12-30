"""The local network server's request checks, over a real TLS connection to a loopback address."""

import http.client
import json
import ssl
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from investment_analysis_engine.application.group import PairingFailedError, open_pairing
from investment_analysis_engine.application.group_join import PinnedConnection, join_group
from investment_analysis_engine.application.service import administrator_credential
from investment_analysis_engine.config import ProjectSettings
from tests.application._lan_server import RunningLan, running_lan


def _request(
    running: RunningLan,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    body: dict[str, object] | None = None,
) -> tuple[int, dict[str, Any]]:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = http.client.HTTPSConnection(running.address, running.port, context=context, timeout=10)
    try:
        sent = dict(headers or {})
        payload = None
        if body is not None:
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            sent["Content-Type"] = "application/json"
        connection.request(method, path, body=payload, headers=sent)
        response = connection.getresponse()
        text = response.read()
        return response.status, json.loads(text) if text else {}
    finally:
        connection.close()


_Lan = tuple[RunningLan, dict[str, str]]


@pytest.fixture
def lan(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> Iterator[_Lan]:
    with running_lan(isolated_cli_settings, name="pi") as running:
        state = join_group(
            tmp_path / "joiner",
            address=running.address,
            code=open_pairing(running.folder).code,
            port=running.port,
            name="laptop",
        )
        assert state.host is not None
        yield running, {"Authorization": f"Bearer {state.host.credential}"}


def test_a_paired_credential_reads_the_group_status_and_nothing_secret_is_in_it(lan: _Lan) -> None:
    running, auth = lan

    status, body = _request(running, "GET", "/v1/group", headers=auth)

    assert status == 200
    assert body["in_group"] is True
    assert [member["name"] for member in body["members"]] == ["laptop"]
    text = json.dumps(body, ensure_ascii=False)
    for secret in ("token_hash", "key_pem", "credential", "ianp_", "PRIVATE KEY"):
        assert secret not in text


def test_the_port_serves_nothing_else(lan: _Lan) -> None:
    running, auth = lan

    for method, path in (
        ("GET", "/v1/info"),
        ("GET", "/v1/watchlists"),
        ("POST", "/v1/group"),
        ("POST", "/v1/service/stop"),
    ):
        status, body = _request(running, method, path, headers=auth, body={} if method == "POST" else None)
        assert (status, body["reason_code"]) in {(404, "endpoint_not_found"), (405, "endpoint_not_found")}, path


def test_the_administrator_credential_and_no_token_open_nothing(
    lan: _Lan,
    isolated_cli_settings: ProjectSettings,
) -> None:
    running, _auth = lan
    admin = {"Authorization": f"Bearer {administrator_credential(isolated_cli_settings.config_dir)}"}

    for headers in (admin, {}, {"Authorization": "Bearer ianp_unknown"}, {"Authorization": "Basic abc"}):
        status, body = _request(running, "GET", "/v1/group", headers=headers)
        assert (status, body["reason_code"]) == (401, "not_authenticated")


def test_the_host_header_must_be_the_address_and_port(lan: _Lan) -> None:
    running, auth = lan

    for host in ("evil.example", f"localhost:{running.port}", f"{running.address}:1"):
        status, body = _request(running, "GET", "/v1/group", headers={**auth, "Host": host})
        assert (status, body["reason_code"]) == (400, "host_not_allowed")


def test_a_request_from_a_web_page_is_refused(lan: _Lan) -> None:
    running, auth = lan

    status, body = _request(running, "GET", "/v1/group", headers={**auth, "Origin": "http://page.example"})

    assert (status, body["reason_code"]) == (400, "origin_not_allowed")


def test_the_pairing_steps_open_without_a_token_but_only_while_a_code_is_open(lan: _Lan) -> None:
    running, _auth = lan

    status, body = _request(running, "POST", "/v1/group/pairing/hello", body={"nonce_joiner": "00" * 16})

    assert (status, body["reason_code"]) == (403, "pairing_failed")
    open_pairing(running.folder)
    status, body = _request(running, "POST", "/v1/group/pairing/hello", body={"nonce_joiner": "00" * 16})
    assert status == 200
    assert set(body) == {"schema_version", "nonce_host", "fingerprint", "proof"}


def test_a_malformed_pairing_request_is_refused_without_counting(lan: _Lan) -> None:
    running, _auth = lan
    open_pairing(running.folder)

    bodies: tuple[dict[str, object], ...] = ({}, {"nonce_joiner": "nothex"}, {"nonce_joiner": "00" * 16, "extra": 1})
    for body in bodies:
        status, _ = _request(running, "POST", "/v1/group/pairing/hello", body=body)
        assert status in {400, 403}


def test_a_wrong_proof_is_refused(lan: _Lan) -> None:
    running, _auth = lan
    open_pairing(running.folder)

    status, body = _request(
        running,
        "POST",
        "/v1/group/pairing/join",
        body={
            "name": "intruder",
            "credential_hash": "00" * 32,
            "nonce_joiner": "00" * 16,
            "nonce_host": "00" * 16,
            "proof": "00" * 32,
        },
    )

    assert (status, body["reason_code"]) == (403, "pairing_failed")


def test_a_connection_pinned_to_another_fingerprint_is_closed_before_a_request(lan: _Lan) -> None:
    running, _auth = lan
    connection = PinnedConnection(running.address, running.port, pinned=b"\x00" * 32)

    with pytest.raises(PairingFailedError, match="certificate is different"):
        connection.connect()


def test_a_paired_credential_reads_the_backups_and_the_state_and_no_workspace_header_counts(lan: _Lan) -> None:
    running, auth = lan

    status, body = _request(running, "GET", "/v1/group/backups", headers={**auth, "IAN-Workspace": "sample"})

    assert status == 200
    assert body["engine_name"] == "pi"
    status, body = _request(running, "GET", "/v1/group/state", headers=auth)
    assert status == 200
    assert [member["name"] for member in body["members"]] == ["laptop"]
    for path in ("/v1/group/backups/bk-20261229T120000Z", "/v1/group/backups/bk-20261229T120000Z?source=nowhere"):
        status, body = _request(running, "GET", path, headers=auth)
        assert (status, body["reason_code"]) == (404, "backup_not_found"), path
