"""The workspace operations: which workspace is active, switching between them, and the sample's availability.

The user's own workspace is the default. The sample workspace is a sample the engine ships inside its package and never
works on; opening it makes a fresh working copy of that sample and makes that active, and leaving discards the copy.
Nothing here reaches a data provider or the network. A switch is recorded in the user's database, so every interface
sees it at its next operation.
"""

from dataclasses import dataclass
from datetime import date
from typing import ClassVar

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_user_database
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import (
    SampleUnavailableError,
    WorkspaceKind,
    active_workspace,
    bundled_sample,
    discard_working_copy,
    make_working_copy,
    set_active_workspace,
)


class WorkspaceSwitchRefusedError(ValueError):
    """The workspace cannot change while a refresh is running."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WORKSPACE_SWITCH_REFUSED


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
    """The active workspace and the sample's status."""

    active: WorkspaceKind
    sample: SampleStatus


def sample_status() -> SampleStatus:
    """Return the shipped sample's status."""
    bundled = bundled_sample()
    return SampleStatus(
        available=bundled.available, definition_version=bundled.definition_version, built_on=bundled.built_on
    )


def workspace_status(context: ApplicationContext) -> WorkspaceStatus:
    """Return the active workspace and the sample's status."""
    return WorkspaceStatus(active=active_workspace(context.settings), sample=sample_status())


def use_sample(context: ApplicationContext) -> None:
    """Make a fresh working copy of the shipped sample and make the sample workspace active.

    Opening while the sample is already active starts again from the shipped sample.

    Raises:
        SampleUnavailableError: If the shipped sample is missing or damaged, or its copy cannot be made ready.
        DatabaseError: If the user's database is not ready.
    """
    with open_user_database(context) as database:
        try:
            make_working_copy(context.settings)
        except DatabaseError as exc:
            raise SampleUnavailableError("The shipped sample cannot be opened. Reinstall the engine.") from exc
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


__all__ = [
    "SampleStatus",
    "WorkspaceStatus",
    "WorkspaceSwitchRefusedError",
    "sample_status",
    "use_own_workspace",
    "use_sample",
    "workspace_status",
]
