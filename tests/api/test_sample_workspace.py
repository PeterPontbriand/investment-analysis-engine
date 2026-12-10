"""The workspace endpoints and the headers every response carries; a stand-in bundle and no network."""

import threading
from pathlib import Path

import httpx2
import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import MOMENTUM
from tests._sample_bundle import TEST_BUILT_ON, discard_sample_workspace, open_sample_workspace, write_test_bundle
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


def _get(client: TestClient, path: str, workspace: str | None = None) -> httpx2.Response:
    headers = AUTH if workspace is None else {**AUTH, "IAN-Workspace": workspace}
    return client.get(path, headers=headers)


def _create(client: TestClient, name: str, kind: str = "sample") -> httpx2.Response:
    return client.post("/v1/workspaces", json={"name": name, "kind": kind}, headers=AUTH)


def _delete(client: TestClient, name: str) -> httpx2.Response:
    return client.delete(f"/v1/workspaces/{name}", headers=AUTH)


def _watchlist_names(client: TestClient, workspace: str | None) -> list[str]:
    return [item["display_name"] for item in _get(client, "/v1/watchlists", workspace).json()["items"]]


@pytest.mark.usefixtures("shipped")
def test_a_new_users_only_workspace_is_default_and_the_shipped_sample_is_available(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = _get(client, "/v1/workspaces")

    assert response.status_code == 200
    assert (response.headers["IAN-Workspace"], response.headers["IAN-Workspace-Kind"]) == ("default", "user")
    assert response.json() == {
        "schema_version": 1,
        "items": [{"schema_version": 1, "name": "default", "kind": "user"}],
        "sample": {
            "available": True,
            "definition_version": SAMPLE_DEFINITION_VERSION,
            "built_on": TEST_BUILT_ON.isoformat(),
        },
    }


def test_an_installation_without_its_sample_says_so_and_refuses_to_create_a_sample_workspace(
    isolated_cli_settings: ProjectSettings, bundled_sample_directory: Path
) -> None:
    assert bundled_sample_directory.is_dir()
    with client_for(isolated_cli_settings) as client:
        shown = _get(client, "/v1/workspaces")
        refused = _create(client, "try")
        after = _get(client, "/v1/workspaces")

    assert shown.json()["sample"] == {"available": False, "definition_version": None, "built_on": None}
    assert (refused.status_code, refused.json()["reason_code"]) == (409, "sample_unavailable")
    assert [item["name"] for item in after.json()["items"]] == ["default"]


@pytest.mark.usefixtures("shipped")
def test_every_response_names_the_workspace_it_used_a_failure_and_a_rejected_request_included(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        assert _create(client, "try").status_code == 200
        statuses = {
            "ok": _get(client, "/v1/info"),
            "unauthenticated": client.get("/v1/info"),
            "not found": _get(client, "/v1/nowhere"),
            "bad request": client.post("/v1/workspaces", json={"kind": "other"}, headers=AUTH),
        }
        assert {key: item.headers["IAN-Workspace"] for key, item in statuses.items()} == dict.fromkeys(
            statuses, "default"
        )
        assert {key: item.headers["IAN-Workspace-Kind"] for key, item in statuses.items()} == dict.fromkeys(
            statuses, "user"
        )
        assert statuses["unauthenticated"].status_code == 401
        assert statuses["bad request"].status_code == 400

        named = _get(client, "/v1/info", "try")
        assert (named.headers["IAN-Workspace"], named.headers["IAN-Workspace-Kind"]) == ("try", "sample")
        # The engine keeps no current workspace: the next request without the header is the user's own again.
        assert _get(client, "/v1/info").headers["IAN-Workspace"] == "default"

        unknown = _get(client, "/v1/watchlists", "nowhere")
        assert (unknown.status_code, unknown.json()["reason_code"]) == (404, "workspace_not_found")
        assert (unknown.headers["IAN-Workspace"], unknown.headers["IAN-Workspace-Kind"]) == ("default", "user")


@pytest.mark.usefixtures("shipped")
def test_several_sample_workspaces_work_apart_from_each_other_and_from_the_users_own(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        assert (_create(client, "first").json()["kind"], _create(client, "second").json()["kind"]) == (
            "sample",
            "sample",
        )
        listed = _get(client, "/v1/workspaces").json()["items"]
        assert [(item["name"], item["kind"]) for item in listed] == [
            ("default", "user"),
            ("first", "sample"),
            ("second", "sample"),
        ]
        added = client.post("/v1/watchlists", json={"name": "Mine"}, headers={**AUTH, "IAN-Workspace": "first"})
        assert added.status_code == 201

        assert set(_watchlist_names(client, "first")) == {SAMPLE_WATCHLIST, "Mine"}
        assert _watchlist_names(client, "second") == [SAMPLE_WATCHLIST]
        assert _watchlist_names(client, None) == []


@pytest.mark.usefixtures("shipped")
def test_deleting_a_sample_workspace_discards_it_and_the_users_own_cannot_be_deleted(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        _create(client, "try")
        deleted = _delete(client, "try")
        after = _get(client, "/v1/watchlists", "try")
        own = _delete(client, "default")
        missing = _delete(client, "try")

    assert (deleted.status_code, deleted.json()["name"], deleted.json()["kind"]) == (200, "try", "sample")
    assert (after.status_code, after.json()["reason_code"]) == (404, "workspace_not_found")
    assert (own.status_code, own.json()["reason_code"]) == (400, "invalid_parameter")
    assert (missing.status_code, missing.json()["reason_code"]) == (404, "workspace_not_found")
    assert not list(isolated_cli_settings.config_dir.parent.rglob("*.sample-*.sqlite3"))


@pytest.mark.usefixtures("shipped")
def test_a_workspace_name_is_unique_and_follows_the_rule(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        first = _create(client, "try")
        again = _create(client, "try")
        default = _create(client, "default")
        spaced = _create(client, "has space")
        user_kind = _create(client, "other", "user")

    assert first.status_code == 200
    assert (again.status_code, again.json()["reason_code"]) == (409, "workspace_name_conflict")
    assert (default.status_code, default.json()["reason_code"]) == (409, "workspace_name_conflict")
    assert (spaced.status_code, spaced.json()["reason_code"]) == (400, "invalid_parameter")
    assert (user_kind.status_code, user_kind.json()["reason_code"]) == (400, "invalid_parameter")


@pytest.mark.usefixtures("shipped")
def test_the_endpoints_of_the_single_workspace_switch_are_gone(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        responses = [
            client.get("/v1/workspace", headers=AUTH),
            client.post("/v1/workspace", json={"kind": "sample"}, headers=AUTH),
            client.get("/v1/sample", headers=AUTH),
        ]
    assert {item.status_code for item in responses} <= {404, 405}


@pytest.mark.usefixtures("shipped")
def test_a_deletion_is_refused_while_a_refresh_runs(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        _create(client, "try")
        gate = threading.Event()
        with fakes(Probe(), FakeRuns(gate=gate)):
            started = _start(client, {"entries": [_entry(MOMENTUM, "KO")], "save": False, "workers": 1})
            deleting = _delete(client, "try")
            gate.set()
            _ended(client, started.json()["refresh_id"])

    assert started.status_code == 202
    assert (deleting.status_code, deleting.json()["reason_code"]) == (409, "workspace_switch_refused")


def test_the_requests_body_is_checked(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        assert client.post("/v1/workspaces", json={"kind": "sample"}, headers=AUTH).status_code == 400
        assert client.post("/v1/workspaces", json={"name": "x"}, headers=AUTH).status_code == 400
        assert client.post("/v1/workspaces", json={"name": "x", "kind": "mine"}, headers=AUTH).status_code == 400
        assert (
            client.post("/v1/workspaces", json={"name": "x", "kind": "sample", "y": 1}, headers=AUTH).status_code == 400
        )


@pytest.mark.usefixtures("shipped")
def test_a_workspace_made_outside_the_server_shows_at_the_next_request(isolated_cli_settings: ProjectSettings) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        open_sample_workspace(context, "outside")  # a command-line creation in another process
        assert [item["name"] for item in _get(client, "/v1/workspaces").json()["items"]] == ["default", "outside"]
        assert _get(client, "/v1/info", "outside").headers["IAN-Workspace-Kind"] == "sample"
        discard_sample_workspace(context, "outside")
        assert _get(client, "/v1/watchlists", "outside").status_code == 404
