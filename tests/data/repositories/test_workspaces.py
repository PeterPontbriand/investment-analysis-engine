"""The workspace storage: the active workspace record, the sample's files and the fresh working copy."""

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import (
    SampleNotBuiltError,
    WorkspaceKind,
    active_workspace,
    commit_build,
    discard_build,
    discard_working_copy,
    make_working_copy,
    pristine_sample,
    remove_pristine,
    sample_files,
    set_active_workspace,
    settings_for_build,
    workspace_database,
    workspace_settings,
)

_VERSION = 7


def _settings(tmp_path: Path) -> ProjectSettings:
    return ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'user.sqlite3').as_posix()}")


def _ready(settings: ProjectSettings) -> None:
    database = SQLiteDatabase(settings)
    try:
        ensure_database_ready(database)
    finally:
        database.close()


def _build_sample(settings: ProjectSettings, *watchlist: str) -> None:
    """Build a pristine sample holding the named watchlists, by the same steps a build takes."""
    build_settings, path = settings_for_build(settings)
    database = SQLiteDatabase(build_settings)
    try:
        ensure_database_ready(database)
        with database.transaction() as connection:
            for name in watchlist:
                connection.exec_driver_sql(
                    "INSERT INTO watchlists VALUES (?, ?, ?, '2026-09-15T12:00:00.000000Z', NULL)",
                    (f"id-{name}", name.casefold(), name),
                )
    finally:
        database.close()
    commit_build(settings, path, _VERSION)


def _watchlist_names(settings: ProjectSettings) -> list[str]:
    database = workspace_database(settings)
    try:
        ensure_database_ready(database)
        with database.read() as connection:
            return list(connection.exec_driver_sql("SELECT display_name FROM watchlists ORDER BY 1").scalars())
    finally:
        database.close()


def _rows(path: Path) -> list[tuple[str, ...]]:
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        return connection.execute("SELECT display_name FROM watchlists ORDER BY 1").fetchall()
    finally:
        connection.close()


def test_a_database_with_no_record_is_the_users_own_workspace(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    assert active_workspace(settings) is WorkspaceKind.USER  # no file yet
    _ready(settings)
    assert active_workspace(settings) is WorkspaceKind.USER  # a file with the table and no row
    assert workspace_settings(settings) is settings


def test_a_database_before_the_workspace_revision_is_the_users_own_workspace(tmp_path: Path) -> None:
    path = tmp_path / "user.sqlite3"
    sqlite3.connect(path).close()  # a file with no workspace_state table
    assert active_workspace(_settings(tmp_path)) is WorkspaceKind.USER


def test_the_active_workspace_is_recorded_in_the_users_database_and_read_each_time(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    database = SQLiteDatabase(settings)
    try:
        set_active_workspace(database, WorkspaceKind.SAMPLE)
        assert active_workspace(settings) is WorkspaceKind.SAMPLE
        set_active_workspace(database, WorkspaceKind.USER)
        assert active_workspace(settings) is WorkspaceKind.USER
    finally:
        database.close()


def test_the_sample_workspace_database_is_the_working_copy_and_never_the_pristine_sample(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(settings, "Sample one")
    files = sample_files(settings)
    assert files is not None
    make_working_copy(settings)
    database = SQLiteDatabase(settings)
    try:
        set_active_workspace(database, WorkspaceKind.SAMPLE)
    finally:
        database.close()

    assert workspace_database(settings).database_path == files.working
    assert workspace_settings(settings).database_url.endswith(files.working.name)
    assert _watchlist_names(settings) == ["Sample one"]


def test_changes_in_the_working_copy_never_reach_the_pristine_sample_and_each_copy_is_fresh(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(settings, "Sample one")
    files = sample_files(settings)
    assert files is not None
    pristine_before = files.pristine.read_bytes()

    make_working_copy(settings)
    working = SQLiteDatabase(settings.model_copy(update={"database_url": f"sqlite:///{files.working.as_posix()}"}))
    try:
        with working.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO watchlists VALUES ('x', 'mine', 'Mine', '2026-09-15T12:00:00.000000Z', NULL)"
            )
    finally:
        working.close()
    assert _rows(files.working) == [("Mine",), ("Sample one",)]
    assert files.pristine.read_bytes() == pristine_before

    make_working_copy(settings)  # opening again starts from the pristine sample
    assert _rows(files.working) == [("Sample one",)]
    assert files.pristine.read_bytes() == pristine_before


def test_the_pristine_sample_keeps_the_definition_version_it_was_built_from(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    assert pristine_sample(settings).exists is False
    _build_sample(settings, "Sample one")
    stored = pristine_sample(settings)
    assert (stored.exists, stored.definition_version) == (True, _VERSION)
    remove_pristine(settings)
    assert pristine_sample(settings).exists is False


def test_a_build_that_is_not_committed_leaves_no_pristine_sample_and_no_file(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    build_settings, path = settings_for_build(settings)
    database = SQLiteDatabase(build_settings)
    try:
        ensure_database_ready(database)
    finally:
        database.close()
    assert path.exists()
    discard_build(path)
    assert sorted(item.name for item in tmp_path.iterdir()) == []
    assert pristine_sample(settings).exists is False


def test_opening_with_no_pristine_sample_is_refused(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    with pytest.raises(SampleNotBuiltError, match="has not been built"):
        make_working_copy(settings)


def test_an_active_sample_whose_working_copy_is_missing_is_reported_without_a_path(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(settings, "Sample one")
    make_working_copy(settings)
    database = SQLiteDatabase(settings)
    try:
        set_active_workspace(database, WorkspaceKind.SAMPLE)
    finally:
        database.close()
    discard_working_copy(settings)

    with pytest.raises(SampleNotBuiltError) as caught:
        workspace_settings(settings)
    assert str(tmp_path) not in str(caught.value)
    set_active = SQLiteDatabase(settings)
    try:
        set_active_workspace(set_active, WorkspaceKind.USER)  # switching back never needs the copy
    finally:
        set_active.close()
    assert workspace_settings(settings) is settings


def test_a_private_memory_database_has_no_sample(tmp_path: Path) -> None:
    settings = ProjectSettings(database_url="sqlite:///:memory:")
    assert sample_files(settings) is None
    assert active_workspace(settings) is WorkspaceKind.USER
    assert pristine_sample(settings).exists is False
    with pytest.raises(ValueError, match="file-backed"):
        settings_for_build(settings)
    assert not list(tmp_path.iterdir())


def test_a_storage_problem_reading_the_record_is_raised_and_never_read_as_the_users_workspace(tmp_path: Path) -> None:
    (tmp_path / "user.sqlite3").write_bytes(b"this is not a database" * 100)
    with pytest.raises(DatabaseError):
        active_workspace(_settings(tmp_path))


def test_a_working_copy_that_cannot_be_removed_is_left_and_leaving_still_succeeds(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(settings, "Sample one")
    make_working_copy(settings)
    with patch.object(Path, "unlink", side_effect=PermissionError("in use")):
        discard_working_copy(settings)
    files = sample_files(settings)
    assert files is not None
    assert files.working.is_file()
    discard_working_copy(settings)
    assert not files.working.exists()
