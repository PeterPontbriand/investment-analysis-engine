"""The group's state: creating, leaving, members, adding a computer and the listening address."""

import json
import os
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from investment_analysis_engine.application.group import (
    CERTIFICATE_FILE_NAME,
    DEFAULT_LISTEN_PORT,
    GROUP_FILE_NAME,
    KEY_FILE_NAME,
    PAIRING_WINDOW_MINUTES,
    GroupCache,
    GroupConflictError,
    GroupMember,
    GroupNotFoundError,
    GroupUnreadableError,
    change_group,
    checked_name,
    create_group,
    leave_group,
    new_member_credential,
    open_pairing,
    prepare_to_add_a_computer,
    private_lan_address,
    read_certificate,
    read_group,
    remove_member,
    require_group,
    set_listening,
    system_lan_address,
)
from investment_analysis_engine.application.group_certificate import fingerprint
from investment_analysis_engine.application.service_store import token_hash
from investment_analysis_engine.core.operator_errors import InvalidParameterError

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def test_a_folder_without_a_group_has_none_and_creates_nothing(tmp_path: Path) -> None:
    assert read_group(tmp_path) is None
    assert list(tmp_path.iterdir()) == []
    with pytest.raises(GroupNotFoundError):
        require_group(tmp_path)


def test_creating_a_group_writes_its_state_certificate_and_key(tmp_path: Path) -> None:
    state, print_of_certificate = create_group(tmp_path, name=" pi ", clock=lambda: NOW)

    assert (state.engine_name, state.membership, state.created_at) == ("pi", "created", NOW)
    assert state.listen_address is None
    assert state.listen_port == DEFAULT_LISTEN_PORT
    assert read_group(tmp_path) == state
    stored = read_certificate(tmp_path)
    assert stored is not None
    assert fingerprint(stored.certificate_pem) == print_of_certificate


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the profile's own access; there is no mode to check.")
def test_the_group_files_are_readable_only_by_the_user(tmp_path: Path) -> None:
    create_group(tmp_path)

    for name in (GROUP_FILE_NAME, CERTIFICATE_FILE_NAME, KEY_FILE_NAME):
        assert (tmp_path / name).stat().st_mode & 0o777 == 0o600


def test_a_second_group_is_refused(tmp_path: Path) -> None:
    create_group(tmp_path)

    with pytest.raises(GroupConflictError):
        create_group(tmp_path)


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "bad\nname"])
def test_a_refused_name_is_an_invalid_parameter(name: str, tmp_path: Path) -> None:
    with pytest.raises(InvalidParameterError):
        create_group(tmp_path, name=name)
    assert read_group(tmp_path) is None


def test_the_name_is_trimmed() -> None:
    assert checked_name("  laptop ") == "laptop"


@pytest.mark.parametrize("text", ["not json", '{"schema_version": 2}', '{"group_id": "x"}'])
def test_an_unreadable_state_is_reported_with_advice(text: str, tmp_path: Path) -> None:
    (tmp_path / GROUP_FILE_NAME).write_text(text, encoding="utf-8")

    with pytest.raises(GroupUnreadableError, match="move it"):
        read_group(tmp_path)


def test_leaving_removes_the_files_and_keeps_nothing_of_the_group(tmp_path: Path) -> None:
    create_group(tmp_path)

    left = leave_group(tmp_path)

    assert left.membership == "created"
    assert read_group(tmp_path) is None
    assert read_certificate(tmp_path) is None
    with pytest.raises(GroupNotFoundError):
        leave_group(tmp_path)


def _with_member(folder: Path) -> GroupMember:
    member = GroupMember(member_id=uuid4(), name="laptop", token_hash=token_hash("ianp_x"), joined_at=NOW)
    change_group(folder, lambda state: (state.model_copy(update={"members": (member,)}), None))
    return member


def test_a_group_with_members_is_not_left(tmp_path: Path) -> None:
    create_group(tmp_path)
    _with_member(tmp_path)

    with pytest.raises(GroupConflictError, match="Remove them first"):
        leave_group(tmp_path)


def test_removing_a_member_stops_its_credential(tmp_path: Path) -> None:
    create_group(tmp_path)
    member = _with_member(tmp_path)
    state = require_group(tmp_path)
    assert state.member_of_credential("ianp_x") == member
    assert state.member_of_credential("ianp_y") is None

    assert remove_member(tmp_path, member.member_id) == member

    assert require_group(tmp_path).member_of_credential("ianp_x") is None
    with pytest.raises(GroupNotFoundError):
        remove_member(tmp_path, member.member_id)


def test_adding_a_computer_needs_a_group_lasts_ten_minutes_and_replaces_the_last(tmp_path: Path) -> None:
    with pytest.raises(GroupNotFoundError):
        open_pairing(tmp_path)
    create_group(tmp_path)

    first = open_pairing(tmp_path, clock=lambda: NOW)
    second = open_pairing(tmp_path, clock=lambda: NOW + timedelta(minutes=1))

    assert first.expires_at == NOW + timedelta(minutes=PAIRING_WINDOW_MINUTES)
    assert second.request is None
    assert require_group(tmp_path).pairing == second


