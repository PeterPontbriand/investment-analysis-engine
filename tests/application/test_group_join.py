"""Joining a group over a real TLS connection to a local network server on a loopback address."""

import http.client
import ssl
from pathlib import Path

import pytest

from investment_analysis_engine.application.group import (
    GroupConflictError,
    PairingFailedError,
    certificate_fingerprint,
    leave_group,
    open_pairing,
    remove_member,
    require_group,
)
from investment_analysis_engine.application.group_join import collect_join, start_join, wait_for_join
from investment_analysis_engine.application.group_pairing import decide
from investment_analysis_engine.config import ProjectSettings
from tests.application._lan_server import RunningLan, running_lan
from tests.application._pairing import pair


def _get(running: RunningLan, path: str, credential: str | None = None) -> tuple[int, bytes]:
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    connection = http.client.HTTPSConnection(running.address, running.port, context=context, timeout=10)
    try:
        headers = {} if credential is None else {"Authorization": f"Bearer {credential}"}
        connection.request("GET", path, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def test_an_engine_joins_after_both_confirm_and_both_keep_the_group(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    joiner = tmp_path / "joiner"
    with running_lan(isolated_cli_settings, name="pi") as running:
        state = pair(joiner, running)

        host_state = require_group(running.folder)
        assert state.membership == "joined"
        assert state.group_id == host_state.group_id
        assert state.host is not None
        assert (state.host.name, state.host.address, state.host.port) == ("pi", running.address, running.port)
        assert [member.name for member in host_state.members] == ["laptop"]
        assert host_state.members[0].member_id == state.host.member_id
        assert host_state.pairing is None
        assert certificate_fingerprint(joiner) == certificate_fingerprint(running.folder)
        assert host_state.member_of_credential(state.host.credential) is not None


def test_both_computers_get_the_same_number_and_nothing_is_kept_until_the_host_confirms(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        open_pairing(running.folder)

        pending = start_join(tmp_path / "joiner", address=running.address, port=running.port, name="laptop")

        window = require_group(running.folder).pairing
        assert window is not None
        assert window.request is not None
        assert window.request.number == pending.number
        assert collect_join(tmp_path / "joiner", pending) is None
        assert not (tmp_path / "joiner").exists()
        with pytest.raises(PairingFailedError, match="did not confirm"):
            wait_for_join(tmp_path / "joiner", pending, wait_seconds=0.0)


def test_a_refused_number_joins_nothing(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> None:
    with running_lan(isolated_cli_settings) as running:
        open_pairing(running.folder)
        pending = start_join(tmp_path / "joiner", address=running.address, port=running.port)
        decide(running.folder, pending.request_id, accept=False)

        with pytest.raises(PairingFailedError, match="refused"):
            collect_join(tmp_path / "joiner", pending)

        assert require_group(running.folder).members == ()


def test_a_host_that_is_not_adding_a_computer_refuses(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> None:
    with running_lan(isolated_cli_settings) as running, pytest.raises(PairingFailedError, match="refused"):
        start_join(tmp_path / "joiner", address=running.address, port=running.port)


def test_an_address_where_nothing_listens_is_reported_as_such(tmp_path: Path) -> None:
    with pytest.raises(PairingFailedError, match="No Engine answered"):
        start_join(tmp_path / "joiner", address="127.0.0.1", port=9)


def test_an_engine_that_has_a_group_does_not_join_another(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        joiner = tmp_path / "joiner"
        pair(joiner, running)

        with pytest.raises(GroupConflictError):
            start_join(joiner, address=running.address, port=running.port)


def test_a_joined_credential_opens_the_group_status_until_the_member_is_removed(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        state = pair(tmp_path / "joiner", running)
        assert state.host is not None

        before = _get(running, "/v1/group", state.host.credential)
        remove_member(running.folder, state.host.member_id)
        after = _get(running, "/v1/group", state.host.credential)

        assert before[0] == 200
        assert after[0] == 401


def test_a_group_with_a_member_is_not_left_until_the_member_is_removed(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        state = pair(tmp_path / "joiner", running)
        assert state.host is not None

        with pytest.raises(GroupConflictError):
            leave_group(running.folder)
        remove_member(running.folder, state.host.member_id)
        leave_group(running.folder)
