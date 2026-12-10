"""The personal-use mark: set by revision 0014 for data already stored, read without changing the database."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.personal_use_mark import (
    mark_personal_use_data,
    personal_use_data_stored,
    provider_ids_in,
)
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from tests._migrated_database import migrated_database_url
from tests.data.repositories.test_migrations import migration_config

_STAMP = "2026-09-15T12:00:00.000000Z"


def _settings(path: Path) -> ProjectSettings:
    return ProjectSettings(database_url=f"sqlite:///{path.as_posix()}")


def _tables(database: SQLiteDatabase) -> set[str]:
    with database.read() as connection:
        return set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())


def _marked_at(database: SQLiteDatabase) -> list[str]:
    with database.read() as connection:
        return list(connection.exec_driver_sql("SELECT marked_at FROM personal_use_data").scalars())


def test_provider_ids_are_found_under_provider_id_keys_at_any_depth() -> None:
    document = {
        "provider_id": "sec_edgar",
        "quote": {"quote_provider_id": "yfinance", "provider": "not a provider ID key"},
        "lineage": [{"input_provider_id": "bank_of_canada"}, {"provider_id": 3}, "yfinance"],
    }
    assert sorted(provider_ids_in(document)) == ["bank_of_canada", "sec_edgar", "yfinance"]
    assert list(provider_ids_in(["provider_id", 1, None])) == []


def test_the_mark_is_set_once_and_keeps_its_first_time(migrated_database: SQLiteDatabase) -> None:
    with migrated_database.transaction() as connection:
        mark_personal_use_data(connection, ["sec_edgar", "bank_of_canada", "user_override", "unknown"])
    assert _marked_at(migrated_database) == []

    with migrated_database.transaction() as connection:
        mark_personal_use_data(connection, ["sec_edgar", "yfinance"])
    first = _marked_at(migrated_database)
    assert len(first) == 1
    assert datetime.fromisoformat(first[0]).tzinfo == UTC

    with migrated_database.transaction() as connection:
        mark_personal_use_data(connection, iter(["yfinance"]))
    assert _marked_at(migrated_database) == first


def test_reading_the_mark_changes_nothing_and_a_missing_database_has_none(tmp_path: Path) -> None:
    missing = tmp_path / "missing.sqlite3"
    assert personal_use_data_stored(_settings(missing)) is False
    assert not missing.exists()
    assert personal_use_data_stored(ProjectSettings(database_url="sqlite:///:memory:")) is False

    older = tmp_path / "older.sqlite3"
    command.upgrade(migration_config(older), "0013_refresh_records")
    assert personal_use_data_stored(_settings(older)) is False

    current = ProjectSettings(database_url=migrated_database_url(tmp_path))
    database = SQLiteDatabase(current)
    try:
        assert personal_use_data_stored(current) is False
        with database.transaction() as connection:
            mark_personal_use_data(connection, ["yfinance"])
        assert personal_use_data_stored(current) is True
    finally:
        database.close()


@pytest.mark.parametrize(
    ("statement", "marked"),
    [
        (f"INSERT INTO company_about VALUES ('KO', '{_STAMP}', 'yfinance', 1, '{{}}')", True),
        (f"INSERT INTO company_about VALUES ('KO', '{_STAMP}', 'sec_edgar', 1, '{{}}')", False),
        (None, False),
    ],
    ids=["personal-use data", "open data", "no data"],
)
def test_the_revision_drops_the_identity_and_marks_a_database_that_holds_personal_use_data(
    tmp_path: Path, statement: str | None, marked: bool
) -> None:
    path = tmp_path / "upgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(_settings(path))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO sec_identity VALUES (1, 'Someone someone@example.com', 'now')")
            if statement is not None:
                connection.exec_driver_sql(statement)

        command.upgrade(config, "0014_users")

        tables = _tables(database)
        assert "sec_identity" not in tables
        assert "personal_use_data" in tables
        stamps = _marked_at(database)
        assert len(stamps) == (1 if marked else 0)
        if marked:
            assert stamps[0].endswith(".000000Z")
            assert datetime.fromisoformat(stamps[0]).tzinfo == UTC
    finally:
        database.close()


def test_the_revision_finds_a_personal_use_provider_inside_a_stored_document(tmp_path: Path) -> None:
    path = tmp_path / "upgrade-json.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0013_refresh_records")
    database = SQLiteDatabase(_settings(path))
    try:
        with database.transaction() as connection:
            # A text that holds the name only as a value of another key does not count.
            connection.exec_driver_sql(
                "INSERT INTO instrument_profiles (profile_id, ticker, identity_anchor, cached_at, refreshed_at, "
                "schema_version, evidence_json) VALUES ('11111111-1111-4111-8111-111111111111', 'KO', '0000021344', "
                f"'{_STAMP}', '{_STAMP}', 1, '{{\"note\": \"yfinance\"}}')"
            )
        command.upgrade(config, "0014_users")
        assert _marked_at(database) == []

        command.downgrade(config, "0013_refresh_records")
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO instrument_profiles (profile_id, ticker, identity_anchor, cached_at, refreshed_at, "
                "schema_version, evidence_json) VALUES ('22222222-2222-4222-8222-222222222222', 'PEP', '0000077476', "
                f"'{_STAMP}', '{_STAMP}', 1, '{{\"quote\": {{\"quote_provider_id\": \"yfinance\"}}}}')"
            )
        command.upgrade(config, "0014_users")
        assert len(_marked_at(database)) == 1
    finally:
        database.close()


def test_the_downgrade_drops_the_mark_and_creates_an_empty_identity_table(tmp_path: Path) -> None:
    path = tmp_path / "downgrade.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0014_users")
    database = SQLiteDatabase(_settings(path))
    try:
        with database.transaction() as connection:
            mark_personal_use_data(connection, ["yfinance"])
            connection.exec_driver_sql("INSERT INTO workspace_state VALUES (1, 'user')")
        command.downgrade(config, "0013_refresh_records")
        tables = _tables(database)
        assert "personal_use_data" not in tables
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM sec_identity").scalar_one() == 0
            assert connection.exec_driver_sql("SELECT active FROM workspace_state").scalar_one() == "user"
    finally:
        database.close()
