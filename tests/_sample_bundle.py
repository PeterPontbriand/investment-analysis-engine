"""A small bundled sample for tests: a database holding named watchlists, installed where the engine looks for it.

The real bundled sample is prepared from live data and checked by ``tests/test_bundled_sample.py``; every other test
works against this stand-in, which is made the same way the maintainer script makes the real one.
"""

from datetime import date
from pathlib import Path
from uuid import NAMESPACE_URL, uuid4, uuid5

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.application.workspaces import (
    command_line_user_id,
    create_workspace,
    delete_workspace,
    resolve_workspace,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import workspaces as workspace_storage
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind
from scripts.build_sample import finish_database, write_bundle

TEST_BUILT_ON = date(2026, 1, 15)
"""The date the stand-in sample says it was prepared."""


def write_test_bundle(
    directory: Path,
    scratch: Path,
    *watchlists: str,
    definition_version: int = SAMPLE_DEFINITION_VERSION,
    built_on: date = TEST_BUILT_ON,
) -> None:
    """Write a bundle holding the named watchlists to ``directory``, building its database in ``scratch``."""
    built = scratch / f"bundle-build-{uuid4().hex}.sqlite3"
    settings = ProjectSettings(database_url=f"sqlite:///{built.as_posix()}")
    database = SQLiteDatabase(settings)
    try:
        ensure_database_ready(database)
        with database.transaction() as connection:
            for name in watchlists:
                connection.exec_driver_sql(
                    "INSERT INTO watchlists VALUES (?, ?, ?, '2026-09-15T12:00:00.000000Z', NULL)",
                    (str(uuid5(NAMESPACE_URL, name)), name.casefold(), name),
                )
    finally:
        database.close()
    finish_database(built, definition_version)
    write_bundle(built, directory, definition_version=definition_version, built_on=built_on, engine_version="0.2.0a4")


def open_sample_workspace(context: ApplicationContext, name: str = "sample") -> ApplicationContext:
    """Create the sample workspace ``name`` for the command line's user and return the context that works in it."""
    user_id = command_line_user_id(context)
    create_workspace(context, user_id, name, WorkspaceKind.SAMPLE)
    return resolve_workspace(context, user_id, name)[0]


def discard_sample_workspace(context: ApplicationContext, name: str = "sample") -> None:
    """Delete the sample workspace ``name`` of the command line's user."""
    delete_workspace(context, command_line_user_id(context), name)


@pytest.fixture
def bundled_sample_directory(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Point the engine at an empty bundle folder and return it; a test writes a bundle there when it needs one."""
    directory = tmp_path_factory.mktemp("bundle")
    monkeypatch.setattr(workspace_storage, "BUNDLE_DIRECTORY", directory)
    return directory
