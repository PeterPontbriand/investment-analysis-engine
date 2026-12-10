"""The ``workspace`` commands, the notice on standard error, and the output that stays as it was."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.cli import app
from investment_analysis_engine.cli_sample_workspace import sample_workspace_notice
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle

pytestmark = pytest.mark.usefixtures("isolated_cli_settings", "stub_yahoo_identity_metadata")

runner = CliRunner()

SAMPLE_WATCHLIST = "Shipped sample"


@pytest.fixture
def shipped(bundled_sample_directory: Path, tmp_path: Path) -> Path:
    """Install a stand-in bundle holding one watchlist and return its folder."""
    write_test_bundle(bundled_sample_directory, tmp_path, SAMPLE_WATCHLIST)
    return bundled_sample_directory


def _json(args: list[str]) -> dict[str, Any]:
    result = runner.invoke(app, [*args, "--json"])
    assert result.exit_code == 0, result.output
    document: dict[str, Any] = json.loads(result.stdout)
    return document


@pytest.mark.usefixtures("shipped")
def test_list_shows_the_users_own_workspace_and_the_shipped_sample() -> None:
    result = runner.invoke(app, ["workspace", "list"])
    assert result.exit_code == 0
    assert result.stdout.splitlines() == ["default (your own)", f"Sample: available (prepared on {TEST_BUILT_ON})"]
    document = _json(["workspace", "list"])
    assert document["schema_version"] == 1
    assert document["items"] == [{"schema_version": 1, "name": "default", "kind": "user"}]
    assert document["sample"] == {
        "available": True,
        "definition_version": SAMPLE_DEFINITION_VERSION,
        "built_on": TEST_BUILT_ON.isoformat(),
    }


def test_list_says_when_the_installation_lacks_its_sample(bundled_sample_directory: Path) -> None:
    assert bundled_sample_directory.is_dir()
    result = runner.invoke(app, ["workspace", "list"])
    assert result.stdout.splitlines()[-1].startswith("Sample: unavailable")
    assert _json(["workspace", "list"])["sample"] == {"available": False, "definition_version": None, "built_on": None}


@pytest.mark.usefixtures("shipped")
def test_a_sample_workspace_is_made_used_with_the_option_and_deleted() -> None:
    created = runner.invoke(app, ["workspace", "create", "try"])
    assert created.exit_code == 0
    assert created.stdout.splitlines() == ["Workspace try created."]

    own = runner.invoke(app, ["watchlist", "list", "--json"])
    assert json.loads(own.stdout)["items"] == []
    assert sample_workspace_notice("try") not in own.stderr

    listed = runner.invoke(app, ["--workspace", "try", "watchlist", "list", "--json"])
    assert listed.exit_code == 0
    assert sample_workspace_notice("try") in listed.stderr
    assert sample_workspace_notice("try") not in listed.stdout
    assert [item["display_name"] for item in json.loads(listed.stdout)["items"]] == [SAMPLE_WATCHLIST]

    deleted = runner.invoke(app, ["workspace", "delete", "try", "--yes"])
    assert deleted.exit_code == 0
    assert deleted.stdout.splitlines() == ["Workspace try deleted."]
    assert [item["name"] for item in _json(["workspace", "list"])["items"]] == ["default"]


@pytest.mark.usefixtures("shipped")
def test_the_option_can_be_given_by_the_environment() -> None:
    runner.invoke(app, ["workspace", "create", "try"])
    listed = runner.invoke(app, ["watchlist", "list", "--json"], env={"IAN_WORKSPACE": "try"})
    assert [item["display_name"] for item in json.loads(listed.stdout)["items"]] == [SAMPLE_WATCHLIST]


def test_a_workspace_the_user_does_not_have_is_an_invalid_option() -> None:
    result = runner.invoke(app, ["--workspace", "nowhere", "watchlist", "list"])
    assert result.exit_code != 0
    assert "nowhere" in result.output


def test_the_notice_is_one_line_naming_the_way_to_remove_the_workspace() -> None:
    notice = sample_workspace_notice("try")
    assert "\n" not in notice
    assert "ian workspace delete try" in notice


def test_creating_a_sample_workspace_of_an_incomplete_installation_fails_with_its_failure_code(
    bundled_sample_directory: Path,
) -> None:
    assert bundled_sample_directory.is_dir()
    result = runner.invoke(app, ["workspace", "create", "try", "--json"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "sample_unavailable"


@pytest.mark.usefixtures("shipped")
def test_a_name_in_use_a_bad_name_and_a_kind_that_is_not_available_are_refused() -> None:
    runner.invoke(app, ["workspace", "create", "try"])
    again = runner.invoke(app, ["workspace", "create", "try", "--json"])
    assert (again.exit_code, json.loads(again.stdout)["reason_code"]) == (1, "workspace_name_conflict")
    bad = runner.invoke(app, ["workspace", "create", "has space", "--json"])
    assert (bad.exit_code, json.loads(bad.stdout)["reason_code"]) == (1, "invalid_parameter")
    kind = runner.invoke(app, ["workspace", "create", "other", "--kind", "user", "--json"])
    assert (kind.exit_code, json.loads(kind.stdout)["reason_code"]) == (1, "invalid_parameter")
    unknown = runner.invoke(app, ["workspace", "create", "other", "--kind", "x", "--json"])
    assert (unknown.exit_code, json.loads(unknown.stdout)["reason_code"]) == (1, "invalid_parameter")


@pytest.mark.usefixtures("shipped")
def test_deleting_needs_yes_when_input_is_not_interactive_and_the_default_cannot_be_deleted() -> None:
    runner.invoke(app, ["workspace", "create", "try"])
    result = runner.invoke(app, ["workspace", "delete", "try"])
    assert result.exit_code == 1
    assert "--yes is required" in result.output
    assert [item["name"] for item in _json(["workspace", "list"])["items"]] == ["default", "try"]
    own = runner.invoke(app, ["workspace", "delete", "default", "--yes", "--json"])
    assert (own.exit_code, json.loads(own.stdout)["reason_code"]) == (1, "invalid_parameter")


@pytest.mark.usefixtures("shipped")
def test_a_confirmation_that_is_declined_changes_nothing() -> None:
    runner.invoke(app, ["workspace", "create", "try"])
    with patch("investment_analysis_engine.cli_sample_workspace._stdin_is_interactive", return_value=True):
        declined = runner.invoke(app, ["workspace", "delete", "try"], input="n\n")
        accepted = runner.invoke(app, ["workspace", "delete", "try"], input="y\n")
    assert declined.exit_code == 1
    assert "Nothing was changed." in declined.stdout
    assert accepted.exit_code == 0
    assert [item["name"] for item in _json(["workspace", "list"])["items"]] == ["default"]


def test_the_sample_commands_that_built_and_removed_the_sample_no_longer_exist() -> None:
    for command in ("build", "remove"):
        result = runner.invoke(app, ["sample", command])
        assert result.exit_code != 0


@pytest.mark.usefixtures("shipped")
def test_no_output_names_a_storage_path(tmp_path: Path) -> None:
    outputs = [
        runner.invoke(app, ["workspace", "create", "try"]),
        runner.invoke(app, ["workspace", "list"]),
        runner.invoke(app, ["--workspace", "try", "watchlist", "list"]),
        runner.invoke(app, ["workspace", "delete", "try", "--yes"]),
    ]
    for result in outputs:
        assert str(tmp_path) not in result.output
        assert ".sample" not in result.output


@pytest.mark.usefixtures("shipped")
def test_database_commands_and_a_database_override_print_no_notice() -> None:
    runner.invoke(app, ["workspace", "create", "try"])
    result = runner.invoke(app, ["--workspace", "try", "db", "status"])
    assert sample_workspace_notice("try") not in result.stderr
    with patch("sys.argv", ["ian", "--workspace", "try", "watchlist", "list", "--database-url", "sqlite:///x.sqlite3"]):
        other = runner.invoke(app, ["--workspace", "try", "watchlist", "list"])
    assert sample_workspace_notice("try") not in other.stderr
