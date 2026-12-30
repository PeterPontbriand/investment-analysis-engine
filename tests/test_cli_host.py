"""The ``host`` commands: the group, adding a computer, the join and the listening address."""

import json
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.application.group import GROUP_FILE_NAME, open_pairing, require_group
from investment_analysis_engine.application.group_join import start_join, wait_for_join
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from tests.application._lan_server import running_lan
from tests.application._pairing import pair

runner = CliRunner()


def _json(*arguments: str) -> Any:
    result = runner.invoke(app, [*arguments, "--json"])
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def _failure(*arguments: str) -> str:
    result = runner.invoke(app, [*arguments, "--json"])
    assert result.exit_code == 1, result.output
    return str(json.loads(result.stdout)["reason_code"])


def test_a_new_engine_says_it_has_no_group(isolated_cli_settings: ProjectSettings) -> None:
    result = runner.invoke(app, ["host", "status"])

    assert result.exit_code == 0
    assert result.stdout.startswith("This Engine has no group.")
    assert not (isolated_cli_settings.config_dir / GROUP_FILE_NAME).exists()


def test_the_group_is_created_once_and_shown(isolated_cli_settings: ProjectSettings) -> None:
    created = _json("host", "group", "--name", "pi")

    assert (created["in_group"], created["engine_name"], created["membership"]) == (True, "pi", "created")
    assert _failure("host", "group") == "configuration_error"
    assert _json("host", "status")["group_id"] == created["group_id"]
    text = runner.invoke(app, ["host", "status"]).stdout
    assert "This Engine (pi) created this group." in text
    assert created["certificate_fingerprint"] in text
    assert isolated_cli_settings.config_dir.joinpath(GROUP_FILE_NAME).is_file()


def test_adding_a_computer_makes_the_group_listens_and_asks_for_the_answer(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.application.group.system_lan_address", lambda: "10.1.2.3")
    folder = isolated_cli_settings.config_dir

    def wait_for(_folder: Path, _expires: datetime) -> None:
        return None

    monkeypatch.setattr("investment_analysis_engine.cli_host._wait_for_request", wait_for)

    result = runner.invoke(app, ["host", "add", "--name", "pi"])

    assert result.exit_code == 1, result.output
    assert "ian host join 10.1.2.3" in result.output
    assert "No computer asked to join" in result.output
    assert require_group(folder).listen_address == "10.1.2.3"


def test_add_confirms_the_number_a_joining_computer_shows(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    folder = isolated_cli_settings.config_dir
    with running_lan(isolated_cli_settings, name="pi") as running:
        joiner = tmp_path / "other"
        outcome: list[str] = []

        def join() -> None:
            for _ in range(500):
                window = require_group(folder).pairing
                if window is not None:
                    break
                time.sleep(0.01)
            pending = start_join(joiner, address=running.address, port=running.port, name="laptop")
            outcome.append(pending.number)
            wait_for_join(joiner, pending, wait_seconds=20.0, pause=lambda _seconds: time.sleep(0.05))

        thread = threading.Thread(target=join)
        thread.start()
        result = runner.invoke(app, ["host", "add"], input="y\n")
        thread.join(30)

    assert result.exit_code == 0, result.output
    assert f"{outcome[0][:3]} {outcome[0][3:]}" in result.output
    assert [member.name for member in require_group(folder).members] == ["laptop"]


def test_listening_needs_a_group_a_private_address_and_can_be_turned_off(
    isolated_cli_settings: ProjectSettings,
) -> None:
    assert _failure("host", "listen", "192.168.1.20") == "group_not_found"
    runner.invoke(app, ["host", "group"])

    assert _failure("host", "listen", "8.8.8.8") == "invalid_parameter"
    assert _failure("host", "listen", "192.168.1.20", "--off") == "invalid_parameter"
    on = runner.invoke(app, ["host", "listen", "192.168.1.20", "--port", "50123"])
    assert on.exit_code == 0, on.output
    assert "192.168.1.20:50123" in on.stdout
    assert "within a few seconds" in on.stdout
    assert _json("host", "status")["listening"] == {
        "state": "configured",
        "address": "192.168.1.20",
        "port": 50123,
        "detail": None,
    }
    off = runner.invoke(app, ["host", "listen", "--off"])
    assert off.exit_code == 0
    assert "does not listen on the network" in off.stdout
    assert require_group(isolated_cli_settings.config_dir).listen_address is None


def test_listening_with_no_address_uses_the_one_the_system_picks(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner.invoke(app, ["host", "group"])
    monkeypatch.setattr("investment_analysis_engine.cli_host.system_lan_address", lambda: "10.1.2.3")

    assert runner.invoke(app, ["host", "listen"]).exit_code == 0

    assert require_group(isolated_cli_settings.config_dir).listen_address == "10.1.2.3"


@pytest.mark.usefixtures("isolated_cli_settings")
def test_listening_with_no_address_and_no_network_asks_for_one(monkeypatch: pytest.MonkeyPatch) -> None:
    runner.invoke(app, ["host", "group"])
    monkeypatch.setattr("investment_analysis_engine.cli_host.system_lan_address", lambda: None)

    assert _failure("host", "listen") == "invalid_parameter"


def test_members_are_listed_removed_and_the_group_is_left(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings, name="pi") as running:
        pair(tmp_path / "other", running)

        members = _json("host", "members")["members"]
        assert [member["name"] for member in members] == ["laptop"]
        assert _failure("host", "leave") == "configuration_error"
        assert _failure("host", "remove", "not-an-id") == "invalid_parameter"
        removed = runner.invoke(app, ["host", "remove", members[0]["member_id"]])
        assert removed.exit_code == 0, removed.output
        assert runner.invoke(app, ["host", "members"]).stdout.strip() == "No computer joined this Engine."
        assert _json("host", "leave")["in_group"] is False


def test_join_shows_the_number_and_a_refusal_keeps_nothing(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    host = isolated_cli_settings.model_copy(update={"config_dir": tmp_path / "host"})
    with running_lan(host, name="pi") as running:
        open_pairing(running.folder)
        result = runner.invoke(app, ["host", "join", running.address, "--port", str(running.port)], input="n\n")

    assert result.exit_code == 1, result.output
    assert "Number: " in result.output
    assert "Nothing was joined" in result.output
    assert not (isolated_cli_settings.config_dir / GROUP_FILE_NAME).exists()


@pytest.mark.usefixtures("isolated_cli_settings")
def test_pull_reports_that_an_engine_with_no_group_copies_nothing() -> None:
    result = runner.invoke(app, ["host", "pull"])

    assert result.exit_code == 0, result.output
    assert "Nothing to copy" in result.output
