"""Verify listing-link storage: the round trip, refresh, supersession, schema versions and constraints."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.data.listing_link import ListingLinkOutcome, ListingLinkRecord
from investment_analysis_engine.data.repositories.listing_links import SQLiteListingLinkRepository
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)
LATER = NOW + timedelta(days=2)


def _linked(resolved_at: datetime, *, cik: str = "0001725964", us_ticker: str = "NTR") -> ListingLinkRecord:
    return ListingLinkRecord("NTR.TO", ListingLinkOutcome.LINKED, resolved_at, cik, "BBG00JM9SM69", us_ticker)


@pytest.fixture
def repository(migrated_database: SQLiteDatabase) -> SQLiteListingLinkRepository:
    return SQLiteListingLinkRepository(migrated_database)


def _rows(database: SQLiteDatabase) -> list[tuple[str, str, str | None]]:
    with database.read() as connection:
        return [
            tuple(row)
            for row in connection.exec_driver_sql(
                "SELECT outcome, resolved_at, superseded_at FROM listing_links ORDER BY link_id"
            ).all()
        ]


def test_an_unknown_ticker_has_no_record(repository: SQLiteListingLinkRepository) -> None:
    assert repository.current("NTR.TO") is None


def test_a_linked_record_round_trips_and_the_ticker_is_normalised(repository: SQLiteListingLinkRepository) -> None:
    repository.put(_linked(NOW))
    assert repository.current(" ntr.to ") == _linked(NOW)


def test_a_record_with_no_link_round_trips(repository: SQLiteListingLinkRepository) -> None:
    record = ListingLinkRecord("CYX-H.V", ListingLinkOutcome.NO_US_LISTING, NOW, share_class_figi="BBG001S5YJ06")
    repository.put(record)
    assert repository.current("CYX-H.V") == record


def test_the_same_answer_only_moves_the_time(
    repository: SQLiteListingLinkRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put(_linked(NOW))
    repository.put(_linked(LATER))
    assert repository.current("NTR.TO") == _linked(LATER)
    assert len(_rows(migrated_database)) == 1


def test_a_different_answer_supersedes_the_row_and_keeps_it(
    repository: SQLiteListingLinkRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put(_linked(NOW))
    changed = _linked(LATER, cik="0000000042", us_ticker="NTRX")
    repository.put(changed)
    assert repository.current("NTR.TO") == changed
    rows = _rows(migrated_database)
    assert [row[0] for row in rows] == ["linked", "linked"]
    assert rows[0][2] is not None
    assert rows[1][2] is None


def test_a_stored_answer_that_there_is_no_link_is_superseded_by_a_link(
    repository: SQLiteListingLinkRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put(ListingLinkRecord("NTR.TO", ListingLinkOutcome.NOT_IN_SEC_LIST, NOW, us_ticker="NTR"))
    repository.put(_linked(LATER))
    assert repository.current("NTR.TO") == _linked(LATER)
    assert len(_rows(migrated_database)) == 2


def test_a_row_under_another_schema_version_counts_as_absent_and_is_superseded(
    repository: SQLiteListingLinkRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put(_linked(NOW))
    with migrated_database.transaction() as connection:
        connection.exec_driver_sql("UPDATE listing_links SET schema_version = 2")
    assert repository.current("NTR.TO") is None
    repository.put(_linked(LATER))
    assert repository.current("NTR.TO") == _linked(LATER)
    assert len(_rows(migrated_database)) == 2


def test_each_ticker_has_its_own_current_row(repository: SQLiteListingLinkRepository) -> None:
    other = ListingLinkRecord("TD.TO", ListingLinkOutcome.LINKED, NOW, "0000947263", "BBG001S60L15", "TD")
    repository.put(_linked(NOW))
    repository.put(other)
    assert repository.current("TD.TO") == other
    assert repository.current("NTR.TO") == _linked(NOW)


def test_a_blank_ticker_is_refused(repository: SQLiteListingLinkRepository) -> None:
    with pytest.raises(ValueError, match="ticker"):
        repository.put(ListingLinkRecord(" ", ListingLinkOutcome.NO_US_LISTING, NOW))


@pytest.mark.parametrize(
    "values",
    [
        "('ntr.to', 'linked', '0001725964', 'F', 'NTR', '2026-12-06T12:00:00.000000Z', NULL, 1)",
        "('NTR.TO', 'maybe', NULL, NULL, NULL, '2026-12-06T12:00:00.000000Z', NULL, 1)",
        "('NTR.TO', 'linked', NULL, 'F', 'NTR', '2026-12-06T12:00:00.000000Z', NULL, 1)",
        "('NTR.TO', 'no_us_listing', '0001725964', NULL, NULL, '2026-12-06T12:00:00.000000Z', NULL, 1)",
        "('NTR.TO', 'linked', '0001725964', NULL, 'NTR', '2026-12-06T12:00:00.000000Z', NULL, 1)",
        "('NTR.TO', 'no_us_listing', NULL, NULL, NULL, '2026-12-06', NULL, 1)",
        "('NTR.TO', 'no_us_listing', NULL, NULL, NULL, '2026-12-06T12:00:00.000000Z', 'yesterday', 1)",
        "('NTR.TO', 'no_us_listing', NULL, NULL, NULL, '2026-12-06T12:00:00.000000Z', NULL, 0)",
    ],
)
def test_the_table_refuses_a_row_that_breaks_its_shape(migrated_database: SQLiteDatabase, values: str) -> None:
    with pytest.raises(IntegrityError), migrated_database.transaction() as connection:
        connection.exec_driver_sql(
            "INSERT INTO listing_links (ticker, outcome, cik, share_class_figi, us_ticker, resolved_at, "
            f"superseded_at, schema_version) VALUES {values}"
        )
