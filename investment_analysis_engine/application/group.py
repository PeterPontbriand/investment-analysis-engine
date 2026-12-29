"""The Engine's group: the computers that trust each other on one local network, and what one Engine keeps of it.

A group has a random ID, one self-made certificate that every member pins by its fingerprint, and the members that
paired with this Engine. An Engine either created the group or joined it with a pairing code. The state is one JSON
file, ``group.json``, in the settings folder, written whole in one replace and readable only by the user, as the
service's other files are. A change holds the lock of ``group.lock`` while it reads, changes and writes the file. The
certificate and its private key are two more private files beside it, because the web server reads them from files.

A member's credential is never stored on the Engine that checks it: this Engine keeps its SHA-256 hash. An Engine that
joined keeps its own credential in the clear, because it must present it to the Engine it joined.
"""

import hmac
import ipaddress
import platform
import secrets
import socket
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar, Final, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, ValidationError

from investment_analysis_engine.application.group_certificate import (
    GroupCertificate,
    fingerprint,
    key_matches,
    make_group_certificate,
)
from investment_analysis_engine.application.service import file_lock, write_private_file
from investment_analysis_engine.application.service_store import token_hash
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError

GROUP_FILE_NAME: Final = "group.json"
"""The group's state, in the settings folder."""

GROUP_LOCK_FILE_NAME: Final = "group.lock"
"""The file whose lock a change of the group's state holds, in the settings folder."""

CERTIFICATE_FILE_NAME: Final = "group-certificate.pem"
"""The group's certificate, in the settings folder."""

KEY_FILE_NAME: Final = "group-key.pem"
"""The private key of the group's certificate, in the settings folder, readable only by the user."""

DEFAULT_LISTEN_PORT: Final = 49327
"""The port an Engine listens on, on the local network, when the user names none. It is in the range that no program
has registered."""

PAIRING_ALPHABET: Final = "ABCDEFGHJKMNPQRSTVWXYZ23456789"
"""The 30 characters of a pairing code: letters and digits that look unlike each other."""

PAIRING_CODE_LENGTH: Final = 16
"""The characters of a pairing code, 80 bits of choice: too many for a guess to succeed."""

PAIRING_CODE_MINUTES: Final = 10
"""How long a pairing code works."""

PAIRING_MAX_FAILED_ATTEMPTS: Final = 5
"""How many wrong proofs cancel a pairing code."""

PAIRING_GROUP_SIZE: Final = 4
"""The characters between two dashes when a pairing code is shown."""

MEMBER_CREDENTIAL_PREFIX: Final = "ianp_"
"""The start of every paired credential, so a person can tell one apart from a client token."""

MEMBER_CREDENTIAL_BYTES: Final = 32
"""The random bytes in a paired credential."""

MAX_NAME_LENGTH: Final = 100
"""The most characters of an Engine's or a member's name."""

ROUTE_PROBE_ADDRESS: Final = "192.0.2.1"
"""A documentation address (RFC 5737) that the Engine asks the system how it would reach. Nothing is sent to it."""

type Membership = Literal["created", "joined"]
"""How this Engine belongs to the group: it made the group, or it joined one with a code."""


class GroupNotFoundError(LookupError):
    """The Engine has no group, or the group has no such member."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.GROUP_NOT_FOUND


class GroupConflictError(ValueError):
    """The request does not fit the state of the group, for example a second group on one Engine."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


class GroupUnreadableError(ValueError):
    """The group's state exists but is not a state this Engine can read."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


class PairingFailedError(PermissionError):
    """A pairing did not succeed: no code is open, the proof was wrong, or the other Engine did not answer."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.PAIRING_FAILED


class GroupMember(BaseModel):
    """An Engine that paired with this one: its name and the hash of its credential."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    member_id: UUID
    name: str
    token_hash: str
    joined_at: datetime


class GroupHost(BaseModel):
    """The Engine this Engine joined: where it listens, and the credential this Engine presents to it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    address: str
    port: int
    member_id: UUID
    credential: str


