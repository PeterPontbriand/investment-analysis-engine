"""The schedule repository: one schedule for each watchlist, replaced in place, deleted with its watchlist."""

from datetime import UTC, datetime, time, timedelta
from uuid import uuid4

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.watchlists import create_watchlist, delete_watchlist
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.workspace.repositories.schedules import SQLiteScheduleRepository
from investment_analysis_engine.workspace.schedules import DueResult, ScheduleNotFoundError, ScheduleSpec, Weekday
from investment_analysis_engine.workspace.watchlists import WatchlistId, WatchlistName, WatchlistNotFoundError

_NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
_SPEC = ScheduleSpec((Weekday.MONDAY, Weekday.FRIDAY), time(9, 30), "America/Toronto")


def _context(settings: ProjectSettings) -> ApplicationContext:
    context = ApplicationContext(settings=settings)
    create_watchlist(context, "Core")
    create_watchlist(context, "Bonds")
    return context


def test_a_schedule_is_set_read_listed_and_removed(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    with open_database(context) as database:
        schedules = SQLiteScheduleRepository(database)
        stored = schedules.set(WatchlistName("core"), _SPEC, _NOW)
        assert (stored.watchlist_name, stored.spec, stored.last_handled_at) == ("Core", _SPEC, _NOW)
        assert schedules.get(WatchlistId(stored.watchlist_id)) == stored
        assert schedules.list() == (stored,)
        assert schedules.remove(WatchlistName("Core")) == stored
        assert schedules.list() == ()
        with pytest.raises(ScheduleNotFoundError):
            schedules.get(WatchlistName("Core"))
        with pytest.raises(ScheduleNotFoundError):
            schedules.remove(WatchlistName("Core"))


def test_setting_again_replaces_the_schedule_and_restarts_its_progress(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    later = _NOW + timedelta(hours=5)
    other = ScheduleSpec((Weekday.SUNDAY,), time(7, 0), "UTC")
    with open_database(context) as database:
        schedules = SQLiteScheduleRepository(database)
        schedules.set(WatchlistName("Core"), _SPEC, _NOW)
        replaced = schedules.set(WatchlistName("Core"), other, later)
        assert (replaced.spec, replaced.last_handled_at) == (other, later)
        assert len(schedules.list()) == 1


def test_the_list_is_ordered_by_the_watchlist_name(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    with open_database(context) as database:
        schedules = SQLiteScheduleRepository(database)
        schedules.set(WatchlistName("Core"), _SPEC, _NOW)
        schedules.set(WatchlistName("Bonds"), _SPEC, _NOW)
        assert [item.watchlist_name for item in schedules.list()] == ["Bonds", "Core"]


def test_a_missing_watchlist_is_reported_by_name_and_by_id(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    with open_database(context) as database:
        schedules = SQLiteScheduleRepository(database)
        with pytest.raises(WatchlistNotFoundError):
            schedules.set(WatchlistName("Nope"), _SPEC, _NOW)
        with pytest.raises(WatchlistNotFoundError):
            schedules.get(WatchlistId(uuid4()))


def test_a_schedule_is_deleted_with_its_watchlist(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    with open_database(context) as database:
        SQLiteScheduleRepository(database).set(WatchlistName("Core"), _SPEC, _NOW)
    delete_watchlist(context, WatchlistName("Core"))
    with open_database(context) as database:
        assert SQLiteScheduleRepository(database).list() == ()


def test_progress_is_recorded_only_while_the_schedule_still_holds_the_expected_instant(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings)
    due = _NOW + timedelta(days=4)
    with open_database(context) as database:
        schedules = SQLiteScheduleRepository(database)
        stored = schedules.set(WatchlistName("Core"), _SPEC, _NOW)
        assert schedules.mark_handled(stored.watchlist_id, _NOW, due, DueResult.SKIPPED_LATE) is True
        assert schedules.get(WatchlistName("Core")).last_handled_at == due
        assert (
            schedules.mark_handled(stored.watchlist_id, _NOW, due + timedelta(days=1), DueResult.SKIPPED_LATE) is False
        )  # a stale caller
        assert schedules.get(WatchlistName("Core")).last_handled_at == due
