"""The maintainer script that prepares the shipped sample: reports, audit, file finishing and bundle writing.

Fake providers only: the script's own logic runs for real, against runs a fake analyzer returns.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from unittest.mock import patch

import pytest

from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DEFINITION_VERSION,
    SampleEntry,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.repositories.workspaces import (
    BUNDLE_DATABASE_NAME,
    BUNDLE_DESCRIPTION_NAME,
    bundled_sample,
)
from investment_analysis_engine.data.yfinance.client import YFinanceClient
from scripts import build_sample
from scripts.build_sample import audit_lines, entry_reports, finish_database, prepare
from scripts.release_assets import normalize_version, read_project_version
from tests.application._refresh_fakes import FakeRuns, Probe, fakes

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

_ENTRIES = (SampleEntry("AAPL", "momentum"), SampleEntry("MSFT", "momentum", as_of="2025-06-30"))
_DIRECT = SampleEntry("AAPL", "momentum")
BUILT_ON = date(2026, 12, 3)


@contextmanager
def _fake_providers(runs: FakeRuns | None = None) -> Iterator[FakeRuns]:
    """Replace every provider the build reaches: the refresh's and the saved analysis' run functions and probes."""
    with fakes(Probe(), runs) as chosen:

        def runner(_selection: object) -> FakeRuns:
            return chosen

        with (
            patch("investment_analysis_engine.application.analysis.analysis_runner_for", runner),
            patch("investment_analysis_engine.application.analysis.build_provider_probe", return_value=Probe()),
        ):
            yield chosen


@pytest.fixture(autouse=True)
def small_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shrink the sample to two Momentum entries, the one strategy the fakes can run."""
    monkeypatch.setattr(build_sample, "SAMPLE_ENTRIES", _ENTRIES)
    monkeypatch.setattr(build_sample, "SAMPLE_DIRECT_ANALYSIS", _DIRECT)


