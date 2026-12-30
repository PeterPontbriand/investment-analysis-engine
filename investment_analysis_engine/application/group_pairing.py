"""The pairing of two Engines by number comparison: the values both sides compute and the host's side of the exchange.

A person starts "Add a computer" on the Engine that is in the group and, on the Engine that joins, gives that
Engine's address. Both then show a 6-digit number, and the person confirms on both that the numbers are the same.
Nothing is typed. The two Engines talk over TLS with the group's certificate, which nobody has verified yet; the number
is what verifies it:

1. The joining Engine sends a commitment to a random value, to the hash of a credential it made and to its name. The
   host answers with its own random value. Neither side can pick its value to steer the number: the joiner is bound
   before it sees the host's value, and the host answers before it sees the joiner's.
2. The joining Engine reveals what it committed to. Both sides compute the number from the certificate's fingerprint,
   both random values, the credential's hash and the name. A computer in between presents its own certificate, so the
   two numbers differ, except once in a million, and it cannot retry: a rejected pairing closes "Add a computer".
3. The host's person confirms the number. The joining Engine's person confirms it too, and only then does the joining
   Engine send its credential and ask for the result. The host answers with the group's certificate and key only when
   its person has confirmed, and only to the holder of that credential.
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
    GroupMember,
    GroupState,
    OpenPairing,
    PairingFailedError,
    PairingRequest,
    certificate_fingerprint,
    change_group,
    checked_name,
    read_certificate,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace_documents.group import (
    PairingHelloDocument,
    PairingResultDocument,
    PairingRevealDocument,
)

logger = logging.getLogger(__name__)

COMMIT_LABEL: Final = b"ian-pairing-commit"
"""The label of the joining Engine's commitment."""

NUMBER_LABEL: Final = b"ian-pairing-number"
"""The label of the number both computers show."""

NONCE_BYTES: Final = 16
"""The bytes of a pairing nonce."""

NUMBER_DIGITS: Final = 6
"""The digits of the number both computers show."""

REFUSED_MESSAGE: Final = "The pairing was refused, or it has ended."
"""What a person is told when a pairing step is refused; it does not say why."""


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


def credential_digest(credential: str) -> bytes:
    """Return the SHA-256 of a paired credential, which is what the host stores (as hexadecimal)."""
    return hashlib.sha256(credential.encode("utf-8")).digest()


def commitment(nonce_joiner: bytes, credential_hash: bytes, name: str) -> bytes:
    """Return the joining Engine's commitment to its value, its credential's hash and its name."""
    return hashlib.sha256(COMMIT_LABEL + b"\0" + nonce_joiner + credential_hash + b"\0" + name.encode("utf-8")).digest()


def comparison_number(  # noqa: PLR0913 - each argument is one part of what the number binds
    fingerprint: bytes,
    *,
    nonce_joiner: bytes,
    nonce_host: bytes,
    credential_hash: bytes,
    name: str,
) -> str:
    """Return the number both computers show, six digits, over the certificate and everything exchanged."""
    digest = hashlib.sha256(
        NUMBER_LABEL + b"\0" + fingerprint + nonce_joiner + nonce_host + credential_hash + b"\0" + name.encode("utf-8")
    ).digest()
    return f"{int.from_bytes(digest[:8], 'big') % 10**NUMBER_DIGITS:0{NUMBER_DIGITS}d}"


def display_number(number: str) -> str:
    """Return the number as a person reads it: two groups of three digits."""
    return f"{number[:3]} {number[3:]}"


def _window(state: GroupState, now: datetime) -> OpenPairing | None:
    """Return the open, unexpired pairing window of ``state``, or ``None``."""
    pairing = state.pairing
    return None if pairing is None or pairing.expires_at <= now else pairing


def _request(state: GroupState, request_id: UUID, now: datetime) -> tuple[OpenPairing, PairingRequest]:
    window = _window(state, now)
    if window is None or window.request is None or window.request.request_id != request_id:
        raise PairingFailedError(REFUSED_MESSAGE)
    return window, window.request


def answer_hello(
    folder: Path,
    committed: bytes,
    *,
    clock: Callable[[], datetime] = utc_now,
    nonce: Callable[[], bytes] = new_nonce,
) -> PairingHelloDocument:
    """Answer the first step: keep the joining Engine's commitment and give this Engine's value.

    A request that has not revealed its values yet is replaced; one that has shown its number is not.

    Raises:
        PairingFailedError: If "Add a computer" is not open, or another computer's number is being confirmed.
    """
    fingerprint_hex = certificate_fingerprint(folder)
    if fingerprint_hex is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    now = clock()
    request = PairingRequest(request_id=uuid4(), commitment=committed.hex(), nonce_host=nonce().hex())

    def change(state: GroupState) -> tuple[GroupState, tuple[bool, str]]:
        window = _window(state, now)
        if window is None or (window.request is not None and window.request.number is not None):
            return state, (False, "")
        return state.model_copy(update={"pairing": window.model_copy(update={"request": request})}), (
            True,
            state.engine_name,
        )

    accepted, host_name = change_group(folder, change)
    if not accepted:
        raise PairingFailedError(REFUSED_MESSAGE)
    return PairingHelloDocument(
        request_id=request.request_id, nonce_host=request.nonce_host, fingerprint=fingerprint_hex, host_name=host_name
    )


