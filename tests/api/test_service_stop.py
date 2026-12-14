"""``POST /v1/service/stop``: it asks the server to stop and answers before the server ends."""

import pytest

from investment_analysis_engine.application.refresh_jobs import RefreshJobs
from investment_analysis_engine.config import ProjectSettings
from tests.api._support import AUTH, client_for


def test_the_stop_asks_the_server_to_stop_once_and_answers_202(isolated_cli_settings: ProjectSettings) -> None:
    stops: list[str] = []
    with client_for(isolated_cli_settings, stop_server=lambda: stops.append("stop")) as client:
        response = client.post("/v1/service/stop", headers=AUTH)

    assert response.status_code == 202
    assert response.json() == {"schema_version": 1, "state": "stopping"}
    assert stops == ["stop"]


def test_the_stop_needs_the_token(isolated_cli_settings: ProjectSettings) -> None:
    stops: list[str] = []
    with client_for(isolated_cli_settings, stop_server=lambda: stops.append("stop")) as client:
        response = client.post("/v1/service/stop")

    assert response.status_code == 401
    assert stops == []


def test_a_stop_when_idle_stops_the_server_when_no_refresh_runs_or_waits(
    isolated_cli_settings: ProjectSettings,
) -> None:
    stops: list[str] = []
    with client_for(isolated_cli_settings, stop_server=lambda: stops.append("stop")) as client:
        response = client.post("/v1/service/stop", json={"when_idle": True}, headers=AUTH)

    assert (response.status_code, response.json()) == (202, {"schema_version": 1, "state": "stopping"})
    assert stops == ["stop"]


def test_a_stop_when_idle_is_refused_while_a_refresh_runs_or_waits_and_a_plain_stop_still_works(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(RefreshJobs, "is_running", lambda _self: True)
    stops: list[str] = []
    with client_for(isolated_cli_settings, stop_server=lambda: stops.append("stop")) as client:
        refused = client.post("/v1/service/stop", json={"when_idle": True}, headers=AUTH)
        assert stops == []
        explicit_false = client.post("/v1/service/stop", json={"when_idle": False}, headers=AUTH)
        plain = client.post("/v1/service/stop", headers=AUTH)

    assert (refused.status_code, refused.json()["reason_code"]) == (409, "operation_in_progress")
    assert (explicit_false.status_code, plain.status_code) == (202, 202)
    assert stops == ["stop", "stop"]


def test_a_stop_body_with_another_field_or_a_wrong_type_is_rejected(isolated_cli_settings: ProjectSettings) -> None:
    stops: list[str] = []
    with client_for(isolated_cli_settings, stop_server=lambda: stops.append("stop")) as client:
        unknown = client.post("/v1/service/stop", json={"force": True}, headers=AUTH)
        wrong_type = client.post("/v1/service/stop", json={"when_idle": "yes"}, headers=AUTH)

    assert (unknown.status_code, wrong_type.status_code) == (400, 400)
    assert stops == []
