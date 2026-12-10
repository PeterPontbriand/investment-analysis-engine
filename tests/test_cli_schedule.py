"""The ``schedule`` commands: set, show, list and remove the schedule of a watchlist."""

import json
from typing import Any

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app

pytestmark = pytest.mark.usefixtures("isolated_cli_settings")

runner = CliRunner()


def _json(*arguments: str) -> Any:
    result = runner.invoke(app, [*arguments, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _create(name: str = "Core") -> None:
    assert runner.invoke(app, ["watchlist", "create", name]).exit_code == 0


def _set(name: str = "Core") -> None:
    result = runner.invoke(
        app, ["schedule", "set", name, "--days", "wed, mon", "--local-time", "09:30", "--time-zone", "America/Toronto"]
    )
    assert result.exit_code == 0, result.output


def test_set_show_list_and_remove_a_schedule() -> None:
    _create()
    assert runner.invoke(app, ["schedule", "list"]).stdout.startswith("No watchlist has a schedule.")
    _set()

    shown = runner.invoke(app, ["schedule", "show", "core"])
    assert shown.exit_code == 0
    assert shown.stdout.startswith("Core: mon,wed at 09:30 America/Toronto; next run ")
    assert runner.invoke(app, ["schedule", "list"]).stdout == shown.stdout
    document = _json("schedule", "show", "Core")
    assert (document["days"], document["local_time"], document["time_zone"]) == (
        ["mon", "wed"],
        "09:30",
        "America/Toronto",
    )
    assert _json("schedule", "list")["schedules"] == [document]

    removed = runner.invoke(app, ["schedule", "remove", "Core"])
    assert removed.stdout == "Removed the schedule of watchlist 'Core'.\n"
    assert _json("schedule", "list")["schedules"] == []


def test_a_rejected_option_is_reported_under_its_own_spelling() -> None:
    _create()
    for option, value, name in (
        ("--days", "someday", "--days"),
        ("--local-time", "9:30", "--local-time"),
        ("--time-zone", "Mars/Olympus", "--time-zone"),
    ):
        arguments = {"--days": "mon", "--local-time": "09:30", "--time-zone": "UTC", option: value}
        flat = [item for pair in arguments.items() for item in pair]
        result = runner.invoke(app, ["schedule", "set", "Core", *flat, "--json"])
        assert result.exit_code == 1, result.output
        failure = json.loads(result.stdout)
        assert failure["reason_code"] == "invalid_parameter"
        assert failure["parameters"] == [name]
    assert _json("schedule", "list")["schedules"] == []


def test_a_missing_watchlist_or_schedule_is_a_failure() -> None:
    missing_watchlist = runner.invoke(app, ["schedule", "show", "Nope", "--json"])
    assert missing_watchlist.exit_code == 1
    assert json.loads(missing_watchlist.stdout)["reason_code"] == "watchlist_not_found"

    _create()
    for command in ("show", "remove"):
        result = runner.invoke(app, ["schedule", command, "Core", "--json"])
        assert result.exit_code == 1
        assert json.loads(result.stdout)["reason_code"] == "schedule_not_found"
