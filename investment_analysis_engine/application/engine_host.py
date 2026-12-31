"""This computer as the Engine host: whether it offers its Engine, the computers it confirmed and their requests.

The state is one file, ``host.json``, in the settings folder, readable only by the user. A change holds the lock of
``host.lock``, so a command beside a running service cannot lose a change. The engine keeps only the hash of each
computer's credential. The backup key is kept as it is, because the host hands it to each computer it confirms; it
opens nothing but the reading of backups.

A connection request needs no token, because the asking computer has none. The user confirms it with ``ian host
allow`` after comparing its number. One request waits at a time, for two minutes. The credential is made when the
asking computer reads that its request was allowed, and is sent that one time.
"""

import secrets
import socket
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import ClassVar, Final, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, ValidationError

from investment_analysis_engine.application.clients import Caller, validate_client_name
from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.application.operation_targets import (
    COMPUTER_SCOPES,
    FORWARDED_OPERATIONS,
    MERGED_OPERATIONS,
)
from investment_analysis_engine.application.service import file_lock, write_private_file
from investment_analysis_engine.application.service_store import ServiceStore, load_store, token_hash
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.workspace_documents.engine_host import (
    HostBackupDocument,
    HostBackupListDocument,
    HostComputerDocument,
    HostConnectionDocument,
    HostConnectionRequestedDocument,
    HostStateDocument,
)

HOST_FILE_NAME: Final = "host.json"
"""The state of this computer as the Engine host, in the settings folder."""

HOST_LOCK_FILE_NAME: Final = "host.lock"
"""The file whose lock a change of the host state holds."""

REQUEST_LIFETIME: Final = timedelta(minutes=2)
"""How long a connection request waits for the user."""

NUMBER_DIGITS: Final = 6
"""The digits of the number both computers show."""

BACKUP_OPERATIONS: Final = frozenset({"list_host_backups", "get_host_backup", "get_host_state"})
"""The operations a computer's credential and the backup key open."""

REQUEST_OPERATIONS: Final = frozenset({"request_host_connection", "get_host_connection"})
"""The operations that need no token: asking to connect and reading the outcome."""

_SECRET_BYTES: Final = 32


class ComputerNotFoundError(LookupError):
    """No confirmed computer, or more than one, matches the name or identifier given."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.INVALID_PARAMETER


class HostConnectionNotFoundError(LookupError):
    """This computer does not offer its Engine, or has no connection request with that identifier."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.ENDPOINT_NOT_FOUND


class HostConnectionWaitingError(RuntimeError):
    """Another connection request already waits."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.OPERATION_IN_PROGRESS


class HostStateUnreadableError(ValueError):
    """The host file exists but cannot be read."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


class Computer(BaseModel):
    """A confirmed computer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    computer_id: UUID
    name: str
    credential_hash: str
    added_at: datetime


class PendingRequest(BaseModel):
    """A connection request and what the user answered."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str
    name: str
    number: str
    answer: Literal["waiting", "allowed", "denied"]
    expires_at: datetime


class HostState(BaseModel):
    """What the host file holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    offering: bool = False
    backup_key: str | None = None
    computers: tuple[Computer, ...] = ()
    pending: PendingRequest | None = None


def computer_name() -> str:
    """Return the name this computer shows the others."""
    return socket.gethostname() or "computer"


def read_host(folder: Path) -> HostState:
    """Return the host state of the settings folder ``folder``; an empty one when there is none.

    Raises:
        HostStateUnreadableError: If the file exists but cannot be read.
    """
    path = folder / HOST_FILE_NAME
    try:
        return HostState.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return HostState()
    except (OSError, ValueError, ValidationError) as exc:
        raise HostStateUnreadableError(f"{HOST_FILE_NAME} in the settings folder cannot be read.") from exc


def _change[T](folder: Path, change: Callable[[HostState], tuple[HostState, T]]) -> T:
    with file_lock(folder / HOST_LOCK_FILE_NAME):
        updated, answer = change(read_host(folder))
        write_private_file(folder / HOST_FILE_NAME, updated.model_dump_json(indent=2) + "\n")
        return answer


def offer(folder: Path) -> None:
    """Offer this computer's Engine to the user's other computers, and make the backup key the first time."""

    def change(state: HostState) -> tuple[HostState, None]:
        key = state.backup_key or secrets.token_urlsafe(_SECRET_BYTES)
        return state.model_copy(update={"offering": True, "backup_key": key}), None

    _change(folder, change)


def stop_offering(folder: Path) -> None:
    """Stop offering this computer's Engine. The confirmed computers are kept, so offering again needs no number."""

    def change(state: HostState) -> tuple[HostState, None]:
        return state.model_copy(update={"offering": False, "pending": None}), None

    _change(folder, change)


