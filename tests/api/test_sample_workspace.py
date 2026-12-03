"""The workspace endpoints and the header every response carries; a stand-in bundle and no network."""

import threading
from pathlib import Path

import httpx2
import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.application.workspaces import use_own_workspace, use_sample
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import MOMENTUM
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle
from tests.api._support import AUTH, client_for
from tests.api.test_refresh_jobs import _ended, _entry, _start
from tests.application._refresh_fakes import FakeRuns, Probe, fakes

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

SAMPLE_WATCHLIST = "Shipped sample"


@pytest.fixture
def shipped(bundled_sample_directory: Path, tmp_path: Path) -> Path:
    """Install a stand-in bundle holding one watchlist and return its folder."""
    write_test_bundle(bundled_sample_directory, tmp_path, SAMPLE_WATCHLIST)
    return bundled_sample_directory


def _get(client: TestClient, path: str) -> httpx2.Response:
    return client.get(path, headers=AUTH)


def _switch(client: TestClient, kind: str) -> httpx2.Response:
    return client.post("/v1/workspace", json={"kind": kind}, headers=AUTH)


@pytest.mark.usefixtures("shipped")
def test_a_new_servers_workspace_is_the_users_own_and_the_shipped_sample_is_available(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = _get(client, "/v1/workspace")

    assert response.status_code == 200
    assert response.headers["IAN-Workspace"] == "user"
    assert response.json() == {
        "schema_version": 2,
        "active": "user",
        "sample": {
            "available": True,
            "definition_version": SAMPLE_DEFINITION_VERSION,
            "built_on": TEST_BUILT_ON.isoformat(),
        },
    }


def test_an_installation_without_its_sample_says_so_and_refuses_to_open_it(
    isolated_cli_settings: ProjectSettings, bundled_sample_directory: Path
) -> None:
    assert bundled_sample_directory.is_dir()
    with client_for(isolated_cli_settings) as client:
        shown = _get(client, "/v1/workspace")
        refused = _switch(client, "sample")
        after = _get(client, "/v1/workspace")

    assert shown.json()["sample"] == {"available": False, "definition_version": None, "built_on": None}
    assert (refused.status_code, refused.json()["reason_code"]) == (409, "sample_unavailable")
    assert refused.headers["IAN-Workspace"] == "user"
    assert after.json()["active"] == "user"


@pytest.mark.usefixtures("shipped")
def test_every_response_names_the_workspace_a_failure_and_a_rejected_request_included(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        statuses = {
            "ok": _get(client, "/v1/info"),
            "unauthenticated": client.get("/v1/info"),
            "not found": _get(client, "/v1/nowhere"),
            "bad request": client.post("/v1/workspace", json={"kind": "other"}, headers=AUTH),
        }
        assert {key: item.headers["IAN-Workspace"] for key, item in statuses.items()} == dict.fromkeys(statuses, "user")
        assert statuses["unauthenticated"].status_code == 401
        assert statuses["bad request"].status_code == 400
        assert _get(client, "/v1/info").json()["workspace"] == "user"

        opened = _switch(client, "sample")
        assert opened.status_code == 200
        assert opened.headers["IAN-Workspace"] == "sample"
        assert opened.json()["active"] == "sample"
        assert {item.headers["IAN-Workspace"] for item in (_get(client, "/v1/info"), _get(client, "/v1/nowhere"))} == {
            "sample"
        }
        assert _get(client, "/v1/info").json()["workspace"] == "sample"

        left = _switch(client, "user")
        assert left.headers["IAN-Workspace"] == "user"
        assert left.json()["active"] == "user"


@pytest.mark.usefixtures("shipped")
def test_the_endpoints_that_built_and_removed_the_sample_are_gone(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        responses = [
            client.get("/v1/sample", headers=AUTH),
            client.post("/v1/sample", headers=AUTH),
            client.delete("/v1/sample", headers=AUTH),
        ]
    assert {item.status_code for item in responses} <= {404, 405}


@pytest.mark.usefixtures("shipped")
def test_a_switch_is_refused_while_a_refresh_runs(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        gate = threading.Event()
        with fakes(Probe(), FakeRuns(gate=gate)):
            started = _start(client, {"entries": [_entry(MOMENTUM, "KO")], "save": False, "workers": 1})
            switching = _switch(client, "sample")
            gate.set()
            _ended(client, started.json()["refresh_id"])

    assert started.status_code == 202
    assert (switching.status_code, switching.json()["reason_code"]) == (409, "workspace_switch_refused")


def test_the_requests_body_is_checked(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        assert _switch(client, "mine").status_code == 400
        assert client.post("/v1/workspace", json={}, headers=AUTH).status_code == 400
        assert client.post("/v1/workspace", json={"kind": "user", "x": 1}, headers=AUTH).status_code == 400


@pytest.mark.usefixtures("shipped")
def test_a_switch_made_outside_the_server_shows_at_the_next_request(isolated_cli_settings: ProjectSettings) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        use_sample(context)  # a command-line switch in another process
        assert _get(client, "/v1/workspace").json()["active"] == "sample"
        assert _get(client, "/v1/info").headers["IAN-Workspace"] == "sample"
        use_own_workspace(context)
        assert _get(client, "/v1/workspace").json()["active"] == "user"
