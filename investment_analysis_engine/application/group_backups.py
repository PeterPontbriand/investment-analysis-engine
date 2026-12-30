"""Backups between the computers of an Engine group: the Engine host makes them, and joined Engines copy them.

Two jobs run in one background thread of the engine service, a pass every few minutes. An Engine that created a group
and has a paired computer makes a backup of the user's database after its data changed. An Engine that joined a group
asks the Engine it joined for its backups and the state beside them, over the pinned TLS connection of the group,
copies the backups worth keeping and checks each one. Nothing here runs on an Engine with no group.

What is worth keeping is the newest backup of each of the last seven days that have one and of each of the last four
weeks that have one, at most as many as the settings give. Older copies are deleted only after the wanted ones are
there, so a host that lost its backups never empties a copy.
"""

import http.client
import json
import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ValidationError

from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.application.group import (
    GroupHost,
    GroupState,
    certificate_fingerprint,
    read_group,
    require_group,
)
from investment_analysis_engine.application.group_join import PinnedConnection
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import (
    BackupKind,
    BackupRecord,
    create_backup,
    list_backups,
)
from investment_analysis_engine.data.repositories.workspaces import database_file
from investment_analysis_engine.workspace_documents.group_backups import (
    GroupBackupDocument,
    GroupBackupListDocument,
    GroupStateDocument,
    GroupStateMemberDocument,
)

logger = logging.getLogger(__name__)

HOST_SOURCE: Final = "host"
"""The folder name of the backups copied from the Engine this Engine joined."""

START_DELAY_SECONDS: Final = 30.0
"""How long after the service starts the first pass waits, so that the first requests are served first."""

LIST_PATH: Final = "/v1/group/backups"
STATE_PATH: Final = "/v1/group/state"

_DAYS_KEPT: Final = 7
_WEEKS_KEPT: Final = 4
_CHUNK: Final = 1024 * 1024


class GroupSyncError(RuntimeError):
    """A copy of the Engine host's backups could not be made."""

    reason_code = FailureReasonCode.CONFIGURATION_ERROR


@dataclass
class SyncReport:
    """What one pass did.

    Attributes:
        made: The identifier of the backup this Engine host made, or ``None``.
        copied: The identifiers of the backups copied from the Engine joined.
        failed: The identifiers of the backups that failed their check or could not be downloaded.
        source: The name of the Engine copied from, or ``None`` when this Engine copies from none.
    """

    made: str | None = None
    copied: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    source: str | None = None


def wanted_keys(items: Sequence[tuple[str, datetime]], keep: int) -> frozenset[str]:
    """Return the keys of the backups worth keeping among ``items``, pairs of a key and the time it was made."""
    newest_first = sorted(items, key=lambda item: (item[1], item[0]), reverse=True)
    days: dict[object, str] = {}
    weeks: dict[object, str] = {}
    for key, moment in newest_first:
        day = moment.date()
        week = moment.isocalendar()[:2]
        if day not in days and len(days) < _DAYS_KEPT:
            days[day] = key
        if week not in weeks and len(weeks) < _WEEKS_KEPT:
            weeks[week] = key
    chosen = set(days.values()) | set(weeks.values())
    return frozenset([key for key, _moment in newest_first if key in chosen][:keep])


def backup_document(held: fetched.HeldBackup) -> GroupBackupDocument:
    """Return the document of one held backup."""
    record = held.record
    return GroupBackupDocument(
        id=record.id,
        source=held.source,
        origin=held.origin_name,
        created_at=record.created_at,
        kind=record.kind.value,
        engine_version=record.engine_version,
        revision=record.revision,
        size_bytes=record.size_bytes,
        sha256=held.sha256,
    )


def build_group_backup_list(settings: ProjectSettings) -> GroupBackupListDocument:
    """Return the backups this Engine offers a paired computer.

    Raises:
        GroupNotFoundError: If this Engine has no group.
    """
    state = require_group(settings.config_dir)
    return GroupBackupListDocument(
        engine_name=state.engine_name,
        backups=[backup_document(item) for item in fetched.offered_backups(settings)],
    )


