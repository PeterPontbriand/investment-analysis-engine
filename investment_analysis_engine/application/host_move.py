"""Moving the role of Engine host to another computer, and the background job of the engine service.

The role moves only when a user moves it. After a failure, ``promote`` on a connected computer takes the newest backup
of the host's data that any paired computer holds. In a planned move, ``stop`` on the old host makes a last backup, and
``promote`` on the new one restores it; the other computers then follow by themselves, because nothing can be missing.
The failover counter rises by one at each promotion. ``planned_since`` is the lowest counter from which every move was
planned, so a computer connected at that counter or later follows, and one that missed a move after a failure does not.
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import ClassVar, Final

from investment_analysis_engine.application.backup_copies import (
    BackupCopyError,
    database_changed_since,
    make_host_backup,
)
from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.application.engine_host import (
    Computer,
    Handover,
    HostState,
    forget_handover,
    forget_host_keys,
    mark_replaced,
    offer,
    read_host,
    stop_offering,
    take_over_role,
)
from investment_analysis_engine.application.host_connection import (
    BACKUPS_PATH,
    STATE_PATH,
    Connection,
    HostBackupSource,
    HostClient,
    HostRefusedError,
    forget_connection,
    pull_from_host,
    read_connection,
    save_connection,
)
from investment_analysis_engine.application.link import LinkError, open_engine, other_computers, share
from investment_analysis_engine.application.service_store import ServiceStore, take_over_store, token_hash
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import (
    BackupIncompatibleError,
    BackupKind,
    create_backup,
    list_backups,
)
from investment_analysis_engine.data.repositories.failover import read_failover_counter, write_failover_counter
from investment_analysis_engine.data.repositories.workspaces import database_file
from investment_analysis_engine.workspace_documents.engine_host import (
    HostBackupListDocument,
    HostRoleDocument,
    HostStateDocument,
)

logger = logging.getLogger(__name__)

ROLE_PATH: Final = "/v1/host/role"

START_DELAY_SECONDS: Final = 5.0
"""How long after the service starts the first pass waits."""

HOST_CHECK_SECONDS: Final = 600.0
"""The longest an Engine host waits between two looks for a computer that took over without it."""


class HostMoveError(RuntimeError):
    """The role of Engine host cannot move now; the message says why and what to do."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


@dataclass(frozen=True)
class Candidate:
    """A backup of the Engine host's data that a new host can start from.

    Attributes:
        backup: The backup.
        local: Whether this computer already holds its file.
        computer: The paired computer that offers it, or ``None`` when only this one holds it.
        state: The state that travels with it, as JSON text.
    """

    backup: fetched.HeldBackup
    local: bool
    computer: str | None
    state: str | None


@dataclass(frozen=True)
class Survey:
    """What the paired computers hold of the Engine host's data.

    Attributes:
        candidates: The backups of the host's data, the newest first: highest counter, then latest time.
        unanswered: The paired computers that did not answer.
    """

    candidates: tuple[Candidate, ...]
    unanswered: tuple[str, ...]


def client_to(settings: ProjectSettings, computer: str, credential: str | None) -> HostClient:
    """Return a client of the engine of the paired computer ``computer``.

    Raises:
        LinkError: If the link cannot reach it.
    """
    return HostClient(open_engine(settings, computer), credential, computer)


def role_of(settings: ProjectSettings, computer: str) -> HostRoleDocument | None:
    """Return what ``computer`` says about its role, or ``None`` when it does not say."""
    try:
        return client_to(settings, computer, None).document("GET", ROLE_PATH, HostRoleDocument)
    except (LinkError, BackupCopyError):
        return None


def serving_host(settings: ProjectSettings) -> str | None:
    """Return the name of a paired computer that is an Engine host now, or ``None`` when none says so.

    An engine that cannot say its role counts as a host when it still answers this computer's connection to it.

    Raises:
        LinkError: If the link cannot list the paired computers.
        BackupCopyError: If the connection file cannot be read.
    """
    connection = read_connection(settings.config_dir)
    names = other_computers(settings)
    if connection is not None and connection.host not in names:
        names = (*names, connection.host)
    for name in names:
        role = role_of(settings, name)
        if role is not None:
            if role.host:
                return name
        elif connection is not None and name == connection.host:
            try:
                client_to(settings, name, connection.credential).document("GET", BACKUPS_PATH, HostBackupListDocument)
            except (LinkError, BackupCopyError):
                continue
            return name
    return None


