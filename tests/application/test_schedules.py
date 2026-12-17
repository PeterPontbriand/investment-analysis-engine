"""The schedule operations: values are checked before the database opens, and a rejected value names its parameter."""

from pathlib import Path

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.schedules import (
    get_schedule,
    list_schedules,
    next_run_of,
    remove_schedule,
    set_schedule,
)
from investment_analysis_engine.application.watchlists import create_watchlist
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.workspace.schedules import ScheduleNotFoundError, Weekday
from investment_analysis_engine.workspace.watchlists import WatchlistName
from tests.application._unready_database import unready_database_url


def _context(settings: ProjectSettings) -> ApplicationContext:
    context = ApplicationContext(settings=settings)
    create_watchlist(context, "Core")
    return context


def test_days_are_trimmed_case_folded_ordered_and_counted_once(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    schedule = set_schedule(
        context, WatchlistName("Core"), days=[" Fri", "MON", "mon"], local_time=" 09:05 ", time_zone=" UTC "
    )
    assert schedule.spec.days == (Weekday.MONDAY, Weekday.FRIDAY)
    assert (schedule.spec.local_time_text, schedule.spec.time_zone) == ("09:05", "UTC")


def test_the_whole_cycle_of_set_get_list_and_remove(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    set_schedule(context, WatchlistName("Core"), days=["sun"], local_time="23:59", time_zone="America/Toronto")
    stored = get_schedule(context, WatchlistName("Core"))
    assert list_schedules(context, limit=100, offset=0) == ((stored,), False)
    assert next_run_of(stored) > stored.last_handled_at
    assert remove_schedule(context, WatchlistName("Core")) == stored
    with pytest.raises(ScheduleNotFoundError):
        get_schedule(context, WatchlistName("Core"))


@pytest.mark.parametrize(
    ("days", "local_time", "time_zone", "expected"),
    [
        ([], "09:30", "UTC", ("schedule.days_empty", "days")),
        (["mon", "someday"], "09:30", "UTC", ("schedule.day_unknown", "days")),
        (["mon"], "9:30", "UTC", ("schedule.local_time_format", "local_time")),
        (["mon"], "24:00", "UTC", ("schedule.local_time_format", "local_time")),
        (["mon"], "09-30", "UTC", ("schedule.local_time_format", "local_time")),
        (["mon"], "09:30", "Mars/Olympus", ("schedule.time_zone_unknown", "time_zone")),
        (["mon"], "09:30", "", ("schedule.time_zone_unknown", "time_zone")),
    ],
)
def test_a_rejected_value_names_its_rule_and_parameter_before_any_database_opens(
    days: list[str], local_time: str, time_zone: str, expected: tuple[str, str], tmp_path: Path
) -> None:
    unready = ApplicationContext(settings=ProjectSettings(database_url=unready_database_url(tmp_path)))
    with pytest.raises(ActionParameterError) as raised:
        set_schedule(unready, WatchlistName("Core"), days=days, local_time=local_time, time_zone=time_zone)
    assert (raised.value.rule, raised.value.parameters) == (expected[0], (expected[1],))
