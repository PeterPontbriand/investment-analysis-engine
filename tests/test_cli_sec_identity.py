"""The ``sec-identity`` commands: show, set and clear, their JSON documents, their refusals and their confirmation."""

import json

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings

pytestmark = pytest.mark.usefixtures("isolated_cli_settings")

runner = CliRunner()
IDENTITY = "Someone someone@example.com"


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


def _show_json() -> dict[str, object]:
    result = runner.invoke(app, ["sec-identity", "show", "--json"])
    assert result.exit_code == 0, result.output
    document: dict[str, object] = json.loads(result.stdout)
    return document


def test_show_says_when_nothing_is_set() -> None:
    result = runner.invoke(app, ["sec-identity", "show"])

    assert result.exit_code == 0
    assert result.stdout.startswith("SEC identity: not set.")
    assert _show_json() == {"schema_version": 1, "configured": False, "source": "none", "identity": None}


def test_set_stores_the_identity_and_show_prints_it() -> None:
    result = runner.invoke(app, ["sec-identity", "set", f"  {IDENTITY}  "])

    assert result.exit_code == 0, result.output
    assert result.stdout.splitlines() == [f"SEC identity: {IDENTITY} (stored)"]
    shown = runner.invoke(app, ["sec-identity", "show"])
    assert shown.stdout.splitlines() == [f"SEC identity: {IDENTITY} (stored)"]
    assert _show_json() == {"schema_version": 1, "configured": True, "source": "stored", "identity": IDENTITY}


def test_set_with_json_writes_the_document() -> None:
    result = runner.invoke(app, ["sec-identity", "set", IDENTITY, "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {
        "schema_version": 1,
        "configured": True,
        "source": "stored",
        "identity": IDENTITY,
    }


@pytest.mark.parametrize("identity", ["", "   ", "x" * 201, "Name\nname@example.com"])
def test_a_refused_identity_is_reported_by_its_argument_name_and_not_stored(identity: str) -> None:
    result = runner.invoke(app, ["sec-identity", "set", identity])

    assert result.exit_code == 1
    assert "SEC identity must not" in result.output
    assert identity.strip() == "" or identity.strip() not in result.output
    assert _show_json()["configured"] is False


def test_a_refusal_with_json_is_the_failure_document_naming_the_argument() -> None:
    result = runner.invoke(app, ["sec-identity", "set", "", "--json"])

    assert result.exit_code == 1
    document = json.loads(result.stdout)
    assert document["reason_code"] == "invalid_parameter"
    assert document["parameters"] == ["IDENTITY"]


def test_clear_needs_yes_when_input_is_not_interactive_and_removes_the_identity_with_it() -> None:
    runner.invoke(app, ["sec-identity", "set", IDENTITY])

    refused = runner.invoke(app, ["sec-identity", "clear"])
    assert refused.exit_code == 1
    assert "--yes is required" in refused.output
    assert _show_json()["identity"] == IDENTITY

    cleared = runner.invoke(app, ["sec-identity", "clear", "--yes"])
    assert cleared.exit_code == 0, cleared.output
    assert cleared.stdout.startswith("SEC identity: not set.")
    assert _show_json()["configured"] is False


def test_a_value_from_the_settings_is_named_and_never_printed(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = ApplicationContext(
        settings=isolated_cli_settings.model_copy(update={"sec_user_agent": "Hidden hidden@example.com"})
    )
    monkeypatch.setattr("investment_analysis_engine.cli_sec_identity.application_context", lambda: context)

    result = runner.invoke(app, ["sec-identity", "show"])

    assert result.exit_code == 0
    assert "hidden@example.com" not in result.output
    assert "settings folder" in result.stdout