def notice_counter(settings: ProjectSettings, counter: int, computer: str) -> bool:
    """Hold still if this Engine host learns of a higher failover counter, which ``computer`` has.

    Returns:
        Whether this computer holds still from now on.
    """
    folder = settings.config_dir
    if not read_host(folder).offering or counter <= read_failover_counter(settings):
        return False
    mark_replaced(folder, computer, counter)
    logger.warning("%s replaced this computer as the Engine host; it holds still.", computer)
    return True


def check_replaced(settings: ProjectSettings) -> bool:
    """Ask each paired computer for its counter, and hold still if one is the Engine host with a higher one.

    Returns:
        Whether this computer holds still from now on.

    Raises:
        LinkError: If the link cannot list the paired computers.
    """
    if not read_host(settings.config_dir).offering:
        return False
    for name in other_computers(settings):
        role = role_of(settings, name)
        if role is not None and role.host and notice_counter(settings, role.counter, name):
            return True
    return False


def keep_data(settings: ProjectSettings) -> None:
    """Back up this computer's data before a replaced host changes what its apps show.

    Raises:
        BackupFailedError: If the backup could not be made.
    """
    if _has_data(settings):
        create_backup(settings, BackupKind.MANUAL, engine_version())


def leave(settings: ProjectSettings) -> Connection | None:
    """Leave the Engine host this computer is connected to, and use its own data again.

    The credential and the backup key are deleted, so it offers no copies any more. The copied backups stay.

    Returns:
        The connection that was ended, or ``None`` when this computer was connected to no host.

    Raises:
        BackupCopyError: If the connection file cannot be read.
    """
    folder = settings.config_dir
    connection = read_connection(folder)
    if connection is None:
        return None
    forget_host_keys(folder)
    fetched.forget_state(settings, fetched.HOST_SOURCE)
    forget_connection(folder)
    return connection


def _newest_first(candidate: Candidate) -> tuple[int, datetime, str]:
    record = candidate.backup.record
    return record.failover_counter, record.created_at, record.id


def survey(settings: ProjectSettings) -> Survey:
    """Ask each paired computer for its newest backup of the host's data, and add the copies held here.

    Raises:
        HostMoveError: If this computer is connected to no Engine host.
        LinkError: If the link cannot list the paired computers.
    """
    connection = read_connection(settings.config_dir)
    if connection is None or connection.backup_key is None:
        raise HostMoveError("This computer is not connected to an Engine host.")
    held: dict[tuple[str, str], Candidate] = {}
    own_state = fetched.read_state(settings, fetched.HOST_SOURCE)
    for item in fetched.fetched_backups(settings, fetched.HOST_SOURCE):
        held[(item.record.id, item.sha256)] = Candidate(item, local=True, computer=None, state=own_state)
    unanswered: list[str] = []
    for name in other_computers(settings):
        try:
            source = HostBackupSource(client_to(settings, name, connection.backup_key))
            _engine, listed = source.offered()
            state = source.state() if listed else None
        except (LinkError, BackupCopyError) as exc:
            logger.info("%s did not answer: %s", name, exc)
            unanswered.append(name)
            continue
        for item in listed:
            known = held.get((item.record.id, item.sha256))
            held[(item.record.id, item.sha256)] = Candidate(
                item if known is None else known.backup,
                local=known is not None and known.local,
                computer=name,
                state=state,
            )
    local = [item for item in held.values() if item.local]
    reference = max(local or held.values(), key=_newest_first, default=None)
    wanted = None if reference is None else reference.backup.record.database_id
    candidates = sorted(
        (item for item in held.values() if item.backup.record.database_id == wanted), key=_newest_first, reverse=True
    )
    return Survey(tuple(candidates), tuple(unanswered))


def _fetch(settings: ProjectSettings, candidate: Candidate, key: str) -> None:
    """Download a candidate this computer does not hold, and check it."""
    assert candidate.computer is not None  # a candidate that is not local came from a computer
    record = candidate.backup.record
    partial = fetched.partial_path(settings, fetched.HOST_SOURCE)
    try:
        client_to(settings, candidate.computer, key).download(f"{BACKUPS_PATH}/{record.id}", partial, record.size_bytes)
    except BackupCopyError:
        fetched.discard_partial(partial)
        raise
    reason = fetched.keep_fetched(
        settings,
        fetched.HOST_SOURCE,
        partial,
        record,
        sha256=candidate.backup.sha256,
        source_name=candidate.computer,
        now=utc_now(),
    )
    if reason is not None:
        raise HostMoveError(f"The backup from {candidate.computer} failed its check ({reason.value}).")


