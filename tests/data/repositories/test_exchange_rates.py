"""Verify exchange-rate storage: the round trip, the newest rate before a day, no overwrite and the constraints."""

from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.data.exchange_rate import USD_CAD_SERIES, ExchangeRate, RateSpan
from investment_analysis_engine.data.repositories.exchange_rates import SQLiteExchangeRateRepository
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase

NOW = datetime(2026, 12, 6, 12, 0, 0, tzinfo=UTC)


def _rate(day: date, value: float, fetched_at: datetime = NOW) -> ExchangeRate:
    return ExchangeRate(USD_CAD_SERIES, day, value, fetched_at)


@pytest.fixture
def repository(migrated_database: SQLiteDatabase) -> SQLiteExchangeRateRepository:
    return SQLiteExchangeRateRepository(migrated_database)


def test_no_rate_is_stored_at_first(repository: SQLiteExchangeRateRepository) -> None:
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 6)) is None


def test_a_rate_round_trips(repository: SQLiteExchangeRateRepository) -> None:
    repository.put_many([_rate(date(2026, 12, 4), 1.4213)])
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 5)) == _rate(date(2026, 12, 4), 1.4213)


def test_the_newest_rate_strictly_before_a_day_is_found(repository: SQLiteExchangeRateRepository) -> None:
    repository.put_many(
        [_rate(date(2026, 12, 2), 1.4235), _rate(date(2026, 12, 3), 1.4266), _rate(date(2026, 12, 4), 1.4213)]
    )
    found = repository.latest_before(USD_CAD_SERIES, date(2026, 12, 4))
    assert found is not None
    assert found.rate_date == date(2026, 12, 3)
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 2)) is None
    assert repository.latest_before("FXEURCAD", date(2026, 12, 6)) is None


def test_a_stored_rate_is_never_overwritten(repository: SQLiteExchangeRateRepository) -> None:
    repository.put_many([_rate(date(2026, 12, 4), 1.4213)])
    repository.put_many([_rate(date(2026, 12, 4), 9.9, NOW + timedelta(days=1))])
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 5)) == _rate(date(2026, 12, 4), 1.4213)


def test_an_empty_batch_stores_nothing(repository: SQLiteExchangeRateRepository) -> None:
    repository.put_many([])
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 6)) is None


def test_a_row_under_another_schema_version_counts_as_absent(
    repository: SQLiteExchangeRateRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.put_many([_rate(date(2026, 12, 4), 1.4213)])
    with migrated_database.transaction() as connection:
        connection.exec_driver_sql("UPDATE exchange_rates SET schema_version = 2")
    assert repository.latest_before(USD_CAD_SERIES, date(2026, 12, 5)) is None


def test_the_database_refuses_a_rate_that_is_not_positive(migrated_database: SQLiteDatabase) -> None:
    with pytest.raises(IntegrityError), migrated_database.transaction() as connection:
        connection.exec_driver_sql(
            "INSERT INTO exchange_rates (series, rate_date, value, fetched_at, schema_version) "
            "VALUES ('FXUSDCAD', '2026-12-04', 0.0, '2026-12-06T12:00:00.000000Z', 1)"
        )


def test_the_database_refuses_a_malformed_date(migrated_database: SQLiteDatabase) -> None:
    with pytest.raises(IntegrityError), migrated_database.transaction() as connection:
        connection.exec_driver_sql(
            "INSERT INTO exchange_rates (series, rate_date, value, fetched_at, schema_version) "
            "VALUES ('FXUSDCAD', '2026-02-30', 1.4, '2026-12-06T12:00:00.000000Z', 1)"
        )


def _span(first: date, last: date, fetched_at: datetime = NOW) -> RateSpan:
    return RateSpan(USD_CAD_SERIES, first, last, fetched_at)


def test_stored_rates_between_two_days_are_listed_oldest_first(repository: SQLiteExchangeRateRepository) -> None:
    repository.put_many(
        [_rate(date(2026, 12, 4), 1.4213), _rate(date(2026, 12, 2), 1.4235), _rate(date(2026, 12, 3), 1.4266)]
    )
    found = repository.between(USD_CAD_SERIES, date(2026, 12, 2), date(2026, 12, 3))
    assert [rate.rate_date for rate in found] == [date(2026, 12, 2), date(2026, 12, 3)]
    assert repository.between("FXEURCAD", date(2026, 12, 2), date(2026, 12, 4)) == []


def test_no_span_is_stored_at_first(repository: SQLiteExchangeRateRepository) -> None:
    assert repository.spans(USD_CAD_SERIES) == []


def test_a_span_round_trips(repository: SQLiteExchangeRateRepository) -> None:
    repository.record_span(_span(date(2026, 12, 1), date(2026, 12, 4)))
    assert repository.spans(USD_CAD_SERIES) == [_span(date(2026, 12, 1), date(2026, 12, 4))]


def test_overlapping_and_adjacent_spans_are_joined(repository: SQLiteExchangeRateRepository) -> None:
    later = NOW + timedelta(days=1)
    repository.record_span(_span(date(2026, 12, 1), date(2026, 12, 4)))
    repository.record_span(_span(date(2026, 12, 3), date(2026, 12, 8), later))
    repository.record_span(_span(date(2026, 12, 9), date(2026, 12, 10), later))
    repository.record_span(_span(date(2026, 11, 1), date(2026, 11, 5), later))
    assert repository.spans(USD_CAD_SERIES) == [
        _span(date(2026, 11, 1), date(2026, 11, 5), later),
        _span(date(2026, 12, 1), date(2026, 12, 10), NOW),
    ]


def test_a_span_inside_a_stored_span_changes_nothing(repository: SQLiteExchangeRateRepository) -> None:
    repository.record_span(_span(date(2026, 12, 1), date(2026, 12, 10)))
    repository.record_span(_span(date(2026, 12, 3), date(2026, 12, 4), NOW + timedelta(days=1)))
    assert repository.spans(USD_CAD_SERIES) == [_span(date(2026, 12, 1), date(2026, 12, 10))]


def test_spans_of_other_series_are_kept_apart(repository: SQLiteExchangeRateRepository) -> None:
    repository.record_span(_span(date(2026, 12, 1), date(2026, 12, 4)))
    repository.record_span(RateSpan("FXEURCAD", date(2026, 12, 2), date(2026, 12, 3), NOW))
    assert repository.spans("FXEURCAD") == [RateSpan("FXEURCAD", date(2026, 12, 2), date(2026, 12, 3), NOW)]
    assert repository.spans(USD_CAD_SERIES) == [_span(date(2026, 12, 1), date(2026, 12, 4))]


def test_a_span_under_another_schema_version_counts_as_absent(
    repository: SQLiteExchangeRateRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.record_span(_span(date(2026, 12, 1), date(2026, 12, 4)))
    with migrated_database.transaction() as connection:
        connection.exec_driver_sql("UPDATE exchange_rate_spans SET schema_version = 2")
    assert repository.spans(USD_CAD_SERIES) == []