def accept_reveal(  # noqa: PLR0913 - each argument is one part of the joining Engine's request
    folder: Path,
    *,
    request_id: UUID,
    nonce_joiner: bytes,
    credential_hash: bytes,
    name: str,
    clock: Callable[[], datetime] = utc_now,
) -> PairingRevealDocument:
    """Accept the second step: check the values against the commitment and compute the number to confirm.

    Raises:
        PairingFailedError: If there is no such request, or the values do not match the commitment.
        InvalidParameterError: If the name is refused.
    """
    member_name = checked_name(name, parameter="name")
    fingerprint_hex = certificate_fingerprint(folder)
    if fingerprint_hex is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    now = clock()
    expected = commitment(nonce_joiner, credential_hash, member_name)

    def change(state: GroupState) -> tuple[GroupState, bool]:
        window, request = _request(state, request_id, now)
        if request.number is not None or not hmac.compare_digest(bytes.fromhex(request.commitment), expected):
            return state.model_copy(update={"pairing": None}), False
        number = comparison_number(
            bytes.fromhex(fingerprint_hex),
            nonce_joiner=nonce_joiner,
            nonce_host=bytes.fromhex(request.nonce_host),
            credential_hash=credential_hash,
            name=member_name,
        )
        shown = request.model_copy(
            update={"name": member_name, "credential_hash": credential_hash.hex(), "number": number}
        )
        return state.model_copy(update={"pairing": window.model_copy(update={"request": shown})}), True

    if not change_group(folder, change):
        logger.warning("A pairing request did not match what it had committed to; Add a computer is closed.")
        raise PairingFailedError(REFUSED_MESSAGE)
    return PairingRevealDocument(request_id=request_id)


def decide(folder: Path, request_id: UUID, *, accept: bool, clock: Callable[[], datetime] = utc_now) -> None:
    """Record the person's answer on the host: the numbers match, or they do not.

    A rejection closes "Add a computer". An acceptance lets the joining Engine collect the result.

    Raises:
        PairingFailedError: If there is no request with a number to confirm.
    """
    now = clock()

    def change(state: GroupState) -> tuple[GroupState, None]:
        window, request = _request(state, request_id, now)
        if request.number is None:
            raise PairingFailedError(REFUSED_MESSAGE)
        if not accept:
            return state.model_copy(update={"pairing": None}), None
        confirmed = request.model_copy(update={"accepted": True})
        return state.model_copy(update={"pairing": window.model_copy(update={"request": confirmed})}), None

    change_group(folder, change)


def answer_result(
    folder: Path,
    *,
    request_id: UUID,
    credential: str,
    clock: Callable[[], datetime] = utc_now,
) -> PairingResultDocument:
    """Answer the third step: whether the host's person confirmed, and if so the group's certificate and key.

    The host adds the member here and closes "Add a computer".

    Raises:
        PairingFailedError: If there is no such request, or ``credential`` is not the one it named.
    """
    stored = read_certificate(folder)
    if stored is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    now = clock()
    member_id = uuid4()
    digest = credential_digest(credential)

    def change(state: GroupState) -> tuple[GroupState, PairingResultDocument]:
        _window_open, request = _request(state, request_id, now)
        named = request.credential_hash
        if named is None or request.name is None or not hmac.compare_digest(bytes.fromhex(named), digest):
            raise PairingFailedError(REFUSED_MESSAGE)
        if not request.accepted:
            return state, PairingResultDocument(state="waiting")
        member = GroupMember(member_id=member_id, name=request.name, token_hash=named, joined_at=now)
        joined = state.model_copy(update={"members": (*state.members, member), "pairing": None})
        return joined, PairingResultDocument(
            state="accepted",
            group_id=state.group_id,
            host_name=state.engine_name,
            member_id=member_id,
            certificate_pem=stored.certificate_pem,
            key_pem=stored.key_pem,
        )

    return change_group(folder, change)


__all__ = [
    "COMMIT_LABEL",
    "NONCE_BYTES",
    "NUMBER_LABEL",
    "REFUSED_MESSAGE",
    "accept_reveal",
    "answer_hello",
    "answer_result",
    "commitment",
    "comparison_number",
    "credential_digest",
    "decide",
    "display_number",
    "new_nonce",
    "parse_hex",
]
