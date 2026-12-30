"""The host's side of a pairing: the number, the person's answer, the credential and the member it adds."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest

from investment_analysis_engine.application.group import (
    PairingFailedError,
    create_group,
    open_pairing,
    read_certificate,
    require_group,
)
from investment_analysis_engine.application.group_certificate import fingerprint
from investment_analysis_engine.application.group_pairing import (
    accept_reveal,
    answer_hello,
    answer_result,
    commitment,
    comparison_number,
    credential_digest,
    decide,
    display_number,
    parse_hex,
)
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.workspace_documents.group import PairingHelloDocument

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
NONCE_J = bytes(range(16))
NONCE_H = bytes(range(16, 32))
CREDENTIAL = "ianp_credential-of-the-joining-engine"
DIGEST = credential_digest(CREDENTIAL)


@pytest.fixture
def host(tmp_path: Path) -> Path:
    create_group(tmp_path, name="pi", clock=lambda: NOW)
    open_pairing(tmp_path, clock=lambda: NOW)
    return tmp_path


def _fingerprint(folder: Path) -> bytes:
    stored = read_certificate(folder)
    assert stored is not None
    return bytes.fromhex(fingerprint(stored.certificate_pem))


def _hello(folder: Path, name: str = "laptop", *, at: datetime = NOW) -> PairingHelloDocument:
    return answer_hello(folder, commitment(NONCE_J, DIGEST, name), clock=lambda: at, nonce=lambda: NONCE_H)


def _reveal(folder: Path, hello: PairingHelloDocument, name: str = "laptop") -> None:
    accept_reveal(
        folder,
        request_id=hello.request_id,
        nonce_joiner=NONCE_J,
        credential_hash=DIGEST,
        name=name,
        clock=lambda: NOW,
    )


def test_the_host_keeps_the_number_the_joiner_computes(host: Path) -> None:
    hello = _hello(host)
    _reveal(host, hello)

    request = require_group(host).pairing
    assert request is not None
    assert request.request is not None
    assert request.request.number == comparison_number(
        _fingerprint(host), nonce_joiner=NONCE_J, nonce_host=NONCE_H, credential_hash=DIGEST, name="laptop"
    )
    assert bytes.fromhex(hello.fingerprint) == _fingerprint(host)
    assert hello.host_name == "pi"


def test_the_number_changes_with_every_part_it_binds() -> None:
    def number(finger: bytes = b"f" * 32, nonce_host: bytes = NONCE_H, name: str = "laptop") -> str:
        return comparison_number(finger, nonce_joiner=NONCE_J, nonce_host=nonce_host, credential_hash=DIGEST, name=name)

    base = number()

    assert len(base) == 6
    assert base.isdigit()
    assert number(finger=b"g" * 32) != base
    assert number(nonce_host=NONCE_J) != base
    assert number(name="other") != base
    assert display_number("012345") == "012 345"


def test_the_result_waits_until_the_person_confirms_and_then_adds_the_member(host: Path) -> None:
    hello = _hello(host)
    _reveal(host, hello)

    waiting = answer_result(host, request_id=hello.request_id, credential=CREDENTIAL, clock=lambda: NOW)
    assert waiting.state == "waiting"
    assert waiting.key_pem is None
    assert require_group(host).members == ()

    decide(host, hello.request_id, accept=True, clock=lambda: NOW)
    accepted = answer_result(host, request_id=hello.request_id, credential=CREDENTIAL, clock=lambda: NOW)

    state = require_group(host)
    stored = read_certificate(host)
    assert stored is not None
    assert accepted.state == "accepted"
    assert accepted.key_pem == stored.key_pem
    assert [member.name for member in state.members] == ["laptop"]
    assert state.member_of_credential(CREDENTIAL) is not None
    assert state.pairing is None


def test_a_refusal_closes_add_a_computer(host: Path) -> None:
    hello = _hello(host)
    _reveal(host, hello)

    decide(host, hello.request_id, accept=False, clock=lambda: NOW)

    assert require_group(host).pairing is None
    with pytest.raises(PairingFailedError):
        answer_result(host, request_id=hello.request_id, credential=CREDENTIAL, clock=lambda: NOW)
    with pytest.raises(PairingFailedError):
        _hello(host)


def test_only_the_named_credential_collects_the_result(host: Path) -> None:
    hello = _hello(host)
    _reveal(host, hello)
    decide(host, hello.request_id, accept=True, clock=lambda: NOW)

    with pytest.raises(PairingFailedError):
        answer_result(host, request_id=hello.request_id, credential="ianp_someone-else", clock=lambda: NOW)
    assert require_group(host).members == ()


def test_values_that_do_not_match_the_commitment_close_add_a_computer(host: Path) -> None:
    hello = _hello(host)

    with pytest.raises(PairingFailedError):
        _reveal(host, hello, name="other")

    assert require_group(host).pairing is None


def test_a_second_computer_is_refused_once_a_number_is_shown_and_replaces_one_that_is_not(host: Path) -> None:
    first = _hello(host)
    second = _hello(host)
    with pytest.raises(PairingFailedError):
        _reveal(host, first)

    _reveal(host, second)

    with pytest.raises(PairingFailedError):
        _hello(host)


def test_nothing_is_accepted_without_a_window_or_after_it_ends(host: Path) -> None:
    with pytest.raises(PairingFailedError):
        _hello(host, at=NOW + timedelta(minutes=11))
    with pytest.raises(PairingFailedError):
        decide(host, uuid4(), accept=True, clock=lambda: NOW)


def test_hello_is_refused_with_no_group(tmp_path: Path) -> None:
    with pytest.raises(PairingFailedError):
        answer_hello(tmp_path, b"c" * 32)


def test_a_refused_name_is_an_invalid_parameter(host: Path) -> None:
    hello = _hello(host)

    with pytest.raises(InvalidParameterError):
        _reveal(host, hello, name="   ")


def test_a_value_that_is_not_hexadecimal_of_the_right_length_is_refused() -> None:
    assert parse_hex("00" * 16, 16) == bytes(16)
    for text in ("", "zz" * 16, "00" * 15, "00" * 17):
        with pytest.raises(PairingFailedError):
            parse_hex(text, 16)
