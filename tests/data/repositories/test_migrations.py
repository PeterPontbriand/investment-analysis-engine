"""Deterministic Alembic bootstrap checks against disposable SQLite databases."""

import logging
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from alembic import command, context, op
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.schema import SchemaItem, Table

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import migrations, readiness
from investment_analysis_engine.data.repositories.readiness import ReadinessOutcome, ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from investment_analysis_engine.workspace.runs import RefreshQuery
from scripts.repository_root import REPOSITORY_ROOT
from tests._refresh_runs import CORE_ID, at, refresh_run


def migration_config(path: Path) -> Config:
    """Build a repository-rooted Alembic config for a disposable database."""
    config = Config(str(REPOSITORY_ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{path.as_posix()}".replace("%", "%%"))
    return config


def test_cli_schema_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "cli database.sqlite3"
    unused = tmp_path / "unused.sqlite3"
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite:///{unused.as_posix()}")
    for operation, revision in [("upgrade", "head"), ("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")]:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-x", f"database_url=sqlite:///{path.as_posix()}", operation, revision],
            cwd=REPOSITORY_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
        try:
            with database.read() as connection:
                tables = connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").scalars().all()
                expected = (
                    {"alembic_version"}
                    if operation == "downgrade"
                    else {
                        "alembic_version",
                        "schema_metadata",
                        "resolved_input_cache",
                        "market_data_cache_entries",
                        "market_price_observations",
                        "watchlists",
                        "watchlist_entries",
                        "analysis_runs",
                        "instrument_profiles",
                        "company_about",
                        "workspace_state",
                        "personal_use_data",
                        "database_identity",
                        "listing_links",
                        "exchange_rates",
                        "exchange_rate_spans",
                        "refresh_records",
                        "schedules",
                        "portfolio_analysis_runs",
                    }
                )
                assert set(tables) == expected
                versions = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalars().all()
                assert versions == ([] if operation == "downgrade" else ["0020_portfolio_analysis_runs"])
        finally:
            database.close()
    assert not unused.exists()


def test_workspace_revision_downgrade_retains_predecessor_data(tmp_path: Path) -> None:
    path = tmp_path / "workspace-downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "head")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO schema_metadata VALUES ('retained_test_value', 42)")
            connection.exec_driver_sql(
                "INSERT INTO watchlists VALUES ('watchlist-1','core','Core','2026-09-15T12:00:00.000000Z',NULL)"
            )
        command.downgrade(config, "0001_persistence")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert not tables.intersection({"watchlists", "watchlist_entries", "analysis_runs"})
            assert (
                connection.exec_driver_sql(
                    "SELECT metadata_value FROM schema_metadata WHERE metadata_key='retained_test_value'"
                ).scalar_one()
                == 42
            )
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0001_persistence"
            )
        command.upgrade(config, "head")
        with database.read() as connection:
            version = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            assert version == "0020_portfolio_analysis_runs"
    finally:
        database.close()


def test_workspace_upgrade_failure_rolls_back_to_predecessor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "workspace-failure.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0001_persistence")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO schema_metadata VALUES ('retained_test_value', 42)")
        real_create_table = op.create_table

        def fail_after_first_table(name: str, *columns: SchemaItem, **kwargs: Any) -> Table:
            table = real_create_table(name, *columns, **kwargs)
            if name == "watchlists":
                raise RuntimeError("deliberate workspace migration failure")
            return table

        monkeypatch.setattr(op, "create_table", fail_after_first_table)
        with pytest.raises(RuntimeError, match="deliberate workspace migration failure"):
            command.upgrade(config, "head")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "watchlists" not in tables
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0001_persistence"
            )
            assert (
                connection.exec_driver_sql(
                    "SELECT metadata_value FROM schema_metadata WHERE metadata_key='retained_test_value'"
                ).scalar_one()
                == 42
            )
    finally:
        database.close()