def promote_from(
    settings: ProjectSettings, found: Survey, candidate: Candidate, *, clock: Callable[[], datetime] = utc_now
) -> None:
    """Make this connected computer the Engine host with the data of ``candidate``.

    The data this computer held is backed up first. Nothing changes when the backup cannot be fetched or restored.

    Raises:
        HostMoveError: If the backup cannot be used.
        BackupCopyError: If the download fails.
        LinkError: If the link cannot reach the computer that holds it.
    """
    folder = settings.config_dir
    connection = read_connection(folder)
    if connection is None or connection.backup_key is None or candidate.state is None:
        raise HostMoveError("This computer holds no state of the Engine host to take over.")
    state = HostStateDocument.model_validate_json(candidate.state)
    if not candidate.local:
        _fetch(settings, candidate, connection.backup_key)
    try:
        fetched.restore_offered(settings, candidate.backup.record.id, fetched.HOST_SOURCE, engine_version())
    except BackupIncompatibleError as exc:
        raise HostMoveError(
            "The newest backup needs a newer Engine, or is damaged. Update this computer's Engine and run "
            "`ian host promote` again, or name an older backup with --backup."
        ) from exc
    take_over_store(folder, ServiceStore.model_validate(state.service_store))
    counters = [item.backup.record.failover_counter for item in found.candidates]
    counter = max([*counters, state.counter, connection.counter, read_failover_counter(settings)]) + 1
    write_failover_counter(settings, counter)
    record = candidate.backup.record
    planned = record.final and record.failover_counter == max(counters, default=record.failover_counter)
    own = token_hash(connection.credential)
    computers = tuple(
        Computer.model_validate(item.model_dump(mode="json")) for item in state.computers if item.credential_hash != own
    )
    take_over_role(
        folder,
        backup_key=state.backup_key,
        computers=computers,
        planned_since=state.planned_since if planned else counter,
        clock=clock,
    )
    forget_connection(folder)
    create_backup(settings, BackupKind.AUTOMATIC, engine_version())


def _has_data(settings: ProjectSettings) -> bool:
    path = database_file(settings)
    return path is not None and path.is_file()


def designate(settings: ProjectSettings, *, clock: Callable[[], datetime] = utc_now) -> None:
    """Make this computer, connected to no host, the Engine host with its current data.

    Raises:
        BackupFailedError: If the data could not be backed up first; nothing changes then.
    """
    folder = settings.config_dir
    before = read_host(folder)
    known = 0 if before.replaced is None else before.replaced.counter
    counter = max(read_failover_counter(settings), known) + 1
    write_failover_counter(settings, counter)
    if _has_data(settings):
        create_backup(settings, BackupKind.AUTOMATIC, engine_version())
    offer(folder, clock=clock)
    state = read_host(folder)
    if before.handover is None and not before.computers and state.backup_key is not None:
        # a first designation: the chain of planned moves starts here
        take_over_role(
            folder, backup_key=state.backup_key, computers=state.computers, planned_since=counter, clock=clock
        )


def stop_host(settings: ProjectSettings) -> bool:
    """Stop being the Engine host, with a last backup from which another computer can take over with nothing missing.

    Returns:
        Whether there was data, and so a last backup.

    Raises:
        BackupFailedError: If the last backup could not be made; this computer stays the host then.
    """
    folder = settings.config_dir
    if not read_host(folder).offering:
        return False
    stop_offering(folder)  # no other computer changes the data from here on
    if not _has_data(settings):
        return False
    try:
        record = create_backup(settings, BackupKind.AUTOMATIC, engine_version(), final=True)
    except Exception:
        offer(folder)
        raise
    stop_offering(folder, handover=Handover(backup_id=record.id, counter=read_failover_counter(settings)))
    return True


def _back_up_before_following(settings: ProjectSettings, state: HostState) -> None:
    """Keep what a stopped host wrote after its last backup, before its apps turn to the new host."""
    if state.handover is None or not _has_data(settings):
        return
    last = next((item for item in list_backups(settings) if item.id == state.handover.backup_id), None)
    if database_changed_since(settings, None if last is None else last.created_at):
        create_backup(settings, BackupKind.MANUAL, engine_version())


