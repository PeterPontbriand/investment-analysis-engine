"""The joining side of a pairing: connect to an Engine, prove the code, and keep the group it sends.

The connection is TLS with the group's certificate, which this Engine has never seen, so the usual check of a
certificate chain cannot apply. The check is the fingerprint: the first connection reads it from the handshake, the
host proves in the answer that it knows the pairing code *for that fingerprint*, and the second connection must show
the same fingerprint again before anything secret is sent. See ``group_pairing``.
"""

import hashlib
import hmac
import http.client
import json
import logging
import ssl
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Final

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
    credential_digest,
    host_proof,
    join_proof,
    new_nonce,
    parse_hex,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace_documents.group import PairingHelloDocument, PairingJoinedDocument

logger = logging.getLogger(__name__)

CONNECT_TIMEOUT_SECONDS: Final = 10.0
"""How long the joining Engine waits for the host to answer."""

FINGERPRINT_BYTES: Final = 32
"""The bytes of a SHA-256 fingerprint."""

HELLO_PATH: Final = "/v1/group/pairing/hello"
"""The path of the first step."""

JOIN_PATH: Final = "/v1/group/pairing/join"
"""The path of the second step."""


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


def join_group(  # noqa: PLR0913 - each argument is one part of the request a person makes
    folder: Path,
    *,
    address: str,
    code: str,
    port: int = DEFAULT_LISTEN_PORT,
    name: str | None = None,
    clock: Callable[[], datetime] = utc_now,
    new_nonce_bytes: Callable[[], bytes] = new_nonce,
) -> GroupState:
    """Join the group of the Engine at ``address`` with its pairing code, and keep the group.

    Raises:
        GroupConflictError: If this Engine already has a group.
        PairingFailedError: If the host does not answer, is not the Engine that gave the code, or refuses the code.
        InvalidParameterError: If the name or the port is refused.
    """
    engine_name = default_engine_name() if name is None else checked_name(name)
    chosen_port = listen_port(port)
    host_address = address.strip()
    if read_group(folder) is not None:
        raise GroupConflictError("This Engine already has a group. Leave it first with `ian host leave`.")
    nonce_joiner = new_nonce_bytes()
    hello, seen = _post(
        host_address,
        chosen_port,
        path=HELLO_PATH,
        body={"nonce_joiner": nonce_joiner.hex()},
        answer=PairingHelloDocument,
        pinned=None,
    )
    nonce_host = parse_hex(hello.nonce_host, len(nonce_joiner))
    announced = parse_hex(hello.fingerprint, FINGERPRINT_BYTES)
    expected = host_proof(code, seen, nonce_joiner, nonce_host)
    if not hmac.compare_digest(announced, seen) or not hmac.compare_digest(
        expected, parse_hex(hello.proof, len(expected))
    ):
        raise PairingFailedError(
            "The Engine did not prove that it knows the code. The code is wrong, or this is not the Engine you meant."
        )
    credential = new_member_credential()
    digest = credential_digest(credential)
    proof = join_proof(
        code,
        fingerprint=seen,
        nonce_joiner=nonce_joiner,
        nonce_host=nonce_host,
        credential_hash=digest,
        name=engine_name,
    )
    joined, _ = _post(
        host_address,
        chosen_port,
        path=JOIN_PATH,
        body={
            "name": engine_name,
            "credential_hash": digest.hex(),
            "nonce_joiner": nonce_joiner.hex(),
            "nonce_host": nonce_host.hex(),
            "proof": proof.hex(),
        },
        answer=PairingJoinedDocument,
        pinned=seen,
    )
    certificate = GroupCertificate(certificate_pem=joined.certificate_pem, key_pem=joined.key_pem)
    try:
        received = bytes.fromhex(fingerprint(certificate.certificate_pem))
    except ValueError:
        raise PairingFailedError(REFUSED_MESSAGE) from None
    if not hmac.compare_digest(received, seen):
        raise PairingFailedError(REFUSED_MESSAGE)
    state = GroupState(
        group_id=joined.group_id,
        engine_name=engine_name,
        created_at=clock(),
        membership="joined",
        host=GroupHost(
            name=joined.host_name,
            address=host_address,
            port=chosen_port,
            member_id=joined.member_id,
            credential=credential,
        ),
    )
    store_joined_group(folder, state, certificate)
    return state


__all__ = ["CONNECT_TIMEOUT_SECONDS", "PinnedConnection", "join_group"]