def test_environment_url_and_logging_are_preserved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "environment.sqlite3"
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite:///{path.as_posix()}")
    logger = logging.getLogger()
    handlers = list(logger.handlers)
    level = logger.level

    command.upgrade(Config(str(REPOSITORY_ROOT / "alembic.ini")), "head")

    assert path.exists()
    assert logger.handlers == handlers
    assert logger.level == level


def test_migration_connection_uses_b1_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IAN_DATABASE_BUSY_TIMEOUT_MS", "123")
    visited: list[bool] = []

    def inspect_connection() -> None:
        connection = context.get_context().connection
        assert connection is not None
        assert connection.in_transaction()
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one() == "wal"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 123
        visited.append(True)

    monkeypatch.setattr(context, "run_migrations", inspect_connection)
    command.upgrade(migration_config(tmp_path / "policy.sqlite3"), "head")
    assert visited == [True]


def test_failure_rolls_back_ddl_and_releases_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "failed.sqlite3"

    def fail_migration() -> None:
        connection = context.get_context().connection
        assert connection is not None
        connection.exec_driver_sql("CREATE TABLE should_rollback (id INTEGER)")
        raise RuntimeError("deliberate migration failure")

    monkeypatch.setattr(context, "run_migrations", fail_migration)
    with pytest.raises(RuntimeError, match="deliberate migration failure"):
        command.upgrade(migration_config(path), "head")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table'").all() == []
    finally:
        database.close()
    assert path.rename(tmp_path / "released.sqlite3").exists()


def test_programmatic_override_with_percent_and_independent_cwd(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "100% valid.sqlite3"
    unused = tmp_path / "unused.sqlite3"
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite:///{unused.as_posix()}")
    monkeypatch.chdir(tmp_path)

    command.upgrade(migration_config(path), "head")

    assert path.exists()
    assert not unused.exists()


def test_offline_mode_rejected_without_creating_database(tmp_path: Path) -> None:
    path = tmp_path / "offline.sqlite3"
    with pytest.raises(ValueError, match="Offline migrations"):
        command.upgrade(migration_config(path), "head", sql=True)
    assert not path.exists()


def test_borrowed_transaction_is_not_committed_or_closed(tmp_path: Path) -> None:
    path = tmp_path / "borrowed.sqlite3"
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))

    def migrate_and_abort() -> None:
        with database.transaction() as connection:
            migrations.upgrade_fresh_database(connection)
            assert not connection.closed
            assert connection.in_transaction()
            revision = connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one()
            assert revision == "0020_portfolio_analysis_runs"
            raise RuntimeError("outer rollback")

    try:
        with pytest.raises(RuntimeError, match="outer rollback"):
            migrate_and_abort()
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").all() == []
    finally:
        database.close()


def test_borrowed_connection_rejects_url_override_without_touching_it(tmp_path: Path) -> None:
    unused = tmp_path / "unused.sqlite3"
    config = migration_config(unused)
    database = SQLiteDatabase(ProjectSettings(database_url="sqlite:///:memory:"))
    try:
        with database.transaction() as connection:
            config.attributes["connection"] = connection
            with pytest.raises(ValueError, match="URL overrides"):
                command.upgrade(config, "head")
            assert not connection.closed
        assert not unused.exists()
    finally:
        database.close()


def test_invalid_borrowed_connection_rejected(tmp_path: Path) -> None:
    config = migration_config(tmp_path / "unused.sqlite3")
    config.attributes["connection"] = object()
    with pytest.raises(ValueError, match="active SQLAlchemy"):
        command.upgrade(config, "head")
    assert not (tmp_path / "unused.sqlite3").exists()


def test_fresh_upgrade_requires_active_transaction() -> None:
    engine = create_engine("sqlite://")
    try:
        with engine.connect() as connection, pytest.raises(ValueError, match="active transaction"):
            migrations.upgrade_fresh_database(connection)
    finally:
        engine.dispose()


