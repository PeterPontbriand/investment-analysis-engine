"""The schedule operations: set, read, list and remove the schedule of a watchlist.

A schedule says when the engine service refreshes a watchlist on its own ([the scheduler](
investment_analysis_engine.application.scheduler)). Each operation checks its arguments before it opens the database,
so a rejected argument is reported even when the database is not ready.
"""

from collections.abc import Collection
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.workspace.repositories.schedules import SQLiteScheduleRepository
from investment_analysis_engine.workspace.schedules import Schedule, ScheduleSpec, Weekday, next_due
from investment_analysis_engine.workspace.watchlists import WatchlistRef


def parse_days(values: Collection[str]) -> tuple[Weekday, ...]:
    """Return the days named by ``values`` in week order, each once.

    Raises:
        ActionParameterError: If no day is given (rule ``schedule.days_empty``) or a value is not a day (rule
            ``schedule.day_unknown``); the parameter is ``days``.
    """
    if not values:
        raise ActionParameterError(
            "{days} must name at least one day of the week.", parameters=("days",), rule="schedule.days_empty"
        )
    chosen: set[Weekday] = set()
    for value in values:
        try:
            chosen.add(Weekday(value.strip().lower()))
        except ValueError:
            raise ActionParameterError(
                "{days} has {argument}; use mon, tue, wed, thu, fri, sat or sun.",
                parameters=("days",),
                rule="schedule.day_unknown",
                arguments={"argument": repr(value)},
            ) from None
    return tuple(day for day in Weekday if day in chosen)


def parse_local_time(value: str) -> time:
    """Return the local time in ``value``, written ``HH:MM`` on the 24-hour clock.

    Raises:
        ActionParameterError: If ``value`` is not such a time (rule ``schedule.local_time_format``); the parameter is
            ``local_time``.
    """
    text = value.strip()
    try:
        if len(text) != len("HH:MM") or text[2] != ":":
            raise ValueError(text)
        return datetime.strptime(text, "%H:%M").time()  # noqa: DTZ007 - a wall-clock time has no zone
    except ValueError:
        raise ActionParameterError(
            "{local_time} {argument} is not a time written HH:MM, such as 09:30.",
            parameters=("local_time",),
            rule="schedule.local_time_format",
            arguments={"argument": repr(value)},
        ) from None


def parse_time_zone(value: str) -> str:
    """Return the name of the IANA time zone in ``value``, as the zone database spells it.

    Raises:
        ActionParameterError: If no such time zone exists (rule ``schedule.time_zone_unknown``); the parameter is
            ``time_zone``.
    """
    name = value.strip()
    try:
        return ZoneInfo(name).key
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise ActionParameterError(
            "{time_zone} {argument} is not a time zone name, such as America/Toronto or UTC.",
            parameters=("time_zone",),
            rule="schedule.time_zone_unknown",
            arguments={"argument": repr(value)},
        ) from None


def build_spec(days: Collection[str], local_time: str, time_zone: str) -> ScheduleSpec:
    """Check what a user set and return it as a spec; the first rejected value is the error."""
    return ScheduleSpec(parse_days(days), parse_local_time(local_time), parse_time_zone(time_zone))


def set_schedule(
    context: ApplicationContext, ref: WatchlistRef, *, days: Collection[str], local_time: str, time_zone: str
) -> Schedule:
    """Give a watchlist a schedule, or replace the one it has, and return it.

    The change takes effect from now: a due instant that is already past never starts a refresh.

    Raises:
        ActionParameterError: If a value is rejected (parameters ``days``, ``local_time`` or ``time_zone``); nothing is
            opened.
        WatchlistNotFoundError: If no watchlist matches ``ref``.
    """
    spec = build_spec(days, local_time, time_zone)
    with open_database(context) as database:
        return SQLiteScheduleRepository(database).set(ref, spec, utc_now())


def get_schedule(context: ApplicationContext, ref: WatchlistRef) -> Schedule:
    """Return a watchlist's schedule.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        ScheduleNotFoundError: If the watchlist has no schedule.
    """
    with open_database(context) as database:
        return SQLiteScheduleRepository(database).get(ref)


def list_schedules(context: ApplicationContext, *, limit: int, offset: int) -> tuple[tuple[Schedule, ...], bool]:
    """Return one page of the workspace's schedules, ordered by watchlist name, and whether more follow it.

    The caller checks the page with :func:`~investment_analysis_engine.application.watchlists.check_page`.
    """
    with open_database(context) as database:
        return SQLiteScheduleRepository(database).list_page(limit=limit, offset=offset)


def remove_schedule(context: ApplicationContext, ref: WatchlistRef) -> Schedule:
    """Remove a watchlist's schedule and return what it was.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        ScheduleNotFoundError: If the watchlist has no schedule.
    """
    with open_database(context) as database:
        return SQLiteScheduleRepository(database).remove(ref)


def next_run_of(schedule: Schedule, now: datetime | None = None) -> datetime:
    """Return the next instant after ``now`` (the present when absent) at which the schedule starts a refresh."""
    return next_due(schedule.spec, utc_now() if now is None else now)


__all__ = ["get_schedule", "list_schedules", "next_run_of", "remove_schedule", "set_schedule"]
