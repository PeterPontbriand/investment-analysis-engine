"""The workspace operations: which workspace is active, switching between them, and the sample's state.

The user's own workspace is the default. The sample workspace is built once from the sample definition into a pristine
sample the engine never works on; opening it makes a fresh working copy and makes that active, and leaving discards the
copy. A switch is recorded in the user's database, so every interface sees it at its next operation.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_user_database
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import (
    SampleNotBuiltError,
    WorkspaceKind,
    active_workspace,
    discard_working_copy,
    make_working_copy,
    pristine_sample,
    remove_pristine,
    set_active_workspace,
)


class SampleActiveError(ValueError):
    """The sample cannot be removed while it is the active workspace."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SAMPLE_ACTIVE


class SampleBuildRunningError(ValueError):
    """A sample build is running; only one runs at a time and nothing else may change the sample meanwhile."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SAMPLE_BUILD_RUNNING


class WorkspaceSwitchRefusedError(ValueError):
    """The workspace cannot change while a refresh or a sample build is running."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WORKSPACE_SWITCH_REFUSED


class SampleState(StrEnum):
    """Where the pristine sample is; a client treats a value it does not know as not ready."""

    ABSENT = "absent"
    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"
    OUTDATED = "outdated"


@dataclass(frozen=True)
class SampleStatus:
    """The pristine sample's state and the version of the definition it was built from.

    Attributes:
        state: Where the sample is.
        definition_version: The version of the definition the pristine sample was built from; ``None`` when there is
            none.
        current_definition_version: The version of the definition this engine builds from.
    """

    state: SampleState
    definition_version: int | None
    current_definition_version: int


@dataclass(frozen=True)
class WorkspaceStatus:
    """The active workspace and the sample's status."""

    active: WorkspaceKind
    sample: SampleStatus


def sample_status(context: ApplicationContext, *, building: bool = False, failed: bool = False) -> SampleStatus:
    """Return the sample's status.

    Args:
        context: What the operation needs from its caller.
        building: Whether a build is running in this process.
        failed: Whether the last build in this process failed and no later build or removal has replaced it. It
            decides the state only when no sample is stored: a failed rebuild leaves the earlier sample as it was.
    """
    stored = pristine_sample(context.settings)
    if building:
        state = SampleState.BUILDING
    elif stored.exists:
        state = SampleState.READY if stored.definition_version == SAMPLE_DEFINITION_VERSION else SampleState.OUTDATED
    elif failed:
        state = SampleState.FAILED
    else:
        state = SampleState.ABSENT
    return SampleStatus(
        state=state, definition_version=stored.definition_version, current_definition_version=SAMPLE_DEFINITION_VERSION
    )


def workspace_status(context: ApplicationContext, *, building: bool = False, failed: bool = False) -> WorkspaceStatus:
    """Return the active workspace and the sample's status."""
    return WorkspaceStatus(
        active=active_workspace(context.settings), sample=sample_status(context, building=building, failed=failed)
    )


def use_sample(context: ApplicationContext) -> None:
    """Make a fresh working copy of the pristine sample and make the sample workspace active.

    Opening while the sample is already active starts again from the pristine sample.

    Raises:
        SampleNotBuiltError: If there is no pristine sample, or the built sample cannot be made ready.
        DatabaseError: If the user's database is not ready.
    """
    with open_user_database(context) as database:
        try:
            make_working_copy(context.settings)
        except DatabaseError as exc:
            raise SampleNotBuiltError("The built sample cannot be opened. Build it again.") from exc
        set_active_workspace(database, WorkspaceKind.SAMPLE)


def use_own_workspace(context: ApplicationContext) -> None:
    """Make the user's own workspace active and discard the sample's working copy and every change made in it.

    Raises:
        DatabaseError: If the user's database is not ready.
    """
    if active_workspace(context.settings) is WorkspaceKind.USER:
        discard_working_copy(context.settings)
        return
    with open_user_database(context) as database:
        set_active_workspace(database, WorkspaceKind.USER)
    discard_working_copy(context.settings)


def remove_sample(context: ApplicationContext) -> None:
    """Remove the pristine sample.

    Raises:
        SampleActiveError: If the sample workspace is active.
    """
    if active_workspace(context.settings) is WorkspaceKind.SAMPLE:
        raise SampleActiveError("The sample workspace is active. Switch back to your own workspace first.")
    remove_pristine(context.settings)


__all__ = [
    "SampleActiveError",
    "SampleBuildRunningError",
    "SampleState",
    "SampleStatus",
    "WorkspaceStatus",
    "WorkspaceSwitchRefusedError",
    "remove_sample",
    "sample_status",
    "use_own_workspace",
    "use_sample",
    "workspace_status",
]
