"""The database endpoints: status, backups, upgrade, restore and erase.

It includes a server started over a database that needs its one-time upgrade.
"""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from uuid import UUID

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.refresh_jobs import RefreshJobs
from investment_analysis_engine.config import ProjectSettings
from tests._older_database import OLDER_REVISION, older_database_settings
from tests.api._support import AUTH, HOST, client_for

DATABASE = "/v1/database"
BACKUPS = "/v1/database/backups"


def _path(settings: ProjectSettings) -> Path:
    return Path(settings.database_url.removeprefix("sqlite:///"))


def test_the_status_of_a_ready_database(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get(DATABASE, headers=AUTH)

    document = response.json()
    assert response.status_code == 200
    assert (document["state"], document["upgrade_needed"], document["backups"]) == ("ready", False, 0)
    assert document["current_revision"] == document["expected_revision"]
    assert document["schema_version"] == 3
    assert document["personal_use_data_stored"] is False
    assert UUID(document["database_id"]).version == 4
    assert (document["saved_runs"], document["size_bytes"] > 0) == (0, True)


def test_a_backup_is_made_listed_and_deleted_without_naming_a_path(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        created = client.post(BACKUPS, headers=AUTH)
        listed = client.get(BACKUPS, headers=AUTH)
        backup_id = created.json()["id"]
        deleted = client.delete(f"{BACKUPS}/{backup_id}", headers=AUTH)
        missing = client.delete(f"{BACKUPS}/{backup_id}", headers=AUTH)

    assert created.status_code == 201
    assert created.json()["kind"] == "manual"
    assert created.json()["size_bytes"] > 0
    assert [item["id"] for item in listed.json()["backups"]] == [backup_id]
    assert str(_path(isolated_cli_settings).parent) not in created.text + listed.text
    assert (deleted.status_code, deleted.json()["backups"]) == (200, [])
    assert (missing.status_code, missing.json()["reason_code"]) == (404, "backup_not_found")


def test_restore_replaces_the_data_and_an_unknown_or_malformed_request_is_refused(
    isolated_cli_settings: ProjectSettings,
) -> None:
    path = _path(isolated_cli_settings)
    with client_for(isolated_cli_settings) as client:
        backup_id = client.post(BACKUPS, headers=AUTH).json()["id"]
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("INSERT INTO schema_metadata VALUES ('marker', 3)")
            connection.commit()
        restored = client.post(f"{DATABASE}/restore", json={"backup_id": backup_id}, headers=AUTH)
        unknown = client.post(f"{DATABASE}/restore", json={"backup_id": "bk-20200101T000000Z"}, headers=AUTH)
        malformed = client.post(f"{DATABASE}/restore", json={}, headers=AUTH)

    assert (restored.status_code, restored.json()["state"], restored.json()["backups"]) == (200, "ready", 2)
    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("SELECT 1 FROM schema_metadata WHERE metadata_key = 'marker'").fetchone() is None
    assert (unknown.status_code, unknown.json()["reason_code"]) == (404, "backup_not_found")
    assert (malformed.status_code, malformed.json()["reason_code"]) == (400, "invalid_parameter")


def test_erase_with_delete_backups_deletes_everything_and_the_next_use_starts_empty(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        client.post(BACKUPS, headers=AUTH)
        erased = client.post(f"{DATABASE}/erase", json={"delete_backups": True}, headers=AUTH)
        listed = client.get("/v1/watchlists", headers=AUTH)

    assert (erased.status_code, erased.json()["state"], erased.json()["backups"]) == (200, "missing", 0)
    assert listed.status_code == 200
    assert listed.json()["items"] == []
    assert _path(isolated_cli_settings).exists()


def test_erase_keeps_the_backups_without_a_body_or_when_told_to_and_a_kept_backup_restores(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        made = client.post(BACKUPS, headers=AUTH).json()
        bare = client.post(f"{DATABASE}/erase", headers=AUTH)
        restored = client.post(f"{DATABASE}/restore", json={"backup_id": made["id"]}, headers=AUTH)
        explicit = client.post(f"{DATABASE}/erase", json={"delete_backups": False}, headers=AUTH)
        wrong_type = client.post(f"{DATABASE}/erase", json={"delete_backups": "yes"}, headers=AUTH)
        unknown = client.post(f"{DATABASE}/erase", json={"keep_backups": True}, headers=AUTH)

    assert (bare.status_code, bare.json()["state"], bare.json()["backups"]) == (200, "missing", 1)
    assert (restored.status_code, restored.json()["state"]) == (200, "ready")
    assert (explicit.status_code, explicit.json()["backups"]) == (200, 1)
    assert (wrong_type.status_code, wrong_type.json()["reason_code"]) == (400, "invalid_parameter")
    assert (unknown.status_code, unknown.json()["reason_code"]) == (400, "invalid_parameter")


def test_a_server_over_a_database_that_needs_its_upgrade_serves_only_info_and_the_database_care(
    tmp_path: Path,
) -> None:
    settings = older_database_settings(tmp_path)
    with client_for(settings) as client:
        info = client.get("/v1/info", headers=AUTH)
        status = client.get(DATABASE, headers=AUTH)
        watchlists = client.get("/v1/watchlists", headers=AUTH)
        upgraded = client.post(f"{DATABASE}/upgrade", headers=AUTH)
        after = client.get("/v1/watchlists", headers=AUTH)

    assert info.status_code == 200
    assert (status.json()["state"], status.json()["upgrade_needed"]) == ("upgrade_required", True)
    assert status.json()["current_revision"] == OLDER_REVISION
    assert (watchlists.status_code, watchlists.json()["reason_code"]) == (503, "database_upgrade_required")
    document = upgraded.json()
    assert (upgraded.status_code, document["outcome"], document["from_revision"]) == (200, "upgraded", OLDER_REVISION)
    assert document["backup"]["kind"] == "before_upgrade"
    assert after.status_code == 200


def test_concurrent_requests_over_a_database_that_needs_its_upgrade_answer_as_sequential_ones(
    tmp_path: Path,
) -> None:
    settings = older_database_settings(tmp_path)
    paths = [DATABASE, "/v1/watchlists"] * 6
    with client_for(settings) as client, ThreadPoolExecutor(len(paths)) as pool:
        responses = list(pool.map(lambda path: client.get(path, headers=AUTH), paths))

    for path, response in zip(paths, responses, strict=True):
        if path == DATABASE:
            assert (response.status_code, response.json()["state"]) == (200, "upgrade_required")
        else:
            assert (response.status_code, response.json()["reason_code"]) == (503, "database_upgrade_required")


def test_upgrade_restore_and_erase_are_refused_while_a_refresh_runs(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(RefreshJobs, "is_running", lambda _self: True)
    app = create_app(
        context=ApplicationContext(settings=isolated_cli_settings), token="t", port=8123, stop_server=lambda: None
    )
    with TestClient(app, base_url=f"http://{HOST}") as client:
        headers = {"Authorization": "Bearer t"}
        answers = [
            client.post(f"{DATABASE}/upgrade", headers=headers),
            client.post(f"{DATABASE}/restore", json={"backup_id": "bk-20200101T000000Z"}, headers=headers),
            client.post(f"{DATABASE}/erase", headers=headers),
        ]
        backup = client.post(BACKUPS, headers=headers)

    assert [(item.status_code, item.json()["reason_code"]) for item in answers] == [(409, "operation_in_progress")] * 3
    assert backup.status_code == 201