def _live(pending: PendingRequest | None, now: datetime) -> PendingRequest | None:
    return pending if pending is not None and pending.expires_at > now else None


def request_connection(
    folder: Path, name: str, *, clock: Callable[[], datetime] = utc_now
) -> HostConnectionRequestedDocument:
    """Keep a computer's request to connect and return the number both computers show.

    Raises:
        InvalidParameterError: If the name is refused.
        HostConnectionNotFoundError: If this computer does not offer its Engine.
        HostConnectionWaitingError: If a request already waits.
    """
    checked = validate_client_name(name, parameter="computer_name")

    def change(state: HostState) -> tuple[HostState, HostConnectionRequestedDocument]:
        if not state.offering:
            raise HostConnectionNotFoundError("This computer is not the Engine host.")
        now = clock()
        if _live(state.pending, now) is not None:
            raise HostConnectionWaitingError("Another computer's request waits. Try again in two minutes.")
        pending = PendingRequest(
            request_id=secrets.token_urlsafe(_SECRET_BYTES),
            name=checked,
            number=f"{secrets.randbelow(10**NUMBER_DIGITS):0{NUMBER_DIGITS}d}",
            answer="waiting",
            expires_at=now + REQUEST_LIFETIME,
        )
        answer = HostConnectionRequestedDocument(
            request_id=pending.request_id,
            number=pending.number,
            expires_in_seconds=int(REQUEST_LIFETIME.total_seconds()),
        )
        return state.model_copy(update={"pending": pending}), answer

    return _change(folder, change)


def waiting_request(folder: Path, *, clock: Callable[[], datetime] = utc_now) -> PendingRequest | None:
    """Return the request that waits for the user, or ``None``."""
    pending = _live(read_host(folder).pending, clock())
    return pending if pending is not None and pending.answer == "waiting" else None


def answer_request(folder: Path, request_id: str, *, allow: bool, clock: Callable[[], datetime] = utc_now) -> None:
    """Keep the user's answer to the request ``request_id``.

    Raises:
        HostConnectionNotFoundError: If that request no longer waits.
    """

    def change(state: HostState) -> tuple[HostState, None]:
        pending = _live(state.pending, clock())
        if pending is None or pending.request_id != request_id or pending.answer != "waiting":
            raise HostConnectionNotFoundError("That connection request no longer waits.")
        answered = pending.model_copy(update={"answer": "allowed" if allow else "denied"})
        return state.model_copy(update={"pending": answered}), None

    _change(folder, change)


def connection_outcome(
    folder: Path, request_id: str, *, clock: Callable[[], datetime] = utc_now
) -> HostConnectionDocument:
    """Return the outcome of a request; an allowed one adds the computer and hands it its credential, once.

    Raises:
        HostConnectionNotFoundError: If this computer does not offer its Engine or has no such request.
    """

    def change(state: HostState) -> tuple[HostState, HostConnectionDocument]:
        pending = state.pending
        if not state.offering or pending is None or not secrets.compare_digest(pending.request_id, request_id):
            raise HostConnectionNotFoundError("There is no connection request with that identifier.")
        now = clock()
        if pending.expires_at <= now:
            return state.model_copy(update={"pending": None}), HostConnectionDocument(status="expired")
        if pending.answer == "waiting":
            return state, HostConnectionDocument(status="waiting")
        if pending.answer == "denied":
            return state.model_copy(update={"pending": None}), HostConnectionDocument(status="denied")
        credential = secrets.token_urlsafe(_SECRET_BYTES)
        computer = Computer(
            computer_id=uuid4(), name=pending.name, credential_hash=token_hash(credential), added_at=now
        )
        others = tuple(item for item in state.computers if item.name != pending.name)
        updated = state.model_copy(update={"computers": (*others, computer), "pending": None})
        return updated, HostConnectionDocument(
            status="allowed", engine_name=computer_name(), credential=credential, backup_key=state.backup_key
        )

    return _change(folder, change)


