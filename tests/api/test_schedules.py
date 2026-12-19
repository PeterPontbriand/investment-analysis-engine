"""The schedule endpoints, the service status's next run and a scheduled refresh through the service's own app."""

import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from starlette.testclient import TestClient

from investment_analysis_engine.api.app import scheduler_of
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.watchlists import create_watchlist, get_watchlist_summary
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests.api._support import AUTH, client_for
from tests.api.test_users_and_clients import CREDENTIAL_AUTH, _bearer, _failure, _register, service_client_for
from tests.application._refresh_fakes import Probe, fakes
from tests.application.test_refresh import _seed

_BODY = {"days": ["wed", "mon"], "local_time": "09:30", "time_zone": "America/Toronto"}


def _watchlist(settings: ProjectSettings, name: str = "Core") -> str:
    context = ApplicationContext(settings=settings)
    create_watchlist(context, name)
    return str(get_watchlist_summary(context, WatchlistName(name)).watchlist_id)


def _put(client: TestClient, watchlist_id: str, body: dict[str, Any], headers: dict[str, str] = AUTH) -> Any:
    return client.put(f"/v1/watchlists/{watchlist_id}/schedule", json=body, headers=headers)


def test_a_schedule_is_set_read_listed_and_removed(isolated_cli_settings: ProjectSettings) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        before = client.get("/v1/schedules", headers=AUTH).json()
        set_response = _put(client, watchlist_id, _BODY)
        read = client.get(f"/v1/watchlists/{watchlist_id}/schedule", headers=AUTH)
        listed = client.get("/v1/schedules", headers=AUTH).json()
        removed = client.delete(f"/v1/watchlists/{watchlist_id}/schedule", headers=AUTH)
        gone = client.get(f"/v1/watchlists/{watchlist_id}/schedule", headers=AUTH)
        after = client.get("/v1/schedules", headers=AUTH).json()

    assert before == {"schema_version": 3, "items": [], "has_more": False}
    document = set_response.json()
    assert set_response.status_code == 200
    assert list(document) == [
        "schema_version",
        "watchlist_id",
        "watchlist_name",
        "days",
        "local_time",
        "time_zone",
        "next_run_at",
        "last_due_at",
        "last_due_result",
        "last_refresh_id",
    ]
    assert (document["last_due_at"], document["last_due_result"], document["last_refresh_id"]) == (None, None, None)
    assert (document["watchlist_id"], document["watchlist_name"]) == (watchlist_id, "Core")
    assert (document["days"], document["local_time"], document["time_zone"]) == (
        ["mon", "wed"],
        "09:30",
        "America/Toronto",
    )
    assert datetime.fromisoformat(document["next_run_at"]) > datetime.now(UTC)
    assert read.json() == document
    assert listed == {"schema_version": 3, "items": [document], "has_more": False}
    assert removed.status_code == 200
    assert removed.json() == document
    _failure(gone, 404, "schedule_not_found")
    assert after["items"] == []


def test_setting_a_schedule_again_replaces_it(isolated_cli_settings: ProjectSettings) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        _put(client, watchlist_id, _BODY)
        replaced = _put(client, watchlist_id, {"days": ["sun"], "local_time": "23:00", "time_zone": "UTC"})
        listed = client.get("/v1/schedules", headers=AUTH).json()
    assert replaced.json()["days"] == ["sun"]
    assert [item["local_time"] for item in listed["items"]] == ["23:00"]


def test_the_schedule_list_pages_with_limit_and_offset(isolated_cli_settings: ProjectSettings) -> None:
    first = _watchlist(isolated_cli_settings, "First")
    second = _watchlist(isolated_cli_settings, "Second")
    with client_for(isolated_cli_settings) as client:
        _put(client, first, _BODY)
        _put(client, second, _BODY)
        page = client.get("/v1/schedules", params={"limit": 1}, headers=AUTH).json()
        rest = client.get("/v1/schedules", params={"limit": 1, "offset": 1}, headers=AUTH).json()
        refused = client.get("/v1/schedules", params={"limit": 0}, headers=AUTH)

    assert (len(page["items"]), page["has_more"]) == (1, True)
    assert (len(rest["items"]), rest["has_more"]) == (1, False)
    assert {page["items"][0]["watchlist_id"], rest["items"][0]["watchlist_id"]} == {first, second}
    assert (refused.status_code, refused.json()["parameters"]) == (400, ["limit"])


