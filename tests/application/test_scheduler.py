"""The scheduler: it starts a due refresh once, runs a missed one once when it is less than 24 hours late, and waits."""

import logging
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.refresh_jobs import RefreshJobRunningError
from investment_analysis_engine.application.scheduler import Scheduler
from investment_analysis_engine.application.schedules import get_schedule, set_schedule
from investment_analysis_engine.application.watchlists import create_watchlist
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.workspace.refresh import EmptyRefreshTargetError
from investment_analysis_engine.workspace.schedules import MAX_LATE, DueResult
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests.application._unready_database import unready_database_url

_SET_AT = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)  # a Monday, noon UTC
_DUE = datetime(2026, 12, 9, 14, 30, tzinfo=UTC)  # Wednesday 09:30 in Toronto, in winter time


class _Starts:
    """Records the watchlists the scheduler starts, and can raise for the next start."""

    def __init__(self) -> None:
        self.started: list[UUID] = []
        self.raises: Exception | None = None

    def __call__(self, _context: ApplicationContext, watchlist_id: UUID) -> UUID:
        if self.raises is not None:
            raise self.raises
        self.started.append(watchlist_id)
        return UUID(int=len(self.started))


def _scheduled(settings: ProjectSettings) -> tuple[ApplicationContext, UUID]:
    """Create a watchlist with the schedule Monday and Wednesday at 09:30 in Toronto, set at ``_SET_AT``."""
    context = ApplicationContext(settings=settings)
    create_watchlist(context, "Core")
    with patch("investment_analysis_engine.application.schedules.utc_now", return_value=_SET_AT):
        set_schedule(
            context, WatchlistName("Core"), days=["mon", "wed"], local_time="09:30", time_zone="America/Toronto"
        )
    return context, get_schedule(context, WatchlistName("Core")).watchlist_id


def _scheduler(context: ApplicationContext, starts: _Starts) -> Scheduler:
    return Scheduler(context, starts)


