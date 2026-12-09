"""Verify the stored refresh records: how they are written, ended, listed with their runs and read by ID."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import NewRefreshRecord, RefreshRecordState
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from investment_analysis_engine.workspace.repositories.refresh_records import (
    RefreshRecordConflictError,
    SQLiteRefreshRecordRepository,
    encode_instant,
)
from investment_analysis_engine.workspace.runs import RefreshQuery
from tests._refresh_runs import CORE_ID, VALUE_ID, at, refresh_run

FIRST = UUID("bbbbbbbb-0000-4000-8000-000000000001")
SECOND = UUID("bbbbbbbb-0000-4000-8000-000000000002")
THIRD = UUID("bbbbbbbb-0000-4000-8000-000000000003")
NOW = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)


def _new(
    refresh_id: UUID, *, watchlist: tuple[UUID, str] | None = (CORE_ID, "Core"), entries: int = 3
) -> NewRefreshRecord:
    return NewRefreshRecord(
        refresh_id=refresh_id,
        watchlist_id=None if watchlist is None else watchlist[0],
        watchlist_name=None if watchlist is None else watchlist[1],
        origin="api",
        entry_count=entries,
    )


@pytest.fixture
def records(migrated_database: SQLiteDatabase) -> SQLiteRefreshRecordRepository:
    return SQLiteRefreshRecordRepository(migrated_database)


@pytest.fixture
def runs(migrated_database: SQLiteDatabase) -> SQLiteAnalysisRunRepository:
    return SQLiteAnalysisRunRepository(migrated_database)


def test_a_refresh_that_starts_at_once_is_recorded_running_then_completed(
    records: SQLiteRefreshRecordRepository,
) -> None:
    records.start(_new(FIRST), NOW)
    running = records.get(FIRST)
    assert running is not None
    assert (running.state, running.queued_at, running.started_at, running.ended_at) == (
        RefreshRecordState.RUNNING,
        NOW,
        NOW,
        None,
    )
    assert (running.unexpected_problem_count, running.not_started_count) == (None, None)
    assert (running.watchlist_id, running.watchlist_name, running.origin, running.entry_count) == (
        CORE_ID,
        "Core",
        "api",
        3,
    )

    records.end(
        FIRST, RefreshRecordState.COMPLETED, NOW + timedelta(seconds=5), unexpected_problem_count=1, not_started_count=0
    )

    ended = records.get(FIRST)
    assert ended is not None
    assert ended.state is RefreshRecordState.COMPLETED
    assert ended.ended_at == NOW + timedelta(seconds=5)
    assert (ended.unexpected_problem_count, ended.not_started_count) == (1, 0)


def test_a_queued_refresh_keeps_its_queue_time_and_starts_later(records: SQLiteRefreshRecordRepository) -> None:
    records.queue(_new(FIRST, watchlist=None), NOW)
    queued = records.get(FIRST)
    assert queued is not None
    assert (queued.state, queued.started_at, queued.watchlist_id) == (RefreshRecordState.QUEUED, None, None)

    records.start(_new(FIRST, watchlist=None), NOW + timedelta(minutes=2))

    started = records.get(FIRST)
    assert started is not None
    assert (started.state, started.queued_at, started.started_at) == (
        RefreshRecordState.RUNNING,
        NOW,
        NOW + timedelta(minutes=2),
    )


def test_a_queue_or_a_start_over_an_existing_record_is_a_conflict(records: SQLiteRefreshRecordRepository) -> None:
    records.queue(_new(FIRST), NOW)
    with pytest.raises(RefreshRecordConflictError):
        records.queue(_new(FIRST), NOW)
    records.start(_new(FIRST), NOW)
    with pytest.raises(RefreshRecordConflictError):
        records.start(_new(FIRST), NOW)


def test_a_refresh_stopped_in_the_queue_ends_stopped_with_every_entry_not_started(
    records: SQLiteRefreshRecordRepository,
) -> None:
    records.queue(_new(FIRST, entries=4), NOW)

    records.end(FIRST, RefreshRecordState.STOPPED, NOW, unexpected_problem_count=0, not_started_count=4)

    stopped = records.get(FIRST)
    assert stopped is not None
    assert (stopped.state, stopped.started_at, stopped.not_started_count) == (RefreshRecordState.STOPPED, None, 4)


def test_an_ended_record_is_left_as_it_is_by_a_second_end(records: SQLiteRefreshRecordRepository) -> None:
    records.start(_new(FIRST), NOW)
    records.end(FIRST, RefreshRecordState.COMPLETED, NOW, unexpected_problem_count=0, not_started_count=0)

    records.end(
        FIRST,
        RefreshRecordState.FAILED,
        NOW + timedelta(hours=1),
        unexpected_problem_count=None,
        not_started_count=None,
    )

    kept = records.get(FIRST)
    assert kept is not None
    assert (kept.state, kept.ended_at) == (RefreshRecordState.COMPLETED, NOW)


def test_a_failed_end_may_leave_the_counts_empty_and_no_other_end_may(records: SQLiteRefreshRecordRepository) -> None:
    records.start(_new(FIRST), NOW)
    with pytest.raises(ValueError, match="both counts"):
        records.end(FIRST, RefreshRecordState.COMPLETED, NOW, unexpected_problem_count=None, not_started_count=None)
    for state in (RefreshRecordState.QUEUED, RefreshRecordState.RUNNING, RefreshRecordState.INTERRUPTED):
        with pytest.raises(ValueError, match="not an end state"):
            records.end(FIRST, state, NOW, unexpected_problem_count=0, not_started_count=0)

    records.end(FIRST, RefreshRecordState.FAILED, NOW, unexpected_problem_count=None, not_started_count=None)

    failed = records.get(FIRST)
    assert failed is not None
    assert (failed.state, failed.unexpected_problem_count, failed.not_started_count) == (
        RefreshRecordState.FAILED,
        None,
        None,
    )


def test_fail_turns_a_completed_or_stopped_refresh_that_started_into_failed_and_keeps_its_counts(
    records: SQLiteRefreshRecordRepository,
) -> None:
    records.start(_new(FIRST), NOW)
    records.end(FIRST, RefreshRecordState.COMPLETED, NOW, unexpected_problem_count=2, not_started_count=0)
    records.queue(_new(SECOND), NOW)
    records.end(SECOND, RefreshRecordState.STOPPED, NOW, unexpected_problem_count=0, not_started_count=3)
    records.start(_new(THIRD), NOW)

    for refresh_id in (FIRST, SECOND, THIRD):
        records.fail(refresh_id)

    first, second, third = (records.get(item) for item in (FIRST, SECOND, THIRD))
    assert first is not None
    assert (first.state, first.unexpected_problem_count, first.ended_at) == (RefreshRecordState.FAILED, 2, NOW)
    assert second is not None
    assert second.state is RefreshRecordState.STOPPED  # it never started, so it cannot have failed
    assert third is not None
    assert third.state is RefreshRecordState.RUNNING  # an unfinished record is ended by end, not by fail


def test_the_next_start_ends_every_unfinished_record_as_interrupted_with_empty_counts(
    records: SQLiteRefreshRecordRepository,
) -> None:
    records.queue(_new(FIRST), NOW)
    records.start(_new(SECOND), NOW)
    records.start(_new(THIRD), NOW)
    records.end(THIRD, RefreshRecordState.COMPLETED, NOW, unexpected_problem_count=0, not_started_count=0)

    interrupted = records.interrupt_unfinished(NOW + timedelta(hours=1))

    assert interrupted == 2
    first, second, third = (records.get(item) for item in (FIRST, SECOND, THIRD))
    assert first is not None
    assert (first.state, first.started_at, first.ended_at) == (
        RefreshRecordState.INTERRUPTED,
        None,
        NOW + timedelta(hours=1),
    )
    assert second is not None
    assert (second.state, second.unexpected_problem_count, second.not_started_count) == (
        RefreshRecordState.INTERRUPTED,
        None,
        None,
    )
    assert third is not None
    assert third.state is RefreshRecordState.COMPLETED
    assert records.interrupt_unfinished(NOW + timedelta(hours=2)) == 0


def test_an_unknown_refresh_has_no_record(records: SQLiteRefreshRecordRepository) -> None:
    assert records.get(FIRST) is None


def test_the_table_refuses_a_record_whose_state_and_times_disagree(migrated_database: SQLiteDatabase) -> None:
    with pytest.raises(IntegrityError), migrated_database.transaction() as connection:
        connection.exec_driver_sql(
            "INSERT INTO refresh_records (refresh_id, origin, state, queued_at, entry_count, schema_version) "
            f"VALUES ('x', 'api', 'completed', '{encode_instant(NOW)}', 1, 1)"
        )


def test_instants_without_a_timezone_are_refused() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        encode_instant(datetime(2026, 12, 9, 12, 0))  # noqa: DTZ001 - the naive instant is the case under test


def test_a_refresh_with_a_record_and_no_saved_run_is_listed_and_one_with_both_shows_both(
    records: SQLiteRefreshRecordRepository, runs: SQLiteAnalysisRunRepository
) -> None:
    runs.insert(refresh_run(FIRST, 0, at(5), watchlist=(CORE_ID, "Core")))
    records.start(_new(FIRST, entries=2), at(4))
    records.end(FIRST, RefreshRecordState.STOPPED, at(6), unexpected_problem_count=0, not_started_count=1)
    records.queue(_new(SECOND, watchlist=(VALUE_ID, "Value")), at(10))
    runs.insert(refresh_run(THIRD, 0, at(2), watchlist=(CORE_ID, "Core")))

    page = runs.list_refreshes(RefreshQuery())
    by_id = {item.refresh_id: item for item in page.summaries}

    assert [item.refresh_id for item in page.summaries] == [SECOND, FIRST, THIRD]  # by latest activity, newest first
    queued = by_id[SECOND]
    assert (queued.run_count, queued.first_completed_at, queued.last_completed_at) == (0, None, None)
    assert queued.record is not None
    assert queued.record.state is RefreshRecordState.QUEUED
    assert (queued.watchlist_id, queued.watchlist_name) == (VALUE_ID, "Value")
    assert dict(queued.outcome_counts) == dict.fromkeys(RunOutcome, 0)
    both = by_id[FIRST]
    assert both.run_count == 1
    assert both.record is not None
    assert (both.record.state, both.record.not_started_count) == (RefreshRecordState.STOPPED, 1)
    assert by_id[THIRD].record is None  # a refresh from before records has none


def test_the_watchlist_filter_finds_a_refresh_by_its_record_and_get_refresh_reads_a_record_without_runs(
    records: SQLiteRefreshRecordRepository, runs: SQLiteAnalysisRunRepository
) -> None:
    records.queue(_new(SECOND, watchlist=(VALUE_ID, "Value")), at(10))

    value = runs.list_refreshes(RefreshQuery(watchlist_id=VALUE_ID))
    core = runs.list_refreshes(RefreshQuery(watchlist_id=CORE_ID))
    stored = runs.get_refresh(SECOND)

    assert [item.refresh_id for item in value.summaries] == [SECOND]
    assert core.summaries == ()
    assert stored is not None
    assert stored.runs == ()
    assert stored.summary.record is not None
    assert stored.summary.record.refresh_id == SECOND
    assert runs.get_refresh(FIRST) is None


def test_a_refresh_with_neither_a_run_nor_a_record_is_unknown(runs: SQLiteAnalysisRunRepository) -> None:
    assert runs.get_refresh(UUID(int=99)) is None
