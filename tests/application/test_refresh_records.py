"""The refresh record: when the refresh operation and the jobs write it, and what the next start does with it."""

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from unittest.mock import patch
from uuid import UUID

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.jobs import JobState
from investment_analysis_engine.application.refresh import (
    PreparedRefresh,
    interrupt_unfinished_refreshes,
    new_record_of,
    prepare_refresh,
    run_refresh,
)
from investment_analysis_engine.application.refresh_jobs import RefreshJob, RefreshJobs
from investment_analysis_engine.application.runs import get_refresh_summary, list_refreshes
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import RefreshRecord, RefreshRecordState
from investment_analysis_engine.workspace.repositories.refresh_records import SQLiteRefreshRecordRepository
from investment_analysis_engine.workspace.runs import AnalysisRunNotFoundError, RefreshQuery
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests.application._refresh_fakes import FakeRuns, Probe, fakes
from tests.application.test_refresh import _seed
from tests.application.test_refresh_jobs import Recorded, _Recorder, _wait


def _prepared(context: ApplicationContext, *, save: bool = True, origin: str = "api") -> PreparedRefresh:
    return prepare_refresh(context, WatchlistName("Core"), workers=1, save=save, provider_check=False, origin=origin)


def _record(settings: ProjectSettings, refresh_id: UUID) -> RefreshRecord | None:
    database = SQLiteDatabase(settings)
    try:
        return SQLiteRefreshRecordRepository(database).get(refresh_id)
    finally:
        database.close()


def _record_state(settings: ProjectSettings, refresh_id: UUID) -> Callable[[], RefreshRecordState | None]:
    def state() -> RefreshRecordState | None:
        record = _record(settings, refresh_id)
        return None if record is None else record.state

    return state


