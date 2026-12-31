"""Two engines connected through a stand-in Suite link: the number, the credential and the copy of a backup."""

import json
import socket
import sys
import threading
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
import uvicorn

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.engine_host import (
    ComputerNotFoundError,
    HostConnectionNotFoundError,
    HostConnectionWaitingError,
    answer_request,
    caller_of_credential,
    connection_outcome,
    offer,
    read_host,
    remove_computer,
    request_connection,
    stop_offering,
    waiting_request,
)
from investment_analysis_engine.application.host_connection import (
    ConnectionNotAllowedError,
    HostRefusedError,
    connect,
    pull_from_host,
    read_connection,
    sync_once,
)
from investment_analysis_engine.application.service import administrator_credential
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import list_backups

_STAND_IN = """
import json, pathlib, sys
state = pathlib.Path(__file__).with_suffix(".json")
known = json.loads(state.read_text()) if state.exists() else {}
command, args = sys.argv[1], sys.argv[2:]
if command == "share":
    known["port"] = int(args[1])
    print(json.dumps({"reply": "sharing", "service": args[0], "port": known["port"]}))
elif command == "unshare":
    print(json.dumps({"reply": "unshared"}))
elif command == "open" and args[2] == "desk":
    address = f"127.0.0.1:{known['port']}"
    print(json.dumps({"reply": "opened", "address": address, "host": address, "reached": True}))
else:
    print(json.dumps({"reply": "failed", "reason": "unknown_computer", "message": "No computer has that name."}))
    sys.exit(1)
state.write_text(json.dumps(known))
"""


@pytest.fixture
def link_program(tmp_path: Path) -> str:
    """Return a stand-in for ian-link that opens the computer ``desk`` at the port last shared."""
    script = tmp_path / "stand_in_link.py"
    script.write_text(_STAND_IN, encoding="utf-8")
    if sys.platform == "win32":
        launcher = tmp_path / "ian-link.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        launcher = tmp_path / "ian-link"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o700)
    return str(launcher)


def _settings(folder: Path, link_program: str) -> ProjectSettings:
    return ProjectSettings(
        config_dir=folder / "config",
        data_dir=folder / "data",
        database_url=f"sqlite:///{(folder / 'data' / 'engine.sqlite3').as_posix()}",
        link_program=link_program,
    )


@pytest.fixture
def host(tmp_path: Path, link_program: str) -> Iterator[ProjectSettings]:
    """Serve the engine of a computer that is the Engine host, shared through the stand-in link."""
    settings = _settings(tmp_path / "host", link_program)
    context = ApplicationContext(settings=settings)
    with open_database(context):
        pass
    offer(settings.config_dir)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    app = create_app(
        context=context,
        token=administrator_credential(settings.config_dir),
        port=port,
        stop_server=lambda: None,
        clients=True,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    sync_once(settings, port)
    try:
        yield settings
    finally:
        server.should_exit = True
        thread.join()
        listener.close()


def _allow(host: ProjectSettings, *, allow: bool = True) -> None:
    pending = waiting_request(host.config_dir)
    assert pending is not None
    answer_request(host.config_dir, pending.request_id, allow=allow)


def test_connect_confirms_a_number_and_copies_the_hosts_backup(
    host: ProjectSettings, tmp_path: Path, link_program: str
) -> None:
    other = _settings(tmp_path / "other", link_program)
    shown: list[str] = []

    connection = connect(other, "desk", show_number=shown.append, sleep=lambda _seconds: _allow(host))

    assert len(shown) == 1
    assert len(shown[0]) == 6
    assert shown[0].isdigit()
    assert [computer.name for computer in read_host(host.config_dir).computers]
    assert connection.credential not in (host.config_dir / "host.json").read_text(encoding="utf-8")

    sync_once(host, int(_shared_port(link_program)))  # a computer is confirmed now, so the host makes a backup
    made = list_backups(host)
    assert len(made) == 1

    report = pull_from_host(other)

    assert report is not None
    assert report.copied == [made[0].id]
    assert report.failed == []
    assert [item.record.id for item in fetched.fetched_backups(other, "host")] == [made[0].id]


def _shared_port(link_program: str) -> str:
    state = Path(link_program).parent / "stand_in_link.json"
    return str(json.loads(state.read_text(encoding="utf-8"))["port"])


def test_a_refused_request_leaves_no_connection(host: ProjectSettings, tmp_path: Path, link_program: str) -> None:
    other = _settings(tmp_path / "other", link_program)

    with pytest.raises(ConnectionNotAllowedError):
        connect(other, "desk", show_number=lambda _number: None, sleep=lambda _seconds: _allow(host, allow=False))

    assert read_connection(other.config_dir) is None
    assert read_host(host.config_dir).computers == ()


def test_a_removed_computer_is_refused(host: ProjectSettings, tmp_path: Path, link_program: str) -> None:
    other = _settings(tmp_path / "other", link_program)
    connect(other, "desk", show_number=lambda _number: None, sleep=lambda _seconds: _allow(host))
    computer = read_host(host.config_dir).computers[0]
    remove_computer(host.config_dir, str(computer.computer_id))

    # The shared backup key is not this computer's credential, so the removed credential opens nothing.
    with pytest.raises(HostRefusedError):
        pull_from_host(other)
    with pytest.raises(ComputerNotFoundError):
        remove_computer(host.config_dir, computer.name)


def test_one_request_waits_and_it_expires(tmp_path: Path, link_program: str) -> None:
    folder = _settings(tmp_path, link_program).config_dir
    with pytest.raises(HostConnectionNotFoundError):
        request_connection(folder, "Laptop")
    offer(folder)
    first = request_connection(folder, "Laptop")
    with pytest.raises(HostConnectionWaitingError):
        request_connection(folder, "Other")

    later = utc_now() + timedelta(minutes=3)

    assert connection_outcome(folder, first.request_id, clock=lambda: later).status == "expired"
    assert waiting_request(folder) is None
    with pytest.raises(HostConnectionNotFoundError):
        connection_outcome(folder, first.request_id)


def test_a_computer_that_stops_offering_accepts_no_credential(tmp_path: Path, link_program: str) -> None:
    folder = _settings(tmp_path, link_program).config_dir
    offer(folder)
    key = read_host(folder).backup_key
    assert key is not None
    store = load_store(folder)
    assert caller_of_credential(folder, store, key) is not None

    stop_offering(folder)

    assert caller_of_credential(folder, store, key) is None
