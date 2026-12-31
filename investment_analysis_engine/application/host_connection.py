"""This computer's connection to an Engine host, the copy of the host's backups, and the service's background job.

A connected computer keeps ``host-connection.json`` in the settings folder: the host's name on the Suite link, its own
credential and the backup key. Every exchange first asks the link where the host's engine answers, so a restart or a
new port on either side needs no action.

:class:`HostSync` runs in the engine service. On an Engine host it shares the service's port over the link and makes a
backup after the data changed. On a connected computer it copies the host's backups that are worth keeping.
"""

import http.client
import json
import logging
import threading
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Final, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

from investment_analysis_engine.application.backup_copies import (
    BackupCopyError,
    CopyReport,
    make_host_backup,
    pull_backups,
)
from investment_analysis_engine.application.engine_host import computer_name, read_host
from investment_analysis_engine.application.link import LinkError, OpenedAddress, open_engine, share
from investment_analysis_engine.application.service import write_private_file
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import BackupKind, BackupRecord
from investment_analysis_engine.workspace_documents.engine_host import (
    HostBackupListDocument,
    HostConnectionDocument,
    HostConnectionRequestedDocument,
    HostStateDocument,
)

logger = logging.getLogger(__name__)

CONNECTION_FILE_NAME: Final = "host-connection.json"
"""The connection to an Engine host, in the settings folder."""

CONNECTIONS_PATH: Final = "/v1/host/connections"
BACKUPS_PATH: Final = "/v1/host/backups"
STATE_PATH: Final = "/v1/host/state"

REQUEST_TIMEOUT_SECONDS: Final = 30.0
"""How long one request to the Engine host may wait for the next bytes."""

ANSWER_POLL_SECONDS: Final = 2.0
"""How often a waiting connection request is read again."""

START_DELAY_SECONDS: Final = 5.0
"""How long after the service starts the first pass waits."""

_CHUNK: Final = 1024 * 1024
_NO_TOKEN_STATUSES: Final = (401, 403)


class HostUnreachableError(BackupCopyError):
    """The Engine host did not answer, or its answer could not be read."""


class HostRefusedError(BackupCopyError):
    """The Engine host refused the request."""


class ConnectionNotAllowedError(RuntimeError):
    """The Engine host did not allow the connection."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


class Connection(BaseModel):
    """What the connection file holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    host: str
    engine_name: str
    credential: str
    backup_key: str | None
    active: bool = False
    """Whether the apps on this computer use the host's data. A file written before this field existed reads as
    false, so its apps go on using this computer's own data until the user connects again."""


def read_connection(folder: Path) -> Connection | None:
    """Return the connection of the settings folder ``folder``, or ``None`` when this computer has none.

    Raises:
        BackupCopyError: If the file exists but cannot be read.
    """
    try:
        return Connection.model_validate_json((folder / CONNECTION_FILE_NAME).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, ValidationError) as exc:
        raise BackupCopyError(f"{CONNECTION_FILE_NAME} in the settings folder cannot be read.") from exc


def active_connection(folder: Path) -> Connection | None:
    """Return the Engine host whose data the apps on this computer use, or ``None`` when they use its own.

    Raises:
        BackupCopyError: If the connection file exists but cannot be read.
    """
    connection = read_connection(folder)
    return connection if connection is not None and connection.active else None


def use_this_computer(folder: Path) -> Connection | None:
    """Turn the apps back to this computer's own data. The connection and the copied backups stay.

    Returns:
        The connection that was kept, or ``None`` when this computer has none.

    Raises:
        BackupCopyError: If the connection file exists but cannot be read.
    """
    connection = read_connection(folder)
    if connection is None or not connection.active:
        return connection
    kept = connection.model_copy(update={"active": False})
    _save_connection(folder, kept)
    return kept


def _save_connection(folder: Path, connection: Connection) -> None:
    write_private_file(folder / CONNECTION_FILE_NAME, connection.model_dump_json(indent=2) + "\n")


def forget_connection(folder: Path) -> None:
    """Delete the connection; the copied backups stay."""
    (folder / CONNECTION_FILE_NAME).unlink(missing_ok=True)


