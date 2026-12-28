"""An upgrade keeps every saved run: its ID, its stored envelope and its readability stay as they were."""

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path
from uuid import UUID

from alembic import command

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import bundled_sample_path
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from tests.data.repositories.test_migrations import migration_config

_COLUMNS = "analysis_run_id, refresh_id, run_schema_version, envelope_json"


def _runs(path: Path) -> list[tuple[object, ...]]:
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(f"SELECT {_COLUMNS} FROM analysis_runs ORDER BY analysis_run_id").fetchall()  # noqa: S608


def test_every_run_of_the_shipped_sample_keeps_its_id_and_stays_readable_after_the_upgrade(tmp_path: Path) -> None:
    path = tmp_path / "sample.sqlite3"
    shutil.copyfile(bundled_sample_path(), path)
    before = _runs(path)
    assert before, "the shipped sample holds saved runs"

    command.upgrade(migration_config(path), "head")

    assert _runs(path) == before
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        repository = SQLiteAnalysisRunRepository(database)
        for run_id, _refresh_id, stored_version, _envelope in before:
            run = repository.get(UUID(str(run_id)))
            assert run is not None
            assert (run.analysis_run_id, run.run_schema_version) == (UUID(str(run_id)), stored_version)
    finally:
        database.close()
    with closing(sqlite3.connect(path)) as connection:
        identities = connection.execute("SELECT database_id FROM database_identity").fetchall()
    assert len(identities) == 1
    assert UUID(identities[0][0]).version == 4


def test_a_second_upgrade_and_a_downgrade_with_an_upgrade_keep_the_run_ids(tmp_path: Path) -> None:
    path = tmp_path / "sample.sqlite3"
    shutil.copyfile(bundled_sample_path(), path)
    before = _runs(path)
    config = migration_config(path)

    command.upgrade(config, "head")
    command.upgrade(config, "head")
    command.downgrade(config, "0014_users")
    command.upgrade(config, "head")

    assert _runs(path) == before
