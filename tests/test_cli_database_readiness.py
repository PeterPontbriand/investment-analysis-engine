"""Analysis storage failures retain their safe presentation and bypass contracts."""

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.cli_support import database_message
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import migrations, readiness
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from scripts.repository_root import REPOSITORY_ROOT

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

COMMANDS = ["momentum", "graham-number", "graham-growth", "fcf-growth"]


def arguments(command: str) -> list[str]:
    """Use valid offline arguments so storage, rather than parsing, fails."""
    return [command, "SYNTH", *(["-g", "5", "-y", "4.5"] if command == "graham-growth" else [])]


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("mode", [[], ["--details"], ["--diagnostics"], ["--json"]])
@pytest.mark.parametrize("reason", list(DatabaseReason))
def test_typed_readiness_failure_preserves_envelope_and_closes_storage(
    tmp_path: Path, command: str, mode: list[str], reason: DatabaseReason
) -> None:
    path = tmp_path / "selected % café.sqlite3"
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    error = DatabaseError(reason, path, "0001_persistence")
    error.__cause__ = RuntimeError("private SQL parameters and credentials")
    with (
        patch("investment_analysis_engine.application.providers.SQLiteDatabase", return_value=database),
        patch("investment_analysis_engine.application.providers.ensure_database_ready", side_effect=error),
        patch(
            "investment_analysis_engine.strategies.fcf_growth.application.build_sec_production_provider",
            side_effect=AssertionError("Provider must not run"),
        ) as facts,
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.fetch_historical_data",
            side_effect=AssertionError("Provider must not run"),
        ) as history,
    ):
        result = CliRunner().invoke(app, [*arguments(command), *mode])
    assert result.exit_code == 1, result.output
    facts.assert_not_called()
    history.assert_not_called()
    assert "private SQL" not in result.output
    if mode == ["--json"]:
        report = json.loads(result.stdout)
        assert report["schema_version"] == 16
        assert report["status"] == "error"
        assert report["result"] is None
        assert report["reason_code"] == reason.value
        assert report["reason"] == database_message(error)
        assert report["database"] == {"database_path": str(path), "expected_revision": "0001_persistence"}
        assert not result.stderr
    else:
        assert not result.stdout
        assert result.stderr.strip() == database_message(error)
    assert not path.exists()
    with pytest.raises(RuntimeError, match="closed"), database.read():
        pytest.fail("Storage leaked after a readiness failure.")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize("state", ["incompatible", "corrupt", "older"])
def test_real_rejected_storage_precedes_provider_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, command: str, state: str
) -> None:
    path = tmp_path / "selected.sqlite3"
    selected = ProjectSettings(database_url=f"sqlite:///{path.as_posix()}")
    if state == "corrupt":
        path.write_bytes(b"private-invalid-file")
        reason = DatabaseReason.INVALID_FILE
    elif state == "incompatible":
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("CREATE TABLE private_records(value TEXT)")
            connection.commit()
        reason = DatabaseReason.INCOMPATIBLE_SCHEMA
    else:
        database = SQLiteDatabase(selected)
        try:
            readiness.ensure_database_ready(database)
        finally:
            database.close()
        resources = migrations.migration_resources()
        monkeypatch.setattr(
            readiness,
            "migration_resources",
            lambda: replace(resources, head="synthetic_head", ancestors=frozenset({resources.head})),
        )
        reason = DatabaseReason.UPGRADE_REQUIRED
    before = path.read_bytes()
    with (
        patch("investment_analysis_engine.cli_support.settings", selected),
        patch(
            "investment_analysis_engine.strategies.fcf_growth.application.build_sec_production_provider",
            side_effect=AssertionError("Provider must not run"),
        ) as facts,
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.fetch_historical_data",
            side_effect=AssertionError("Provider must not run"),
        ) as history,
    ):
        result = CliRunner().invoke(app, [*arguments(command), "--json"])
    assert result.exit_code == 1, result.output
    report = json.loads(result.stdout)
    assert report["reason_code"] == reason.value
    assert json.dumps(str(path), ensure_ascii=False) in report["reason"]
    assert ("\n\n    ian db upgrade\n\n" in report["reason"]) == (state == "older")
    assert not result.stderr
    assert path.read_bytes() == before
    facts.assert_not_called()
    history.assert_not_called()


@pytest.mark.parametrize("command", [[], *[[name] for name in COMMANDS], ["db"], ["db", "status"], ["db", "upgrade"]])
def test_help_never_opens_storage(tmp_path: Path, command: list[str]) -> None:
    path = tmp_path / "absent" / "help.sqlite3"
    selected = ProjectSettings(database_url=f"sqlite:///{path.as_posix()}")
    with (
        patch("investment_analysis_engine.cli_support.settings", selected),
        patch("investment_analysis_engine.cli_database_target.settings", selected),
        patch(
            "investment_analysis_engine.application.providers.SQLiteDatabase",
            side_effect=AssertionError("Storage must not open"),
        ) as analysis_db,
        patch(
            "investment_analysis_engine.cli_database.SQLiteDatabase",
            side_effect=AssertionError("Storage must not open"),
        ) as maintenance_db,
    ):
        result = CliRunner().invoke(app, [*command, "--help"])
    assert result.exit_code == 0, result.output
    analysis_db.assert_not_called()
    maintenance_db.assert_not_called()
    assert not path.parent.exists()


def test_fresh_process_cli_import_does_not_connect_or_create_storage(tmp_path: Path) -> None:
    path = tmp_path / "absent" / "import.sqlite3"
    environment = dict(os.environ, IAN_DATABASE_URL=f"sqlite:///{path.as_posix()}")
    script = (
        "from unittest.mock import patch\n"
        "with patch('sqlite3.connect', side_effect=AssertionError('Import must not connect')) as connect:\n"
        "    import investment_analysis_engine.cli\n"
        "    connect.assert_not_called()\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPOSITORY_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert not result.stdout
    assert not path.parent.exists()
