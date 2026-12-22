"""The workspace operations: the user's workspaces, creating and deleting sample workspaces, and choosing one.

A workspace is the one thing a client names and a user sees. The user's first workspace, ``default``, has the user's own
database. A sample workspace holds a working copy of the sample the engine ships: creating one makes a fresh copy,
and deleting it discards the copy and every change made in it. A user may have several sample workspaces, and no
workspace is the sample. The engine remembers no "current workspace": each request or command names its workspace, and
a request or command that names none uses ``default``. Nothing here reaches a data provider or the network.
"""

import re
from dataclasses import dataclass, replace
from datetime import date
from typing import ClassVar, Final
from uuid import UUID, uuid4

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.service_store import (
    DEFAULT_WORKSPACE_NAME,
    ServiceStore,
    StoredWorkspace,
    WorkspaceNameConflictError,
    WorkspaceNotFoundError,
    change_store,
    load_store,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import (
    SampleUnavailableError,
    WorkspaceKind,
    bring_working_copy_current,
    bundled_sample,
    discard_all_working_copies,
    discard_working_copy,
    make_working_copy,
)

WORKSPACE_NAME_PATTERN: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
"""A workspace name: 1 to 64 letters, digits, dots, hyphens and underscores, starting with a letter or a digit."""

WORKSPACE_NAME_RULE: Final = (
    "A workspace name has 1 to 64 letters, digits, dots, hyphens or underscores, and starts with a letter or a digit."
)
"""The message of a name the pattern refuses."""


@dataclass(frozen=True)
class SampleStatus:
    """The sample this engine ships.

    Attributes:
        available: Whether the bundled sample is present and undamaged; false means the installation is incomplete.
        definition_version: The version of the sample definition it was prepared from; ``None`` when not available.
        built_on: The date it was prepared; ``None`` when not available.
    """

    available: bool
    definition_version: int | None
    built_on: date | None


@dataclass(frozen=True)
class WorkspaceStatus:
    """A user's workspaces and the sample's status."""

    workspaces: tuple[StoredWorkspace, ...]
    sample: SampleStatus


def sample_status() -> SampleStatus:
    """Return the shipped sample's status."""
    bundled = bundled_sample()
    return SampleStatus(
        available=bundled.available, definition_version=bundled.definition_version, built_on=bundled.built_on
    )


def check_workspace_name(name: str) -> str:
    """Return ``name`` when it is a valid workspace name.

    Raises:
        InvalidParameterError: If the name does not follow the rule.
    """
    if WORKSPACE_NAME_PATTERN.fullmatch(name) is None:
        raise InvalidParameterError(WORKSPACE_NAME_RULE, parameters=("name",))
    return name


def command_line_user_id(context: ApplicationContext) -> UUID:
    """Return the user the command line acts for: the administrator."""
    return load_store(context.settings.config_dir).administrator().user_id


def workspace_status(context: ApplicationContext, user_id: UUID) -> WorkspaceStatus:
    """Return the workspaces of ``user_id`` and the sample's status."""
    store = load_store(context.settings.config_dir)
    return WorkspaceStatus(workspaces=store.workspaces_of(user_id), sample=sample_status())


def resolve_workspace(
    context: ApplicationContext, user_id: UUID, name: str | None
) -> tuple[ApplicationContext, StoredWorkspace]:
    """Return the context that works in the workspace ``name`` of ``user_id``, and that workspace.

    ``None`` names ``default``. The context's database is the sample's working copy for a sample workspace, and the
    user's own database otherwise. A sample workspace's copy that an older engine made is brought to the current
    revision first.

    Raises:
        WorkspaceNotFoundError: If the user has no workspace of that name.
        SampleUnavailableError: If a sample workspace's copy from an older engine cannot be brought up to date.
    """
    wanted = DEFAULT_WORKSPACE_NAME if name is None else name
    entry = load_store(context.settings.config_dir).workspace(user_id, wanted)
    if entry is None:
        raise WorkspaceNotFoundError(f"You have no workspace named {wanted}.")
    sample = entry.workspace_id if entry.kind is WorkspaceKind.SAMPLE else None
    if sample is not None:
        bring_working_copy_current(context.settings, sample)
    return replace(context, sample_workspace=sample), entry


def create_workspace(context: ApplicationContext, user_id: UUID, name: str, kind: WorkspaceKind) -> StoredWorkspace:
    """Create a workspace for ``user_id``; a sample workspace starts from a fresh copy of the shipped sample.

    Raises:
        InvalidParameterError: If the name is invalid, or the kind is ``user``, which needs several user workspaces.
        WorkspaceNameConflictError: If the user has a workspace of that name.
        SampleUnavailableError: If the shipped sample is missing or damaged, or its copy cannot be made ready.
    """
    check_workspace_name(name)
    if kind is not WorkspaceKind.SAMPLE:
        raise InvalidParameterError("Only sample workspaces can be created in this version.", parameters=("kind",))
    if not bundled_sample().available:
        raise SampleUnavailableError("This engine installation lacks its sample. Reinstall the engine.")
    workspace_id = uuid4()
    try:
        make_working_copy(context.settings, workspace_id)
    except DatabaseError as exc:
        raise SampleUnavailableError("The shipped sample cannot be opened. Reinstall the engine.") from exc

    entry = StoredWorkspace(
        workspace_id=workspace_id,
        name=name,
        kind=WorkspaceKind.SAMPLE,
        owner_user_id=user_id,
        database_name=None,
        created_at=utc_now(),
    )

    def apply(store: ServiceStore) -> tuple[ServiceStore, StoredWorkspace]:
        if store.workspace(user_id, name) is not None:
            raise WorkspaceNameConflictError(f"You already have a workspace named {name}.")
        return store.model_copy(update={"workspaces": (*store.workspaces, entry)}), entry

    try:
        return change_store(context.settings.config_dir, apply)
    except BaseException:
        discard_working_copy(context.settings, workspace_id)
        raise


def delete_workspace(context: ApplicationContext, user_id: UUID, name: str) -> None:
    """Delete a sample workspace of ``user_id``, and discard its working copy and every change made in it.

    Raises:
        WorkspaceNotFoundError: If the user has no workspace of that name.
        InvalidParameterError: If the workspace is not a sample workspace.
    """

    def apply(store: ServiceStore) -> tuple[ServiceStore, StoredWorkspace]:
        entry = store.workspace(user_id, name)
        if entry is None:
            raise WorkspaceNotFoundError(f"You have no workspace named {name}.")
        if entry.kind is not WorkspaceKind.SAMPLE:
            raise InvalidParameterError("Only a sample workspace can be deleted.", parameters=("name",))
        kept = tuple(item for item in store.workspaces if item.workspace_id != entry.workspace_id)
        return store.model_copy(update={"workspaces": kept}), entry

    entry = change_store(context.settings.config_dir, apply)
    discard_working_copy(context.settings, entry.workspace_id)


def remove_sample_workspaces(context: ApplicationContext) -> None:
    """Delete every sample workspace of every user and discard every working copy, as an erase does."""

    def apply(store: ServiceStore) -> tuple[ServiceStore, None]:
        kept = tuple(item for item in store.workspaces if item.kind is not WorkspaceKind.SAMPLE)
        return store.model_copy(update={"workspaces": kept}), None

    change_store(context.settings.config_dir, apply)
    discard_all_working_copies(context.settings)


class WorkspaceSwitchRefusedError(ValueError):
    """The workspace cannot be deleted while a refresh is running."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WORKSPACE_SWITCH_REFUSED


__all__ = [
    "WORKSPACE_NAME_PATTERN",
    "SampleStatus",
    "WorkspaceStatus",
    "WorkspaceSwitchRefusedError",
    "check_workspace_name",
    "command_line_user_id",
    "create_workspace",
    "delete_workspace",
    "remove_sample_workspaces",
    "resolve_workspace",
    "sample_status",
    "workspace_status",
]
