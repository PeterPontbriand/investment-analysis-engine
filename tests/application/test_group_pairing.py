"""The host's side of a pairing: the proofs, the attempts, the end of a code and the member it adds."""

import hmac
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application.group import (
    PAIRING_CODE_LENGTH,
    PAIRING_MAX_FAILED_ATTEMPTS,
    PairingFailedError,
    create_group,
    open_pairing,
    read_certificate,
    require_group,
)
from investment_analysis_engine.application.group_certificate import fingerprint
from investment_analysis_engine.application.group_pairing import (
    accept_join,
    answer_hello,
    credential_digest,
    host_proof,
    join_proof,
    parse_hex,
)
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.workspace_documents.group import PairingJoinedDocument

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
CODE = "ABCDEFGHJKMNPQRS"
NONCE_J = bytes(range(16))
NONCE_H = bytes(range(16, 32))
CREDENTIAL = "ianp_credential-of-the-joining-engine"


@pytest.fixture
def host(tmp_path: Path) -> Path:
    create_group(tmp_path, name="pi", clock=lambda: NOW)
    open_pairing(tmp_path, clock=lambda: NOW, new_code=lambda: CODE)
    return tmp_path


def _fingerprint(folder: Path) -> bytes:
    stored = read_certificate(folder)
    assert stored is not None
    return bytes.fromhex(fingerprint(stored.certificate_pem))


def _join(folder: Path, *, code: str = CODE, name: str = "laptop", at: datetime = NOW) -> PairingJoinedDocument:
    digest = credential_digest(CREDENTIAL)
    proof = join_proof(
        code,
        fingerprint=_fingerprint(folder),
        nonce_joiner=NONCE_J,
        nonce_host=NONCE_H,
        credential_hash=digest,
        name=name,
    )
    return accept_join(
        folder,
        name=name,
        credential_hash=digest,
        nonce_joiner=NONCE_J,
        nonce_host=NONCE_H,
        proof=proof,
        clock=lambda: at,
    )


def test_hello_answers_with_a_proof_only_a_holder_of_the_code_can_make(host: Path) -> None:
    answer = answer_hello(host, NONCE_J, clock=lambda: NOW, nonce=lambda: NONCE_H)

    assert bytes.fromhex(answer.fingerprint) == _fingerprint(host)
    assert bytes.fromhex(answer.nonce_host) == NONCE_H
    assert hmac.compare_digest(bytes.fromhex(answer.proof), host_proof(CODE, _fingerprint(host), NONCE_J, NONCE_H))
    assert not hmac.compare_digest(
        bytes.fromhex(answer.proof), host_proof("A" * PAIRING_CODE_LENGTH, _fingerprint(host), NONCE_J, NONCE_H)
    )


def test_the_proof_depends_on_the_code_the_fingerprint_and_both_nonces() -> None:
    base = host_proof(CODE, b"f" * 32, NONCE_J, NONCE_H)

    assert host_proof("abcd-efgh-jkmn-pqrs", b"f" * 32, NONCE_J, NONCE_H) == base
    assert host_proof(CODE, b"g" * 32, NONCE_J, NONCE_H) != base
    assert host_proof(CODE, b"f" * 32, NONCE_H, NONCE_J) != base
    assert host_proof(CODE, b"f" * 32, NONCE_J, NONCE_J) != base


def test_hello_is_refused_when_no_code_is_open(tmp_path: Path) -> None:
    create_group(tmp_path)

    with pytest.raises(PairingFailedError):
        answer_hello(tmp_path, NONCE_J)


def test_hello_is_refused_with_no_group(tmp_path: Path) -> None:
    with pytest.raises(PairingFailedError):
        answer_hello(tmp_path, NONCE_J)


def test_hello_is_refused_after_the_code_ended(host: Path) -> None:
    with pytest.raises(PairingFailedError):
        answer_hello(host, NONCE_J, clock=lambda: NOW + timedelta(minutes=10))


def test_a_right_proof_adds_the_member_uses_the_code_and_sends_the_group(host: Path) -> None:
    joined = _join(host)

    state = require_group(host)
    stored = read_certificate(host)
    assert stored is not None
    assert state.pairing is None
    assert [member.name for member in state.members] == ["laptop"]
    assert state.members[0].token_hash == credential_digest(CREDENTIAL).hex()
    assert state.member_of_credential(CREDENTIAL) is not None
    assert joined.group_id == state.group_id
    assert joined.host_name == "pi"
    assert joined.certificate_pem == stored.certificate_pem
    assert joined.key_pem == stored.key_pem


def test_a_code_works_once(host: Path) -> None:
    _join(host)

    with pytest.raises(PairingFailedError):
        _join(host)
    assert len(require_group(host).members) == 1


def test_a_wrong_proof_adds_nobody_and_counts(host: Path) -> None:
    with pytest.raises(PairingFailedError):
        _join(host, code="Z" * PAIRING_CODE_LENGTH)

    state = require_group(host)
    assert state.members == ()
    assert state.pairing is not None
    assert state.pairing.failed_attempts == 1


def test_the_fifth_wrong_proof_cancels_the_code_even_for_the_right_one(host: Path) -> None:
    for _ in range(PAIRING_MAX_FAILED_ATTEMPTS):
        with pytest.raises(PairingFailedError):
            _join(host, code="Z" * PAIRING_CODE_LENGTH)

    assert require_group(host).pairing is None
    with pytest.raises(PairingFailedError):
        _join(host)
    assert require_group(host).members == ()


def test_a_proof_after_the_code_ended_is_refused(host: Path) -> None:
    with pytest.raises(PairingFailedError):
        _join(host, at=NOW + timedelta(minutes=11))

    assert require_group(host).members == ()


def test_a_proof_that_names_another_credential_or_name_is_wrong(host: Path) -> None:
    proof = join_proof(
        CODE,
        fingerprint=_fingerprint(host),
        nonce_joiner=NONCE_J,
        nonce_host=NONCE_H,
        credential_hash=credential_digest(CREDENTIAL),
        name="laptop",
    )

    for name, digest in (("other", credential_digest(CREDENTIAL)), ("laptop", credential_digest("another"))):
        with pytest.raises(PairingFailedError):
            accept_join(
                host,
                name=name,
                credential_hash=digest,
                nonce_joiner=NONCE_J,
                nonce_host=NONCE_H,
                proof=proof,
                clock=lambda: NOW,
            )
    assert require_group(host).members == ()


def test_a_refused_name_is_an_invalid_parameter(host: Path) -> None:
    with pytest.raises(InvalidParameterError):
        _join(host, name="   ")


def test_a_value_that_is_not_hexadecimal_of_the_right_length_is_refused() -> None:
    assert parse_hex("00" * 16, 16) == bytes(16)
    for text in ("", "zz" * 16, "00" * 15, "00" * 17):
        with pytest.raises(PairingFailedError):
            parse_hex(text, 16)