def _lines(database: Path, sql: str) -> list[tuple[object, ...]]:
    connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def test_a_build_of_completed_entries_writes_the_bundle_with_its_description(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    printed: list[str] = []
    with _fake_providers():
        reports = prepare(isolated_cli_settings, out, built_on=BUILT_ON, print_line=printed.append)

    assert [(r.ticker, r.alias, r.as_of, r.outcome) for r in reports] == [
        ("AAPL", "momentum", None, "completed"),
        ("MSFT", "momentum", "2025-06-30", "completed"),
        ("AAPL", "momentum", None, "completed"),
    ]
    assert printed[0].startswith("ok   AAPL")
    description = json.loads((out / BUNDLE_DESCRIPTION_NAME).read_text(encoding="utf-8"))
    assert description["definition_version"] == SAMPLE_DEFINITION_VERSION
    assert description["built_on"] == "2026-12-03"
    assert description["engine_version"] == normalize_version(
        read_project_version(Path(build_sample.__file__).resolve().parents[1] / "pyproject.toml")
    )
    assert sorted(path.name for path in out.iterdir()) == sorted([BUNDLE_DATABASE_NAME, BUNDLE_DESCRIPTION_NAME])
    assert bundled_sample(out).available is True
    assert any(line.startswith("AUDIT: rows per table") for line in printed)
    runs = _lines(out / BUNDLE_DATABASE_NAME, "SELECT refresh_id IS NOT NULL FROM analysis_runs")
    assert sorted(int(str(run[0])) for run in runs) == [0, 1, 1]  # two refreshed entries and the saved analysis


def test_every_entry_is_run_and_reported_and_one_failure_writes_nothing(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    printed: list[str] = []
    with _fake_providers(FakeRuns(failing=frozenset({"MSFT"}))):
        reports = prepare(isolated_cli_settings, out, built_on=BUILT_ON, print_line=printed.append)

    assert [r.completed for r in reports] == [True, False, True]  # the entry after the failure still ran
    assert printed[1].startswith("FAIL MSFT")
    assert "2025-06-30" in printed[1]
    assert not out.exists()


def test_a_saved_analysis_that_raises_is_reported_missing_and_writes_nothing(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"
    with _fake_providers(), patch.object(build_sample, "analyze", side_effect=RuntimeError("provider down")):
        reports = prepare(isolated_cli_settings, out, built_on=BUILT_ON, print_line=lambda _line: None)

    assert [r.outcome for r in reports] == ["completed", "completed", "missing"]
    assert not out.exists()


def test_the_database_is_finished_without_caches_or_sidecar_files(tmp_path: Path) -> None:
    database = tmp_path / "built.sqlite3"
    connection = sqlite3.connect(database)
    try:
        connection.execute("CREATE TABLE market_price_observations (x)")
        connection.execute("INSERT INTO market_price_observations VALUES (1)")
        for name in ("resolved_input_cache", "market_data_cache_entries", "personal_use_data"):
            connection.execute(f"CREATE TABLE {name} (x)")
            connection.execute(f"INSERT INTO {name} VALUES (1)")
        connection.execute("CREATE TABLE keep (x)")
        connection.execute("INSERT INTO keep VALUES (1)")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.commit()
    finally:
        connection.close()

    finish_database(database, 7)

    assert sorted(item.name for item in tmp_path.iterdir()) == ["built.sqlite3"]
    assert _lines(database, "PRAGMA user_version") == [(7,)]
    assert _lines(database, "PRAGMA journal_mode") == [("delete",)]
    assert _lines(database, "SELECT COUNT(*) FROM keep") == [(1,)]
    for name in ("resolved_input_cache", "market_data_cache_entries", "market_price_observations", "personal_use_data"):
        assert _lines(database, f"SELECT COUNT(*) FROM {name}") == [(0,)]


def test_the_audit_lists_each_retained_input_with_its_data_source(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with _fake_providers():
        prepare(isolated_cli_settings, tmp_path / "bundle", built_on=BUILT_ON, print_line=lambda _line: None)
    connection = sqlite3.connect(tmp_path / "bundle" / BUNDLE_DATABASE_NAME)
    try:
        connection.execute(
            "UPDATE analysis_runs SET run_schema_version = 4, envelope_json = ?",
            (
                json.dumps(
                    {
                        "inputs": [
                            {"provider_id": "yfinance", "field_name": "price", "value": 1.5},
                            {"provider_id": "sec_edgar", "field_name": "eps"},
                        ]
                    },
                    ensure_ascii=False,
                ),
            ),
        )
        connection.commit()
    finally:
        connection.close()
    lines = audit_lines(tmp_path / "bundle" / BUNDLE_DATABASE_NAME)

    assert "AUDIT: rows per table" in lines
    assert any("analysis_runs: 3" in line for line in lines)
    assert any("[yfinance] inputs[0] price = 1.5" in line for line in lines)
    assert any("[sec_edgar] inputs[1] eps" in line for line in lines)
    assert "  yfinance: 3" in lines
    assert "  sec_edgar: 3" in lines


def test_entry_reports_say_missing_for_an_entry_with_no_run(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with _fake_providers():
        prepare(isolated_cli_settings, tmp_path / "bundle", built_on=BUILT_ON, print_line=lambda _line: None)
    connection = sqlite3.connect(tmp_path / "bundle" / BUNDLE_DATABASE_NAME)
    try:
        connection.execute("DELETE FROM analysis_runs WHERE batch_position = 1")
        connection.commit()
    finally:
        connection.close()

    reports = entry_reports(tmp_path / "bundle" / BUNDLE_DATABASE_NAME)

    assert [r.outcome for r in reports] == ["completed", "missing", "completed"]
    assert "no matching run" in reports[1].line()


def _database_with_envelope(tmp_path: Path, document: object) -> Path:
    path = tmp_path / "findings.sqlite3"
    connection = sqlite3.connect(path)
    try:
        connection.execute("CREATE TABLE runs (envelope_json TEXT, note TEXT)")
        connection.execute("INSERT INTO runs VALUES (?, 'plain')", (json.dumps(document, ensure_ascii=False),))
        connection.commit()
    finally:
        connection.close()
    return path


def test_yahoo_findings_flag_a_value_a_kind_and_a_resolved_note(tmp_path: Path) -> None:
    database = _database_with_envelope(
        tmp_path,
        {
            "price": {"provider_id": "yfinance", "field_name": "current_price", "value": 1.5},
            "kind": {"provider_id": "yfinance", "kind": "equity", "provider_value": "EQUITY"},
            "note": {
                "capability": "instrument_kind",
                "message": "m",
                "provider_failure": None,
                "provider_id": "yfinance",
                "status": "resolved",
            },
            "other": {"provider_id": "sec_edgar", "value": 2},
        },
    )

    findings = build_sample.yahoo_findings(database)

    assert [finding.split(": ")[1] for finding in findings] == ["price", "kind", "note"]


def test_yahoo_findings_accept_a_note_that_yahoo_gave_no_answer(tmp_path: Path) -> None:
    database = _database_with_envelope(
        tmp_path,
        {
            "diagnostics": [
                {
                    "capability": "instrument_kind",
                    "message": "Provider 'yfinance' could not resolve instrument-kind metadata.",
                    "provider_failure": {
                        "kind": "no_data",
                        "provider_id": "yfinance",
                        "input": None,
                        "own_message": None,
                        "ticker_unlisted": False,
                    },
                    "provider_id": "yfinance",
                    "status": "provider_error",
                }
            ]
        },
    )

    assert build_sample.yahoo_findings(database) == []


def test_yahoo_findings_flag_plain_text_that_names_yahoo(tmp_path: Path) -> None:
    database = _database_with_envelope(tmp_path, {})
    connection = sqlite3.connect(database)
    try:
        connection.execute("UPDATE runs SET note = 'yfinance'")
        connection.commit()
    finally:
        connection.close()

    assert build_sample.yahoo_findings(database) == ["runs row 1 column 1: text names yfinance"]


def test_a_switched_off_yahoo_client_answers_no_data_without_a_request() -> None:
    client = YFinanceClient()
    with build_sample.yahoo_switched_off(), pytest.raises(DataFetchError) as caught:
        client.fetch_current_quote("KO")

    assert caught.value.provider_id == "yfinance"
    assert caught.value.kind is ProviderFailureKind.NO_DATA


def test_check_only_fails_on_a_file_that_holds_yahoo_data(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    out = tmp_path / "bundle"

    with _fake_providers():
        prepare(isolated_cli_settings, out, built_on=BUILT_ON, print_line=lambda _line: None)
    database = out / BUNDLE_DATABASE_NAME
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            "UPDATE analysis_runs SET run_schema_version = 4, envelope_json = ?",
            (json.dumps({"price": {"provider_id": "yfinance", "value": 1.5}}, ensure_ascii=False),),
        )
        connection.commit()
    finally:
        connection.close()

    assert build_sample.main(["--check-only", "--output-dir", str(out)]) == 1
