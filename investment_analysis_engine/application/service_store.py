"""The service store: the engine's users, its database registry and its client registrations, in the settings folder.

The store is one JSON file, ``service-store.json``, written whole in one replace and readable only by the user, as the
service's other files are. A change holds the lock of ``service-store.lock`` while it reads, changes and writes the
file, so a command beside a running service cannot lose a change. The engine creates the store the first time it needs
one: with one user, the administrator, who has no name or email yet, and one registry entry, ``default``, which the
user owns and which is the database the settings name.

A client's token is never stored: the store keeps its SHA-256 hash. The store has no published schema, because clients
read users and clients through the API, never from the file.
"""

import hashlib
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import ClassVar, Final, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, ValidationError

from investment_analysis_engine.application.service import file_lock, write_private_file
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind

STORE_FILE_NAME: Final = "service-store.json"
"""The service store, in the settings folder."""

STORE_LOCK_FILE_NAME: Final = "service-store.lock"
"""The file whose lock a change of the service store holds, in the settings folder."""

DEFAULT_WORKSPACE_NAME: Final = "default"
"""The name of each user's first workspace, which a request without a workspace name uses."""

DEFAULT_DATABASE_NAME: Final = "default"
"""The name of the registry entry of the database the settings name; the only entry until several databases exist."""


class StoredUser(BaseModel):
    """One user of the engine. The name and the email are the SEC identity of each database the user owns."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: UUID
    name: str | None
    email: str | None
    administrator: bool
    created_at: datetime


class StoredDatabase(BaseModel):
    """One entry of the database registry. The entry ``default`` is the database the settings name."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    database_id: UUID
    name: str
    owner_user_id: UUID
    created_at: datetime


class StoredWorkspace(BaseModel):
    """One workspace of a user: the one thing a client names and a user sees; its database is the engine's own.

    A workspace of kind ``user`` has the database of the registry entry ``database_name``. A workspace of kind
    ``sample`` has a working copy of the sample the engine ships, which the workspace's ID names; it has no entry.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    workspace_id: UUID
    name: str
    kind: WorkspaceKind
    owner_user_id: UUID
    database_name: str | None
    created_at: datetime


class StoredClient(BaseModel):
    """One registered client: its name, its scopes, the origin of its pages and the hash of its token."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    client_id: UUID
    name: str
    scopes: tuple[Scope, ...]
    origin: str | None
    user_id: UUID
    token_hash: str
    created_at: datetime


class ServiceStore(BaseModel):
    """The whole store, as the file holds it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2] = 2
    users: tuple[StoredUser, ...]
    databases: tuple[StoredDatabase, ...]
    workspaces: tuple[StoredWorkspace, ...] = ()
    clients: tuple[StoredClient, ...] = ()

    def workspace(self, user_id: UUID, name: str) -> StoredWorkspace | None:
        """Return the workspace ``name`` of user ``user_id``, or ``None`` when the user has none of that name."""
        return next((entry for entry in self.workspaces if entry.owner_user_id == user_id and entry.name == name), None)

    def workspaces_of(self, user_id: UUID) -> tuple[StoredWorkspace, ...]:
        """Return the workspaces of user ``user_id``, the default first and the others by name."""
        own = (entry for entry in self.workspaces if entry.owner_user_id == user_id)
        return tuple(sorted(own, key=lambda entry: (entry.name != DEFAULT_WORKSPACE_NAME, entry.name)))

    def administrator(self) -> StoredUser:
        """Return the administrator: the first user, whom the engine creates with the store."""
        return next(user for user in self.users if user.administrator)

    def user(self, user_id: UUID) -> StoredUser | None:
        """Return the user ``user_id``, or ``None`` when the store has none."""
        return next((user for user in self.users if user.user_id == user_id), None)

    def database(self, name: str) -> StoredDatabase | None:
        """Return the registry entry named ``name``, or ``None`` when the registry has none."""
        return next((entry for entry in self.databases if entry.name == name), None)

    def default_database(self) -> StoredDatabase:
        """Return the registry entry of the database the settings name."""
        entry = self.database(DEFAULT_DATABASE_NAME)
        assert entry is not None  # the store is created with it and no operation removes it
        return entry

    def owner_of(self, entry: StoredDatabase) -> StoredUser:
        """Return the user who owns the registry entry ``entry``."""
        owner = self.user(entry.owner_user_id)
        assert owner is not None  # a store that names an unknown owner is refused when it is read
        return owner


class WorkspaceNotFoundError(LookupError):
    """A request named a workspace the user does not have."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WORKSPACE_NOT_FOUND


