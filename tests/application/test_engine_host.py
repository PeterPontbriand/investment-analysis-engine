"""Two engines connected through a stand-in Suite link: the number, the credential and the copy of a backup."""

import json
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application.engine_host import (
    ComputerNotFoundError,
    HostConnectionNotFoundError,
    HostConnectionWaitingError,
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
)
from investment_analysis_engine.application.host_move import sync_once
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import list_backups
from tests._engine_pair import allow, served, settings_of, write_link_program


@pytest.fixture
def link_program(tmp_path: Path) -> str:
    return write_link_program(tmp_path)


@pytest.fixture
def host(tmp_path: Path, link_program: str) -> Iterator[ProjectSettings]:
    """Serve the engine of a computer that is the Engine host, shared through the stand-in link."""
    settings = settings_of(tmp_path / "host", link_program)
    with served(settings, offering=True):
        yield settings


def test_connect_confirms_a_number_and_copies_the_hosts_backup(
    host: ProjectSettings, tmp_path: Path, link_program: str
) -> None:
    other = settings_of(tmp_path / "other", link_program)
    shown: list[str] = []

    connection = connect(other, "desk", show_number=shown.append, sleep=lambda _seconds: allow(host))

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
    state = Path(link_program).parent / "network.json"
    return str(json.loads(state.read_text(encoding="utf-8"))["desk"]["port"])


def test_a_refused_request_leaves_no_connection(host: ProjectSettings, tmp_path: Path, link_program: str) -> None:
    other = settings_of(tmp_path / "other", link_program)

    with pytest.raises(ConnectionNotAllowedError):
        connect(other, "desk", show_number=lambda _number: None, sleep=lambda _seconds: allow(host, allowed=False))

    assert read_connection(other.config_dir) is None
    assert read_host(host.config_dir).computers == ()


def test_a_removed_computer_is_refused(host: ProjectSettings, tmp_path: Path, link_program: str) -> None:
    other = settings_of(tmp_path / "other", link_program)
    connect(other, "desk", show_number=lambda _number: None, sleep=lambda _seconds: allow(host))
    computer = read_host(host.config_dir).computers[0]
    remove_computer(host.config_dir, str(computer.computer_id))

    # The shared backup key is not this computer's credential, so the removed credential opens nothing.
    with pytest.raises(HostRefusedError):
        pull_from_host(other)
    with pytest.raises(ComputerNotFoundError):
        remove_computer(host.config_dir, computer.name)


def test_one_request_waits_and_it_expires(tmp_path: Path, link_program: str) -> None:
    folder = settings_of(tmp_path, link_program).config_dir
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
    folder = settings_of(tmp_path, link_program).config_dir
    offer(folder)
    key = read_host(folder).backup_key
    assert key is not None
    store = load_store(folder)
    assert caller_of_credential(folder, store, key) is not None

    stop_offering(folder)

    assert caller_of_credential(folder, store, key) is None