def test_a_refresh_that_saves_leaves_a_completed_record_with_its_origin_and_counts(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _seed(isolated_cli_settings, ("AAPL", "MSFT", "KO"))
    with fakes(Probe(), FakeRuns(raising=frozenset({"MSFT"}))):
        prepared = _prepared(context, origin="command_line")
        outcome = run_refresh(context, prepared)

    record = _record(isolated_cli_settings, outcome.document.refresh_id)
    assert record is not None
    assert (record.state, record.origin, record.entry_count) == (RefreshRecordState.COMPLETED, "command_line", 3)
    assert (record.unexpected_problem_count, record.not_started_count) == (1, 0)
    assert (record.watchlist_name, record.started_at is not None, record.ended_at is not None) == ("Core", True, True)
    summary = get_refresh_summary(context, record.refresh_id)
    assert summary.record == record
    assert summary.run_count == 2  # the job that raised saved no run


def test_a_refresh_that_does_not_save_leaves_no_record(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings)
    with fakes(Probe()):
        outcome = run_refresh(context, _prepared(context, save=False))

    assert _record(isolated_cli_settings, outcome.document.refresh_id) is None
    with pytest.raises(AnalysisRunNotFoundError):
        get_refresh_summary(context, outcome.document.refresh_id)


def test_a_stop_before_any_entry_starts_leaves_a_stopped_record_with_every_entry_not_started(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _seed(isolated_cli_settings, ("AAPL", "MSFT"))
    stop = threading.Event()
    stop.set()
    with fakes(Probe()):
        outcome = run_refresh(context, _prepared(context), cancellation=stop)

    record = _record(isolated_cli_settings, outcome.document.refresh_id)
    assert record is not None
    assert (record.state, record.not_started_count, record.unexpected_problem_count) == (
        RefreshRecordState.STOPPED,
        2,
        0,
    )
    listed = list_refreshes(context, RefreshQuery()).summaries
    assert [(item.refresh_id, item.run_count) for item in listed] == [(record.refresh_id, 0)]


def test_a_refresh_that_raises_leaves_a_failed_record_with_empty_counts(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _seed(isolated_cli_settings)
    prepared = _prepared(context)
    with (
        fakes(Probe()),
        patch("investment_analysis_engine.application.refresh.coordinate_refresh", side_effect=RuntimeError("broken")),
        pytest.raises(RuntimeError, match="broken"),
    ):
        run_refresh(context, prepared)

    record = _record(isolated_cli_settings, prepared.snapshot.refresh_id)
    assert record is not None
    assert (record.state, record.unexpected_problem_count, record.not_started_count) == (
        RefreshRecordState.FAILED,
        None,
        None,
    )


def test_a_failure_to_end_the_record_is_logged_and_the_refresh_failure_is_the_one_raised(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    context = _seed(isolated_cli_settings)
    prepared = _prepared(context)
    with (
        fakes(Probe()),
        patch("investment_analysis_engine.application.refresh.coordinate_refresh", side_effect=RuntimeError("broken")),
        patch.object(SQLiteRefreshRecordRepository, "end", side_effect=OSError("disk")),
        caplog.at_level("ERROR"),
        pytest.raises(RuntimeError, match="broken"),
    ):
        run_refresh(context, prepared)

    assert any("could not be ended" in record.getMessage() for record in caplog.records)


@contextmanager
def _job_running_with_a_queue(
    settings: ProjectSettings, *, save: bool = True
) -> Iterator[tuple[RefreshJobs[Recorded], RefreshJob[Recorded], RefreshJob[Recorded]]]:
    """Run one job that waits at a gate, queue a second behind it and yield both; the gate opens on exit."""
    context = _seed(settings, ("AAPL",))
    gate, entered = threading.Event(), threading.Event()
    jobs: RefreshJobs[Recorded] = RefreshJobs(_Recorder())
    with fakes(Probe(), FakeRuns(gate=gate, entered=entered)):
        first = jobs.start(context, _prepared(context, save=save))
        assert entered.wait(30)
        second = jobs.start(context, _prepared(context, save=save))
        try:
            yield jobs, first, second
        finally:
            gate.set()
            _wait(lambda: not jobs.is_running())
            assert jobs.wait_for_job(30)


def test_a_queued_refresh_has_a_queued_record_and_runs_through_the_record_states(
    isolated_cli_settings: ProjectSettings,
) -> None:
    gate, entered = threading.Event(), threading.Event()
    context = _seed(isolated_cli_settings, ("AAPL",))
    jobs: RefreshJobs[Recorded] = RefreshJobs(_Recorder())
    with fakes(Probe(), FakeRuns(gate=gate, entered=entered)):
        first = jobs.start(context, _prepared(context))
        assert entered.wait(30)
        second = jobs.start(context, _prepared(context))
        waiting = _record(isolated_cli_settings, second.refresh_id)
        running = _record(isolated_cli_settings, first.refresh_id)
        gate.set()
        _wait(lambda: _record_state(isolated_cli_settings, second.refresh_id)() is RefreshRecordState.COMPLETED)
        _wait(lambda: not jobs.is_running())

    assert waiting is not None
    assert (waiting.state, waiting.started_at, waiting.origin) == (RefreshRecordState.QUEUED, None, "api")
    assert running is not None
    assert running.state is RefreshRecordState.RUNNING
    first_record = _record(isolated_cli_settings, first.refresh_id)
    second_record = _record(isolated_cli_settings, second.refresh_id)
    assert first_record is not None
    assert second_record is not None
    assert first_record.state is second_record.state is RefreshRecordState.COMPLETED
    assert second_record.started_at is not None
    assert second_record.queued_at <= second_record.started_at


def test_a_refresh_that_does_not_save_is_queued_without_a_record(isolated_cli_settings: ProjectSettings) -> None:
    with _job_running_with_a_queue(isolated_cli_settings, save=False) as (_jobs, _first, second):
        assert _record(isolated_cli_settings, second.refresh_id) is None


def test_stopping_a_queued_refresh_ends_its_record_stopped(isolated_cli_settings: ProjectSettings) -> None:
    with _job_running_with_a_queue(isolated_cli_settings) as (jobs, _first, second):
        jobs.stop(second.refresh_id)
        record = _record(isolated_cli_settings, second.refresh_id)

    assert record is not None
    assert (record.state, record.started_at, record.not_started_count) == (RefreshRecordState.STOPPED, None, 1)
    assert record.ended_at is not None


def test_a_shutdown_ends_the_records_of_queued_refreshes_stopped(isolated_cli_settings: ProjectSettings) -> None:
    with _job_running_with_a_queue(isolated_cli_settings) as (jobs, first, second):
        jobs.begin_shutdown()
        waiting = _record(isolated_cli_settings, second.refresh_id)

    assert waiting is not None
    assert waiting.state is RefreshRecordState.STOPPED
    assert first.view(0, 10).state in (JobState.STOPPED, JobState.COMPLETED)


def test_an_event_that_cannot_be_built_changes_the_record_to_failed(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings, ("AAPL", "MSFT"))
    with fakes(Probe()):
        jobs: RefreshJobs[Recorded] = RefreshJobs(_Recorder(fail_on=2))
        job = jobs.start(context, _prepared(context))
        _wait(lambda: job.view(0, 10).state is JobState.FAILED)
        _wait(lambda: not jobs.is_running())
        assert jobs.wait_for_job(30)

    record = _record(isolated_cli_settings, job.refresh_id)
    assert record is not None
    assert record.state is RefreshRecordState.FAILED
    assert record.started_at is not None
    assert record.not_started_count == 1  # the counts the refresh settled are kept


def test_a_job_that_fails_before_it_runs_ends_its_queued_record_failed(isolated_cli_settings: ProjectSettings) -> None:
    gate, entered = threading.Event(), threading.Event()
    context = _seed(isolated_cli_settings, ("AAPL",))
    jobs: RefreshJobs[Recorded] = RefreshJobs(_Recorder())
    with fakes(Probe(), FakeRuns(gate=gate, entered=entered)):
        first = jobs.start(context, _prepared(context))
        assert entered.wait(30)
        second = jobs.start(context, _prepared(context))
        with patch.object(SQLiteRefreshRecordRepository, "start", side_effect=OSError("disk")):
            gate.set()
            _wait(lambda: second.view(0, 10).state is JobState.FAILED)
        _wait(lambda: not jobs.is_running())
        assert jobs.wait_for_job(30)

    record = _record(isolated_cli_settings, second.refresh_id)
    assert record is not None
    assert record.state is RefreshRecordState.FAILED
    assert first.view(0, 10).state is JobState.COMPLETED


def test_the_next_start_ends_a_refresh_that_never_ended_as_interrupted(isolated_cli_settings: ProjectSettings) -> None:
    context = _seed(isolated_cli_settings, ("AAPL",))
    prepared = _prepared(context)
    database = SQLiteDatabase(isolated_cli_settings)
    try:
        SQLiteRefreshRecordRepository(database).start(new_record_of(prepared), utc_now())
    finally:
        database.close()

    assert interrupt_unfinished_refreshes(context) == 1
    assert interrupt_unfinished_refreshes(context) == 0

    record = _record(isolated_cli_settings, prepared.snapshot.refresh_id)
    assert record is not None
    assert (record.state, record.not_started_count) == (RefreshRecordState.INTERRUPTED, None)
