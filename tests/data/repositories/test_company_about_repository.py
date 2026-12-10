"""Verify company-details storage: the round trip, whole replacement, schema versions and migration 0007."""

from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.company_about import (
    COMPANY_ABOUT_SCHEMA_VERSION,
    ChiefExecutive,
    CompanyAbout,
)
from investment_analysis_engine.data.repositories.company_about import CompanyAboutRecord, SQLiteCompanyAboutRepository
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from tests.data.repositories.test_migrations import migration_config

NOW = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 29, 13, 0, 0, tzinfo=UTC)
FULL = CompanyAbout(
    description="Makes drinks.\n\nSells them.",
    website="https://www.example.com",
    country="United States",
    employees=79100,
    chief_executive=ChiefExecutive("J. Quincey", "Chairman & CEO"),
    industry="Beverages - Non-Alcoholic",
)
PARTIAL = CompanyAbout(None, None, "Canada", None, ChiefExecutive("N. Name", None), None)


@pytest.fixture
def repository(migrated_database: SQLiteDatabase) -> SQLiteCompanyAboutRepository:
    return SQLiteCompanyAboutRepository(migrated_database)


def test_get_returns_none_for_an_unknown_ticker(repository: SQLiteCompanyAboutRepository) -> None:
    assert repository.get("KO") is None


def test_round_trip_normalises_the_ticker(repository: SQLiteCompanyAboutRepository) -> None:
    stored = repository.put(" ko ", provider_id="yfinance", about=FULL, refreshed_at=NOW)
    expected = CompanyAboutRecord("KO", NOW, "yfinance", FULL)
    assert stored == expected
    assert repository.get("ko") == expected
    assert repository.get("KO") == expected


def test_round_trip_of_partial_details_and_a_non_utc_instant(repository: SQLiteCompanyAboutRepository) -> None:
    moment = datetime(2026, 11, 29, 7, 0, tzinfo=timezone(timedelta(hours=-5)))
    repository.put("NTR.TO", provider_id="yfinance", about=PARTIAL, refreshed_at=moment)
    record = repository.get("NTR.TO")
    assert record is not None
    assert record.about == PARTIAL
    assert record.refreshed_at == NOW


def test_put_replaces_the_row_whole(repository: SQLiteCompanyAboutRepository) -> None:
    repository.put("KO", provider_id="yfinance", about=FULL, refreshed_at=NOW)
    repository.put("KO", provider_id="other", about=PARTIAL, refreshed_at=LATER)
    assert repository.get("KO") == CompanyAboutRecord("KO", LATER, "other", PARTIAL)


def test_other_tickers_are_untouched(repository: SQLiteCompanyAboutRepository) -> None:
    repository.put("KO", provider_id="yfinance", about=FULL, refreshed_at=NOW)
    repository.put("MSFT", provider_id="yfinance", about=PARTIAL, refreshed_at=LATER)
    assert repository.get("KO") == CompanyAboutRecord("KO", NOW, "yfinance", FULL)


def test_a_row_under_another_schema_version_counts_as_absent_and_is_replaced(
    repository: SQLiteCompanyAboutRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put("KO", provider_id="yfinance", about=FULL, refreshed_at=NOW)
    with migrated_database.transaction() as connection:
        connection.exec_driver_sql(
            "UPDATE company_about SET schema_version = ? WHERE ticker = 'KO'", (COMPANY_ABOUT_SCHEMA_VERSION + 1,)
        )
    assert repository.get("KO") is None
    repository.put("KO", provider_id="yfinance", about=PARTIAL, refreshed_at=LATER)
    assert repository.get("KO") == CompanyAboutRecord("KO", LATER, "yfinance", PARTIAL)


@pytest.mark.parametrize(("ticker", "provider"), [("  ", "yfinance"), ("KO", "  ")])
def test_put_refuses_blank_values(repository: SQLiteCompanyAboutRepository, ticker: str, provider: str) -> None:
    with pytest.raises(ValueError, match="must not be empty|empty|blank"):
        repository.put(ticker, provider_id=provider, about=FULL, refreshed_at=NOW)


def test_put_refuses_a_naive_instant(repository: SQLiteCompanyAboutRepository) -> None:
    with pytest.raises(ValueError, match="timezone"):
        repository.put("KO", provider_id="yfinance", about=FULL, refreshed_at=NOW.replace(tzinfo=None))
    assert repository.get("KO") is None


def test_the_table_refuses_malformed_rows(migrated_database: SQLiteDatabase) -> None:
    good = ("KO", "2026-11-29T12:00:00.000000Z", "yfinance", 1, "{}")
    bad_rows = [
        ("ko",) + good[1:],
        (" ",) + good[1:],
        (good[0], "2026-11-29", good[2], 1, "{}"),
        (good[0], good[1], " ", 1, "{}"),
        (good[0], good[1], good[2], 0, "{}"),
        (good[0], good[1], good[2], 1, "not json"),
        (good[0], good[1], good[2], 1, "[]"),
    ]
    for row in bad_rows:
        with pytest.raises(IntegrityError), migrated_database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO company_about VALUES (?, ?, ?, ?, ?)", row)
    with migrated_database.transaction() as connection:
        connection.exec_driver_sql("INSERT INTO company_about VALUES (?, ?, ?, ?, ?)", good)
        with pytest.raises(IntegrityError):
            connection.exec_driver_sql("INSERT INTO company_about VALUES (?, ?, ?, ?, ?)", good)


def _tables(database: SQLiteDatabase) -> set[str]:
    with database.read() as connection:
        return set(connection.exec_driver_sql("SELECT name FROM sqlite_schema WHERE type='table'").scalars())


def test_migration_up_and_down_from_0006_keeps_earlier_data(tmp_path: Path) -> None:
    path = tmp_path / "from-0006.sqlite3"
    config = migration_config(path)
    command.upgrade(config, "0006_run_watchlist_columns")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{path.as_posix()}"))
    try:
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO schema_metadata VALUES ('retained_test_value', 42)")
        assert "company_about" not in _tables(database)

        command.upgrade(config, "0007_company_about")
        assert "company_about" in _tables(database)
        # A row as revision 0007 stores it; the repository itself writes to tables of later revisions too.
        with database.transaction() as connection:
            connection.exec_driver_sql(
                "INSERT INTO company_about VALUES ('KO', '2026-09-15T12:00:00.000000Z', 'yfinance', 1, '{}')"
            )
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0007_company_about"
            )

        command.downgrade(config, "0006_run_watchlist_columns")
        assert "company_about" not in _tables(database)
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT version_num FROM alembic_version").scalar_one() == (
                "0006_run_watchlist_columns"
            )
            assert (
                connection.exec_driver_sql(
                    "SELECT metadata_value FROM schema_metadata WHERE metadata_key='retained_test_value'"
                ).scalar_one()
                == 42
            )
    finally:
        database.close()


def test_a_fresh_database_is_created_with_the_table(tmp_path: Path) -> None:
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'fresh.sqlite3').as_posix()}"))
    try:
        ensure_database_ready(database)
        assert "company_about" in _tables(database)
        repository = SQLiteCompanyAboutRepository(database)
        repository.put("PEP", provider_id="sec_edgar", about=FULL, refreshed_at=NOW)
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM personal_use_data").scalar_one() == 0
        repository.put("KO", provider_id="yfinance", about=FULL, refreshed_at=NOW)
        assert repository.get("KO") is not None
        with database.read() as connection:
            assert connection.exec_driver_sql("SELECT count(*) FROM personal_use_data").scalar_one() == 1
    finally:
        database.close()
