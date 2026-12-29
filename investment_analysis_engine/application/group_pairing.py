"""The pairing of two Engines: the proofs both sides compute and the host's side of the exchange.

A person reads a pairing code on the Engine that is in the group and types it on the Engine that joins. The two
Engines then talk over TLS with the group's certificate, which nobody has verified yet. The code, which a person
carried and the network never saw, authenticates the connection in two steps:

1. The joining Engine sends a random nonce. The host answers with its own nonce, the certificate's fingerprint and a
   proof that only a holder of the code can make over the fingerprint and both nonces. The joiner compares the
   fingerprint with the one it saw in the TLS handshake and checks the proof. A computer in between presents its own
   certificate, so the fingerprints differ, and it cannot make the proof.
2. Only then does the joiner send its name, the hash of a credential it made, and a proof of its own. The host checks
   it, adds the member and sends the group's certificate and key. The host never sends a secret to an Engine that
   has not proved itself, and the joining Engine never sends one to a host that has not.

A code is guessed only by trying it: a wrong proof counts, and the fifth cancels the code. The code has 80 bits, so
the proofs that a computer in between sees reveal it to no one.
"""

import hashlib
import hmac
import logging
import secrets
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Final
from uuid import UUID, uuid4

from investment_analysis_engine.application.group import (
    PAIRING_MAX_FAILED_ATTEMPTS,
    GroupMember,
    GroupState,
    PairingFailedError,
    certificate_fingerprint,
    change_group,
    checked_name,
    normalized_code,
    read_certificate,
    read_group,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace_documents.group import PairingHelloDocument, PairingJoinedDocument

logger = logging.getLogger(__name__)

HOST_LABEL: Final = b"ian-pairing-host"
"""The label of the proof the host makes."""

JOIN_LABEL: Final = b"ian-pairing-join"
"""The label of the proof the joining Engine makes."""

NONCE_BYTES: Final = 16
"""The bytes of a pairing nonce."""

REFUSED_MESSAGE: Final = "The pairing was refused. The code did not match, or it has ended."
"""What a person is told when a proof fails; it does not say which."""


def new_nonce() -> bytes:
    """Return a new random pairing nonce."""
    return secrets.token_bytes(NONCE_BYTES)


def parse_hex(text: str, length: int) -> bytes:
    """Return the bytes of ``text``, which must be ``length`` bytes as hexadecimal.

    Raises:
        PairingFailedError: If it is not.
    """
    try:
        data = bytes.fromhex(text)
    except ValueError:
        data = b""
    if len(data) != length:
        raise PairingFailedError(REFUSED_MESSAGE)
    return data


def host_proof(code: str, fingerprint: bytes, nonce_joiner: bytes, nonce_host: bytes) -> bytes:
    """Return the proof that the host knows the code, over the certificate fingerprint and both nonces."""
    message = HOST_LABEL + b"\0" + fingerprint + nonce_joiner + nonce_host
    return hmac.new(normalized_code(code).encode("ascii", "replace"), message, hashlib.sha256).digest()


def join_proof(  # noqa: PLR0913 - each argument is one part of what the proof binds
    code: str,
    *,
    fingerprint: bytes,
    nonce_joiner: bytes,
    nonce_host: bytes,
    credential_hash: bytes,
    name: str,
) -> bytes:
    """Return the proof that the joining Engine knows the code, over what it sends and what it saw."""
    message = (
        JOIN_LABEL + b"\0" + fingerprint + nonce_joiner + nonce_host + credential_hash + b"\0" + name.encode("utf-8")
    )
    return hmac.new(normalized_code(code).encode("ascii", "replace"), message, hashlib.sha256).digest()


def credential_digest(credential: str) -> bytes:
    """Return the SHA-256 of a paired credential, which is what the host stores (as hexadecimal)."""
    return hashlib.sha256(credential.encode("utf-8")).digest()


def _open_code(state: GroupState | None, now: datetime) -> str | None:
    """Return the open, unexpired pairing code of ``state``, or ``None``."""
    if state is None or state.pairing is None or state.pairing.expires_at <= now:
        return None
    return state.pairing.code


def answer_hello(
    folder: Path,
    nonce_joiner: bytes,
    *,
    clock: Callable[[], datetime] = utc_now,
    nonce: Callable[[], bytes] = new_nonce,
) -> PairingHelloDocument:
    """Answer the first step: this Engine's nonce, the certificate's fingerprint and the proof that it knows the code.

    Raises:
        PairingFailedError: If no pairing code is open.
    """
    state = read_group(folder)
    code = _open_code(state, clock())
    fingerprint_hex = certificate_fingerprint(folder)
    if code is None or fingerprint_hex is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    nonce_host = nonce()
    proof = host_proof(code, bytes.fromhex(fingerprint_hex), nonce_joiner, nonce_host)
    return PairingHelloDocument(nonce_host=nonce_host.hex(), fingerprint=fingerprint_hex, proof=proof.hex())


def accept_join(  # noqa: PLR0913 - each argument is one part of the joining Engine's request
    folder: Path,
    *,
    name: str,
    credential_hash: bytes,
    nonce_joiner: bytes,
    nonce_host: bytes,
    proof: bytes,
    clock: Callable[[], datetime] = utc_now,
) -> PairingJoinedDocument:
    """Accept the second step: check the proof, add the member and answer with the group's certificate and key.

    A wrong proof counts as a failed attempt, and the fifth cancels the code. A right proof uses the code.

    Raises:
        PairingFailedError: If no code is open, the proof is wrong, or the group has no certificate.
        InvalidParameterError: If the name is refused.
    """
    member_name = checked_name(name, parameter="name")
    fingerprint_hex = certificate_fingerprint(folder)
    stored = read_certificate(folder)
    if fingerprint_hex is None or stored is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    now = clock()
    member_id: UUID = uuid4()

    def change(state: GroupState) -> tuple[GroupState, tuple[bool, GroupState | None]]:
        code = _open_code(state, now)
        if code is None or state.pairing is None:
            return state, (False, None)
        expected = join_proof(
            code,
            fingerprint=bytes.fromhex(fingerprint_hex),
            nonce_joiner=nonce_joiner,
            nonce_host=nonce_host,
            credential_hash=credential_hash,
            name=member_name,
        )
        if not hmac.compare_digest(expected, proof):
            failed = state.pairing.failed_attempts + 1
            cancelled = failed >= PAIRING_MAX_FAILED_ATTEMPTS
            pairing = None if cancelled else state.pairing.model_copy(update={"failed_attempts": failed})
            logger.warning("A pairing proof was wrong (attempt %d of %d).", failed, PAIRING_MAX_FAILED_ATTEMPTS)
            return state.model_copy(update={"pairing": pairing}), (False, None)
        member = GroupMember(member_id=member_id, name=member_name, token_hash=credential_hash.hex(), joined_at=now)
        joined = state.model_copy(update={"members": (*state.members, member), "pairing": None})
        return joined, (True, joined)

    accepted, joined = change_group(folder, change)
    if not accepted or joined is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    return PairingJoinedDocument(
        group_id=joined.group_id,
        host_name=joined.engine_name,
        member_id=member_id,
        certificate_pem=stored.certificate_pem,
        key_pem=stored.key_pem,
    )


__all__ = [
    "HOST_LABEL",
    "JOIN_LABEL",
    "NONCE_BYTES",
    "REFUSED_MESSAGE",
    "accept_join",
    "answer_hello",
    "credential_digest",
    "host_proof",
    "join_proof",
    "new_nonce",
    "parse_hex",
]