def build_group_state(settings: ProjectSettings) -> GroupStateDocument:
    """Return what travels with this Engine's backups.

    Raises:
        GroupNotFoundError: If this Engine has no group.
    """
    state = require_group(settings.config_dir)
    store = load_store(settings.config_dir)
    return GroupStateDocument(
        group_id=state.group_id,
        engine_name=state.engine_name,
        members=[
            GroupStateMemberDocument(
                member_id=item.member_id, name=item.name, token_hash=item.token_hash, joined_at=item.joined_at
            )
            for item in state.members
        ],
        service_store=store.model_dump(mode="json"),
    )


def database_changed_since(settings: ProjectSettings, moment: datetime | None) -> bool:
    """Return whether the user's database file, or its write-ahead log, was written after ``moment``."""
    path = database_file(settings)
    if path is None or not path.is_file():
        return False
    if moment is None:
        return True
    newest = 0.0
    for candidate in (path, path.with_name(f"{path.name}-wal")):
        try:
            newest = max(newest, candidate.stat().st_mtime)
        except FileNotFoundError:
            continue
    return newest > moment.timestamp() + 1


def make_host_backup(settings: ProjectSettings, state: GroupState | None) -> str | None:
    """Make a backup when this Engine is a host with paired computers and its data changed since its newest one.

    Returns:
        The identifier of the backup made, or ``None``.

    Raises:
        BackupFailedError: If the backup could not be made or did not verify.
    """
    if not settings.host_backup_enabled or state is None or state.membership != "created" or not state.members:
        return None
    newest = max((item.created_at for item in list_backups(settings)), default=None)
    if not database_changed_since(settings, newest):
        return None
    return create_backup(settings, BackupKind.AUTOMATIC, engine_version()).id


class _HostClient:
    """Reads from the Engine joined, on the group's pinned TLS connection, with this Engine's credential."""

    def __init__(self, folder: Path, host: GroupHost) -> None:
        pinned = certificate_fingerprint(folder)
        if pinned is None:
            raise GroupSyncError("The group's certificate is missing from the settings folder.")
        self._host = host
        self._pinned = bytes.fromhex(pinned)

    def _get(self, path: str) -> tuple[PinnedConnection, http.client.HTTPResponse]:
        connection = PinnedConnection(self._host.address, self._host.port, pinned=self._pinned)
        try:
            connection.request("GET", path, headers={"Authorization": f"Bearer {self._host.credential}"})
            response = connection.getresponse()
        except (OSError, http.client.HTTPException, TimeoutError, PermissionError) as exc:
            connection.close()
            raise GroupSyncError(
                f"The Engine {self._host.name} at {self._host.address}:{self._host.port} did not answer."
            ) from exc
        if response.status != http.HTTPStatus.OK:
            connection.close()
            raise GroupSyncError(
                f"The Engine {self._host.name} refused the request (status {response.status}). "
                "It may have removed this computer from its group."
            )
        return connection, response

    def document[T: BaseModel](self, path: str, answer: type[T]) -> T:
        connection, response = self._get(path)
        try:
            return answer.model_validate_json(response.read())
        except (OSError, http.client.HTTPException, TimeoutError, ValueError, ValidationError) as exc:
            raise GroupSyncError(f"The answer of the Engine {self._host.name} could not be read.") from exc
        finally:
            connection.close()

    def download(self, backup_id: str, target: Path, size: int) -> None:
        connection, response = self._get(f"{LIST_PATH}/{backup_id}")
        written = 0
        try:
            with target.open("wb") as handle:
                while chunk := response.read(_CHUNK):
                    written += len(chunk)
                    if written > size:
                        raise GroupSyncError("The download is larger than the backup the Engine listed.")
                    handle.write(chunk)
        except (OSError, http.client.HTTPException, TimeoutError) as exc:
            raise GroupSyncError(f"The download from the Engine {self._host.name} stopped early.") from exc
        finally:
            connection.close()


def _record_of(item: GroupBackupDocument) -> BackupRecord:
    return BackupRecord(
        id=item.id,
        created_at=item.created_at,
        kind=BackupKind(item.kind),
        engine_version=item.engine_version,
        revision=item.revision,
        size_bytes=item.size_bytes,
    )


