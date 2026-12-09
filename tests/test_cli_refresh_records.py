"""The command line's view of a refresh record: the refreshes list, the watchlist list and the comparison."""

import json
from uuid import UUID

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.watchlists import get_watchlist_summary
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import NewRefreshRecord, RefreshRecordState
from investment_analysis_engine.workspace.repositories.refresh_records import SQLiteRefreshRecordRepository
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests._refresh_runs import at
from tests.application.test_refresh import _seed

runner = CliRunner()

FIRST = UUID("ffffffff-0000-4000-8000-000000000001")
SECOND = UUID("ffffffff-0000-4000-8000-000000000002")


def _record(settings: ProjectSettings, refresh_id: UUID, watchlist: tuple[UUID, str] | None, *, end: bool) -> None:
    database = SQLiteDatabase(settings)
    try:
        records = SQLiteRefreshRecordRepository(database)
        new = NewRefreshRecord(
            refresh_id,
            None if watchlist is None else watchlist[0],
            None if watchlist is None else watchlist[1],
            "command_line",
            3,
        )
        records.start(new, at(1))
        if end:
            records.end(refresh_id, RefreshRecordState.STOPPED, at(2), unexpected_problem_count=1, not_started_count=2)
    finally:
        database.close()


def test_the_refreshes_list_says_where_a_refresh_with_no_run_is_and_what_it_left_out(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _record(isolated_cli_settings, FIRST, None, end=True)
    _record(isolated_cli_settings, SECOND, None, end=False)

    text = runner.invoke(app, ["runs", "refreshes"])
    document = json.loads(runner.invoke(app, ["runs", "refreshes", "--json"]).stdout)

    assert text.exit_code == 0
    lines = text.stdout.splitlines()
    assert len(lines) == 2
    assert lines[0] == (
        f"{FIRST}  {at(2).isoformat()}  list of entries: 0 runs  "
        "[stopped, 1 stopped on an unexpected problem, 2 not started]"
    )
    assert lines[1] == f"{SECOND}  {at(1).isoformat()}  list of entries: 0 runs  [running]"
    assert [item["end_state"] for item in document["items"]] == ["stopped", None]


def test_the_watchlist_list_names_the_latest_refresh(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings, ("AAPL",))
    core = get_watchlist_summary(context, WatchlistName("Core")).watchlist_id
    _record(isolated_cli_settings, FIRST, (core, "Core"), end=True)

    text = runner.invoke(app, ["watchlist", "list"])
    document = json.loads(runner.invoke(app, ["watchlist", "list", "--json"]).stdout)

    assert text.exit_code == 0
    assert text.stdout.strip() == (
        f"Core ({core}): 1 entry; latest refresh {FIRST}  [stopped, 1 stopped on an unexpected problem, 2 not started]"
    )
    assert document["items"][0]["latest_refresh"]["refresh_id"] == str(FIRST)


@pytest.mark.parametrize("json_output", [False, True])
def test_the_comparison_of_a_refresh_with_no_stored_run_is_an_empty_table(
    isolated_cli_settings: ProjectSettings, json_output: bool
) -> None:
    _record(isolated_cli_settings, FIRST, None, end=True)

    result = runner.invoke(app, ["runs", "compare", str(FIRST), *(["--json"] if json_output else [])])

    assert result.exit_code == 0
    if json_output:
        document = json.loads(result.stdout)
        assert (document["rows"], document["strategies"], document["end_state"]) == ([], [], "stopped")
    else:
        assert f"Refresh {FIRST}" in result.stdout.splitlines()[0]
        assert "no stored runs" in result.stdout.splitlines()[0]
        assert result.stdout.splitlines()[-1] == "This refresh has stored no runs; it is stopped."


def test_the_comparison_of_an_unknown_refresh_is_still_refused(isolated_cli_settings: ProjectSettings) -> None:
    del isolated_cli_settings
    result = runner.invoke(app, ["runs", "compare", str(FIRST)])

    assert result.exit_code != 0
