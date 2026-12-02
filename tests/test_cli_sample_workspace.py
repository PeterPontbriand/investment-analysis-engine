"""The ``workspace`` and ``sample`` commands, the notice on standard error, and the output that stays as it was."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample import build_sample
from investment_analysis_engine.cli import app
from investment_analysis_engine.cli_sample_workspace import SAMPLE_WORKSPACE_NOTICE
from investment_analysis_engine.config import ProjectSettings
from tests.application.test_sample_workspace import _fake_providers, small_definition  # noqa: F401 - autouse fixture

pytestmark = pytest.mark.usefixtures("isolated_cli_settings", "stub_yahoo_identity_metadata")

runner = CliRunner()


def _build(settings: ProjectSettings) -> None:
    with _fake_providers():
        build_sample(ApplicationContext(settings=settings))


def _json(args: list[str]) -> dict[str, object]:
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    document: dict[str, object] = json.loads(result.stdout)
    return document


def test_show_reports_the_users_own_workspace_and_an_absent_sample() -> None:
    result = runner.invoke(app, ["workspace", "show"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == ["Workspace: your own", "Sample: absent"]
    document = _json(["workspace", "show"])
    assert document["active"] == "user"
    assert document["sample"] == {
        "state": "absent",
        "definition_version": None,
        "current_definition_version": 2,
        "build": None,
    }


def test_opening_the_sample_needs_yes_when_input_is_not_interactive(isolated_cli_settings: ProjectSettings) -> None:
    _build(isolated_cli_settings)
    result = runner.invoke(app, ["workspace", "use", "sample"])
    assert result.exit_code == 1
    assert "--yes is required" in result.output
    assert _json(["workspace", "show"])["active"] == "user"


def test_opening_and_leaving_the_sample_switches_every_command_and_prints_the_notice_on_standard_error(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _build(isolated_cli_settings)
    opened = runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    assert opened.exit_code == 0
    assert opened.stdout.splitlines() == ["Workspace: sample", "Sample: ready"]

    listed = runner.invoke(app, ["watchlist", "list", "--json"])
    assert listed.exit_code == 0
    assert SAMPLE_WORKSPACE_NOTICE in listed.stderr
    assert SAMPLE_WORKSPACE_NOTICE not in listed.stdout
    names = [item["display_name"] for item in json.loads(listed.stdout)["items"]]
    assert names == ["Sample: well-known US companies"]

    left = runner.invoke(app, ["workspace", "use", "mine", "--yes"])
    assert left.exit_code == 0
    assert left.stdout.splitlines() == ["Workspace: your own", "Sample: ready"]
    after = runner.invoke(app, ["watchlist", "list", "--json"])
    assert SAMPLE_WORKSPACE_NOTICE not in after.stderr
    assert json.loads(after.stdout)["items"] == []


def test_the_notice_is_one_line_naming_the_way_back() -> None:
    assert "\n" not in SAMPLE_WORKSPACE_NOTICE
    assert "ian workspace use mine" in SAMPLE_WORKSPACE_NOTICE


def test_opening_the_unbuilt_sample_fails_with_its_failure_code() -> None:
    result = runner.invoke(app, ["workspace", "use", "sample", "--yes", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "sample_not_built"


def test_a_workspace_that_is_neither_is_an_invalid_parameter() -> None:
    result = runner.invoke(app, ["workspace", "use", "other", "--yes", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "invalid_parameter"


def test_a_confirmation_that_is_declined_changes_nothing(isolated_cli_settings: ProjectSettings) -> None:
    _build(isolated_cli_settings)
    with patch("investment_analysis_engine.cli_sample_workspace._stdin_is_interactive", return_value=True):
        declined = runner.invoke(app, ["workspace", "use", "sample"], input="n\n")
        accepted = runner.invoke(app, ["workspace", "use", "sample"], input="y\n")
    assert declined.exit_code == 1
    assert "Nothing was changed." in declined.stdout
    assert accepted.exit_code == 0
    assert _json(["workspace", "show"])["active"] == "sample"


def test_building_removing_and_the_refusal_to_remove_the_open_sample() -> None:
    with _fake_providers():
        built = runner.invoke(app, ["sample", "build", "--json"])
    assert built.exit_code == 0, built.output
    assert json.loads(built.stdout)["state"] == "ready"
    assert "Building the sample" not in built.stderr  # JSON output keeps both streams quiet

    runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    refused = runner.invoke(app, ["sample", "remove", "--yes", "--json"])
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["reason_code"] == "sample_active"

    runner.invoke(app, ["workspace", "use", "mine", "--yes"])
    removed = runner.invoke(app, ["sample", "remove", "--yes", "--json"])
    assert removed.exit_code == 0
    assert json.loads(removed.stdout)["state"] == "absent"


def test_a_text_build_reports_each_step_on_standard_error() -> None:
    with _fake_providers():
        built = runner.invoke(app, ["sample", "build"])
    assert built.exit_code == 0
    assert built.stdout.strip() == "Sample built. Sample: ready"
    assert "Building the sample: step 3 of 3." in built.stderr


def test_no_output_names_a_storage_path(tmp_path: Path) -> None:
    with _fake_providers():
        outputs = [
            runner.invoke(app, ["sample", "build"]),
            runner.invoke(app, ["workspace", "use", "sample", "--yes"]),
            runner.invoke(app, ["workspace", "show"]),
            runner.invoke(app, ["workspace", "use", "mine", "--yes"]),
        ]
    for result in outputs:
        assert str(tmp_path) not in result.output
        assert ".sample" not in result.output


def test_a_refused_removal_and_an_unbuilt_sample_are_reported_before_any_question() -> None:
    unbuilt = runner.invoke(app, ["workspace", "use", "sample"])  # no --yes and no input: a question would fail first
    assert unbuilt.exit_code == 1
    assert "has not been built" in unbuilt.stderr + unbuilt.stdout
    with _fake_providers():
        runner.invoke(app, ["sample", "build"])
    runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    refused = runner.invoke(app, ["sample", "remove"])
    assert refused.exit_code == 1
    assert "Remove the built sample?" not in refused.stdout + refused.stderr
    assert "sample workspace is active" in refused.stdout + refused.stderr


def test_database_commands_and_a_database_override_print_no_notice() -> None:
    with _fake_providers():
        runner.invoke(app, ["sample", "build"])
    runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    result = runner.invoke(app, ["db", "status"])
    assert SAMPLE_WORKSPACE_NOTICE not in result.stderr
    with patch("sys.argv", ["ian", "db", "status", "--database-url", "sqlite:///x.sqlite3"]):
        other = runner.invoke(app, ["watchlist", "list"])
    assert SAMPLE_WORKSPACE_NOTICE not in other.stderr
