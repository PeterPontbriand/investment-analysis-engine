"""The sample workspace operations: open and leave the shipped sample, with a stand-in bundle and no network."""

import sqlite3
from pathlib import Path

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.application.watchlists import create_watchlist, list_watchlists
from investment_analysis_engine.application.workspaces import (
    sample_status,
    use_own_workspace,
    use_sample,
    workspace_status,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.workspaces import (
    BUNDLE_DATABASE_NAME,
    SampleUnavailableError,
    WorkspaceKind,
    active_workspace,
    sample_files,
)
from scripts.build_sample import write_bundle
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
    files = sample_files(context.settings)
    assert files is not None
    return files.directory / f"{files.stem}.sqlite3"


@pytest.mark.usefixtures("shipped")
def test_a_new_users_workspace_is_their_own_and_the_shipped_sample_is_available(context: ApplicationContext) -> None:
    status = workspace_status(context)
    assert status.active is WorkspaceKind.USER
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
def test_opening_the_sample_works_on_a_copy_and_leaving_leaves_the_users_workspace_unchanged(
    context: ApplicationContext,
) -> None:
    create_watchlist(context, "Mine")
    before = _tables(_own_database(context))

    use_sample(context)
    assert active_workspace(context.settings) is WorkspaceKind.SAMPLE
    create_watchlist(context, "Added in the sample")
    assert sorted(item.display_name for item in list_watchlists(context)) == sorted(
        [SAMPLE_WATCHLIST, "Added in the sample"]
    )

    use_own_workspace(context)
    assert active_workspace(context.settings) is WorkspaceKind.USER
    assert [item.display_name for item in list_watchlists(context)] == ["Mine"]
    assert _tables(_own_database(context)) == before


@pytest.mark.usefixtures("shipped")
def test_opening_twice_in_a_row_starts_from_the_same_sample_each_time(context: ApplicationContext) -> None:
    use_sample(context)
    create_watchlist(context, "Added in the sample")
    use_sample(context)  # already active: a reset
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST]
    use_own_workspace(context)
    use_sample(context)
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST]


def test_the_shipped_sample_is_never_changed_by_working_in_the_sample(
    context: ApplicationContext, shipped: Path
) -> None:
    before = (shipped / BUNDLE_DATABASE_NAME).read_bytes()
    use_sample(context)
    create_watchlist(context, "Added in the sample")
    use_own_workspace(context)
    assert (shipped / BUNDLE_DATABASE_NAME).read_bytes() == before


def test_opening_the_sample_with_no_bundle_is_refused_and_changes_nothing(
    context: ApplicationContext,
    bundled_sample_directory: Path,
) -> None:
    assert bundled_sample_directory.is_dir()
    create_watchlist(context, "Mine")
    before = _tables(_own_database(context))
    with pytest.raises(SampleUnavailableError, match="Reinstall the engine"):
        use_sample(context)
    assert active_workspace(context.settings) is WorkspaceKind.USER
    assert _tables(_own_database(context)) == before


def test_an_older_schema_in_the_bundled_sample_is_upgraded_in_the_working_copy(
    context: ApplicationContext, shipped: Path
) -> None:
    connection = sqlite3.connect(shipped / BUNDLE_DATABASE_NAME)
    try:
        connection.execute("DROP TABLE workspace_state")
        connection.execute("DROP TABLE sec_identity")
        connection.execute("DROP TABLE listing_links")
        connection.execute("DROP TABLE exchange_rates")
        connection.execute("UPDATE alembic_version SET version_num = '0007_company_about'")
        connection.commit()
    finally:
        connection.close()
    # Describe the changed file again, so it still counts as the shipped one.
    write_bundle(
        shipped / BUNDLE_DATABASE_NAME,
        shipped,
        definition_version=SAMPLE_DEFINITION_VERSION,
        built_on=TEST_BUILT_ON,
        engine_version="0.2.0a4",
    )

    use_sample(context)  # the copy is upgraded to the current schema, so every operation works on it
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST]
