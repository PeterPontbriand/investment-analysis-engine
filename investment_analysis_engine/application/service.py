"""The engine service's own files in the settings folder: its lock, its administrator credential and its service file.

One engine service runs for each user's settings folder. The service holds an exclusive lock on ``service.lock`` for
its whole life; the operating system releases the lock when the process ends, even after a crash, so a second service
is refused however the first one ended. Once it listens, the service writes ``service.json``, which says where it
listens and holds no secret. The token a client presents is ``service-credential``, created once and kept across
restarts. ``service-origins.json`` lists the origins whose pages may call the service; the service reads it for each
request that names an origin. Every file is written whole, in one replace, and only the user can read it.
"""

import json
import logging
import os
import secrets
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from enum import StrEnum
from http import HTTPStatus
from pathlib import Path
from typing import IO, ClassVar, Final

from pydantic import ValidationError

from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace_documents.engine_host import HostWorkDocument
from investment_analysis_engine.workspace_documents.service import (
    EngineStatusDocument,
    ServiceFileDocument,
    ServiceOriginsDocument,
)

logger = logging.getLogger(__name__)

SERVICE_FILE_NAME: Final = "service.json"
"""The service file, in the settings folder."""

LOCK_FILE_NAME: Final = "service.lock"
"""The file whose lock the running service holds, in the settings folder."""

ORIGINS_FILE_NAME: Final = "service-origins.json"
"""The origins whose pages may call the service, in the settings folder."""

ORIGINS_LOCK_FILE_NAME: Final = "service-origins.lock"
"""The file whose lock a change of the allowed origins holds, in the settings folder."""

CREDENTIAL_FILE_NAME: Final = "service-credential"
"""The administrator credential every request to the service presents, in the settings folder."""

PRIVATE_FILE_MODE: Final = 0o600
"""Read and write for the user only, where the file system has such modes; Windows keeps the profile's own access."""

PROBE_TIMEOUT_SECONDS: Final = 5.0
"""How long a check of a running service waits for its answer."""

FILE_LOCK_ATTEMPTS: Final = 200
"""How many times :func:`file_lock` tries a lock that another process holds."""

FILE_LOCK_PAUSE_SECONDS: Final = 0.05
"""The pause between two attempts of :func:`file_lock`: ten seconds in all."""

_LOOPBACK_ADDRESS: Final = "127.0.0.1"


class ServiceAlreadyRunningError(RuntimeError):
    """Another engine service already runs for this settings folder."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SERVICE_ALREADY_RUNNING


ALREADY_RUNNING_MESSAGE: Final = (
    "An engine service already runs for this user. Use it, or stop it with `ian service stop` first."
)
"""The message of :class:`ServiceAlreadyRunningError`."""


def _lock(handle: IO[bytes]) -> None:
    """Take the exclusive lock on ``handle`` without waiting; raise ``OSError`` when another process holds it."""
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows only

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl  # noqa: PLC0415 - every system other than Windows

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(handle: IO[bytes]) -> None:
    """Release the lock taken by :func:`_lock`."""
    if sys.platform == "win32":
        import msvcrt  # noqa: PLC0415 - Windows only

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl  # noqa: PLC0415 - every system other than Windows

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


@contextmanager
def service_lock(folder: Path) -> Iterator[None]:
    """Hold the service lock of ``folder`` for the block, creating the folder and the lock file when needed.

    Raises:
        ServiceAlreadyRunningError: If another process holds the lock.
    """
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / LOCK_FILE_NAME).open("a+b") as handle:
        try:
            _lock(handle)
        except OSError:
            raise ServiceAlreadyRunningError(ALREADY_RUNNING_MESSAGE) from None
        try:
            yield
        finally:
            _unlock(handle)


@contextmanager
def file_lock(path: Path, *, attempts: int = FILE_LOCK_ATTEMPTS) -> Iterator[None]:
    """Hold the exclusive lock of ``path`` for the block, waiting for another holder to release it.

    The lock is tried ``attempts`` times, :data:`FILE_LOCK_PAUSE_SECONDS` apart.

    Raises:
        TimeoutError: If another process still holds the lock after the last attempt.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        for attempt in range(attempts):
            try:
                _lock(handle)
                break
            except OSError:
                if attempt == attempts - 1:
                    raise TimeoutError(f"The lock {path.name} is still held by another process.") from None
                time.sleep(FILE_LOCK_PAUSE_SECONDS)
        try:
            yield
        finally:
            _unlock(handle)


