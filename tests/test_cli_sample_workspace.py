"""The ``workspace`` commands, the notice on standard error, and the output that stays as it was."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.cli import app
from investment_analysis_engine.cli_sample_workspace import SAMPLE_WORKSPACE_NOTICE
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle

pytestmark = pytest.mark.usefixtures("isolated_cli_settings", "stub_yahoo_identity_metadata")

runner = CliRunner()

SAMPLE_WATCHLIST = "Shipped sample"


@pytest.fixture
def shipped(bundled_sample_directory: Path, tmp_path: Path) -> Path:
    """Install a stand-in bundle holding one watchlist and return its folder."""
    write_test_bundle(bundled_sample_directory, tmp_path, SAMPLE_WATCHLIST)
    return bundled_sample_directory


def _json(args: list[str]) -> dict[str, object]:
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    document: dict[str, object] = json.loads(result.stdout)
    return document


@pytest.mark.usefixtures("shipped")
def test_show_reports_the_users_own_workspace_and_the_shipped_sample() -> None:
    result = runner.invoke(app, ["workspace", "show"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == ["Workspace: your own", f"Sample: available (prepared on {TEST_BUILT_ON})"]
    document = _json(["workspace", "show"])
    assert document["active"] == "user"
    assert document["schema_version"] == 2
    assert document["sample"] == {
        "available": True,
        "definition_version": SAMPLE_DEFINITION_VERSION,
        "built_on": TEST_BUILT_ON.isoformat(),
    }


def test_show_says_when_the_installation_lacks_its_sample(bundled_sample_directory: Path) -> None:
    assert bundled_sample_directory.is_dir()
    result = runner.invoke(app, ["workspace", "show"])
    assert result.stdout.splitlines()[1].startswith("Sample: unavailable")
    assert _json(["workspace", "show"])["sample"] == {"available": False, "definition_version": None, "built_on": None}


@pytest.mark.usefixtures("shipped")
def test_opening_the_sample_needs_yes_when_input_is_not_interactive() -> None:
    result = runner.invoke(app, ["workspace", "use", "sample"])
    assert result.exit_code == 1
    assert "--yes is required" in result.output
    assert _json(["workspace", "show"])["active"] == "user"


@pytest.mark.usefixtures("shipped")
def test_opening_and_leaving_the_sample_switches_every_command_and_prints_the_notice_on_standard_error() -> None:
    opened = runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    assert opened.exit_code == 0
    assert opened.stdout.splitlines() == ["Workspace: sample", f"Sample: available (prepared on {TEST_BUILT_ON})"]

    listed = runner.invoke(app, ["watchlist", "list", "--json"])
    assert listed.exit_code == 0
    assert SAMPLE_WORKSPACE_NOTICE in listed.stderr
    assert SAMPLE_WORKSPACE_NOTICE not in listed.stdout
    names = [item["display_name"] for item in json.loads(listed.stdout)["items"]]
    assert names == [SAMPLE_WATCHLIST]

    left = runner.invoke(app, ["workspace", "use", "mine", "--yes"])
    assert left.exit_code == 0
    assert left.stdout.splitlines()[0] == "Workspace: your own"
    after = runner.invoke(app, ["watchlist", "list", "--json"])
    assert SAMPLE_WORKSPACE_NOTICE not in after.stderr
    assert json.loads(after.stdout)["items"] == []


def test_the_notice_is_one_line_naming_the_way_back() -> None:
    assert "\n" not in SAMPLE_WORKSPACE_NOTICE
    assert "ian workspace use mine" in SAMPLE_WORKSPACE_NOTICE


def test_opening_the_sample_of_an_incomplete_installation_fails_with_its_failure_code(
    bundled_sample_directory: Path,
) -> None:
    assert bundled_sample_directory.is_dir()
    result = runner.invoke(app, ["workspace", "use", "sample", "--yes", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "sample_unavailable"
    unasked = runner.invoke(app, ["workspace", "use", "sample"])  # no --yes and no input: the refusal comes first
    assert unasked.exit_code == 1
    assert "Reinstall the engine" in unasked.stderr + unasked.stdout


def test_a_workspace_that_is_neither_is_an_invalid_parameter() -> None:
    result = runner.invoke(app, ["workspace", "use", "other", "--yes", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "invalid_parameter"


@pytest.mark.usefixtures("shipped")
def test_a_confirmation_that_is_declined_changes_nothing() -> None:
    with patch("investment_analysis_engine.cli_sample_workspace._stdin_is_interactive", return_value=True):
        declined = runner.invoke(app, ["workspace", "use", "sample"], input="n\n")
        accepted = runner.invoke(app, ["workspace", "use", "sample"], input="y\n")
    assert declined.exit_code == 1
    assert "Nothing was changed." in declined.stdout
    assert accepted.exit_code == 0
    assert _json(["workspace", "show"])["active"] == "sample"


def test_the_sample_commands_that_built_and_removed_the_sample_no_longer_exist() -> None:
    for command in ("build", "remove"):
        result = runner.invoke(app, ["sample", command])
        assert result.exit_code != 0


@pytest.mark.usefixtures("shipped")
def test_no_output_names_a_storage_path(tmp_path: Path) -> None:
    outputs = [
        runner.invoke(app, ["workspace", "use", "sample", "--yes"]),
        runner.invoke(app, ["workspace", "show"]),
        runner.invoke(app, ["workspace", "use", "mine", "--yes"]),
    ]
    for result in outputs:
        assert str(tmp_path) not in result.output
        assert ".sample" not in result.output


@pytest.mark.usefixtures("shipped")
def test_database_commands_and_a_database_override_print_no_notice() -> None:
    runner.invoke(app, ["workspace", "use", "sample", "--yes"])
    result = runner.invoke(app, ["db", "status"])
    assert SAMPLE_WORKSPACE_NOTICE not in result.stderr
    with patch("sys.argv", ["ian", "db", "status", "--database-url", "sqlite:///x.sqlite3"]):
        other = runner.invoke(app, ["watchlist", "list"])
    assert SAMPLE_WORKSPACE_NOTICE not in other.stderr