class OpenPairing(BaseModel):
    """A pairing code that is open: the code, when it ends, and the wrong proofs it has met."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    expires_at: datetime
    failed_attempts: int = 0


class GroupState(BaseModel):
    """What this Engine keeps of its group."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    group_id: UUID
    engine_name: str
    created_at: datetime
    membership: Membership
    listen_address: str | None = None
    listen_port: int = DEFAULT_LISTEN_PORT
    members: tuple[GroupMember, ...] = ()
    host: GroupHost | None = None
    pairing: OpenPairing | None = None

    def member(self, member_id: UUID) -> GroupMember | None:
        """Return the member ``member_id``, or ``None`` when this Engine has none of that ID."""
        return next((entry for entry in self.members if entry.member_id == member_id), None)

    def member_of_credential(self, credential: str) -> GroupMember | None:
        """Return the member whose credential is ``credential``, or ``None``; the comparison takes the same time."""
        wanted = token_hash(credential)
        found: GroupMember | None = None
        for entry in self.members:
            if hmac.compare_digest(entry.token_hash, wanted):
                found = entry
        return found

    def holds_credential(self, credential: str) -> bool:
        """Return whether ``credential`` is a member's credential, or this Engine's own when it joined."""
        if self.member_of_credential(credential) is not None:
            return True
        own = self.host.credential if self.host is not None else None
        return own is not None and hmac.compare_digest(own.encode("utf-8"), credential.encode("utf-8"))


def default_engine_name() -> str:
    """Return the name of this computer, which names the Engine in the group until the user gives another."""
    return platform.node().strip() or "engine"


def checked_name(name: str, *, parameter: str = "--name") -> str:
    """Return ``name`` trimmed, or refuse it when it is empty, too long or holds a control character.

    Raises:
        InvalidParameterError: If the name is refused.
    """
    trimmed = name.strip()
    if not trimmed:
        raise InvalidParameterError("The name must not be empty.", parameters=(parameter,))
    if len(trimmed) > MAX_NAME_LENGTH:
        raise InvalidParameterError(
            f"The name must not be longer than {MAX_NAME_LENGTH} characters.", parameters=(parameter,)
        )
    if not trimmed.isprintable():
        raise InvalidParameterError("The name must not contain control characters.", parameters=(parameter,))
    return trimmed


def new_pairing_code() -> str:
    """Return a new pairing code: sixteen random characters of the pairing alphabet, with no dashes."""
    return "".join(secrets.choice(PAIRING_ALPHABET) for _ in range(PAIRING_CODE_LENGTH))


def new_member_credential() -> str:
    """Return a new paired credential: the prefix and 43 random URL-safe characters."""
    return MEMBER_CREDENTIAL_PREFIX + secrets.token_urlsafe(MEMBER_CREDENTIAL_BYTES)


def display_code(code: str) -> str:
    """Return a pairing code as a person reads it: groups of four characters, with a dash between them."""
    return "-".join(code[start : start + PAIRING_GROUP_SIZE] for start in range(0, len(code), PAIRING_GROUP_SIZE))


def normalized_code(text: str) -> str:
    """Return the pairing code in ``text`` without dashes or spaces and in capitals; the text may be anything."""
    return "".join(character for character in text.upper() if character not in "- \t")


def private_lan_address(text: str) -> str:
    """Return ``text`` as a private IPv4 address, or refuse it.

    A private address is one of 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16 and 169.254.0.0/16. The Engine never listens
    on any other address, so it never listens beyond the local network.

    Raises:
        InvalidParameterError: If the text is not a private IPv4 address.
    """
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        raise InvalidParameterError(
            f"{text!r} is not an IPv4 address, such as 192.168.1.20.", parameters=("address",)
        ) from None
    if not isinstance(address, ipaddress.IPv4Address):
        raise InvalidParameterError("Only an IPv4 address is supported.", parameters=("address",))
    private = address.is_private and not (address.is_loopback or address.is_unspecified or address.is_multicast)
    if not private or address.is_reserved or address.is_global:
        raise InvalidParameterError(
            f"{address} is not a private network address. The Engine listens only on 10.x.x.x, 172.16.x.x to "
            "172.31.x.x, 192.168.x.x or 169.254.x.x.",
            parameters=("address",),
        )
    return str(address)


def system_lan_address() -> str | None:
    """Return the address the system would use to reach another computer on the network, or ``None`` when it has none.

    The system chooses the address without sending anything: a datagram socket is connected to a documentation address
    and asked for its own address.
    """
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((ROUTE_PROBE_ADDRESS, 9))
        return str(probe.getsockname()[0])
    except OSError:
        return None
    finally:
        probe.close()


def listen_port(port: int) -> int:
    """Return ``port`` when it is a usable port number.

    Raises:
        InvalidParameterError: If it is not between 1 and 65535.
    """
    if not 1 <= port <= 65535:
        raise InvalidParameterError("The port must be between 1 and 65535.", parameters=("--port",))
    return port


def _read(folder: Path) -> GroupState | None:
    path = folder / GROUP_FILE_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        return GroupState.model_validate_json(text)
    except (ValueError, ValidationError) as exc:
        raise GroupUnreadableError(
            f"The group file {path.name} in the settings folder cannot be read. "
            "Restore a copy of it, or move it and the two group-*.pem files out of the settings folder to start again."
        ) from exc