def test_nothing_runs_before_the_first_due_instant_after_the_schedule_was_set(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    starts = _Starts()
    _scheduler(context, starts).tick(_SET_AT + timedelta(hours=1))
    assert starts.started == []  # Monday 09:30 passed before the schedule was set


def test_a_due_refresh_starts_once_however_often_the_scheduler_looks(isolated_cli_settings: ProjectSettings) -> None:
    context, watchlist_id = _scheduled(isolated_cli_settings)
    starts = _Starts()
    scheduler = _scheduler(context, starts)
    scheduler.tick(_DUE - timedelta(seconds=1))
    assert starts.started == []
    scheduler.tick(_DUE)
    scheduler.tick(_DUE + timedelta(minutes=1))
    scheduler.tick(_DUE + timedelta(hours=3))
    assert starts.started == [watchlist_id]
    stored = get_schedule(context, WatchlistName("Core"))
    assert stored.last_handled_at == _DUE
    assert (stored.last_due_at, stored.last_due_result, stored.last_refresh_id) == (
        _DUE,
        DueResult.STARTED,
        UUID(int=1),
    )


def test_a_run_missed_while_the_service_was_off_runs_once_when_it_is_less_than_24_hours_late(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context, watchlist_id = _scheduled(isolated_cli_settings)
    starts = _Starts()
    scheduler = _scheduler(context, starts)
    scheduler.tick(_DUE + MAX_LATE - timedelta(seconds=1))
    scheduler.tick(_DUE + MAX_LATE - timedelta(seconds=1))
    assert starts.started == [watchlist_id]


def test_a_run_that_is_24_hours_late_or_more_is_skipped_and_not_made_up_later(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    starts = _Starts()
    scheduler = _scheduler(context, starts)
    with caplog.at_level(logging.INFO):
        scheduler.tick(_DUE + MAX_LATE)
    assert starts.started == []
    assert any("is skipped" in record.getMessage() for record in caplog.records)
    scheduler.tick(_DUE + MAX_LATE + timedelta(minutes=5))
    assert starts.started == []
    stored = get_schedule(context, WatchlistName("Core"))
    assert stored.last_handled_at == _DUE
    assert (stored.last_due_at, stored.last_due_result, stored.last_refresh_id) == (_DUE, DueResult.SKIPPED_LATE, None)


def test_several_missed_days_run_once_for_the_latest_due_instant(isolated_cli_settings: ProjectSettings) -> None:
    context, watchlist_id = _scheduled(isolated_cli_settings)
    starts = _Starts()
    scheduler = _scheduler(context, starts)
    # The service was off over Monday 12-14 and Wednesday 12-16; it starts 5 hours after the Wednesday time.
    scheduler.tick(datetime(2026, 12, 16, 19, 30, tzinfo=UTC))
    assert starts.started == [watchlist_id]
    assert get_schedule(context, WatchlistName("Core")).last_handled_at == datetime(2026, 12, 16, 14, 30, tzinfo=UTC)


def test_a_full_queue_leaves_the_instant_for_the_next_look(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    context, watchlist_id = _scheduled(isolated_cli_settings)
    starts = _Starts()
    starts.raises = RefreshJobRunningError("full")
    scheduler = _scheduler(context, starts)
    with caplog.at_level(logging.WARNING):
        scheduler.tick(_DUE + timedelta(minutes=1))
    waiting = get_schedule(context, WatchlistName("Core"))
    assert waiting.last_handled_at == _SET_AT
    assert (waiting.last_due_at, waiting.last_due_result, waiting.last_refresh_id) == (None, None, None)
    assert any("queue is full" in record.getMessage() for record in caplog.records)
    starts.raises = None
    scheduler.tick(_DUE + timedelta(minutes=2))
    assert starts.started == [watchlist_id]


def test_a_start_that_fails_is_logged_and_not_tried_again_for_the_same_instant(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    starts = _Starts()
    starts.raises = RuntimeError("the watchlist has no entries")
    scheduler = _scheduler(context, starts)
    with caplog.at_level(logging.ERROR):
        scheduler.tick(_DUE + timedelta(minutes=1))
    assert any("could not start" in record.getMessage() for record in caplog.records)
    starts.raises = None
    scheduler.tick(_DUE + timedelta(minutes=2))
    assert starts.started == []
    stored = get_schedule(context, WatchlistName("Core"))
    assert stored.last_handled_at == _DUE
    assert (stored.last_due_result, stored.last_refresh_id) == (DueResult.NOT_STARTED, None)


def test_an_empty_watchlist_is_a_warning_without_a_traceback_and_the_instant_is_stored(
    isolated_cli_settings: ProjectSettings, caplog: pytest.LogCaptureFixture
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    starts = _Starts()
    starts.raises = EmptyRefreshTargetError("The watchlist has no entries.")
    scheduler = _scheduler(context, starts)
    with caplog.at_level(logging.WARNING):
        scheduler.tick(_DUE + timedelta(minutes=1))
    warned = [record for record in caplog.records if "could not start" in record.getMessage()]
    assert [record.levelno for record in warned] == [logging.WARNING]
    assert warned[0].exc_info is None
    stored = get_schedule(context, WatchlistName("Core"))
    assert stored.last_handled_at == _DUE
    assert (stored.last_due_at, stored.last_due_result) == (_DUE, DueResult.NOT_STARTED)


def test_a_database_that_is_not_ready_is_skipped_and_reported_once(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    unready = ApplicationContext(settings=ProjectSettings(database_url=unready_database_url(tmp_path)))
    starts = _Starts()
    scheduler = _scheduler(unready, starts)
    with caplog.at_level(logging.WARNING):
        scheduler.tick(_DUE)
        scheduler.tick(_DUE)
    assert starts.started == []
    assert [record.getMessage() for record in caplog.records if "not ready" in record.getMessage()] != []
    assert len([record for record in caplog.records if "not ready" in record.getMessage()]) == 1
    assert scheduler.next_run(_DUE) is None


def test_the_next_run_is_the_earliest_next_due_instant_of_every_schedule(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    create_watchlist(context, "Bonds")
    set_schedule(context, WatchlistName("Bonds"), days=["thu"], local_time="08:00", time_zone="UTC")
    scheduler = _scheduler(context, _Starts())
    assert scheduler.next_run(_DUE + timedelta(hours=1)) == datetime(2026, 12, 10, 8, 0, tzinfo=UTC)
    assert scheduler.next_run(datetime(2026, 12, 10, 8, 0, tzinfo=UTC)) == datetime(2026, 12, 14, 14, 30, tzinfo=UTC)


def test_the_next_run_is_none_when_no_watchlist_has_a_schedule(isolated_cli_settings: ProjectSettings) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)
    create_watchlist(context, "Core")
    assert _scheduler(context, _Starts()).next_run(_DUE) is None


def test_the_thread_ticks_at_once_and_stops_when_asked(isolated_cli_settings: ProjectSettings) -> None:
    context, watchlist_id = _scheduled(isolated_cli_settings)
    starts = _Starts()
    scheduler = Scheduler(context, starts, clock=lambda: _DUE + timedelta(minutes=1), tick_seconds=0.01)
    scheduler.start()
    with pytest.raises(RuntimeError):
        scheduler.start()
    for _ in range(500):
        if starts.started:
            break
        threading.Event().wait(0.01)
    scheduler.stop()
    assert starts.started == [watchlist_id]


def test_setting_the_schedule_again_clears_the_result_of_the_latest_due_time(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context, _ = _scheduled(isolated_cli_settings)
    _scheduler(context, _Starts()).tick(_DUE + timedelta(minutes=1))
    assert get_schedule(context, WatchlistName("Core")).last_due_result is DueResult.STARTED

    with patch("investment_analysis_engine.application.schedules.utc_now", return_value=_DUE + timedelta(hours=1)):
        set_schedule(context, WatchlistName("Core"), days=["fri"], local_time="10:00", time_zone="America/Toronto")

    cleared = get_schedule(context, WatchlistName("Core"))
    assert (cleared.last_due_at, cleared.last_due_result, cleared.last_refresh_id) == (None, None, None)
