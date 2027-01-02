"""Moving the Engine host between computers that reach each other through a stand-in Suite link."""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from typer.testing import CliRunner

from investment_analysis_engine import cli, cli_support
from investment_analysis_engine.application import host_connection
from investment_analysis_engine.application.engine_host import caller_of_credential, read_host
from investment_analysis_engine.application.host_connection import connect, read_connection
from investment_analysis_engine.application.host_move import (
    HostMoveError,
    designate,
    promote_from,
    role_of,
    serving_host,
    stop_host,
    survey,
    sync_once,
)
from investment_analysis_engine.application.link import share
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import list_backups
from investment_analysis_engine.data.repositories.failover import read_failover_counter
from tests._engine_pair import allow, served, settings_of, write_link_program


def _computer(tmp_path: Path, name: str) -> ProjectSettings:
    return settings_of(tmp_path / name, write_link_program(tmp_path, name))


@contextmanager
def _running(settings: ProjectSettings, *, offering: bool = False) -> Iterator[int]:
    with served(settings, offering=offering) as port:
        if not offering:
            share(settings, port)
        yield port


def _connect(computer: ProjectSettings, host: ProjectSettings, port: int) -> None:
    name = computer.config_dir.parent.name
    with pytest.MonkeyPatch.context() as patch:  # the computers of one test run on one machine, under their own names
        patch.setattr(host_connection, "computer_name", lambda: name)
        connect(computer, "desk", show_number=lambda _number: None, sleep=lambda _seconds: allow(host))
    sync_once(host, port)  # the host now has a paired computer, so it makes a backup


def _switch_off(tmp_path: Path, name: str) -> None:
    state = tmp_path / "network.json"
    known = json.loads(state.read_text(encoding="utf-8"))
    known[name].pop("port", None)
    state.write_text(json.dumps(known, ensure_ascii=False), encoding="utf-8")


def test_after_a_planned_move_the_old_host_and_another_computer_follow(tmp_path: Path) -> None:
    desk, lap, tablet = (_computer(tmp_path, name) for name in ("desk", "lap", "tablet"))
    with _running(desk, offering=True) as desk_port, _running(lap) as lap_port, _running(tablet) as tablet_port:
        _connect(lap, desk, desk_port)
        _connect(tablet, desk, desk_port)
        assert serving_host(lap) == "desk"

        assert stop_host(desk) is True
        assert serving_host(lap) is None
        found = survey(lap)
        assert found.unanswered == ()
        assert found.candidates[0].backup.record.final

        promote_from(lap, found, found.candidates[0])
        share(lap, lap_port)
        sync_once(desk, desk_port)
        sync_once(tablet, tablet_port)

        assert read_failover_counter(lap) == 1
        assert read_connection(lap.config_dir) is None
        assert serving_host(desk) == "lap"
        for follower in (desk, tablet):
            connection = read_connection(follower.config_dir)
            assert connection is not None
            assert (connection.host, connection.counter) == ("lap", 1)
        assert read_host(desk.config_dir).handover is None
        sync_once(lap, lap_port)
        assert [item.record.failover_counter for item in fetched.fetched_backups(tablet, "host")][0] == 1


def test_after_a_failure_no_computer_switches_by_itself(tmp_path: Path) -> None:
    desk, lap, tablet = (_computer(tmp_path, name) for name in ("desk", "lap", "tablet"))
    with _running(lap) as lap_port, _running(tablet) as tablet_port:
        with _running(desk, offering=True) as desk_port:
            _connect(lap, desk, desk_port)
            _connect(tablet, desk, desk_port)
            sync_once(lap, lap_port)
        _switch_off(tmp_path, "desk")

        found = survey(lap)
        assert found.unanswered == ("desk",)
        promote_from(lap, found, found.candidates[0])
        share(lap, lap_port)
        sync_once_error: Exception | None = None
        try:
            sync_once(tablet, tablet_port)
        except Exception as exc:  # the old host does not answer the copy of backups
            sync_once_error = exc

        connection = read_connection(tablet.config_dir)
        assert connection is not None
        assert connection.host == "desk"
        assert sync_once_error is not None
        role = role_of(tablet, "lap")
        assert role is not None
        assert (role.host, role.counter) == (True, 1)
        assert read_host(lap.config_dir).planned_since == 1


def test_a_host_made_on_a_lone_computer_counts_and_stops_with_a_last_backup(tmp_path: Path) -> None:
    desk = _computer(tmp_path, "desk")
    with _running(desk):
        designate(desk)
        assert read_failover_counter(desk) == 1
        key = read_host(desk.config_dir).backup_key
        assert key is not None

        assert stop_host(desk) is True

        assert list_backups(desk)[0].final
        store = load_store(desk.config_dir)
        caller = caller_of_credential(desk.config_dir, store, key)
        assert caller is not None
        assert caller.name == "backup key"


def test_a_computer_connected_to_no_host_has_nothing_to_survey(tmp_path: Path) -> None:
    with pytest.raises(HostMoveError):
        survey(_computer(tmp_path, "lap"))


def test_the_commands_move_the_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk, lap = (_computer(tmp_path, name) for name in ("desk", "lap"))
    with _running(desk, offering=True) as desk_port, _running(lap):
        _connect(lap, desk, desk_port)

        def run(settings: ProjectSettings, *arguments: str) -> str:
            monkeypatch.setattr(cli_support, "settings", settings)
            result = CliRunner().invoke(cli.app, list(arguments))
            return f"{result.exit_code}\n{result.output}"

        refused = run(lap, "host", "promote")
        assert "Run `ian host stop` on it first" in " ".join(refused.split())
        assert run(desk, "host", "stop").startswith("0\n")
        promoted = run(lap, "host", "promote")

        assert promoted.startswith("0\n"), promoted
        assert "This computer is now the Engine host" in promoted
        assert read_host(lap.config_dir).offering