def pull_backups(
    settings: ProjectSettings, state: GroupState, report: SyncReport, *, clock: Callable[[], datetime]
) -> None:
    """Copy the backups of the Engine joined that are worth keeping, check each and delete the ones no longer wanted.

    Raises:
        GroupSyncError: If the Engine joined does not answer or its answer cannot be read.
    """
    host = state.host
    assert host is not None  # a joined Engine keeps its host
    client = _HostClient(settings.config_dir, host)
    listed = client.document(LIST_PATH, GroupBackupListDocument)
    travelling = client.document(STATE_PATH, GroupStateDocument)
    fetched.save_state(settings, HOST_SOURCE, json.dumps(travelling.model_dump(mode="json"), ensure_ascii=False))
    report.source = listed.engine_name
    own = [item for item in listed.backups if item.source is None]
    held = {item.record.id: item for item in fetched.fetched_backups(settings, HOST_SOURCE)}
    offered = {item.id: item for item in own}
    known = {key: item.record.created_at for key, item in held.items()}
    known.update({key: item.created_at for key, item in offered.items()})
    wanted = wanted_keys(tuple(known.items()), settings.backup_pull_keep)
    fetched.drop_failures_except(settings, HOST_SOURCE, offered)
    complete = True
    for key in sorted(wanted - held.keys(), key=lambda item: known[item], reverse=True):
        item = offered[key]
        partial = fetched.partial_path(settings, HOST_SOURCE)
        try:
            client.download(item.id, partial, item.size_bytes)
        except GroupSyncError:
            logger.warning("The backup %s could not be copied.", key, exc_info=True)
            fetched.discard_partial(partial)
            report.failed.append(key)
            complete = False
            continue
        reason = fetched.keep_fetched(
            settings,
            HOST_SOURCE,
            partial,
            _record_of(item),
            sha256=item.sha256,
            source_name=listed.engine_name,
            now=clock(),
        )
        if reason is None:
            report.copied.append(key)
        else:
            logger.warning("The backup %s of %s failed its check (%s).", key, listed.engine_name, reason.value)
            report.failed.append(key)
            complete = False
    if complete:
        for key in held.keys() - wanted:
            fetched.delete_fetched(settings, HOST_SOURCE, key)


def sync_once(settings: ProjectSettings, *, clock: Callable[[], datetime] = utc_now) -> SyncReport:
    """Make the Engine host's backup, or copy the backups of the Engine joined, as this Engine's part says.

    Raises:
        GroupSyncError: If the Engine joined does not answer or its answer cannot be read.
        BackupFailedError: If the Engine host's backup could not be made.
    """
    report = SyncReport()
    state = read_group(settings.config_dir)
    if state is None:
        return report
    report.made = make_host_backup(settings, state)
    if state.membership == "joined" and settings.backup_pull_enabled:
        pull_backups(settings, state, report, clock=clock)
    return report


class GroupSync:
    """Runs :func:`sync_once` in the background of the engine service."""

    def __init__(
        self,
        settings: ProjectSettings,
        *,
        clock: Callable[[], datetime] = utc_now,
        start_delay_seconds: float = START_DELAY_SECONDS,
    ) -> None:
        """Keep what the job needs; nothing runs until :meth:`start`."""
        self._settings = settings
        self._clock = clock
        self._start_delay = start_delay_seconds
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the thread, unless the settings turn both jobs off."""
        if self._thread is not None:
            raise RuntimeError("The group's backups job already started.")
        if not (self._settings.host_backup_enabled or self._settings.backup_pull_enabled):
            return
        self._thread = threading.Thread(target=self._run, name="group-backups", daemon=True)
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
                sync_once(self._settings, clock=self._clock)
            except GroupSyncError as exc:
                logger.warning("%s", exc)
            except Exception:
                logger.warning("The pass over the group's backups stopped early.", exc_info=True)
            wait = self._settings.backup_pull_interval_minutes * 60


__all__ = [
    "HOST_SOURCE",
    "GroupSync",
    "GroupSyncError",
    "SyncReport",
    "build_group_backup_list",
    "build_group_state",
    "database_changed_since",
    "make_host_backup",
    "pull_backups",
    "sync_once",
    "wanted_keys",
]