def follow_planned_move(settings: ProjectSettings) -> str | None:
    """Turn to the computer that took over from a planned move, if one did.

    A computer follows only a host with a higher counter whose moves were all planned since the counter it knows, and
    that accepts it. It never follows while its own host still serves.

    Returns:
        The name of the computer followed, or ``None``.

    Raises:
        LinkError: If the link cannot list the paired computers.
        BackupCopyError: If the connection file cannot be read.
    """
    folder = settings.config_dir
    state = read_host(folder)
    if state.offering:
        return None
    connection = read_connection(folder)
    if connection is not None:
        role = role_of(settings, connection.host)
        if role is not None and role.host:
            return None
        counter, key, credential = connection.counter, connection.backup_key, connection.credential
    elif state.handover is not None and state.own is not None:
        counter, key, credential = state.handover.counter, state.backup_key, state.own.credential
    else:
        return None
    if key is None:
        return None
    for name in other_computers(settings):
        role = role_of(settings, name)
        if role is None or not role.host or role.counter <= counter:
            continue
        try:
            document = client_to(settings, name, key).document("GET", STATE_PATH, HostStateDocument)
            if document.planned_since > counter:
                continue
            client_to(settings, name, credential).document("GET", BACKUPS_PATH, HostBackupListDocument)
        except (LinkError, BackupCopyError, HostRefusedError) as exc:
            logger.info("%s could not be followed: %s", name, exc)
            continue
        if connection is None:
            _back_up_before_following(settings, state)
        save_connection(
            folder,
            Connection(
                host=name,
                engine_name=document.engine_name,
                credential=credential,
                backup_key=document.backup_key,
                active=True if connection is None else connection.active,
                counter=document.counter,
            ),
        )
        forget_handover(folder)
        logger.info("The Engine host moved to %s; this computer follows it.", name)
        return name
    return None


def sync_once(settings: ProjectSettings, port: int, *, clock: Callable[[], datetime] = utc_now) -> None:
    """Do one pass: serve as the Engine host, or follow a planned move and copy the host's backups.

    Raises:
        LinkError: If the link cannot be used.
        BackupCopyError: If the connected host does not answer or refuses.
        BackupFailedError: If the Engine host's backup could not be made.
    """
    folder = settings.config_dir
    state = read_host(folder)
    if state.replaced is not None:
        return  # it changes nothing until the user says which data to use
    if state.offering:
        try:
            if check_replaced(settings):
                return
        except LinkError as exc:
            logger.warning("%s", exc)
        if state.own is None:
            offer(folder, clock=clock)
        if settings.host_backup_enabled:
            make_host_backup(settings, has_paired_computers=bool(state.computers))
        share(settings, port)
        return
    if read_connection(folder) is None and state.handover is None:
        return
    try:
        share(settings, port)  # so that a computer taking over finds the copies held here
    except LinkError as exc:
        logger.warning("%s", exc)
    follow_planned_move(settings)
    if settings.backup_pull_enabled:
        pull_from_host(settings, clock=clock)


class HostSync:
    """Runs :func:`sync_once` in the background of the engine service."""

    def __init__(
        self,
        settings: ProjectSettings,
        port: int,
        *,
        clock: Callable[[], datetime] = utc_now,
        start_delay_seconds: float = START_DELAY_SECONDS,
    ) -> None:
        """Keep what the job needs; nothing runs until :meth:`start`."""
        self._settings = settings
        self._port = port
        self._clock = clock
        self._start_delay = start_delay_seconds
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the thread."""
        if self._thread is not None:
            raise RuntimeError("The Engine host job already started.")
        self._thread = threading.Thread(target=self._run, name="engine-host", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the thread to end and wait for it."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def _run(self) -> None:
        wait = self._start_delay
        while not self._stopping.wait(wait):
            try:
                sync_once(self._settings, self._port, clock=self._clock)
            except (LinkError, BackupCopyError) as exc:
                logger.warning("%s", exc)
            except Exception:
                logger.warning("The pass of the Engine host job stopped early.", exc_info=True)
            wait = self._settings.backup_pull_interval_minutes * 60
            wait = min(wait, HOST_CHECK_SECONDS) if read_host(self._settings.config_dir).offering else wait


__all__ = [
    "HOST_CHECK_SECONDS",
    "ROLE_PATH",
    "START_DELAY_SECONDS",
    "Candidate",
    "HostMoveError",
    "HostSync",
    "Survey",
    "check_replaced",
    "client_to",
    "designate",
    "follow_planned_move",
    "keep_data",
    "leave",
    "notice_counter",
    "promote_from",
    "role_of",
    "serving_host",
    "stop_host",
    "survey",
    "sync_once",
]