def lock_is_held(folder: Path) -> bool:
    """Return whether a process holds the service lock of ``folder``, without keeping it."""
    path = folder / LOCK_FILE_NAME
    if not path.is_file():
        return False
    try:
        with service_lock(folder):
            return False
    except ServiceAlreadyRunningError:
        return True


def write_private_file(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` as UTF-8 in one replace, readable only by the user."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def read_credential(folder: Path) -> str | None:
    """Return the administrator credential of ``folder``, or ``None`` when there is none."""
    path = folder / CREDENTIAL_FILE_NAME
    try:
        credential = path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    return credential or None


def administrator_credential(folder: Path) -> str:
    """Return the administrator credential of ``folder``, creating it the first time.

    It is kept across restarts. Deleting the file makes the next service start create a new one.
    """
    existing = read_credential(folder)
    if existing is not None:
        return existing
    credential = secrets.token_urlsafe(32)
    write_private_file(folder / CREDENTIAL_FILE_NAME, credential + "\n")
    return credential


def write_service_file(folder: Path, document: ServiceFileDocument) -> None:
    """Write the service file of a service that listens."""
    write_private_file(folder / SERVICE_FILE_NAME, document.model_dump_json(indent=2) + "\n")


def read_service_file(folder: Path) -> ServiceFileDocument | None:
    """Return the service file of ``folder``, or ``None`` when there is none or it cannot be read."""
    path = folder / SERVICE_FILE_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        return ServiceFileDocument.model_validate(json.loads(text))
    except (ValueError, ValidationError):
        logger.warning("The service file %s cannot be read; it is treated as absent.", path)
        return None


def remove_service_file(folder: Path, pid: int) -> None:
    """Delete the service file when it is the one the process ``pid`` wrote; a later service's file stays."""
    document = read_service_file(folder)
    if document is not None and document.pid == pid:
        (folder / SERVICE_FILE_NAME).unlink(missing_ok=True)


def allowed_origins_of(folder: Path) -> tuple[str, ...]:
    """Return the origins whose pages may call the service of ``folder``; none when the file is missing or bad."""
    path = folder / ORIGINS_FILE_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ()
    try:
        return ServiceOriginsDocument.model_validate(json.loads(text)).origins
    except (ValueError, ValidationError):
        logger.warning("The origins file %s cannot be read; no origin is allowed until it is replaced.", path)
        return ()


def _write_origins(folder: Path, origins: tuple[str, ...]) -> ServiceOriginsDocument:
    document = ServiceOriginsDocument(origins=origins)
    write_private_file(folder / ORIGINS_FILE_NAME, document.model_dump_json(indent=2) + "\n")
    return document


def add_allowed_origins(folder: Path, origins: tuple[str, ...]) -> ServiceOriginsDocument:
    """Add normalized ``origins`` to the allowed origins of ``folder``; an origin already there stays once."""
    with file_lock(folder / ORIGINS_LOCK_FILE_NAME):
        return _write_origins(folder, tuple(dict.fromkeys((*allowed_origins_of(folder), *origins))))


def remove_allowed_origins(folder: Path, origins: tuple[str, ...]) -> ServiceOriginsDocument:
    """Remove normalized ``origins`` from the allowed origins of ``folder``; one that is not there is not an error."""
    removed = set(origins)
    with file_lock(folder / ORIGINS_LOCK_FILE_NAME):
        return _write_origins(folder, tuple(item for item in allowed_origins_of(folder) if item not in removed))


def service_url(document: ServiceFileDocument, path: str) -> str:
    """Return the URL of ``path`` on the service the service file describes."""
    return f"http://{_LOOPBACK_ADDRESS}:{document.port}{path}"


def _request(
    document: ServiceFileDocument, credential: str, method: str, path: str, *, body: bytes | None = None
) -> int:
    """Send one request, with a JSON ``body`` when given; return its status, or raise ``OSError`` if nothing answers."""
    headers = {"Authorization": f"Bearer {credential}"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(  # noqa: S310 - a fixed loopback URL
        service_url(document, path), method=method, headers=headers, data=body
    )
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT_SECONDS) as response:  # noqa: S310 - loopback
            response.read()
            return int(response.status)
    except urllib.error.HTTPError as error:
        with error:
            return int(error.code)


def _fetch(document: ServiceFileDocument, credential: str, path: str) -> bytes | None:
    """Send ``GET path`` to the service; return the body of a 200 answer, or ``None`` for any other status.

    Raises:
        OSError: If nothing answers.
    """
    request = urllib.request.Request(  # noqa: S310 - a fixed loopback URL
        service_url(document, path), method="GET", headers={"Authorization": f"Bearer {credential}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=PROBE_TIMEOUT_SECONDS) as response:  # noqa: S310 - loopback
            return bytes(response.read()) if int(response.status) == 200 else None  # noqa: PLR2004 - success
    except urllib.error.HTTPError as error:
        with error:
            return None


def running_service(folder: Path) -> ServiceFileDocument | None:
    """Return the service file of the service that runs for ``folder``, or ``None`` when none answers.

    A service runs when a process holds the lock, its service file exists, and ``GET /v1/info`` with the credential
    answers 200. A service that has the lock but does not listen yet is not running for this check.
    """
    if not lock_is_held(folder):
        return None
    document = read_service_file(folder)
    credential = read_credential(folder)
    if document is None or credential is None:
        return None
    try:
        status = _request(document, credential, "GET", "/v1/info")
    except OSError:
        return None
    return document if status == 200 else None  # noqa: PLR2004 - the success status


class StopAnswer(StrEnum):
    """How the service answered a request to stop."""

    ACCEPTED = "accepted"
    BUSY = "busy"
    FAILED = "failed"


def ask_service_to_stop(folder: Path, document: ServiceFileDocument, *, when_idle: bool = False) -> StopAnswer:
    """Send ``POST /v1/service/stop`` to the service and return how it answered.

    With ``when_idle`` the service refuses while a refresh runs or waits, and the answer is ``BUSY``.
    """
    credential = read_credential(folder)
    if credential is None:
        return StopAnswer.FAILED
    body = json.dumps({"when_idle": True}, ensure_ascii=False).encode() if when_idle else None
    try:
        status = _request(document, credential, "POST", "/v1/service/stop", body=body)
    except OSError:
        return StopAnswer.FAILED
    if status == HTTPStatus.ACCEPTED:
        return StopAnswer.ACCEPTED
    return StopAnswer.BUSY if status == HTTPStatus.CONFLICT else StopAnswer.FAILED


def engine_status_of(folder: Path, document: ServiceFileDocument) -> EngineStatusDocument | None:
    """Ask the running service what it reports about itself (``GET /v1/service``); ``None`` when it does not answer."""
    credential = read_credential(folder)
    if credential is None:
        return None
    try:
        body = _fetch(document, credential, "/v1/service")
        return None if body is None else EngineStatusDocument.model_validate_json(body)
    except (OSError, ValidationError):
        return None


def work_is_running(folder: Path, document: ServiceFileDocument) -> bool:
    """Ask the running service whether a refresh or a portfolio analysis runs or waits (``GET /v1/host/work``).

    A service that does not answer has no work to wait for.
    """
    credential = read_credential(folder)
    if credential is None:
        return False
    try:
        body = _fetch(document, credential, "/v1/host/work")
        return body is not None and HostWorkDocument.model_validate_json(body).busy
    except (OSError, ValidationError):
        return False


__all__ = [
    "ALREADY_RUNNING_MESSAGE",
    "CREDENTIAL_FILE_NAME",
    "FILE_LOCK_ATTEMPTS",
    "FILE_LOCK_PAUSE_SECONDS",
    "LOCK_FILE_NAME",
    "ORIGINS_FILE_NAME",
    "ORIGINS_LOCK_FILE_NAME",
    "PRIVATE_FILE_MODE",
    "PROBE_TIMEOUT_SECONDS",
    "SERVICE_FILE_NAME",
    "ServiceAlreadyRunningError",
    "StopAnswer",
    "add_allowed_origins",
    "administrator_credential",
    "allowed_origins_of",
    "ask_service_to_stop",
    "engine_status_of",
    "file_lock",
    "lock_is_held",
    "read_credential",
    "read_service_file",
    "remove_allowed_origins",
    "remove_service_file",
    "running_service",
    "service_lock",
    "service_url",
    "work_is_running",
    "write_private_file",
    "write_service_file",
]