def test_preparing_to_add_a_computer_makes_the_group_and_turns_listening_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.application.group.system_lan_address", lambda: "10.1.2.3")

    state, window = prepare_to_add_a_computer(tmp_path, name="pi", clock=lambda: NOW)

    assert (state.engine_name, state.listen_address) == ("pi", "10.1.2.3")
    assert require_group(tmp_path).pairing == window


def test_preparing_to_add_a_computer_keeps_an_address_that_was_chosen(tmp_path: Path) -> None:
    create_group(tmp_path)
    set_listening(tmp_path, "192.168.1.20", 50000)

    state, _window = prepare_to_add_a_computer(tmp_path, clock=lambda: NOW)

    assert (state.listen_address, state.listen_port) == ("192.168.1.20", 50000)


def test_preparing_to_add_a_computer_without_a_network_address_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.application.group.system_lan_address", lambda: None)

    with pytest.raises(InvalidParameterError):
        prepare_to_add_a_computer(tmp_path)


def test_a_credential_has_a_prefix_and_is_random() -> None:
    first, second = new_member_credential(), new_member_credential()

    assert first.startswith("ianp_")
    assert first != second
    assert len(first) == len("ianp_") + 43


@pytest.mark.parametrize("address", ["10.0.0.5", "172.16.4.1", "172.31.255.254", "192.168.1.20", "169.254.3.4"])
def test_a_private_address_is_accepted(address: str) -> None:
    assert private_lan_address(f" {address} ") == address


@pytest.mark.parametrize(
    "address",
    [
        "0.0.0.0",
        "127.0.0.1",
        "8.8.8.8",
        "172.32.0.1",
        "100.64.0.1",
        "224.0.0.1",
        "255.255.255.255",
        "::1",
        "fe80::1",
        "nope",
        "",
    ],
)
def test_any_other_address_is_refused(address: str) -> None:
    with pytest.raises(InvalidParameterError):
        private_lan_address(address)


def test_listening_needs_a_group_and_is_stored_and_turned_off(tmp_path: Path) -> None:
    with pytest.raises(GroupNotFoundError):
        set_listening(tmp_path, "192.168.1.20")
    create_group(tmp_path)

    on = set_listening(tmp_path, "192.168.1.20", 50000)
    kept = set_listening(tmp_path, "192.168.1.21")
    off = set_listening(tmp_path, None)

    assert (on.listen_address, on.listen_port) == ("192.168.1.20", 50000)
    assert (kept.listen_address, kept.listen_port) == ("192.168.1.21", 50000)
    assert (off.listen_address, off.listen_port) == (None, 50000)


@pytest.mark.parametrize("port", [0, -1, 65536])
def test_a_port_outside_the_range_is_refused(port: int, tmp_path: Path) -> None:
    create_group(tmp_path)

    with pytest.raises(InvalidParameterError):
        set_listening(tmp_path, "192.168.1.20", port)
    assert require_group(tmp_path).listen_address is None


class _FakeProbe:
    """A datagram socket that answers with a fixed own address, or fails like a computer with no route."""

    def __init__(self, own: str | None) -> None:
        self._own = own
        self.closed = False

    def connect(self, _address: tuple[str, int]) -> None:
        if self._own is None:
            raise OSError("Network is unreachable")

    def getsockname(self) -> tuple[str, int]:
        assert self._own is not None
        return (self._own, 40000)

    def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize(("own", "expected"), [("192.168.1.20", "192.168.1.20"), (None, None)])
def test_the_system_address_is_the_one_the_system_picks_or_none(
    own: str | None, expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = _FakeProbe(own)
    monkeypatch.setattr(socket, "socket", lambda *_args: probe)

    assert system_lan_address() == expected
    assert probe.closed


def test_the_cache_follows_the_file(tmp_path: Path) -> None:
    cache = GroupCache(tmp_path)
    assert cache.current() is None
    create_group(tmp_path)
    first = cache.current()
    assert first is not None
    assert cache.current() is first
    set_listening(tmp_path, "192.168.1.20")
    after = cache.current()
    assert after is not None
    assert after.listen_address == "192.168.1.20"
    (tmp_path / GROUP_FILE_NAME).unlink()
    assert cache.current() is None


def test_the_state_file_holds_no_plain_member_credential(tmp_path: Path) -> None:
    create_group(tmp_path)
    _with_member(tmp_path)

    text = (tmp_path / GROUP_FILE_NAME).read_text(encoding="utf-8")

    assert "ianp_x" not in text
    assert json.loads(text)["members"][0]["token_hash"] == token_hash("ianp_x")