def remove_computer(folder: Path, wanted: str) -> Computer:
    """End one computer's access; ``wanted`` is its identifier or its name.

    Raises:
        ComputerNotFoundError: If no confirmed computer, or more than one, matches.
    """

    def change(state: HostState) -> tuple[HostState, Computer]:
        matches = [item for item in state.computers if wanted in (str(item.computer_id), item.name)]
        if len(matches) != 1:
            raise ComputerNotFoundError(f"No single confirmed computer matches {wanted!r}.")
        kept = tuple(item for item in state.computers if item is not matches[0])
        return state.model_copy(update={"computers": kept}), matches[0]

    return _change(folder, change)


def caller_of_credential(folder: Path, store: ServiceStore, presented: str) -> Caller | None:
    """Return the caller a computer's credential or the backup key stands for, or ``None``.

    Only a computer that offers its Engine accepts them. The backup key opens the reading of backups only. A confirmed
    computer's credential also opens the operations its apps forward; the request then narrows its scopes to those of
    the app that sent it.
    """
    state = read_host(folder)
    if not state.offering:
        return None
    hashed = token_hash(presented)
    computer = next(
        (item.name for item in state.computers if secrets.compare_digest(item.credential_hash, hashed)),
        None,
    )
    if computer is not None:
        return Caller(
            user_id=store.administrator().user_id,
            scopes=COMPUTER_SCOPES,
            name=computer,
            operations=BACKUP_OPERATIONS | FORWARDED_OPERATIONS | MERGED_OPERATIONS,
            computer=computer,
        )
    key = state.backup_key
    if key is None or not secrets.compare_digest(presented.encode("utf-8"), key.encode("utf-8")):
        return None
    return Caller(
        user_id=store.administrator().user_id,
        scopes=frozenset({Scope.READ}),
        name="backup key",
        operations=BACKUP_OPERATIONS,
    )


def require_offering(folder: Path) -> HostState:
    """Return the host state of a computer that offers its Engine.

    Raises:
        HostConnectionNotFoundError: If it does not.
    """
    state = read_host(folder)
    if not state.offering:
        raise HostConnectionNotFoundError("This computer is not the Engine host.")
    return state


def build_backup_list(settings: ProjectSettings) -> HostBackupListDocument:
    """Return the backups this computer made of the user's database, newest first.

    Raises:
        HostConnectionNotFoundError: If this computer does not offer its Engine.
    """
    require_offering(settings.config_dir)
    backups = [
        HostBackupDocument(
            id=held.record.id,
            created_at=held.record.created_at,
            kind=held.record.kind.value,
            engine_version=held.record.engine_version,
            revision=held.record.revision,
            size_bytes=held.record.size_bytes,
            sha256=held.sha256,
        )
        for held in fetched.offered_backups(settings)
        if held.source is None
    ]
    return HostBackupListDocument(engine_name=computer_name(), engine_version=engine_version(), backups=backups)


def build_state_document(settings: ProjectSettings) -> HostStateDocument:
    """Return what travels with this computer's backups.

    Raises:
        HostConnectionNotFoundError: If this computer does not offer its Engine.
    """
    state = require_offering(settings.config_dir)
    assert state.backup_key is not None  # offering makes it
    return HostStateDocument(
        engine_name=computer_name(),
        backup_key=state.backup_key,
        computers=[HostComputerDocument.model_validate(item.model_dump(mode="json")) for item in state.computers],
        service_store=load_store(settings.config_dir).model_dump(mode="json"),
    )


__all__ = [
    "BACKUP_OPERATIONS",
    "HOST_FILE_NAME",
    "HOST_LOCK_FILE_NAME",
    "NUMBER_DIGITS",
    "REQUEST_LIFETIME",
    "REQUEST_OPERATIONS",
    "Computer",
    "ComputerNotFoundError",
    "HostConnectionNotFoundError",
    "HostConnectionWaitingError",
    "HostState",
    "HostStateUnreadableError",
    "PendingRequest",
    "answer_request",
    "build_backup_list",
    "build_state_document",
    "caller_of_credential",
    "computer_name",
    "connection_outcome",
    "offer",
    "read_host",
    "remove_computer",
    "request_connection",
    "require_offering",
    "stop_offering",
    "waiting_request",
]
