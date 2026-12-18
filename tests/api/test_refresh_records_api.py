"""The refresh record through the API: one refresh by its ID, a watchlist's latest refresh and a refresh with no run."""

import threading
import time
from uuid import UUID, uuid4

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.application.watchlists import create_watchlist, get_watchlist_summary, list_watchlists
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import NewRefreshRecord, RefreshRecordState
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from investment_analysis_engine.workspace.repositories.refresh_records import SQLiteRefreshRecordRepository
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests._refresh_runs import at, refresh_run
from tests.api._support import AUTH, client_for
from tests.api.test_refresh_jobs import _MOMENTUM, _ended, _entry, _start
from tests.application._refresh_fakes import FakeRuns, Probe, fakes
from tests.application.test_refresh import _seed

FIRST = UUID("cccccccc-0000-4000-8000-000000000001")
SECOND = UUID("cccccccc-0000-4000-8000-000000000002")


def _write(settings: ProjectSettings, action: str, refresh_id: UUID, watchlist: tuple[UUID, str] | None) -> None:
    database = SQLiteDatabase(settings)
    try:
        records = SQLiteRefreshRecordRepository(database)
        new = NewRefreshRecord(
            refresh_id=refresh_id,
            watchlist_id=None if watchlist is None else watchlist[0],
            watchlist_name=None if watchlist is None else watchlist[1],
            origin="api",
            entry_count=2,
        )
        if action == "queue":
            records.queue(new, at(3))
        else:
            records.start(new, at(3))
            records.end(
                refresh_id,
                RefreshRecordState.STOPPED,
                at(4),
                unexpected_problem_count=0,
                not_started_count=2,
            )
    finally:
        database.close()


