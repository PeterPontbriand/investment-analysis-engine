"""The run record endpoint: the stored record of any saved run, readable by this engine or not."""

import json
import sqlite3
from contextlib import closing
from importlib.metadata import version

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import STRATEGIES
from tests._runs_compare_refresh import alter_row, as_version_3
from tests.api._support import AUTH, client_for, runs_by_alias, store

_UNKNOWN = "00000000-0000-4000-8000-0000000000ee"


def _record(settings: ProjectSettings, run_id: object) -> tuple[int, dict[str, object]]:
    with client_for(settings) as client:
        response = client.get(f"/v1/runs/{run_id}/record", headers=AUTH)
    return response.status_code, response.json()


@pytest.mark.parametrize("alias", [item.alias for item in STRATEGIES])
def test_the_record_of_a_saved_run_holds_its_envelope_its_versions_and_its_database(
    alias: str, isolated_cli_settings: ProjectSettings
) -> None:
    run = runs_by_alias()[alias]
    store(isolated_cli_settings, run)

    status, document = _record(isolated_cli_settings, run.analysis_run_id)
    with client_for(isolated_cli_settings) as client:
        database_id = client.get("/v1/database", headers=AUTH).json()["database_id"]

    assert status == 200
    assert list(document) == [
        "schema_version",
        "engine_version",
        "database_id",
        "analysis_run_id",
        "versions",
        "readable",
        "envelope",
    ]
    assert (document["schema_version"], document["engine_version"]) == (1, version("investment-analysis-engine"))
    assert (document["database_id"], document["analysis_run_id"]) == (database_id, str(run.analysis_run_id))
    assert document["readable"] is True
    assert document["versions"] == {
        "run_schema_version": 5,
        "config_schema_version": run.config_schema_version,
        "method_version": run.method_version,
        "result_schema_version": run.result_schema_version,
        "evidence_codec_version": run.evidence_codec_version,
        "projection_version": run.projection_version,
    }
    assert document["envelope"] == json.loads(json.dumps(run.model_dump(mode="json"), ensure_ascii=False))


def test_the_record_of_a_run_this_engine_cannot_read_still_shows_what_it_stored(
    isolated_cli_settings: ProjectSettings,
) -> None:
    run = runs_by_alias()[STRATEGIES[0].alias]
    store(isolated_cli_settings, run)
    alter_row(isolated_cli_settings, str(run.analysis_run_id), {"run_schema_version": 3}, as_version_3)

    status, document = _record(isolated_cli_settings, run.analysis_run_id)

    assert status == 200
    assert document["readable"] is False
    assert document["versions"]["run_schema_version"] == 3  # type: ignore[index]
    envelope = document["envelope"]
    assert isinstance(envelope, dict)
    assert (envelope["run_schema_version"], envelope["status"], "outcome" in envelope) == (3, "completed", False)


def test_the_record_of_a_run_whose_strategy_version_changed_is_not_readable(
    isolated_cli_settings: ProjectSettings,
) -> None:
    run = runs_by_alias()[STRATEGIES[0].alias]
    store(isolated_cli_settings, run)
    alter_row(
        isolated_cli_settings,
        str(run.analysis_run_id),
        {"result_schema_version": 99},
        lambda document: document.update(result_schema_version=99),
    )

    status, document = _record(isolated_cli_settings, run.analysis_run_id)

    assert (status, document["readable"]) == (200, False)


def test_the_record_of_a_run_of_a_strategy_no_longer_declared_is_not_readable(
    isolated_cli_settings: ProjectSettings,
) -> None:
    run = runs_by_alias()[STRATEGIES[0].alias]
    store(isolated_cli_settings, run)
    alter_row(
        isolated_cli_settings,
        str(run.analysis_run_id),
        {"method_id": "retired_method"},
        lambda document: document.update(method_id="retired_method"),
    )

    status, document = _record(isolated_cli_settings, run.analysis_run_id)

    assert (status, document["readable"]) == (200, False)


def test_an_unknown_run_is_not_found_and_a_malformed_id_is_an_invalid_parameter(
    isolated_cli_settings: ProjectSettings,
) -> None:
    unknown_status, unknown = _record(isolated_cli_settings, _UNKNOWN)
    malformed_status, malformed = _record(isolated_cli_settings, "not-a-uuid")

    assert (unknown_status, unknown["reason_code"]) == (404, "analysis_run_not_found")
    assert (malformed_status, malformed["reason_code"]) == (400, "invalid_parameter")


def test_the_refusal_of_an_unreadable_run_names_its_stored_versions_and_the_versions_read(
    isolated_cli_settings: ProjectSettings,
) -> None:
    run = runs_by_alias()[STRATEGIES[0].alias]
    store(isolated_cli_settings, run)
    alter_row(
        isolated_cli_settings,
        str(run.analysis_run_id),
        {"result_schema_version": 99},
        lambda document: document.update(result_schema_version=99),
    )

    with client_for(isolated_cli_settings) as client:
        shown = client.get(f"/v1/runs/{run.analysis_run_id}", headers=AUTH)

    reason = shown.json()["reason"]
    assert shown.json()["reason_code"] == "unsupported_run_version"
    assert "result 99 (read: " in reason
    assert "run schema 5 (read: 4, 5)" in reason


def test_a_corrupt_stored_envelope_is_an_invalid_stored_run_not_a_record(
    isolated_cli_settings: ProjectSettings,
) -> None:
    run = runs_by_alias()[STRATEGIES[0].alias]
    store(isolated_cli_settings, run)
    path = isolated_cli_settings.database_url.removeprefix("sqlite:///")
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("UPDATE analysis_runs SET envelope_json = '{}'")
        connection.commit()

    status, document = _record(isolated_cli_settings, run.analysis_run_id)

    assert (status, document["reason_code"]) == (500, "invalid_stored_run")