def read_group(folder: Path) -> GroupState | None:
    """Return the group of ``folder``, or ``None`` when there is none; nothing is created.

    Raises:
        GroupUnreadableError: If the file exists but is not a state this Engine can read.
    """
    return _read(folder)


def require_group(folder: Path) -> GroupState:
    """Return the group of ``folder``.

    Raises:
        GroupNotFoundError: If this Engine has no group.
        GroupUnreadableError: If the file exists but is not a state this Engine can read.
    """
    state = _read(folder)
    if state is None:
        raise GroupNotFoundError("This Engine has no group. Create one with `ian host group`, or join one.")
    return state


def read_certificate(folder: Path) -> GroupCertificate | None:
    """Return the group's certificate and key, or ``None`` when either file is missing."""
    try:
        return GroupCertificate(
            certificate_pem=(folder / CERTIFICATE_FILE_NAME).read_text(encoding="ascii"),
            key_pem=(folder / KEY_FILE_NAME).read_text(encoding="ascii"),
        )
    except FileNotFoundError:
        return None


def certificate_fingerprint(folder: Path) -> str | None:
    """Return the fingerprint of the group's certificate, or ``None`` when the Engine has none."""
    stored = read_certificate(folder)
    return None if stored is None else fingerprint(stored.certificate_pem)


def _write(folder: Path, state: GroupState) -> None:
    write_private_file(folder / GROUP_FILE_NAME, state.model_dump_json(indent=2) + "\n")


def change_group[T](
    folder: Path,
    change: Callable[[GroupState], tuple[GroupState, T]],
    *,
    missing: Callable[[], GroupState] | None = None,
) -> T:
    """Apply ``change`` to the group of ``folder`` under its lock, write the result and return ``change``'s answer.

    When the Engine has no group and ``missing`` is given, ``missing`` makes the state ``change`` starts from.

    Raises:
        GroupNotFoundError: If there is no group and ``missing`` is not given.
        GroupUnreadableError: If the file exists but is not a state this Engine can read.
        TimeoutError: If another process holds the lock for too long.
    """
    with file_lock(folder / GROUP_LOCK_FILE_NAME):
        current = _read(folder)
        if current is None:
            if missing is None:
                raise GroupNotFoundError("This Engine has no group. Create one with `ian host group`, or join one.")
            current = missing()
        after, answer = change(current)
        if after != current:
            _write(folder, after)
        return answer


def _store_certificate(folder: Path, certificate: GroupCertificate) -> None:
    write_private_file(folder / CERTIFICATE_FILE_NAME, certificate.certificate_pem)
    write_private_file(folder / KEY_FILE_NAME, certificate.key_pem)


def create_group(
    folder: Path, *, name: str | None = None, clock: Callable[[], datetime] = utc_now
) -> tuple[GroupState, str]:
    """Create this Engine's group, with a new certificate, and return its state and the certificate's fingerprint.

    Raises:
        GroupConflictError: If this Engine already has a group.
        InvalidParameterError: If the name is refused.
    """
    engine_name = default_engine_name() if name is None else checked_name(name)
    now = clock()
    with file_lock(folder / GROUP_LOCK_FILE_NAME):
        if _read(folder) is not None:
            raise GroupConflictError("This Engine already has a group. Leave it first with `ian host leave`.")
        certificate = make_group_certificate(now)
        _store_certificate(folder, certificate)
        state = GroupState(group_id=uuid4(), engine_name=engine_name, created_at=now, membership="created")
        _write(folder, state)
    return state, fingerprint(certificate.certificate_pem)


def store_joined_group(folder: Path, state: GroupState, certificate: GroupCertificate) -> None:
    """Keep the group this Engine has just joined: its state and the certificate and key the host sent.

    Raises:
        GroupConflictError: If this Engine already has a group, or the key does not belong to the certificate.
    """
    if not key_matches(certificate.certificate_pem, certificate.key_pem):
        raise GroupConflictError("The group's key does not belong to its certificate.")
    with file_lock(folder / GROUP_LOCK_FILE_NAME):
        if _read(folder) is not None:
            raise GroupConflictError("This Engine already has a group. Leave it first with `ian host leave`.")
        _store_certificate(folder, certificate)
        _write(folder, state)