class WorkspaceNameConflictError(ValueError):
    """A user already has a workspace of the name a new one asks for."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WORKSPACE_NAME_CONFLICT


class ServiceStoreUnreadableError(ValueError):
    """The service store exists but is not a store this engine can read."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.CONFIGURATION_ERROR


_UNREADABLE_ADVICE: Final = (
    "Restore a copy of it, or move it out of the settings folder to start again with a new user and no clients."
)


def token_hash(token: str) -> str:
    """Return the hash the store keeps of a client token: SHA-256, in lower-case hexadecimal."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_store(now: datetime) -> ServiceStore:
    """Return a new store: one user, the administrator, with no name or email, who owns the ``default`` entry."""
    user = StoredUser(user_id=uuid4(), name=None, email=None, administrator=True, created_at=now)
    entry = StoredDatabase(database_id=uuid4(), name=DEFAULT_DATABASE_NAME, owner_user_id=user.user_id, created_at=now)
    return ServiceStore(users=(user,), databases=(entry,), workspaces=(default_workspace(entry),))


def default_workspace(entry: StoredDatabase) -> StoredWorkspace:
    """Return the workspace ``default`` of the user who owns the registry entry ``entry``.

    Its ID is the entry's database ID, so a version 1 store, which has no workspaces, reads the same ID each time.
    """
    return StoredWorkspace(
        workspace_id=entry.database_id,
        name=DEFAULT_WORKSPACE_NAME,
        kind=WorkspaceKind.USER,
        owner_user_id=entry.owner_user_id,
        database_name=entry.name,
        created_at=entry.created_at,
    )


def _with_default_workspace(store: ServiceStore) -> ServiceStore:
    """Return ``store`` with the workspace ``default`` of the user who owns the ``default`` entry, when it lacks one."""
    entry = store.default_database()
    if store.workspace(entry.owner_user_id, DEFAULT_WORKSPACE_NAME) is not None:
        return store
    return store.model_copy(update={"schema_version": 2, "workspaces": (default_workspace(entry), *store.workspaces)})


def _checked(store: ServiceStore, path: Path) -> ServiceStore:
    """Return ``store`` when it holds what every operation relies on; raise otherwise."""
    user_ids = {user.user_id for user in store.users}
    if (
        sum(user.administrator for user in store.users) != 1
        or len(user_ids) != len(store.users)
        or store.database(DEFAULT_DATABASE_NAME) is None
        or any(entry.owner_user_id not in user_ids for entry in store.databases)
        or any(entry.owner_user_id not in user_ids for entry in store.workspaces)
        or len({(entry.owner_user_id, entry.name) for entry in store.workspaces}) != len(store.workspaces)
        or any(
            entry.kind is WorkspaceKind.USER
            and (entry.database_name is None or store.database(entry.database_name) is None)
            for entry in store.workspaces
        )
        or any(client.user_id not in user_ids for client in store.clients)
    ):
        raise ServiceStoreUnreadableError(
            f"The service store {path.name} in the settings folder does not hold a valid set of users. "
            f"{_UNREADABLE_ADVICE}"
        )
    return store


def read_store(folder: Path) -> ServiceStore | None:
    """Return the store of ``folder``, or ``None`` when there is none; nothing is created.

    Raises:
        ServiceStoreUnreadableError: If the file exists but is not a store this engine can read.
    """
    path = folder / STORE_FILE_NAME
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    try:
        store = ServiceStore.model_validate(json.loads(text))
    except (ValueError, ValidationError) as exc:
        raise ServiceStoreUnreadableError(
            f"The service store {path.name} in the settings folder cannot be read. {_UNREADABLE_ADVICE}"
        ) from exc
    return _checked(_with_default_workspace(_checked(store, path)), path)


def _write(folder: Path, store: ServiceStore) -> None:
    write_private_file(folder / STORE_FILE_NAME, store.model_dump_json(indent=2) + "\n")


def change_store[T](
    folder: Path,
    change: Callable[[ServiceStore], tuple[ServiceStore, T]],
    *,
    clock: Callable[[], datetime] = utc_now,
) -> T:
    """Apply ``change`` to the store of ``folder`` under its lock, write the result and return ``change``'s answer.

    The store is created first when there is none. When ``change`` raises, nothing is written.

    Raises:
        ServiceStoreUnreadableError: If the file exists but is not a store this engine can read.
        TimeoutError: If another process holds the store's lock for too long.
    """
    with file_lock(folder / STORE_LOCK_FILE_NAME):
        current = read_store(folder)
        before = new_store(clock()) if current is None else current
        after, answer = change(before)
        if current is None or after != current:
            _write(folder, _checked(after, folder / STORE_FILE_NAME))
        return answer


def load_store(folder: Path, *, clock: Callable[[], datetime] = utc_now) -> ServiceStore:
    """Return the store of ``folder``, creating it the first time.

    Raises:
        ServiceStoreUnreadableError: If the file exists but is not a store this engine can read.
        TimeoutError: If another process holds the store's lock for too long.
    """
    existing = read_store(folder)
    if existing is not None:
        return existing
    return change_store(folder, lambda store: (store, store), clock=clock)


def take_over_store(folder: Path, host: ServiceStore) -> None:
    """Take the users, database registry and workspaces of an Engine host whose data this computer now serves.

    The apps registered on this computer stay registered, as clients of the host's administrator, and this computer's
    sample workspaces stay with it.

    Raises:
        ServiceStoreUnreadableError: If the file exists but is not a store this engine can read.
        TimeoutError: If another process holds the store's lock for too long.
    """
    owner = host.administrator().user_id

    def change(store: ServiceStore) -> tuple[ServiceStore, None]:
        hosted = tuple(item for item in host.workspaces if item.kind is WorkspaceKind.USER)
        names = {(item.owner_user_id, item.name) for item in hosted}
        samples = tuple(
            item.model_copy(update={"owner_user_id": owner})
            for item in store.workspaces
            if item.kind is WorkspaceKind.SAMPLE and (owner, item.name) not in names
        )
        clients = tuple(item.model_copy(update={"user_id": owner}) for item in store.clients)
        taken = ServiceStore(
            users=host.users, databases=host.databases, workspaces=(*hosted, *samples), clients=clients
        )
        return taken, None

    change_store(folder, change)


class StoreCache:
    """The store of one settings folder, read again only when the file changes.

    A service reads the store for each request; the cache compares the file's modification time and size first, so a
    change made by a command beside the service applies to the next request.
    """

    def __init__(self, folder: Path) -> None:
        """Keep the folder; nothing is read yet."""
        self._folder = folder
        self._stamp: tuple[int, int] | None = None
        self._store: ServiceStore | None = None

    def current(self) -> ServiceStore:
        """Return the store as the file holds it now, creating it the first time.

        Raises:
            ServiceStoreUnreadableError: If the file exists but is not a store this engine can read.
        """
        path = self._folder / STORE_FILE_NAME
        try:
            status = path.stat()
        except FileNotFoundError:
            status = None
        stamp = None if status is None else (status.st_mtime_ns, status.st_size)
        if self._store is not None and stamp is not None and stamp == self._stamp:
            return self._store
        store = load_store(self._folder)
        if stamp is None:
            created = path.stat()
            stamp = (created.st_mtime_ns, created.st_size)
        # The stamp was taken before the read, so a change written in between is read again at the next request.
        self._stamp = stamp
        self._store = store
        return store


__all__ = [
    "DEFAULT_DATABASE_NAME",
    "STORE_FILE_NAME",
    "STORE_LOCK_FILE_NAME",
    "ServiceStore",
    "ServiceStoreUnreadableError",
    "StoreCache",
    "StoredClient",
    "StoredDatabase",
    "StoredUser",
    "StoredWorkspace",
    "WorkspaceNameConflictError",
    "WorkspaceNotFoundError",
    "DEFAULT_WORKSPACE_NAME",
    "default_workspace",
    "change_store",
    "load_store",
    "new_store",
    "read_store",
    "take_over_store",
    "token_hash",
]
