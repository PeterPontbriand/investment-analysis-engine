"""The workspace operations: create and delete sample workspaces, with a stand-in bundle and no network."""

import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.application.service_store import WorkspaceNameConflictError, WorkspaceNotFoundError
from investment_analysis_engine.application.watchlists import create_watchlist, list_watchlists
from investment_analysis_engine.application.workspaces import (
    command_line_user_id,
    create_workspace,
    delete_workspace,
    resolve_workspace,
    sample_status,
    workspace_status,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.workspaces import (
    BUNDLE_DATABASE_NAME,
    OLDER_COPY_MESSAGE,
    SampleUnavailableError,
    WorkspaceKind,
    database_file,
    working_copies,
    working_copy_path,
)
from scripts.build_sample import write_bundle
from tests._migrated_database import alembic_config
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle

SAMPLE_WATCHLIST = "Shipped sample"


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    return ApplicationContext(settings=isolated_cli_settings)


@pytest.fixture
def shipped(bundled_sample_directory: Path, tmp_path: Path) -> Path:
    """Install a stand-in bundle holding one watchlist and return its folder."""
    write_test_bundle(bundled_sample_directory, tmp_path, SAMPLE_WATCHLIST)
    return bundled_sample_directory


def _tables(path: Path) -> dict[str, list[tuple[object, ...]]]:
    """Every table of a database but the workspace record, as sorted rows."""
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        names = [
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
            if row[0] != "workspace_state"
        ]
        return {name: sorted(connection.execute(f"SELECT * FROM {name}").fetchall(), key=repr) for name in names}
    finally:
        connection.close()


def _own_database(context: ApplicationContext) -> Path:
    path = database_file(context.settings)
    assert path is not None
    return path


def _in(context: ApplicationContext, name: str) -> ApplicationContext:
    """Return the context that works in the workspace ``name`` of the command line's user."""
    return resolve_workspace(context, command_line_user_id(context), name)[0]


@pytest.mark.usefixtures("shipped")
def test_a_new_users_only_workspace_is_default_and_the_shipped_sample_is_available(context: ApplicationContext) -> None:
    status = workspace_status(context, command_line_user_id(context))
    assert [(item.name, item.kind) for item in status.workspaces] == [("default", WorkspaceKind.USER)]
    assert (status.sample.available, status.sample.definition_version, status.sample.built_on) == (
        True,
        SAMPLE_DEFINITION_VERSION,
        TEST_BUILT_ON,
    )


def test_a_missing_bundle_is_reported_as_not_available(bundled_sample_directory: Path) -> None:
    assert bundled_sample_directory.is_dir()
    status = sample_status()
    assert (status.available, status.definition_version, status.built_on) == (False, None, None)


@pytest.mark.usefixtures("shipped")
def test_a_sample_workspace_works_on_a_copy_and_deleting_it_leaves_the_users_workspace_unchanged(
    context: ApplicationContext,
) -> None:
    user = command_line_user_id(context)
    create_watchlist(context, "Mine")
    before = _tables(_own_database(context))

    create_workspace(context, user, "try", WorkspaceKind.SAMPLE)
    sample = _in(context, "try")
    create_watchlist(sample, "Added in the sample")
    assert sorted(item.display_name for item in list_watchlists(sample, limit=100, offset=0).summaries) == sorted(
        [SAMPLE_WATCHLIST, "Added in the sample"]
    )
    assert [item.display_name for item in list_watchlists(context, limit=100, offset=0).summaries] == ["Mine"]

    delete_workspace(context, user, "try")
    assert [item.display_name for item in list_watchlists(context, limit=100, offset=0).summaries] == ["Mine"]
    assert _tables(_own_database(context)) == before
    assert working_copies(context.settings) == ()


@pytest.mark.usefixtures("shipped")
def test_several_sample_workspaces_start_from_the_same_sample_and_stay_apart(context: ApplicationContext) -> None:
    user = command_line_user_id(context)
    create_workspace(context, user, "first", WorkspaceKind.SAMPLE)
    create_workspace(context, user, "second", WorkspaceKind.SAMPLE)
    create_watchlist(_in(context, "first"), "Added in the first")

    assert sorted(
        item.display_name for item in list_watchlists(_in(context, "first"), limit=100, offset=0).summaries
    ) == sorted([SAMPLE_WATCHLIST, "Added in the first"])
    assert [item.display_name for item in list_watchlists(_in(context, "second"), limit=100, offset=0).summaries] == [
        SAMPLE_WATCHLIST
    ]
    assert len(working_copies(context.settings)) == 2
    assert [item.name for item in workspace_status(context, user).workspaces] == ["default", "first", "second"]


def test_the_shipped_sample_is_never_changed_by_working_in_a_sample_workspace(
    context: ApplicationContext, shipped: Path
) -> None:
    before = (shipped / BUNDLE_DATABASE_NAME).read_bytes()
    user = command_line_user_id(context)
    create_workspace(context, user, "try", WorkspaceKind.SAMPLE)
    create_watchlist(_in(context, "try"), "Added in the sample")
    delete_workspace(context, user, "try")
    assert (shipped / BUNDLE_DATABASE_NAME).read_bytes() == before


def test_creating_a_sample_workspace_with_no_bundle_is_refused_and_changes_nothing(
    context: ApplicationContext,
    bundled_sample_directory: Path,
) -> None:
    assert bundled_sample_directory.is_dir()
    create_watchlist(context, "Mine")
    before = _tables(_own_database(context))
    user = command_line_user_id(context)
    with pytest.raises(SampleUnavailableError, match="Reinstall the engine"):
        create_workspace(context, user, "try", WorkspaceKind.SAMPLE)
    assert [item.name for item in workspace_status(context, user).workspaces] == ["default"]
    assert _tables(_own_database(context)) == before
    assert working_copies(context.settings) == ()


@pytest.mark.usefixtures("shipped")
def test_a_name_is_checked_and_a_name_in_use_is_refused_without_leaving_a_copy(context: ApplicationContext) -> None:
    user = command_line_user_id(context)
    create_workspace(context, user, "try", WorkspaceKind.SAMPLE)
    with pytest.raises(WorkspaceNameConflictError):
        create_workspace(context, user, "try", WorkspaceKind.SAMPLE)
    with pytest.raises(WorkspaceNameConflictError):
        create_workspace(context, user, "default", WorkspaceKind.SAMPLE)
    for bad in ("", " x", "has space", "-x", "x" * 65, "a/b"):
        with pytest.raises(InvalidParameterError):
            create_workspace(context, user, bad, WorkspaceKind.SAMPLE)
    with pytest.raises(InvalidParameterError):
        create_workspace(context, user, "other", WorkspaceKind.USER)
    assert len(working_copies(context.settings)) == 1


@pytest.mark.usefixtures("shipped")
def test_the_default_workspace_cannot_be_deleted_and_an_unknown_one_is_not_found(context: ApplicationContext) -> None:
    user = command_line_user_id(context)
    with pytest.raises(InvalidParameterError):
        delete_workspace(context, user, "default")
    with pytest.raises(WorkspaceNotFoundError):
        delete_workspace(context, user, "nowhere")
    with pytest.raises(WorkspaceNotFoundError):
        resolve_workspace(context, user, "nowhere")
    assert resolve_workspace(context, user, None)[1].name == "default"


@pytest.mark.usefixtures("shipped")
def test_a_workspace_of_another_user_is_not_reachable(context: ApplicationContext) -> None:
    create_workspace(context, command_line_user_id(context), "try", WorkspaceKind.SAMPLE)
    with pytest.raises(WorkspaceNotFoundError):
        resolve_workspace(context, uuid4(), "try")


def test_an_older_schema_in_the_bundled_sample_is_upgraded_in_the_working_copy(
    context: ApplicationContext, shipped: Path
) -> None:
    command.downgrade(alembic_config(f"sqlite:///{(shipped / BUNDLE_DATABASE_NAME).as_posix()}"), "0007_company_about")
    # Describe the changed file again, so it still counts as the shipped one.
    write_bundle(
        shipped / BUNDLE_DATABASE_NAME,
        shipped,
        definition_version=SAMPLE_DEFINITION_VERSION,
        built_on=TEST_BUILT_ON,
        engine_version="0.2.0a4",
    )

    create_workspace(context, command_line_user_id(context), "try", WorkspaceKind.SAMPLE)  # the copy is upgraded
    assert [item.display_name for item in list_watchlists(_in(context, "try"), limit=100, offset=0).summaries] == [
        SAMPLE_WATCHLIST
    ]


def _copy_of(context: ApplicationContext, name: str) -> Path:
    entry = resolve_workspace(context, command_line_user_id(context), name)[1]
    path = working_copy_path(context.settings, entry.workspace_id)
    assert path is not None
    return path


def _revision(path: Path) -> str:
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        return str(connection.execute("SELECT version_num FROM alembic_version").fetchone()[0])
    finally:
        connection.close()


@pytest.mark.usefixtures("shipped")
def test_a_working_copy_that_an_older_engine_made_is_upgraded_when_the_workspace_is_opened(
    context: ApplicationContext,
) -> None:
    create_workspace(context, command_line_user_id(context), "try", WorkspaceKind.SAMPLE)
    copy = _copy_of(context, "try")
    current = _revision(copy)
    # An older engine made this copy: its schema stops at an earlier revision.
    command.downgrade(alembic_config(f"sqlite:///{copy.as_posix()}"), "0016_schedules")
    assert _revision(copy) == "0016_schedules"

    opened = _in(context, "try")

    assert _revision(copy) == current
    assert [item.display_name for item in list_watchlists(opened, limit=100, offset=0).summaries] == [SAMPLE_WATCHLIST]


@pytest.mark.usefixtures("shipped")
def test_a_working_copy_that_cannot_be_brought_up_to_date_says_to_create_the_workspace_again(
    context: ApplicationContext,
) -> None:
    create_workspace(context, command_line_user_id(context), "try", WorkspaceKind.SAMPLE)
    copy = _copy_of(context, "try")
    connection = sqlite3.connect(copy)
    try:
        connection.execute("UPDATE alembic_version SET version_num = 'not_a_revision'")
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(SampleUnavailableError, match="Delete the workspace and create it again"):
        _in(context, "try")
    assert OLDER_COPY_MESSAGE.endswith("Delete the workspace and create it again.")