@pytest.mark.parametrize("shape", ["missing", "empty", "two_heads", "ancestor"])
def test_resource_discovery_checks_actual_synthetic_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shape: str
) -> None:
    monkeypatch.setattr(migrations, "PACKAGE_ROOT", tmp_path)
    scripts = tmp_path / "data" / "repositories" / "migration_scripts"
    if shape != "missing":
        (scripts / "versions").mkdir(parents=True)
        (scripts / "env.py").write_text('"""Synthetic migration environment."""\n', encoding="utf-8")
    if shape in ("two_heads", "ancestor"):
        (scripts / "versions" / "a.py").write_text("revision = 'a'\ndown_revision = None\n", encoding="utf-8")
        parent = "'a'" if shape == "ancestor" else "None"
        (scripts / "versions" / "b.py").write_text(f"revision = 'b'\ndown_revision = {parent}\n", encoding="utf-8")
    if shape == "ancestor":
        resources = migrations.migration_resources()
        assert resources.head == "b"
        assert resources.ancestors == frozenset({"a"})
    else:
        with pytest.raises(ValueError, match="missing|exactly one head"):
            migrations.migration_resources()


_RUN_COLUMNS = (
    "(analysis_run_id, ticker, analysis_id, method_id, outcome, completed_at, run_schema_version, "
    "config_schema_version, method_version, result_schema_version, evidence_codec_version, projection_version, "
    "envelope_json)"
)


def _insert_run(connection: Any, run_id: str, outcome: str) -> None:
    connection.exec_driver_sql(
        f"INSERT INTO analysis_runs {_RUN_COLUMNS} VALUES "  # noqa: S608
        f"('{run_id}', 'KO', 'momentum', 'sma_crossover', '{outcome}', '2026-09-15T12:00:00.000000Z', "
        "1, 1, 1, 1, 1, 1, '{}')"
    )


def _tables_referencing(connection: Any, target: str) -> list[str]:
    """Return every table that declares a foreign key to ``target``."""
    tables = connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars().all()
    return [
        table
        for table in tables
        if any(row[2] == target for row in connection.exec_driver_sql(f"PRAGMA foreign_key_list('{table}')"))
    ]


def _insert_watchlist_with_entry(connection: Any) -> None:
    """Hold a parent and a foreign-key child, whose cascade a careless table rebuild could trigger."""
    connection.exec_driver_sql(
        "INSERT INTO watchlists VALUES ('watchlist-1','core','Core','2026-09-15T12:00:00.000000Z',NULL)"
    )
    connection.exec_driver_sql(
        "INSERT INTO watchlist_entries VALUES ('watchlist-1', 0, 'KO', 'sma_crossover', 1, '{}')"
    )


def _assert_watchlist_entry_intact(connection: Any) -> None:
    rows = connection.exec_driver_sql(
        "SELECT e.watchlist_id, e.ticker FROM watchlist_entries e JOIN watchlists w USING (watchlist_id)"
    ).all()
    assert [tuple(row) for row in rows] == [("watchlist-1", "KO")]


