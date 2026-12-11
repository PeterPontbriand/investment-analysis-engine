"""The workspace storage: the bundled sample and the working copy of each sample workspace."""

import sqlite3
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import (
    BUNDLE_DATABASE_NAME,
    BUNDLE_DESCRIPTION_NAME,
    MAX_BUNDLE_BYTES,
    SampleUnavailableError,
    bundled_sample,
    discard_all_working_copies,
    discard_working_copy,
    make_working_copy,
    working_copies,
    working_copy_path,
    workspace_database,
    workspace_settings,
)
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle

_VERSION = 3


def _settings(tmp_path: Path) -> ProjectSettings:
    return ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'user.sqlite3').as_posix()}")


def _ready(settings: ProjectSettings) -> None:
    database = SQLiteDatabase(settings)
    try:
        ensure_database_ready(database)
    finally:
        database.close()


def _build_sample(directory: Path, scratch: Path, *watchlist: str) -> None:
    """Install a bundled sample holding the named watchlists."""
    write_test_bundle(directory, scratch, *watchlist, definition_version=_VERSION)


def _watchlist_names(settings: ProjectSettings, workspace_id: UUID | None) -> list[str]:
    database = workspace_database(settings, workspace_id)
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


def test_no_sample_workspace_is_the_users_own_database(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    assert workspace_settings(settings, None) is settings
    _ready(settings)
    assert workspace_settings(settings, None) is settings


def test_a_sample_workspaces_database_is_its_working_copy_and_never_the_bundled_sample(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    workspace = uuid4()
    copy = working_copy_path(settings, workspace)
    assert copy is not None
    make_working_copy(settings, workspace)

    assert workspace_database(settings, workspace).database_path == copy
    assert workspace_settings(settings, workspace).database_url.endswith(copy.name)
    assert _watchlist_names(settings, workspace) == ["Sample one"]
    assert _watchlist_names(settings, None) == []


def test_a_working_copy_is_made_when_the_database_folder_does_not_exist_yet(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    folder = tmp_path / "fresh" / "data"
    settings = ProjectSettings(database_url=f"sqlite:///{(folder / 'user.sqlite3').as_posix()}")
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    workspace = uuid4()
    make_working_copy(settings, workspace)
    copy = working_copy_path(settings, workspace)
    assert copy is not None
    assert copy.is_file()


def test_each_sample_workspace_has_its_own_copy(tmp_path: Path, bundled_sample_directory: Path) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    first, second = uuid4(), uuid4()
    make_working_copy(settings, first)
    make_working_copy(settings, second)
    first_copy = working_copy_path(settings, first)
    second_copy = working_copy_path(settings, second)
    assert first_copy is not None
    assert second_copy is not None
    assert first_copy != second_copy
    assert working_copies(settings) == tuple(sorted((first_copy, second_copy)))

    discard_working_copy(settings, first)
    assert working_copies(settings) == (second_copy,)
    discard_all_working_copies(settings)
    assert working_copies(settings) == ()


def test_changes_in_a_working_copy_never_reach_the_bundled_sample_and_each_copy_is_fresh(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    workspace = uuid4()
    copy = working_copy_path(settings, workspace)
    assert copy is not None
    bundled_before = (bundled_sample_directory / BUNDLE_DATABASE_NAME).read_bytes()

    make_working_copy(settings, workspace)
    working = SQLiteDatabase(settings.model_copy(update={"database_url": f"sqlite:///{copy.as_posix()}"}))
    try:
        with working.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO watchlists VALUES ('x', 'mine', 'Mine', '2026-09-15T12:00:00.000000Z', NULL)"
            )
    finally:
        working.close()
    assert _rows(copy) == [("Mine",), ("Sample one",)]
    assert (bundled_sample_directory / BUNDLE_DATABASE_NAME).read_bytes() == bundled_before

    make_working_copy(settings, workspace)  # making it again starts from the bundled sample
    assert _rows(copy) == [("Sample one",)]
    assert (bundled_sample_directory / BUNDLE_DATABASE_NAME).read_bytes() == bundled_before
    assert sorted(item.name for item in tmp_path.iterdir() if "copy" in item.name) == []  # no staging file is left


def test_the_bundled_sample_reports_the_version_date_and_engine_it_was_prepared_with(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    assert bundled_sample().available is False
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    stored = bundled_sample()
    assert (stored.available, stored.definition_version, stored.built_on, stored.engine_version) == (
        True,
        _VERSION,
        TEST_BUILT_ON,
        "0.2.0a4",
    )


def test_a_bundled_sample_that_differs_from_its_checksum_or_is_too_large_is_not_available(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    database = bundled_sample_directory / BUNDLE_DATABASE_NAME
    original = database.read_bytes()

    database.write_bytes(original + b"x")
    assert bundled_sample().available is False

    database.write_bytes(original)
    assert bundled_sample().available is True

    database.write_bytes(b"\0" * (MAX_BUNDLE_BYTES + 1))
    assert bundled_sample().available is False


@pytest.mark.parametrize("description", ["not json", "{}", '{"definition_version": "3"}', "[]"])
def test_a_bundled_sample_with_an_unreadable_description_is_not_available(
    tmp_path: Path, bundled_sample_directory: Path, description: str
) -> None:
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    (bundled_sample_directory / BUNDLE_DESCRIPTION_NAME).write_text(description, encoding="utf-8")
    assert bundled_sample().available is False


def test_the_bundled_file_can_be_read_from_a_folder_nothing_can_be_written_to(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    bundled_sample_directory.chmod(0o555)
    try:
        make_working_copy(settings, uuid4())
    finally:
        bundled_sample_directory.chmod(0o755)
    assert sorted(item.name for item in bundled_sample_directory.iterdir()) == [
        BUNDLE_DESCRIPTION_NAME,
        BUNDLE_DATABASE_NAME,
    ]


def test_opening_with_no_bundled_sample_is_refused_and_says_to_reinstall(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    with pytest.raises(SampleUnavailableError, match="Reinstall the engine"):
        make_working_copy(settings, uuid4())
    assert bundled_sample_directory.is_dir()


def test_a_sample_workspace_whose_working_copy_is_missing_is_reported_without_a_path(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    workspace = uuid4()
    make_working_copy(settings, workspace)
    discard_working_copy(settings, workspace)

    with pytest.raises(SampleUnavailableError) as caught:
        workspace_settings(settings, workspace)
    assert str(tmp_path) not in str(caught.value)
    assert workspace_settings(settings, None) is settings


def test_a_private_memory_database_has_no_working_copy_to_make(tmp_path: Path, bundled_sample_directory: Path) -> None:
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    before = sorted(item.name for item in tmp_path.iterdir())
    settings = ProjectSettings(database_url="sqlite:///:memory:")
    assert working_copy_path(settings, uuid4()) is None
    assert working_copies(settings) == ()
    with pytest.raises(SampleUnavailableError):
        make_working_copy(settings, uuid4())
    assert sorted(item.name for item in tmp_path.iterdir()) == before


def test_a_working_copy_that_cannot_be_removed_is_left_and_discarding_still_succeeds(
    tmp_path: Path, bundled_sample_directory: Path
) -> None:
    settings = _settings(tmp_path)
    _ready(settings)
    _build_sample(bundled_sample_directory, tmp_path, "Sample one")
    workspace = uuid4()
    make_working_copy(settings, workspace)
    with patch.object(Path, "unlink", side_effect=PermissionError("in use")):
        discard_working_copy(settings, workspace)
    copy = working_copy_path(settings, workspace)
    assert copy is not None
    assert copy.is_file()
    discard_working_copy(settings, workspace)
    assert not copy.exists()