def leave_group(folder: Path) -> GroupState:
    """Remove this Engine's group state, certificate and key, and return the state removed.

    The Engine keeps its data. A group that has members is not removed: they would lose the Engine they joined.

    Raises:
        GroupNotFoundError: If this Engine has no group.
        GroupConflictError: If other Engines have joined this one.
    """
    with file_lock(folder / GROUP_LOCK_FILE_NAME):
        state = require_group(folder)
        if state.members:
            raise GroupConflictError(
                f"{len(state.members)} computer(s) joined this Engine. Remove them first with `ian host remove`."
            )
        for name in (GROUP_FILE_NAME, CERTIFICATE_FILE_NAME, KEY_FILE_NAME):
            (folder / name).unlink(missing_ok=True)
        return state


def remove_member(folder: Path, member_id: UUID) -> GroupMember:
    """Remove the member ``member_id``, so its credential stops working at once, and return it.

    Raises:
        GroupNotFoundError: If this Engine has no group, or no such member.
    """

    def change(state: GroupState) -> tuple[GroupState, GroupMember]:
        member = state.member(member_id)
        if member is None:
            raise GroupNotFoundError("This Engine has no member with that ID.")
        return state.model_copy(update={"members": tuple(item for item in state.members if item != member)}), member

    return change_group(folder, change)


def open_pairing(
    folder: Path,
    *,
    clock: Callable[[], datetime] = utc_now,
    new_code: Callable[[], str] = new_pairing_code,
) -> OpenPairing:
    """Open a pairing code, replacing any code that is open, and return it.

    Raises:
        GroupNotFoundError: If this Engine has no group.
    """
    opened = OpenPairing(code=new_code(), expires_at=clock() + timedelta(minutes=PAIRING_CODE_MINUTES))

    def change(state: GroupState) -> tuple[GroupState, OpenPairing]:
        return state.model_copy(update={"pairing": opened}), opened

    return change_group(folder, change)


def set_listening(folder: Path, address: str | None, port: int | None = None) -> GroupState:
    """Set the private address and port this Engine listens on, or turn listening off with ``None``.

    The running service uses the setting at its next start.

    Raises:
        GroupNotFoundError: If this Engine has no group.
        InvalidParameterError: If the address is not a private IPv4 address, or the port is not a port number.
    """
    chosen = None if address is None else private_lan_address(address)
    chosen_port = None if port is None else listen_port(port)

    def change(state: GroupState) -> tuple[GroupState, GroupState]:
        update: dict[str, object] = {"listen_address": chosen}
        if chosen_port is not None:
            update["listen_port"] = chosen_port
        after = state.model_copy(update=update)
        return after, after

    return change_group(folder, change)


class GroupCache:
    """The group of one settings folder, read again only when the file changes.

    The LAN server reads the group for each request, to check a credential; the cache compares the file's modification
    time and size first, so a member added or removed by a command applies to the next request.
    """

    def __init__(self, folder: Path) -> None:
        """Keep the folder; nothing is read yet."""
        self._folder = folder
        self._stamp: tuple[int, int] | None = None
        self._state: GroupState | None = None

    def current(self) -> GroupState | None:
        """Return the group as the file holds it now, or ``None`` when there is none."""
        try:
            status = (self._folder / GROUP_FILE_NAME).stat()
        except FileNotFoundError:
            self._stamp = None
            self._state = None
            return None
        stamp = (status.st_mtime_ns, status.st_size)
        if self._state is None or stamp != self._stamp:
            self._state = _read(self._folder)
            self._stamp = stamp
        return self._state


__all__ = [
    "CERTIFICATE_FILE_NAME",
    "DEFAULT_LISTEN_PORT",
    "GROUP_FILE_NAME",
    "GROUP_LOCK_FILE_NAME",
    "KEY_FILE_NAME",
    "MEMBER_CREDENTIAL_PREFIX",
    "PAIRING_ALPHABET",
    "PAIRING_CODE_LENGTH",
    "PAIRING_CODE_MINUTES",
    "PAIRING_MAX_FAILED_ATTEMPTS",
    "GroupCache",
    "GroupConflictError",
    "GroupHost",
    "GroupMember",
    "GroupNotFoundError",
    "GroupState",
    "GroupUnreadableError",
    "Membership",
    "OpenPairing",
    "PairingFailedError",
    "certificate_fingerprint",
    "change_group",
    "checked_name",
    "create_group",
    "default_engine_name",
    "display_code",
    "leave_group",
    "listen_port",
    "new_member_credential",
    "new_pairing_code",
    "normalized_code",
    "open_pairing",
    "private_lan_address",
    "read_certificate",
    "read_group",
    "remove_member",
    "require_group",
    "set_listening",
    "store_joined_group",
    "system_lan_address",
]
