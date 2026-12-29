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
from investment_analysis_engine.application.group_join import join_group
from investment_analysis_engine.config import ProjectSettings
from tests.application._lan_server import RunningLan, running_lan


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


def test_an_engine_joins_with_the_code_and_both_keep_the_group(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    joiner = tmp_path / "joiner"
    with running_lan(isolated_cli_settings, name="pi") as running:
        code = open_pairing(running.folder).code

        state = join_group(joiner, address=running.address, code=code, port=running.port, name="laptop")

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


def test_the_code_can_be_typed_with_dashes_and_in_lower_case(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        code = open_pairing(running.folder).code
        typed = "-".join(code[start : start + 4] for start in range(0, 16, 4)).lower()

        state = join_group(tmp_path / "joiner", address=running.address, code=typed, port=running.port)

        assert state.membership == "joined"


def test_a_wrong_code_fails_before_the_joiner_sends_anything_secret(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        open_pairing(running.folder)

        with pytest.raises(PairingFailedError, match="did not prove"):
            join_group(tmp_path / "joiner", address=running.address, code="Z" * 16, port=running.port)

        assert require_group(running.folder).members == ()
        assert require_group(running.folder).pairing is not None
        assert not (tmp_path / "joiner").exists()


def test_a_host_with_no_open_code_refuses(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> None:
    with running_lan(isolated_cli_settings) as running, pytest.raises(PairingFailedError, match="refused"):
        join_group(tmp_path / "joiner", address=running.address, code="A" * 16, port=running.port)


def test_an_address_where_nothing_listens_is_reported_as_such(tmp_path: Path) -> None:
    with pytest.raises(PairingFailedError, match="No Engine answered"):
        join_group(tmp_path / "joiner", address="127.0.0.1", code="A" * 16, port=9)


def test_an_engine_that_has_a_group_does_not_join_another(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        joiner = tmp_path / "joiner"
        join_group(joiner, address=running.address, code=open_pairing(running.folder).code, port=running.port)

        with pytest.raises(GroupConflictError):
            join_group(joiner, address=running.address, code=open_pairing(running.folder).code, port=running.port)


def test_a_joined_credential_opens_the_group_status_until_the_member_is_removed(
    isolated_cli_settings: ProjectSettings, tmp_path: Path
) -> None:
    with running_lan(isolated_cli_settings) as running:
        state = join_group(
            tmp_path / "joiner",
            address=running.address,
            code=open_pairing(running.folder).code,
            port=running.port,
            name="laptop",
        )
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
        state = join_group(
            tmp_path / "joiner", address=running.address, code=open_pairing(running.folder).code, port=running.port
        )
        assert state.host is not None

        with pytest.raises(GroupConflictError):
            leave_group(running.folder)
        remove_member(running.folder, state.host.member_id)
        leave_group(running.folder)