class HostClient:
    """Requests to the engine of another computer, at the address the link gave."""

    def __init__(self, address: OpenedAddress, credential: str | None, name: str) -> None:
        """Keep where to connect, the credential to present, and the host's name for messages."""
        self._address = address
        self._credential = credential
        self._name = name

    def _open(
        self, method: str, path: str, body: bytes | None = None
    ) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse]:
        host, _, port = self._address.address.rpartition(":")
        headers = {"Host": self._address.host}
        if self._credential is not None:
            headers["Authorization"] = f"Bearer {self._credential}"
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection = http.client.HTTPConnection(host, int(port), timeout=REQUEST_TIMEOUT_SECONDS)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
        except (OSError, http.client.HTTPException, ValueError) as exc:
            connection.close()
            raise HostUnreachableError(f"The Engine host {self._name} did not answer.") from exc
        if response.status >= http.HTTPStatus.BAD_REQUEST:
            message = _failure_message(response)
            connection.close()
            if response.status in _NO_TOKEN_STATUSES:
                raise HostRefusedError(
                    f"The Engine host {self._name} no longer accepts this computer. "
                    "Connect it again with `ian host use`."
                )
            raise HostRefusedError(f"The Engine host {self._name} refused the request: {message}")
        return connection, response

    def document[T: BaseModel](self, method: str, path: str, answer: type[T], body: bytes | None = None) -> T:
        """Return the document of one request.

        Raises:
            BackupCopyError: If the host does not answer, refuses, or its answer cannot be read.
        """
        connection, response = self._open(method, path, body)
        try:
            return answer.model_validate_json(response.read())
        except (OSError, http.client.HTTPException, ValueError, ValidationError) as exc:
            raise HostUnreachableError(f"The answer of the Engine host {self._name} could not be read.") from exc
        finally:
            connection.close()

    def download(self, path: str, target: Path, size: int) -> None:
        """Write the file of ``path`` to ``target``, refusing more than ``size`` bytes.

        Raises:
            BackupCopyError: If the download fails or is too large.
        """
        connection, response = self._open("GET", path)
        written = 0
        try:
            with target.open("wb") as handle:
                while chunk := response.read(_CHUNK):
                    written += len(chunk)
                    if written > size:
                        raise HostUnreachableError("The download is larger than the backup the Engine host listed.")
                    handle.write(chunk)
        except (OSError, http.client.HTTPException) as exc:
            raise HostUnreachableError(f"The download from the Engine host {self._name} stopped early.") from exc
        finally:
            connection.close()


def _failure_message(response: http.client.HTTPResponse) -> str:
    try:
        return str(json.loads(response.read())["reason"])
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError):
        return f"status {response.status}."


class HostBackupSource:
    """The Engine host's backups, as :func:`~.backup_copies.pull_backups` reads them."""

    def __init__(self, client: HostClient) -> None:
        """Keep the client that reads the host."""
        self._client = client

    def offered(self) -> tuple[str, Sequence[fetched.HeldBackup]]:
        """Return the host's name and the backups it made."""
        listed = self._client.document("GET", BACKUPS_PATH, HostBackupListDocument)
        held = [
            fetched.HeldBackup(
                BackupRecord(
                    id=item.id,
                    created_at=item.created_at,
                    kind=BackupKind(item.kind),
                    engine_version=item.engine_version,
                    revision=item.revision,
                    size_bytes=item.size_bytes,
                ),
                item.sha256,
            )
            for item in listed.backups
        ]
        return listed.engine_name, held

    def state(self) -> str:
        """Return the state that travels with the host's backups, as JSON text."""
        document = self._client.document("GET", STATE_PATH, HostStateDocument)
        return json.dumps(document.model_dump(mode="json"), ensure_ascii=False)

    def download(self, backup_id: str, target: Path, size: int) -> None:
        """Write the database file of one backup to ``target``."""
        self._client.download(f"{BACKUPS_PATH}/{backup_id}", target, size)


def client_of(settings: ProjectSettings, connection: Connection) -> HostClient:
    """Return a client of the connected Engine host.

    Raises:
        LinkError: If the link cannot reach it.
    """
    address = open_engine(settings, connection.host)
    return HostClient(address, connection.credential, connection.host)


def host_answers(settings: ProjectSettings, connection: Connection) -> bool:
    """Return whether the connected Engine host answers as an Engine host now."""
    try:
        client_of(settings, connection).document("GET", BACKUPS_PATH, HostBackupListDocument)
    except (LinkError, BackupCopyError):
        return False
    return True


