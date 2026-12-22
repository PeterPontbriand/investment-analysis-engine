"""Request IDs, the request log line, ``GET /v1/service`` and ``GET /v1/service/diagnostics``."""

import logging
import re
from pathlib import Path
from unittest.mock import patch

import pytest

from investment_analysis_engine.api.request_log import UNROUTED_PATTERN, path_pattern
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import LOG_FILE_NAME, ProjectSettings
from tests.api._support import AUTH, TOKEN, client_for
from tests.api.test_users_and_clients import CREDENTIAL_AUTH, _bearer, _register, service_client_for

_REQUEST_ID = re.compile(r"[0-9a-f]{16}")
_LOGGER = "investment_analysis_engine.api.request_log"


def test_every_response_carries_a_fresh_request_id_even_a_rejected_one(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        answers = [
            client.get("/v1/info", headers=AUTH),
            client.get("/v1/info"),
            client.get("/v1/nothing-here", headers=AUTH),
            client.get("/v1/info", headers={**AUTH, "Host": "example.test"}),
            client.get("/v1/info", headers={**AUTH, "Origin": "http://elsewhere.test"}),
        ]
    ids = [answer.headers["IAN-Request-Id"] for answer in answers]
    assert [answer.status_code for answer in answers] == [200, 401, 404, 400, 400]
    assert all(_REQUEST_ID.fullmatch(value) for value in ids)
    assert len(set(ids)) == len(ids)


def test_a_failure_document_names_the_request_id_its_header_carries(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        failures = [client.get("/v1/info"), client.get("/v1/nothing-here", headers=AUTH)]
        refused = client.get("/v1/runs/not-a-uuid", headers=AUTH)
        success = client.get("/v1/info", headers=AUTH)
    for response in (*failures, refused):
        assert response.json()["request_id"] == response.headers["IAN-Request-Id"]
    assert "request_id" not in success.json()


def test_an_unexpected_exception_still_carries_the_request_id_in_header_and_document(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with (
        client_for(isolated_cli_settings, raise_server_exceptions=False) as client,
        patch("investment_analysis_engine.api.checks.RequestChecks._caller", side_effect=RuntimeError("boom")),
    ):
        response = client.get("/v1/info", headers=AUTH)
    assert response.status_code == 500
    assert response.json()["reason_code"] == "execution_error"
    assert response.json()["request_id"] == response.headers["IAN-Request-Id"]


def test_the_path_pattern_is_the_route_template_so_no_path_value_is_logged() -> None:
    assert path_pattern("GET", "/v1/runs/0b0f9a52-1111-4222-8333-444455556666") == "/v1/runs/{analysis_run_id}"
    assert path_pattern("GET", "/v1/refreshes/job") == "/v1/refreshes/job"
    assert path_pattern("POST", "/v1/service/stop") == "/v1/service/stop"
    assert path_pattern("GET", "/v1/service") == "/v1/service"
    assert path_pattern("DELETE", "/v1/info") == UNROUTED_PATTERN
    assert path_pattern("GET", "/secret/value") == UNROUTED_PATTERN


def test_each_request_writes_one_line_with_its_id_caller_user_pattern_status_and_no_secret(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    run_id = "0b0f9a52-1111-4222-8333-444455556666"
    with service_client_for(isolated_cli_settings) as client, caplog.at_level(logging.INFO, logger=_LOGGER):
        token = _register(client, ["read"], name="Notebook")["token"]
        client.get(f"/v1/runs/{run_id}", headers={**_bearer(token), "IAN-Client": "desktop/1.2.0"})
        client.get("/v1/info")
    lines = [record.getMessage() for record in caplog.records if record.name == _LOGGER]
    user_id = str(load_store(isolated_cli_settings.config_dir).administrator().user_id)
    run_line = next(line for line in lines if "/v1/runs/" in line)
    expected = (
        rf"request [0-9a-f]{{16}} client=Notebook app=desktop/1\.2\.0 user={user_id} "
        r"GET /v1/runs/\{analysis_run_id\} -> 404 in \d+ ms"
    )
    assert re.fullmatch(expected, run_line)
    unauthenticated = next(line for line in lines if "/v1/info" in line)
    assert " client=- app=- user=- GET /v1/info -> 401 " in unauthenticated
    assert run_id not in "\n".join(lines)
    assert token not in "\n".join(lines)


def test_a_log_line_cannot_be_split_by_a_value_a_client_chose(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    with service_client_for(isolated_cli_settings) as client, caplog.at_level(logging.INFO, logger=_LOGGER):
        token = _register(client, ["read"], name="Ok name")["token"]
        client.get("/v1/watchlists", headers=_bearer(token))
    assert all("\n" not in record.getMessage() for record in caplog.records)


def test_the_service_status_reports_the_engine_without_a_refresh_or_an_error(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/service", headers=AUTH)
    body = response.json()
    assert response.status_code == 200
    assert body["schema_version"] == 3  # noqa: PLR2004 - the engine status's version
    assert body["running_refresh_id"] is None
    assert body["queued_refresh_ids"] == []
    assert body["next_scheduled_run"] is None
    assert body["latest_error"] is None
    assert body["started_at"].endswith("+00:00")
    # The counts belong to the process, which other tests share, so only their shape is checked here.
    assert set(body["price_lookups"]) == {"provider_calls", "provider_requests", "cache_hits", "shared_requests"}
    assert body["engine_version"] == client.get("/v1/info", headers=AUTH).json()["engine_version"]


def test_the_latest_error_is_the_latest_request_that_failed_on_the_engine_side(
    isolated_cli_settings: ProjectSettings,
) -> None:
    error = RuntimeError("library detail")
    with client_for(isolated_cli_settings) as client:
        client.get("/v1/runs/not-a-uuid", headers=AUTH)  # a mistake of the caller is no engine error
        assert client.get("/v1/service", headers=AUTH).json()["latest_error"] is None
        with patch("investment_analysis_engine.api.handlers.list_watchlists", side_effect=error):
            failed = client.get("/v1/watchlists", headers=AUTH)
        latest = client.get("/v1/service", headers=AUTH).json()["latest_error"]
    assert failed.status_code == 500
    assert latest["reason_code"] == "execution_error"
    assert latest["request_id"] == failed.headers["IAN-Request-Id"]
    assert latest["occurred_at"].endswith("+00:00")
    assert "library detail" not in str(latest)


def test_the_status_needs_read_and_the_credential_may_ask_for_it(isolated_cli_settings: ProjectSettings) -> None:
    with service_client_for(isolated_cli_settings) as client:
        by_credential = client.get("/v1/service", headers=CREDENTIAL_AUTH)
        reader = _bearer(_register(client, ["read"])["token"])
        by_reader = client.get("/v1/service", headers=reader)
        diagnostics = client.get("/v1/service/diagnostics", headers=reader)
        credential_diagnostics = client.get("/v1/service/diagnostics", headers=CREDENTIAL_AUTH)
    assert by_credential.status_code == 200
    assert by_reader.status_code == 200
    assert diagnostics.status_code == 403
    assert credential_diagnostics.status_code == 403


def test_the_diagnostic_report_needs_the_engine_admin_scope_and_holds_no_secret_name_or_email(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    settings = isolated_cli_settings.model_copy(update={"log_dir": tmp_path / "logs"})
    log_file = settings.log_dir / LOG_FILE_NAME
    log_file.parent.mkdir(parents=True, exist_ok=True)
    log_file.write_text(
        "\n".join(
            [
                "2026-12-10 10:00:00 | x | INFO | an ordinary line",
                f"2026-12-10 10:00:01 | x | INFO | Authorization: Bearer {TOKEN}",
                "2026-12-10 10:00:02 | x | INFO | user Ada Lovelace wrote ada@example.test",
                "2026-12-10 10:00:03 | x | INFO | Ada LOVELACE again",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with service_client_for(settings) as client:
        admin = _bearer(_register(client, ["read", "admin", "edit", "engine_admin"], name="Desktop")["token"])
        client.put("/v1/users/me", json={"name": "Ada Lovelace", "email": "ada@example.test"}, headers=admin)
        response = client.get("/v1/service/diagnostics", headers=admin)
    body = response.json()
    assert response.status_code == 200, response.text
    text = response.text
    assert TOKEN not in text
    assert "Ada" not in text
    assert "Lovelace" not in text
    assert "example.test" not in text
    assert body["log_lines"][0].endswith("an ordinary line")
    assert body["service"]["running_refresh_id"] is None
    assert [item["name"] for item in body["workspaces"]] == ["default"]
    assert body["database_problem"] is None or body["database"] is None
    assert len(body["log_lines"]) <= 1000