def test_outcome_revision_keeps_runs_and_rejects_cancelled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "outcome-revision.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0004_instrument_profiles")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            _insert_run(connection, "run-completed", "completed")
            _insert_run(connection, "run-failed", "failed")
            _insert_watchlist_with_entry(connection)
            assert _tables_referencing(connection, "analysis_runs") == []
        enforcement: list[int] = []
        real_drop_table = op.drop_table

        def record_enforcement(name: str, *args: Any, **kwargs: Any) -> None:
            if name == "analysis_runs":
                enforcement.append(op.get_bind().exec_driver_sql("PRAGMA foreign_keys").scalar_one())
            real_drop_table(name, *args, **kwargs)

        monkeypatch.setattr(op, "drop_table", record_enforcement)
        command.upgrade(config, "0005_remove_cancelled_outcome")
        assert enforcement == [1]
        with database.read() as connection:
            assert _tables_referencing(connection, "analysis_runs") == []
            _assert_watchlist_entry_intact(connection)
            rows = connection.exec_driver_sql("SELECT analysis_run_id, outcome FROM analysis_runs ORDER BY 1").all()
            assert [tuple(row) for row in rows] == [("run-completed", "completed"), ("run-failed", "failed")]
            indexes = set(
                connection.exec_driver_sql(
                    "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name='analysis_runs'"
                )
                .scalars()
                .all()
            )
            assert {
                "ix_analysis_runs_ticker",
                "ix_analysis_runs_method_id",
                "ix_analysis_runs_outcome",
                "ix_analysis_runs_completed",
                "ix_analysis_runs_refresh",
            } <= indexes
        with pytest.raises(IntegrityError), database.transaction() as connection:
            _insert_run(connection, "run-cancelled", "cancelled")
        command.downgrade(config, "0004_instrument_profiles")
        with database.transaction() as connection:
            _insert_run(connection, "run-cancelled", "cancelled")
        with database.read() as connection:
            assert _tables_referencing(connection, "analysis_runs") == []
            _assert_watchlist_entry_intact(connection)
            assert connection.exec_driver_sql("SELECT count(*) FROM analysis_runs").scalar_one() == 3
    finally:
        database.close()


def test_outcome_revision_refuses_to_drop_a_stored_cancelled_run(tmp_path: Path) -> None:
    path = tmp_path / "outcome-revision-held.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0004_instrument_profiles")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            _insert_run(connection, "run-cancelled", "cancelled")
        with pytest.raises(RuntimeError, match="'cancelled'"):
            command.upgrade(config, "0005_remove_cancelled_outcome")
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0004_instrument_profiles"
            )
            assert connection.exec_driver_sql("SELECT outcome FROM analysis_runs").scalar_one() == "cancelled"
    finally:
        database.close()


_WATCHLIST_ID = "0b0b0b0b-0b0b-4b0b-8b0b-0b0b0b0b0b0b"


def _insert_run_with_envelope(connection: Any, run_id: str, envelope: str) -> None:
    connection.exec_driver_sql(
        f"INSERT INTO analysis_runs {_RUN_COLUMNS} VALUES "  # noqa: S608
        f"('{run_id}', 'KO', 'momentum', 'sma_crossover', 'completed', '2026-09-15T12:00:00.000000Z', "
        f"1, 1, 1, 1, 1, 1, '{envelope}')"
    )


def test_watchlist_columns_revision_backfills_from_envelopes_and_downgrades(tmp_path: Path) -> None:
    path = tmp_path / "watchlist-columns.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0005_remove_cancelled_outcome")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            _insert_run_with_envelope(
                connection, "run-watchlist", f'{{"watchlist_id":"{_WATCHLIST_ID}","watchlist_name":"Core"}}'
            )
            _insert_run_with_envelope(connection, "run-entries", "{}")
            _insert_run_with_envelope(connection, "run-half", f'{{"watchlist_id":"{_WATCHLIST_ID}"}}')
            _insert_run_with_envelope(connection, "run-unreadable", '{"watchlist_id":7,"watchlist_name":null}')
        command.upgrade(config, "head")
        with database.read() as connection:
            rows = connection.exec_driver_sql(
                "SELECT analysis_run_id, watchlist_id, watchlist_name FROM analysis_runs ORDER BY 1"
            ).all()
            assert [tuple(row) for row in rows] == [
                ("run-entries", None, None),
                ("run-half", None, None),
                ("run-unreadable", None, None),
                ("run-watchlist", _WATCHLIST_ID, "Core"),
            ]
            indexes = set(
                connection.exec_driver_sql(
                    "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name='analysis_runs'"
                )
                .scalars()
                .all()
            )
            assert {"ix_analysis_runs_watchlist", "ix_analysis_runs_refresh", "ix_analysis_runs_completed"} <= indexes
        assert ensure_database_ready(database) is ReadinessOutcome.READY
        with pytest.raises(IntegrityError), database.transaction() as connection:
            connection.exec_driver_sql("UPDATE analysis_runs SET watchlist_name = NULL WHERE watchlist_id IS NOT NULL")
        command.downgrade(config, "0005_remove_cancelled_outcome")
        with database.read() as connection:
            columns = [row[1] for row in connection.exec_driver_sql("PRAGMA table_info('analysis_runs')")]
            assert "watchlist_id" not in columns
            assert "watchlist_name" not in columns
            assert connection.exec_driver_sql("SELECT count(*) FROM analysis_runs").scalar_one() == 4
            indexes = set(
                connection.exec_driver_sql(
                    "SELECT name FROM sqlite_schema WHERE type='index' AND tbl_name='analysis_runs'"
                )
                .scalars()
                .all()
            )
            assert "ix_analysis_runs_watchlist" not in indexes
    finally:
        database.close()


