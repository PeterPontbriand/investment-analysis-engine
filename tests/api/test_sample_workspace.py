"""The workspace and sample endpoints, the header every response carries, and their refusals; fake providers only."""

import threading
import time

import httpx2
import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION, SampleEntry
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import MOMENTUM
from tests.api._support import AUTH, client_for
from tests.api.test_refresh_jobs import _ended, _entry, _start
from tests.application._refresh_fakes import FakeRuns
from tests.application.test_sample_workspace import (  # noqa: F401 - the autouse fixture
    _fake_providers,
    small_definition,
)

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

_ENDED = {"completed", "failed"}


def _get(client: TestClient, path: str) -> httpx2.Response:
    return client.get(path, headers=AUTH)


def _switch(client: TestClient, kind: str) -> httpx2.Response:
    return client.post("/v1/workspace", json={"kind": kind}, headers=AUTH)


def _wait_for_build(client: TestClient) -> dict[str, object]:
    for _ in range(1500):
        document: dict[str, object] = _get(client, "/v1/sample").json()
        build = document["build"]
        if isinstance(build, dict) and build["state"] in _ENDED:
            return document
        time.sleep(0.01)
    raise AssertionError("the build did not end")


def _built(client: TestClient) -> None:
    with _fake_providers():
        assert client.post("/v1/sample", headers=AUTH).status_code == 202
        assert _wait_for_build(client)["state"] == "ready"


