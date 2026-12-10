"""The ``user`` and ``client`` commands: the user's name and email, and the applications that use the service."""

import json
from typing import Any

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.service import ORIGINS_FILE_NAME
from investment_analysis_engine.application.service_store import STORE_FILE_NAME
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings

pytestmark = pytest.mark.usefixtures("isolated_cli_settings")

runner = CliRunner()


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


def _json(*arguments: str) -> Any:
    result = runner.invoke(app, [*arguments, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_user_show_says_when_nothing_is_set_and_set_stores_both() -> None:
    shown = runner.invoke(app, ["user", "show"])
    assert shown.exit_code == 0
    assert shown.stdout.startswith("Name and email: not set.")
    assert _json("user", "show")["sec_identity_configured"] is False

    stored = runner.invoke(app, ["user", "set", "--name", " Jane Doe ", "--email", "jane@example.com"])
    assert stored.exit_code == 0, stored.output
    assert stored.stdout.splitlines() == ["Name: Jane Doe", "Email: jane@example.com"]
    document = _json("user", "show")
    assert (document["name"], document["email"], document["administrator"]) == ("Jane Doe", "jane@example.com", True)
    assert document["sec_identity_configured"] is True


def test_a_refused_email_is_the_failure_document_and_nothing_is_stored() -> None:
    result = runner.invoke(app, ["user", "set", "--name", "Jane Doe", "--email", "jane", "--json"])

    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "invalid_parameter"
    assert _json("user", "show")["email"] is None


def test_the_old_identity_commands_are_gone() -> None:
    result = runner.invoke(app, ["sec-identity", "show"])
    assert result.exit_code != 0


def test_client_add_prints_the_token_once_and_list_never_shows_it(isolated_cli_settings: ProjectSettings) -> None:
    added = runner.invoke(app, ["client", "add", "Desktop", "--scope", "read", "--scope", "edit"])
    assert added.exit_code == 0, added.output
    token_line = next(line for line in added.stdout.splitlines() if line.startswith("Token: "))
    token = token_line.removeprefix("Token: ")
    assert token.startswith("ian_")

    listed = runner.invoke(app, ["client", "list"])
    assert listed.exit_code == 0
    assert "Desktop (read, edit)" in listed.stdout
    assert token not in listed.stdout
    assert token not in (isolated_cli_settings.config_dir / STORE_FILE_NAME).read_text(encoding="utf-8")
    assert [client["name"] for client in _json("client", "list")["clients"]] == ["Desktop"]


def test_client_scopes_and_remove_change_one_client_and_its_origin(isolated_cli_settings: ProjectSettings) -> None:
    registered = _json("client", "add", "Page", "--scope", "read", "--origin", "HTTP://LOCALHOST:5173")
    client_id = registered["client"]["client_id"]
    assert registered["client"]["origin"] == "http://localhost:5173"
    origins = isolated_cli_settings.config_dir / ORIGINS_FILE_NAME
    assert "http://localhost:5173" in origins.read_text(encoding="utf-8")

    changed = _json("client", "scopes", client_id, "--scope", "analyze", "--scope", "read")
    assert changed["scopes"] == ["read", "analyze"]

    removed = _json("client", "remove", client_id)
    assert removed["client_id"] == client_id
    assert _json("client", "list")["clients"] == []
    assert "http://localhost:5173" not in origins.read_text(encoding="utf-8")

    missing = runner.invoke(app, ["client", "remove", client_id, "--json"])
    assert missing.exit_code == 1
    assert json.loads(missing.stdout)["reason_code"] == "client_not_found"


@pytest.mark.parametrize(
    ("arguments", "parameter"),
    [
        (["client", "add", "Desktop", "--scope", "write"], "--scope"),
        (["client", "scopes", "not-an-id", "--scope", "read"], "CLIENT_ID"),
        (["client", "add", "Page", "--scope", "read", "--origin", "localhost"], "--origin"),
    ],
    ids=["unknown scope", "bad client ID", "bad origin"],
)
def test_a_refused_argument_is_named_in_the_failure_document(arguments: list[str], parameter: str) -> None:
    result = runner.invoke(app, [*arguments, "--json"])

    assert result.exit_code == 1
    document = json.loads(result.stdout)
    assert document["reason_code"] == "invalid_parameter"
    assert document["parameters"] == [parameter]