def test_sec_identity_revision_downgrade_drops_only_its_table(tmp_path: Path) -> None:
    path = tmp_path / "sec-identity-downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO workspace_state VALUES (1, 'user')")
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
        command.downgrade(config, "0008_workspace_state")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "sec_identity" not in tables
            assert connection.exec_driver_sql("SELECT active FROM workspace_state").scalar_one() == "user"
        command.upgrade(config, "0013_refresh_records")
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM sec_identity").scalar_one() == 0
    finally:
        database.close()


def test_listing_links_revision_downgrade_drops_only_its_table(tmp_path: Path) -> None:
    path = tmp_path / "listing-links-downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
        command.downgrade(config, "0009_sec_identity")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "listing_links" not in tables
            assert connection.exec_driver_sql("SELECT count(*) FROM sec_identity").scalar_one() == 1
        command.upgrade(config, "0013_refresh_records")
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM listing_links").scalar_one() == 0
    finally:
        database.close()


def test_exchange_rates_revision_downgrade_drops_only_its_table(tmp_path: Path) -> None:
    path = tmp_path / "exchange-rates-downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
        command.downgrade(config, "0010_listing_links")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "exchange_rates" not in tables
            assert "listing_links" in tables
            assert connection.exec_driver_sql("SELECT count(*) FROM sec_identity").scalar_one() == 1
        command.upgrade(config, "0013_refresh_records")
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM exchange_rates").scalar_one() == 0
    finally:
        database.close()


def test_telemetry_revision_drops_the_events_of_an_engine_0_2_0a7_database(tmp_path: Path) -> None:
    """A database at the 0.2.0a7 schema, holding run telemetry, loses the table and keeps everything else."""
    path = tmp_path / "engine-0.2.0a7.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0010_listing_links")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            for sequence, (event_type, mode, model_tag, prompt_tokens) in enumerate(
                (
                    ("run_start", "light", None, None),
                    ("prompt_sent", "full", "local-model", None),
                    ("llm_response", "full", "local-model", 12),
                    ("recovery_attempted", "full", "local-model", None),
                    ("tool_result", "light", None, None),
                ),
                start=1,
            ):
                connection.exec_driver_sql(
                    "INSERT INTO trajectory_events (event_id, run_id, session_id, sequence, timestamp, event_type, "
                    "component, schema_version, mode, span_id, model_tag, prompt_tokens) "
                    "VALUES (?, 'run-1', 'session-1', ?, '2026-12-01T12:00:00.000000Z', ?, 'test', 1, ?, ?, ?, ?)",
                    (f"event-{sequence}", sequence, event_type, mode, f"span-{sequence}", model_tag, prompt_tokens),
                )
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
            connection.exec_driver_sql(
                "INSERT INTO watchlists VALUES ('watchlist-1','core','Core','2026-09-15T12:00:00.000000Z',NULL)"
            )

        assert readiness.upgrade_database(database) == (ReadinessOutcome.UPGRADED, "0020_portfolio_analysis_runs")
        assert ensure_database_ready(database) is ReadinessOutcome.READY
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            indexes = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='index'").scalars())
            assert "trajectory_events" not in tables
            assert "ix_trajectory_events_1" not in indexes
            # The identity moves to the user before the upgrade; the database keeps no copy of it.
            assert "sec_identity" not in tables
            assert connection.exec_driver_sql("SELECT count(*) FROM personal_use_data").scalar_one() == 0
            assert connection.exec_driver_sql("SELECT display_name FROM watchlists").scalar_one() == "Core"
    finally:
        database.close()


