"""The database identity: kept by a backup and a restore, new after an erase, followed by the registry."""

from pathlib import Path
from uuid import UUID

from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from tests.api._support import AUTH, client_for, runs_by_alias, store

DATABASE = "/v1/database"
BACKUPS = "/v1/database/backups"


def _registry_id(settings: ProjectSettings) -> UUID:
    return load_store(settings.config_dir).default_database().database_id


def test_the_status_and_the_description_show_the_same_identity_and_the_registry_takes_it(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        status = client.get(DATABASE, headers=AUTH).json()
        info = client.get("/v1/info", headers=AUTH).json()

    assert status["database_id"] == info["database_id"]
    assert _registry_id(isolated_cli_settings) == UUID(status["database_id"])


def test_a_backup_and_a_restore_keep_the_identity(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        before = client.get(DATABASE, headers=AUTH).json()["database_id"]
        backup_id = client.post(BACKUPS, headers=AUTH).json()["id"]
        restored = client.post(f"{DATABASE}/restore", json={"backup_id": backup_id}, headers=AUTH).json()

    assert restored["database_id"] == before
    assert _registry_id(isolated_cli_settings) == UUID(before)


def test_an_erased_database_has_no_identity_and_a_new_one_gets_another(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        before = client.get(DATABASE, headers=AUTH).json()["database_id"]
        erased = client.post(f"{DATABASE}/erase", headers=AUTH).json()
        client.get("/v1/watchlists", headers=AUTH)
        after = client.get(DATABASE, headers=AUTH).json()

    assert (erased["database_id"], erased["saved_runs"], erased["size_bytes"]) == (None, None, None)
    assert after["database_id"] not in (None, before)
    assert _registry_id(isolated_cli_settings) == UUID(after["database_id"])


def test_a_restore_of_a_backup_from_before_an_erase_brings_back_the_identity_it_had(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        first = client.get(DATABASE, headers=AUTH).json()["database_id"]
        backup_id = client.post(BACKUPS, headers=AUTH).json()["id"]
        client.post(f"{DATABASE}/erase", headers=AUTH)
        client.get("/v1/watchlists", headers=AUTH)
        second = client.get(DATABASE, headers=AUTH).json()["database_id"]
        restored = client.post(f"{DATABASE}/restore", json={"backup_id": backup_id}, headers=AUTH).json()

    assert second != first
    assert restored["database_id"] == first
    assert _registry_id(isolated_cli_settings) == UUID(first)


def test_the_status_counts_the_saved_runs_and_reports_the_size(isolated_cli_settings: ProjectSettings) -> None:
    runs = tuple(runs_by_alias().values())
    store(isolated_cli_settings, *runs)

    with client_for(isolated_cli_settings) as client:
        document = client.get(DATABASE, headers=AUTH).json()

    assert document["saved_runs"] == len(runs)
    assert document["size_bytes"] >= Path(isolated_cli_settings.database_url.removeprefix("sqlite:///")).stat().st_size
