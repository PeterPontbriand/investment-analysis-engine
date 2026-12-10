"""``POST /v1/service/stop``: it asks the server to stop and answers before the server ends."""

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
