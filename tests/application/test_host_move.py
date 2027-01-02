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
from investment_analysis_engine.application.host_connection import (
    BACKUPS_PATH,
    HostClient,
    HostRefusedError,
    connect,
    failover_headers,
    read_connection,
)
from investment_analysis_engine.application.host_move import (
    HostMoveError,
    client_to,
    designate,
    promote_from,
    role_of,
    serving_host,
    stop_host,
    survey,
    sync_once,
)
from investment_analysis_engine.application.link import LinkError, open_engine, share
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import list_backups
from investment_analysis_engine.data.repositories.failover import read_failover_counter
from investment_analysis_engine.workspace_documents.engine_host import HostBackupListDocument, HostRoleDocument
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


def test_a_replaced_host_holds_still_until_the_user_says_which_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    desk, lap = (_computer(tmp_path, name) for name in ("desk", "lap"))
    with _running(lap) as lap_port:
        with _running(desk, offering=True) as desk_port:
            _connect(lap, desk, desk_port)
            sync_once(lap, lap_port)
        _switch_off(tmp_path, "desk")
        found = survey(lap)
        promote_from(lap, found, found.candidates[0])
        share(lap, lap_port)

        backups_before = [item.id for item in list_backups(desk)]
        with _running(desk) as desk_port:
            sync_once(desk, desk_port)  # the old host returns, still marked as the host

            state = read_host(desk.config_dir)
            assert not state.offering
            assert state.replaced is not None
            assert (state.replaced.computer, state.replaced.counter) == ("lap", 1)
            assert [item.id for item in list_backups(desk)] == backups_before
            assert role_of(lap, "desk") == HostRoleDocument(host=False, counter=0)

            def run(*arguments: str) -> str:
                monkeypatch.setattr(cli_support, "settings", desk)
                result = CliRunner().invoke(cli.app, list(arguments))
                return f"{result.exit_code}\n{result.output}"

            status = run("host", "status")
            assert "lap replaced this computer" in status
            kept = run("host", "use", "--this-computer")

            assert kept.startswith("0\n"), kept
            assert read_host(desk.config_dir).replaced is None
            assert len(list_backups(desk)) == len(backups_before) + 1


def test_a_computer_that_asks_with_a_higher_counter_makes_the_host_hold_still(tmp_path: Path) -> None:
    desk, lap = (_computer(tmp_path, name) for name in ("desk", "lap"))
    with _running(desk, offering=True) as desk_port, _running(lap):
        _connect(lap, desk, desk_port)
        connection = read_connection(lap.config_dir)
        assert connection is not None
        host_connection.save_connection(lap.config_dir, connection.model_copy(update={"counter": 5, "host": "tablet"}))
        newer = read_connection(lap.config_dir)
        assert newer is not None
        client = client_to(lap, "desk", newer.credential)
        with pytest.raises(HostRefusedError):
            HostClient(open_engine(lap, "desk"), newer.credential, "desk", failover_headers(newer)).document(
                "GET", BACKUPS_PATH, HostBackupListDocument
            )

        state = read_host(desk.config_dir)
        assert state.replaced is not None
        assert (state.replaced.computer, state.replaced.counter) == ("tablet", 5)
        with pytest.raises(HostRefusedError):
            client.document("GET", BACKUPS_PATH, HostBackupListDocument)


def test_leaving_deletes_the_credential_and_keeps_the_copies(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    desk, lap = (_computer(tmp_path, name) for name in ("desk", "lap"))
    with _running(desk, offering=True) as desk_port, _running(lap) as lap_port:
        _connect(lap, desk, desk_port)
        sync_once(lap, lap_port)
        copies = [item.record.id for item in fetched.fetched_backups(lap, "host")]
        assert copies
        connection = read_connection(lap.config_dir)
        assert connection is not None
        assert connection.backup_key is not None

        monkeypatch.setattr(cli_support, "settings", lap)
        result = CliRunner().invoke(cli.app, ["host", "leave"])

        assert result.exit_code == 0, result.output
        assert read_connection(lap.config_dir) is None
        assert fetched.read_state(lap, "host") is None
        assert [item.record.id for item in fetched.fetched_backups(lap, "host")] == copies
        store = load_store(lap.config_dir)
        assert caller_of_credential(lap.config_dir, store, connection.backup_key) is None
        with pytest.raises(LinkError):  # it no longer offers its engine on the link
            open_engine(desk, "lap")