def test_telemetry_revision_downgrade_creates_the_empty_table_again(tmp_path: Path) -> None:
    path = tmp_path / "telemetry-downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
        command.downgrade(config, "0011_exchange_rates")
        with database.read() as connection:
            indexes = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='index'").scalars())
            assert connection.exec_driver_sql("SELECT count(*) FROM trajectory_events").scalar_one() == 0
            assert "ix_trajectory_events_1" in indexes
            assert connection.exec_driver_sql("SELECT count(*) FROM sec_identity").scalar_one() == 1
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO trajectory_events (event_id, run_id, session_id, sequence, timestamp, event_type, "
                "component, schema_version, mode, span_id) VALUES ('event-1', 'run-1', 'session-1', 1, "
                "'2026-12-01T12:00:00.000000Z', 'prompt_sent', 'test', 1, 'full', 'span-1')"
            )
        command.upgrade(config, "0013_refresh_records")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "trajectory_events" not in tables
    finally:
        database.close()


def test_refresh_records_revision_keeps_stored_runs_and_adds_an_empty_table(tmp_path: Path) -> None:
    path = tmp_path / "refresh-records.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "head")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    refresh_id = UUID("dddddddd-0000-4000-8000-000000000001")
    try:
        runs = SQLiteAnalysisRunRepository(database)
        # The repository writes to tables of later revisions too, so the run is stored at head and kept by the
        # downgrade to the predecessor revision.
        runs.insert(refresh_run(refresh_id, 0, at(1), watchlist=(CORE_ID, "Core")))
        command.downgrade(config, "0012_remove_telemetry")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
        assert "refresh_records" not in tables

        command.upgrade(config, "0013_refresh_records")

        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM refresh_records").scalar_one() == 0
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0013_refresh_records"
            )
        listed = runs.list_refreshes(RefreshQuery()).summaries
        assert [(item.refresh_id, item.run_count, item.record) for item in listed] == [(refresh_id, 1, None)]

        command.downgrade(config, "0012_remove_telemetry")

        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            indexes = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='index'").scalars())
            assert connection.exec_driver_sql("SELECT count(*) FROM analysis_runs").scalar_one() == 1
        assert "refresh_records" not in tables
        assert "ix_refresh_records_watchlist" not in indexes
    finally:
        database.close()


def test_entry_ids_revision_gives_each_stored_entry_its_own_id_and_downgrades(tmp_path: Path) -> None:
    path = tmp_path / "entry-ids.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0016_schedules")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO watchlists (watchlist_id, normalized_name, display_name, created_at, updated_at) "
                f"VALUES ('{_WATCHLIST_ID}', 'core', 'Core', '2026-01-01T00:00:00.000000Z', NULL)"
            )
            for position, ticker in enumerate(("KO", "MSFT", "AAPL")):
                connection.exec_driver_sql(
                    "INSERT INTO watchlist_entries (watchlist_id, position, ticker, method_id, config_schema_version, "
                    f"selection_json) VALUES ('{_WATCHLIST_ID}', {position}, '{ticker}', 'graham_number', 1, '{{}}')"
                )
        command.upgrade(config, "head")
        with database.read() as connection:
            rows = connection.exec_driver_sql(
                "SELECT position, ticker, entry_id FROM watchlist_entries ORDER BY position"
            ).all()
        assert [(row[0], row[1]) for row in rows] == [(0, "KO"), (1, "MSFT"), (2, "AAPL")]
        assert len({UUID(row[2]) for row in rows}) == 3
        assert ensure_database_ready(database) is ReadinessOutcome.READY
        with pytest.raises(IntegrityError), database.transaction() as connection:
            connection.exec_driver_sql(f"UPDATE watchlist_entries SET entry_id = '{rows[0][2]}' WHERE position = 1")
        command.downgrade(config, "0016_schedules")
        with database.read() as connection:
            columns = [row[1] for row in connection.exec_driver_sql("PRAGMA table_info('watchlist_entries')")]
            tickers = connection.exec_driver_sql("SELECT ticker FROM watchlist_entries ORDER BY position").scalars()
            assert list(tickers) == ["KO", "MSFT", "AAPL"]
        assert "entry_id" not in columns
    finally:
        database.close()