def test_a_rejected_value_names_its_parameter_and_an_unknown_watchlist_is_not_found(
    isolated_cli_settings: ProjectSettings,
) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    unknown = "00000000-0000-4000-8000-000000000000"
    with client_for(isolated_cli_settings) as client:
        bad_day = _put(client, watchlist_id, _BODY | {"days": ["someday"]})
        bad_time = _put(client, watchlist_id, _BODY | {"local_time": "9.30"})
        bad_zone = _put(client, watchlist_id, _BODY | {"time_zone": "Mars/Olympus"})
        no_days = _put(client, watchlist_id, _BODY | {"days": []})
        extra = _put(client, watchlist_id, _BODY | {"hour": 9})
        missing = _put(client, unknown, _BODY)
        missing_read = client.get(f"/v1/watchlists/{unknown}/schedule", headers=AUTH)
        stored = client.get("/v1/schedules", headers=AUTH).json()

    for response, parameter in (
        (bad_day, "days"),
        (bad_time, "local_time"),
        (bad_zone, "time_zone"),
        (no_days, "days"),
    ):
        assert response.status_code == 400, response.text
        assert response.json()["reason_code"] == "invalid_parameter"
        assert response.json()["parameters"] == [parameter]
    assert extra.status_code == 400
    _failure(missing, 404, "watchlist_not_found")
    _failure(missing_read, 404, "watchlist_not_found")
    assert stored["items"] == []  # a rejected request changed nothing


def test_a_schedule_goes_with_its_watchlist(isolated_cli_settings: ProjectSettings) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        _put(client, watchlist_id, _BODY)
        assert client.delete(f"/v1/watchlists/{watchlist_id}", headers=AUTH).status_code == 200
        assert client.get("/v1/schedules", headers=AUTH).json()["items"] == []


def test_reading_needs_read_and_changing_needs_edit(isolated_cli_settings: ProjectSettings) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    with service_client_for(isolated_cli_settings) as client:
        reader = _bearer(_register(client, ["read"], name="Reader")["token"])
        editor = _bearer(_register(client, ["read", "edit"], name="Editor")["token"])
        refused_set = _put(client, watchlist_id, _BODY, reader)
        refused_remove = client.delete(f"/v1/watchlists/{watchlist_id}/schedule", headers=reader)
        accepted = _put(client, watchlist_id, _BODY, editor)
        read = client.get("/v1/schedules", headers=reader)
    _failure(refused_set, 403, "scope_not_granted")
    _failure(refused_remove, 403, "scope_not_granted")
    assert accepted.status_code == 200
    assert read.status_code == 200
    assert len(read.json()["items"]) == 1


def test_the_status_of_the_service_shows_the_next_scheduled_run_and_ian_serve_shows_none(
    isolated_cli_settings: ProjectSettings,
) -> None:
    watchlist_id = _watchlist(isolated_cli_settings)
    with service_client_for(isolated_cli_settings) as client:
        editor = _bearer(_register(client, ["read", "edit"], name="Desktop")["token"])
        empty = client.get("/v1/service", headers=CREDENTIAL_AUTH).json()
        document = _put(client, watchlist_id, _BODY, editor).json()
        status = client.get("/v1/service", headers=CREDENTIAL_AUTH).json()
    with client_for(isolated_cli_settings) as client:
        serve_status = client.get("/v1/service", headers=AUTH).json()

    assert empty["next_scheduled_run"] is None
    assert status["next_scheduled_run"] == document["next_run_at"]
    assert serve_status["next_scheduled_run"] is None  # ian serve runs no scheduler, so it promises no run


def test_the_service_starts_a_due_refresh_with_the_origin_schedule(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings)
    watchlist_id = str(get_watchlist_summary(context, WatchlistName("Core")).watchlist_id)
    with service_client_for(isolated_cli_settings) as client, fakes(Probe()):
        token = _bearer(_register(client, ["read", "edit", "analyze"], name="Desktop")["token"])
        every_day = {
            "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
            "local_time": "00:00",
            "time_zone": "UTC",
        }
        set_response = _put(client, watchlist_id, every_day, token)
        assert set_response.status_code == 200
        scheduler = scheduler_of(client.app)  # type: ignore[arg-type]
        assert scheduler is not None
        next_run = scheduler.next_run()
        assert next_run is not None
        assert datetime.fromisoformat(set_response.json()["next_run_at"]) == next_run
        scheduler.tick(next_run + timedelta(minutes=5))

        latest = client.get("/v1/refreshes/job", headers=token)
        assert latest.status_code == 200, latest.text
        refresh_id = latest.json()["refresh_id"]
        for _ in range(1500):
            job = client.get(f"/v1/refreshes/{refresh_id}/job", headers=token).json()
            if job["state"] == "completed":
                break
            threading.Event().wait(0.01)
        record = client.get(f"/v1/refreshes/{refresh_id}", headers=token).json()
        scheduler.tick(next_run + timedelta(minutes=6))
        again = client.get("/v1/refreshes/job", headers=token).json()

    assert job["state"] == "completed"
    assert job["watchlist_id"] == watchlist_id
    assert record["refresh"]["origin"] == "schedule"
    assert again["refresh_id"] == refresh_id  # the same instant never starts a second refresh
