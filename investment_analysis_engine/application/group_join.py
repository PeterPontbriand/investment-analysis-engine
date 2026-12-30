"""The joining side of a pairing: connect to an Engine, prove the code, and keep the group it sends.

The connection is TLS with the group's certificate, which this Engine has never seen, so the usual check of a
certificate chain cannot apply. The check is the person: the number both computers show is made from the certificate
fingerprint this Engine saw, so a computer in between shows a different number. Every later connection must show the
same fingerprint, and the credential is sent only after the person here has confirmed the number. See
``group_pairing``.
"""

import hashlib
import hmac
import http.client
import json
import logging
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ValidationError

from investment_analysis_engine.application.group import (
    DEFAULT_LISTEN_PORT,
    GroupConflictError,
    GroupHost,
    GroupState,
    PairingFailedError,
    checked_name,
    default_engine_name,
    listen_port,
    new_member_credential,
    read_group,
    store_joined_group,
)
from investment_analysis_engine.application.group_certificate import GroupCertificate, fingerprint
from investment_analysis_engine.application.group_pairing import (
    REFUSED_MESSAGE,
    commitment,
    comparison_number,
    credential_digest,
    new_nonce,
    parse_hex,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace_documents.group import (
    PairingHelloDocument,
    PairingResultDocument,
    PairingRevealDocument,
)

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS: Final = 10.0
"""How long the joining Engine waits for the host to answer."""

FINGERPRINT_BYTES: Final = 32
"""The bytes of a SHA-256 fingerprint."""

HELLO_PATH: Final = "/v1/group/pairing/hello"
"""The path of the first step."""

REVEAL_PATH: Final = "/v1/group/pairing/reveal"
"""The path of the second step."""

RESULT_PATH: Final = "/v1/group/pairing/result"
"""The path of the third step."""

RESULT_POLL_SECONDS: Final = 2.0
"""The pause between two requests for the result while the host's person has not confirmed."""


class PinnedConnection(http.client.HTTPSConnection):
    """A TLS connection that checks the peer certificate's fingerprint before any request is sent on it."""

    def __init__(self, host: str, port: int, *, pinned: bytes | None) -> None:
        """Keep the address and the fingerprint the peer must show; nothing connects yet."""
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE  # the fingerprint is the check: no authority signed this certificate
        super().__init__(host, port, timeout=CONNECT_TIMEOUT_SECONDS, context=context)
        self._pinned = pinned
        self.seen: bytes | None = None

    def connect(self) -> None:
        """Connect, read the peer's certificate fingerprint and, when one is pinned, refuse any other."""
        super().connect()
        sock = self.sock
        assert isinstance(sock, ssl.SSLSocket)  # an HTTPS connection wraps its socket
        der = sock.getpeercert(binary_form=True)
        if der is None:
            self.close()
            raise PairingFailedError(REFUSED_MESSAGE)
        self.seen = hashlib.sha256(der).digest()
        if self._pinned is not None and not hmac.compare_digest(self.seen, self._pinned):
            self.close()
            raise PairingFailedError(
                "The Engine that answered is not the one that gave the code: its certificate is different."
            )


def _unreachable(address: str, port: int) -> PairingFailedError:
    return PairingFailedError(
        f"No Engine answered at {address}:{port}. Check the address, that its service runs and listens "
        "(`ian host listen`), and that the computer's firewall allows it."
    )


def _post[T: BaseModel](  # noqa: PLR0913 - each argument is one part of the request
    address: str, port: int, *, path: str, body: dict[str, str], answer: type[T], pinned: bytes | None
) -> tuple[T, bytes]:
    """Send one JSON request on a pinned connection; return the answer and the peer's fingerprint."""
    connection = PinnedConnection(address, port, pinned=pinned)
    try:
        payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
        connection.request("POST", path, body=payload, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        data = response.read()
        seen = connection.seen
    except PairingFailedError:
        raise
    except (OSError, http.client.HTTPException, TimeoutError):
        logger.warning("The Engine at %s:%d did not answer the pairing request.", address, port, exc_info=True)
        raise _unreachable(address, port) from None
    finally:
        connection.close()
    if response.status >= http.HTTPStatus.BAD_REQUEST or seen is None:
        raise PairingFailedError(REFUSED_MESSAGE)
    try:
        return answer.model_validate_json(data), seen
    except (ValueError, ValidationError):
        raise PairingFailedError(REFUSED_MESSAGE) from None


@dataclass(frozen=True)
class PendingJoin:
    """A pairing this Engine started and whose number its person has not confirmed yet.

    Attributes:
        address: The address of the host.
        port: Its port.
        name: The name this Engine gave.
        credential: The credential this Engine made; it is sent only after the person confirms.
        fingerprint: The fingerprint of the certificate the host showed.
        request_id: Names the pairing at the host.
        number: The six digits both computers show.
        host_name: The name the host gave.
    """

    address: str
    port: int
    name: str
    credential: str
    fingerprint: bytes
    request_id: UUID
    number: str
    host_name: str


def start_join(  # noqa: PLR0913 - each argument is one part of the request a person makes
    folder: Path,
    *,
    address: str,
    port: int = DEFAULT_LISTEN_PORT,
    name: str | None = None,
    new_nonce_bytes: Callable[[], bytes] = new_nonce,
) -> PendingJoin:
    """Ask to join the group of the Engine at ``address`` and return the number to compare.

    Raises:
        GroupConflictError: If this Engine already has a group.
        PairingFailedError: If the host does not answer or is not adding a computer.
        InvalidParameterError: If the name or the port is refused.
    """
    engine_name = default_engine_name() if name is None else checked_name(name)
    chosen_port = listen_port(port)
    host_address = address.strip()
    if read_group(folder) is not None:
        raise GroupConflictError("This Engine already has a group. Leave it first with `ian host leave`.")
    nonce_joiner = new_nonce_bytes()
    credential = new_member_credential()
    digest = credential_digest(credential)
    hello, seen = _post(
        host_address,
        chosen_port,
        path=HELLO_PATH,
        body={"commitment": commitment(nonce_joiner, digest, engine_name).hex()},
        answer=PairingHelloDocument,
        pinned=None,
    )
    nonce_host = parse_hex(hello.nonce_host, len(nonce_joiner))
    if not hmac.compare_digest(parse_hex(hello.fingerprint, FINGERPRINT_BYTES), seen):
        raise PairingFailedError(REFUSED_MESSAGE)
    _post(
        host_address,
        chosen_port,
        path=REVEAL_PATH,
        body={
            "request_id": str(hello.request_id),
            "nonce_joiner": nonce_joiner.hex(),
            "credential_hash": digest.hex(),
            "name": engine_name,
        },
        answer=PairingRevealDocument,
        pinned=seen,
    )
    number = comparison_number(
        seen, nonce_joiner=nonce_joiner, nonce_host=nonce_host, credential_hash=digest, name=engine_name
    )
    return PendingJoin(
        address=host_address,
        port=chosen_port,
        name=engine_name,
        credential=credential,
        fingerprint=seen,
        request_id=hello.request_id,
        number=number,
        host_name=hello.host_name,
    )


def collect_join(folder: Path, pending: PendingJoin, *, clock: Callable[[], datetime] = utc_now) -> GroupState | None:
    """Ask once for the result of a pairing whose number this Engine's person confirmed.

    Returns:
        The group kept, or ``None`` while the host's person has not confirmed.

    Raises:
        PairingFailedError: If the host refused, or the pairing ended.
    """
    result, _ = _post(
        pending.address,
        pending.port,
        path=RESULT_PATH,
        body={"request_id": str(pending.request_id), "credential": pending.credential},
        answer=PairingResultDocument,
        pinned=pending.fingerprint,
    )
    if result.state != "accepted":
        return None
    if (
        result.group_id is None
        or result.member_id is None
        or result.host_name is None
        or result.certificate_pem is None
        or result.key_pem is None
    ):
        raise PairingFailedError(REFUSED_MESSAGE)
    certificate = GroupCertificate(certificate_pem=result.certificate_pem, key_pem=result.key_pem)
    try:
        received = bytes.fromhex(fingerprint(certificate.certificate_pem))
    except ValueError:
        raise PairingFailedError(REFUSED_MESSAGE) from None
    if not hmac.compare_digest(received, pending.fingerprint):
        raise PairingFailedError(REFUSED_MESSAGE)
    state = GroupState(
        group_id=result.group_id,
        engine_name=pending.name,
        created_at=clock(),
        membership="joined",
        host=GroupHost(
            name=result.host_name,
            address=pending.address,
            port=pending.port,
            member_id=result.member_id,
            credential=pending.credential,
        ),
    )
    store_joined_group(folder, state, certificate)
    return state


def wait_for_join(
    folder: Path,
    pending: PendingJoin,
    *,
    wait_seconds: float,
    pause: Callable[[float], None] = time.sleep,
    elapsed: Callable[[], float] = time.monotonic,
) -> GroupState:
    """Ask for the result until the host's person confirms, at most ``wait_seconds``.

    Raises:
        PairingFailedError: If the host refused, the pairing ended or nobody confirmed in time.
    """
    deadline = elapsed() + wait_seconds
    while True:
        state = collect_join(folder, pending)
        if state is not None:
            return state
        if elapsed() >= deadline:
            raise PairingFailedError("The other computer did not confirm the number in time.")
        pause(RESULT_POLL_SECONDS)


__all__ = ["CONNECT_TIMEOUT_SECONDS", "PendingJoin", "PinnedConnection", "collect_join", "start_join", "wait_for_join"]