def test_a_new_servers_workspace_is_the_users_own_and_the_sample_is_absent(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = _get(client, "/v1/workspace")
        sample = _get(client, "/v1/sample")

    assert response.status_code == 200
    assert response.headers["IAN-Workspace"] == "user"
    assert response.json() == {
        "schema_version": 1,
        "active": "user",
        "sample": {
            "state": "absent",
            "definition_version": None,
            "current_definition_version": SAMPLE_DEFINITION_VERSION,
            "build": None,
        },
    }
    assert sample.json() == {"schema_version": 1, **response.json()["sample"]}


def test_every_response_names_the_workspace_a_failure_and_a_rejected_request_included(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        _built(client)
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
        assert {item.headers["IAN-Workspace"] for item in (_get(client, "/v1/info"), _get(client, "/v1/nowhere"))} == {
            "sample"
        }
        assert _get(client, "/v1/info").json()["workspace"] == "sample"

        left = _switch(client, "user")
        assert left.headers["IAN-Workspace"] == "user"
        assert left.json()["active"] == "user"


def test_building_follows_the_job_and_the_built_sample_holds_the_definitions_version(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        gate = threading.Event()
        with _fake_providers(FakeRuns(gate=gate)):
            started = client.post("/v1/sample", headers=AUTH)
            running = _get(client, "/v1/sample").json()
            gate.set()
            ended = _wait_for_build(client)

    assert started.status_code == 202
    assert started.json()["build"]["state"] == "running"
    assert started.json()["state"] == "building"
    assert running["state"] == "building"
    assert running["build"]["total_steps"] == 3
    assert ended["state"] == "ready"
    assert ended["definition_version"] == SAMPLE_DEFINITION_VERSION
    assert ended["build"] == {"state": "completed", "completed_steps": 3, "total_steps": 3, "failure": None}


def test_a_failed_build_reports_a_failure_envelope_with_no_path_and_leaves_no_sample(
    isolated_cli_settings: ProjectSettings, tmp_path: object
) -> None:
    with client_for(isolated_cli_settings) as client, _fake_providers(FakeRuns(raising=frozenset({"MSFT"}))):
        assert client.post("/v1/sample", headers=AUTH).status_code == 202
        document = _wait_for_build(client)

    assert document["state"] == "failed"
    assert document["definition_version"] is None
    build = document["build"]
    assert isinstance(build, dict)
    assert build["state"] == "failed"
    assert build["failure"]["reason_code"] == "sample_build_failed"
    assert str(tmp_path) not in str(document)


def test_a_second_build_is_refused_while_one_runs(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        gate = threading.Event()
        with _fake_providers(FakeRuns(gate=gate)):
            assert client.post("/v1/sample", headers=AUTH).status_code == 202
            second = client.post("/v1/sample", headers=AUTH)
            removing = client.delete("/v1/sample", headers=AUTH)
            switching = _switch(client, "sample")
            refreshing = _start(client, {"entries": [_entry(MOMENTUM, "KO")], "save": False, "workers": 1})
            gate.set()
            _wait_for_build(client)

    assert [(item.status_code, item.json()["reason_code"]) for item in (second, removing)] == [
        (409, "sample_build_running"),
        (409, "sample_build_running"),
    ]
    assert (switching.status_code, switching.json()["reason_code"]) == (409, "workspace_switch_refused")
    assert (refreshing.status_code, refreshing.json()["reason_code"]) == (409, "sample_build_running")


def test_opening_the_unbuilt_sample_is_refused_and_the_workspace_stays_the_users_own(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        refused = _switch(client, "sample")
        after = _get(client, "/v1/workspace")

    assert (refused.status_code, refused.json()["reason_code"]) == (409, "sample_not_built")
    assert refused.headers["IAN-Workspace"] == "user"
    assert after.json()["active"] == "user"


def test_the_sample_is_removed_only_when_it_is_not_the_active_workspace(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        _built(client)
        _switch(client, "sample")
        refused = client.delete("/v1/sample", headers=AUTH)
        _switch(client, "user")
        removed = client.delete("/v1/sample", headers=AUTH)

    assert (refused.status_code, refused.json()["reason_code"]) == (409, "sample_active")
    assert removed.status_code == 200
    assert removed.json()["state"] == "absent"
    assert removed.json()["build"] is None


def test_a_switch_is_refused_while_a_refresh_runs_and_a_build_is_refused_too(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        _built(client)
        gate = threading.Event()
        with _fake_providers(FakeRuns(gate=gate)):
            started = _start(client, {"entries": [_entry(MOMENTUM, "KO")], "save": False, "workers": 1})
            switching = _switch(client, "sample")
            building = client.post("/v1/sample", headers=AUTH)
            gate.set()
            _ended(client, started.json()["refresh_id"])

    assert started.status_code == 202
    assert (switching.status_code, switching.json()["reason_code"]) == (409, "workspace_switch_refused")
    assert (building.status_code, building.json()["reason_code"]) == (409, "refresh_job_running")


def test_the_requests_body_is_checked(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        assert _switch(client, "mine").status_code == 400
        assert client.post("/v1/workspace", json={}, headers=AUTH).status_code == 400
        assert client.post("/v1/workspace", json={"kind": "user", "x": 1}, headers=AUTH).status_code == 400


def test_a_switch_made_outside_the_server_shows_at_the_next_request(isolated_cli_settings: ProjectSettings) -> None:
    from investment_analysis_engine.application.context import ApplicationContext  # noqa: PLC0415
    from investment_analysis_engine.application.workspaces import use_own_workspace, use_sample  # noqa: PLC0415

    context = ApplicationContext(settings=isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        _built(client)
        use_sample(context)  # a command-line switch in another process
        assert _get(client, "/v1/workspace").json()["active"] == "sample"
        assert _get(client, "/v1/info").headers["IAN-Workspace"] == "sample"
        use_own_workspace(context)
        assert _get(client, "/v1/workspace").json()["active"] == "user"


def test_the_sample_entries_the_tests_use_exist() -> None:
    assert SampleEntry("AAPL", "momentum").as_of is None


def test_a_definition_that_misses_a_required_input_reports_the_sample_build_failure(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "investment_analysis_engine.application.sample.SAMPLE_ENTRIES", (SampleEntry("JNJ", "graham-growth"),)
    )
    with client_for(isolated_cli_settings) as client, _fake_providers():
        assert client.post("/v1/sample", headers=AUTH).status_code == 202
        document = _wait_for_build(client)

    build = document["build"]
    assert isinstance(build, dict)
    assert build["failure"]["reason_code"] == "sample_build_failed"