def test_one_refresh_is_read_by_its_id_from_its_record_when_it_saved_no_run(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _write(isolated_cli_settings, "stop", FIRST, None)

    with client_for(isolated_cli_settings) as client:
        response = client.get(f"/v1/refreshes/{FIRST}", headers=AUTH)
        listed = client.get("/v1/refreshes", headers=AUTH).json()["items"]

    assert response.status_code == 200
    document = response.json()
    assert list(document) == ["schema_version", "refresh"]
    assert document["schema_version"] == 2
    assert document["refresh"] == listed[0]
    assert document["refresh"] == {
        "refresh_id": str(FIRST),
        "watchlist_id": None,
        "watchlist_name": None,
        "first_completed_at": None,
        "last_completed_at": None,
        "run_count": 0,
        "outcome_counts": {"completed": 0, "unavailable": 0, "not_applicable": 0, "failed": 0},
        "origin": "api",
        "origin_kind": "api",
        "started_at": document["refresh"]["started_at"],
        "ended_at": document["refresh"]["ended_at"],
        "end_state": "stopped",
        "entry_count": 2,
        "unexpected_problem_count": 0,
        "not_started_count": 2,
    }


def test_a_queued_refresh_serves_queued_and_a_running_one_serves_no_end_state(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _write(isolated_cli_settings, "queue", FIRST, None)
    database = SQLiteDatabase(isolated_cli_settings)
    try:
        SQLiteRefreshRecordRepository(database).start(NewRefreshRecord(SECOND, None, None, "api", 1), at(5))
    finally:
        database.close()

    with client_for(isolated_cli_settings) as client:
        queued = client.get(f"/v1/refreshes/{FIRST}", headers=AUTH).json()["refresh"]
        running = client.get(f"/v1/refreshes/{SECOND}", headers=AUTH).json()["refresh"]

    assert (queued["end_state"], queued["started_at"], queued["ended_at"]) == ("queued", None, None)
    assert (running["end_state"], running["ended_at"], running["started_at"] is not None) == (None, None, True)


def test_an_unknown_refresh_and_a_malformed_id_are_refused(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        unknown = client.get(f"/v1/refreshes/{uuid4()}", headers=AUTH)
        malformed = client.get("/v1/refreshes/nope", headers=AUTH)
        latest = client.get("/v1/refreshes/job", headers=AUTH)

    assert (unknown.status_code, unknown.json()["reason_code"]) == (404, "analysis_run_not_found")
    assert (malformed.status_code, malformed.json()["reason_code"]) == (400, "invalid_parameter")
    assert latest.json()["reason_code"] == "refresh_job_not_found"  # the job route is not read as a refresh ID


def test_the_comparison_of_a_refresh_with_a_record_and_no_run_has_no_rows(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _write(isolated_cli_settings, "stop", FIRST, None)

    with client_for(isolated_cli_settings) as client:
        response = client.get(f"/v1/refreshes/{FIRST}/compare", headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert (body["strategies"], body["rows"], body["run_count"]) == ([], [], 0)
    assert (body["first_completed_at"], body["last_completed_at"]) == (None, None)
    assert (body["end_state"], body["not_started_count"], body["origin"]) == ("stopped", 2, "api")


def test_each_watchlist_carries_its_latest_refresh_or_null(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings, ("AAPL",))
    core = get_watchlist_summary(context, WatchlistName("Core")).watchlist_id
    _write(isolated_cli_settings, "queue", FIRST, (core, "Core"))
    database = SQLiteDatabase(isolated_cli_settings)
    try:
        SQLiteAnalysisRunRepository(database).insert(refresh_run(SECOND, 0, at(1), watchlist=(core, "Core")))
    finally:
        database.close()
    create_watchlist(context, "Quiet")

    with client_for(isolated_cli_settings) as client:
        items = {item["display_name"]: item for item in client.get("/v1/watchlists", headers=AUTH).json()["items"]}

    assert items["Quiet"]["latest_refresh"] is None
    assert items["Core"]["latest_refresh"]["refresh_id"] == str(FIRST)  # the queued one is the latest activity
    assert items["Core"]["latest_refresh"]["end_state"] == "queued"
    summaries = list_watchlists(context, limit=100, offset=0).summaries
    assert {item.display_name: item.latest_refresh is None for item in summaries} == {
        "Core": False,
        "Quiet": True,
    }


def _record_ended(client: TestClient, refresh_id: object) -> None:
    """Poll the refresh's record until it has an end state."""
    for _ in range(1500):
        record = client.get(f"/v1/refreshes/{refresh_id}", headers=AUTH).json()["refresh"]
        if record["end_state"] is not None:
            return
        time.sleep(0.01)
    raise AssertionError("the refresh did not end")


def test_a_refresh_started_while_one_runs_answers_queued_and_leaves_its_records(
    isolated_cli_settings: ProjectSettings,
) -> None:
    gate, entered = threading.Event(), threading.Event()
    body = {"entries": [_entry(_MOMENTUM, "KO")], "workers": 1}
    with client_for(isolated_cli_settings) as client, fakes(Probe(), FakeRuns(gate=gate, entered=entered)):
        first = _start(client, body).json()
        assert entered.wait(30)
        second = _start(client, body)
        waiting = client.get(f"/v1/refreshes/{second.json()['refresh_id']}", headers=AUTH).json()["refresh"]
        running = client.get(f"/v1/refreshes/{first['refresh_id']}", headers=AUTH).json()["refresh"]
        gate.set()
        # The server keeps only the latest ended job, so the first job may already be gone once the second ends; its
        # record stays, so the test waits on the record.
        _record_ended(client, first["refresh_id"])
        _ended(client, second.json()["refresh_id"])
        done = client.get(f"/v1/refreshes/{second.json()['refresh_id']}", headers=AUTH).json()["refresh"]

    assert second.status_code == 202
    assert second.json()["state"] == "queued"
    assert (waiting["end_state"], waiting["origin"]) == ("queued", "api")
    assert running["end_state"] is None
    assert (done["end_state"], done["run_count"], done["entry_count"]) == ("completed", 1, 1)
    assert waiting["started_at"] is None
    assert done["started_at"] is not None


@pytest.mark.parametrize("path", ["/v1/refreshes/{id}", "/v1/refreshes/{id}/compare"])
def test_the_refresh_routes_need_the_token(isolated_cli_settings: ProjectSettings, path: str) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get(path.format(id=FIRST))

    assert response.status_code in (401, 403)