def test_schedule_due_results_revision_keeps_each_schedule_and_downgrades(tmp_path: Path) -> None:
    path = tmp_path / "due-results.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0017_watchlist_entry_ids")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO watchlists (watchlist_id, normalized_name, display_name, created_at, updated_at) "
                f"VALUES ('{_WATCHLIST_ID}', 'core', 'Core', '2026-01-01T00:00:00.000000Z', NULL)"
            )
            connection.exec_driver_sql(
                "INSERT INTO schedules (watchlist_id, days, local_time, time_zone, last_handled_at, schema_version) "
                f"VALUES ('{_WATCHLIST_ID}', 'mon,wed', '09:30', 'America/Toronto', '2026-01-02T00:00:00.000000Z', 1)"
            )
        command.upgrade(config, "head")
        with database.read() as connection:
            row = connection.exec_driver_sql(
                "SELECT days, local_time, last_handled_at, last_due_at, last_due_result, last_refresh_id FROM schedules"
            ).one()
        assert tuple(row) == ("mon,wed", "09:30", "2026-01-02T00:00:00.000000Z", None, None, None)
        assert ensure_database_ready(database) is ReadinessOutcome.READY
        with pytest.raises(IntegrityError), database.transaction() as connection:
            connection.exec_driver_sql(
                "UPDATE schedules SET last_due_at = '2026-01-05T14:30:00.000000Z', last_due_result = 'skipped_late', "
                f"last_refresh_id = '{_WATCHLIST_ID}'"
            )
        command.downgrade(config, "0017_watchlist_entry_ids")
        with database.read() as connection:
            columns = [item[1] for item in connection.exec_driver_sql("PRAGMA table_info('schedules')")]
            days = connection.exec_driver_sql("SELECT days FROM schedules").scalar_one()
        assert days == "mon,wed"
        assert "last_due_result" not in columns
    finally:
        database.close()


def test_exchange_rate_spans_revision_keeps_stored_rates_of_an_engine_1_0_0rc1_database(tmp_path: Path) -> None:
    """A database written by 1.0.0rc1 keeps its rates, gets an empty span table, and downgrades without losing rates."""
    path = tmp_path / "engine-1.0.0rc1.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0018_schedule_due_results")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO exchange_rates (series, rate_date, value, fetched_at, schema_version) "
                "VALUES ('FXUSDCAD', '2026-12-04', 1.4213, '2026-12-06T12:00:00.000000Z', 1)"
            )
        command.upgrade(config, "head")
        assert ensure_database_ready(database) is ReadinessOutcome.READY
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM exchange_rate_spans").scalar_one() == 0
            assert connection.exec_driver_sql("SELECT count(*) FROM exchange_rates").scalar_one() == 1
        with pytest.raises(IntegrityError), database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO exchange_rate_spans (series, first_date, last_date, fetched_at, schema_version) "
                "VALUES ('FXUSDCAD', '2026-12-05', '2026-12-01', '2026-12-06T12:00:00.000000Z', 1)"
            )
        command.downgrade(config, "0018_schedule_due_results")
        with database.read() as connection:
            tables = set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())
            assert "exchange_rate_spans" not in tables
            assert connection.exec_driver_sql("SELECT count(*) FROM exchange_rates").scalar_one() == 1
    finally:
        database.close()