def connect(
    settings: ProjectSettings,
    computer: str,
    *,
    show_number: Callable[[str], None],
    sleep: Callable[[float], None] = time.sleep,
) -> Connection:
    """Connect this computer to the Engine host ``computer``, by its name on the link.

    A credential that the new computer already accepts, because the role moved to it with its confirmed computers, is
    used as it is. Otherwise the user confirms a number on the host.

    Args:
        settings: This computer's settings.
        computer: The host's name on the link.
        show_number: Shows the user the number to compare.
        sleep: Waits between two reads of the outcome.

    Raises:
        LinkError: If the link cannot reach the computer.
        BackupCopyError: If the computer does not answer or refuses the request.
        ConnectionNotAllowedError: If the request was refused or not answered in time.
    """
    folder = settings.config_dir
    address = open_engine(settings, computer)
    kept = read_connection(folder)
    if kept is not None:
        try:
            listed = HostClient(address, kept.credential, computer).document(
                "GET", BACKUPS_PATH, HostBackupListDocument
            )
        except HostRefusedError:
            pass
        else:
            moved = kept.model_copy(update={"host": computer, "engine_name": listed.engine_name, "active": True})
            _save_connection(folder, moved)
            return moved
    anonymous = HostClient(address, None, computer)
    body = json.dumps({"computer_name": computer_name()}, ensure_ascii=False).encode("utf-8")
    requested = anonymous.document("POST", CONNECTIONS_PATH, HostConnectionRequestedDocument, body)
    show_number(requested.number)
    for _ in range(int(requested.expires_in_seconds / ANSWER_POLL_SECONDS) + 1):
        sleep(ANSWER_POLL_SECONDS)
        outcome = anonymous.document("GET", f"{CONNECTIONS_PATH}/{requested.request_id}", HostConnectionDocument)
        if outcome.status != "waiting":
            break
    else:
        raise ConnectionNotAllowedError(f"Nobody answered on {computer} in time.")
    if outcome.status != "allowed" or outcome.credential is None or outcome.engine_name is None:
        answer = "Nobody answered in time." if outcome.status == "expired" else "The request was refused."
        raise ConnectionNotAllowedError(f"{computer} did not allow the connection. {answer}")
    connection = Connection(
        host=computer,
        engine_name=outcome.engine_name,
        credential=outcome.credential,
        backup_key=outcome.backup_key,
        active=True,
    )
    _save_connection(folder, connection)
    return connection


def pull_from_host(settings: ProjectSettings, *, clock: Callable[[], datetime] = utc_now) -> CopyReport | None:
    """Copy the connected Engine host's backups that are worth keeping, or return ``None`` with no connection.

    Raises:
        LinkError: If the link cannot reach the host.
        BackupCopyError: If the host does not answer or refuses.
    """
    connection = read_connection(settings.config_dir)
    if connection is None:
        return None
    source = HostBackupSource(client_of(settings, connection))
    return pull_backups(settings, source, keep=settings.backup_pull_keep, clock=clock)


def sync_once(settings: ProjectSettings, port: int, *, clock: Callable[[], datetime] = utc_now) -> None:
    """Do one pass: serve as the Engine host, or copy the connected host's backups.

    Raises:
        LinkError: If the link cannot be used.
        BackupCopyError: If the connected host does not answer or refuses.
        BackupFailedError: If the Engine host's backup could not be made.
    """
    state = read_host(settings.config_dir)
    if state.offering:
        if settings.host_backup_enabled:
            make_host_backup(settings, has_paired_computers=bool(state.computers))
        share(settings, port)
    elif settings.backup_pull_enabled:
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


__all__ = [
    "ANSWER_POLL_SECONDS",
    "BACKUPS_PATH",
    "CONNECTIONS_PATH",
    "CONNECTION_FILE_NAME",
    "START_DELAY_SECONDS",
    "STATE_PATH",
    "Connection",
    "ConnectionNotAllowedError",
    "HostBackupSource",
    "HostClient",
    "HostRefusedError",
    "HostSync",
    "HostUnreachableError",
    "active_connection",
    "client_of",
    "connect",
    "forget_connection",
    "host_answers",
    "pull_from_host",
    "read_connection",
    "sync_once",
    "use_this_computer",
]
