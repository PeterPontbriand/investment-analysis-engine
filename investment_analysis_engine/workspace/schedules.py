"""A schedule of a watchlist: the days, the local time and the time zone at which the engine refreshes it.

A schedule is pure data and rules; it performs no storage and no provider work. A watchlist has at most one schedule,
and a schedule names each day at most once, so a watchlist is refreshed at most once a day. The time is a wall-clock
time in a named time zone, so a schedule keeps its local time through a change to or from daylight saving time.

A due instant is the instant at which a schedule says a refresh should start. A local time that a daylight saving
change skips is read with the offset in force before the change, so the refresh starts an hour later by the wall
clock; a local time that happens twice is read at its first occurrence.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from enum import StrEnum
from types import MappingProxyType
from typing import ClassVar, Final
from uuid import UUID
from zoneinfo import ZoneInfo

from investment_analysis_engine.core.failure_codes import FailureReasonCode

SCHEDULE_SCHEMA_VERSION: Final = 1
"""The version of the stored schedule shape."""

MAX_LATE: Final = timedelta(hours=24)
"""How late a missed run may still run, once, at the next start: a run later than this is skipped."""


class DueResult(StrEnum):
    """What the scheduler did with a due instant."""

    STARTED = "started"
    """The scheduler started a refresh for it."""

    SKIPPED_LATE = "skipped_late"
    """It was 24 hours or more late, as when the computer was off or asleep, so the scheduler skipped it."""

    NOT_STARTED = "not_started"
    """The refresh could not start: the watchlist was empty or gone, or an unexpected error stopped it."""


DUE_RESULT_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        DueResult.STARTED.value: "schedule-due-started",
        DueResult.SKIPPED_LATE.value: "schedule-due-skipped-late",
        DueResult.NOT_STARTED.value: "schedule-due-not-started",
    }
)
"""The glossary term that explains each due result."""


class ScheduleNotFoundError(ValueError):
    """The watchlist has no schedule."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SCHEDULE_NOT_FOUND


class Weekday(StrEnum):
    """A day of the week, in the order the week is written: Monday first."""

    MONDAY = "mon"
    TUESDAY = "tue"
    WEDNESDAY = "wed"
    THURSDAY = "thu"
    FRIDAY = "fri"
    SATURDAY = "sat"
    SUNDAY = "sun"

    @property
    def number(self) -> int:
        """Return the day as :meth:`datetime.date.weekday` numbers it: Monday is 0."""
        return tuple(Weekday).index(self)


@dataclass(frozen=True)
class ScheduleSpec:
    """What a user sets: the days, the local time and the time zone.

    Attributes:
        days: The days of the week, each once, in week order; at least one.
        local_time: The wall-clock time of the run, to the minute.
        time_zone: The name of an IANA time zone, such as ``America/Toronto``.
    """

    days: tuple[Weekday, ...]
    local_time: time
    time_zone: str

    @property
    def local_time_text(self) -> str:
        """Return the local time as ``HH:MM``."""
        return self.local_time.strftime("%H:%M")


@dataclass(frozen=True)
class Schedule:
    """A stored schedule: what the user set, and how far the scheduler has handled it.

    Attributes:
        watchlist_id: The watchlist the schedule belongs to.
        watchlist_name: The watchlist's display name now.
        spec: The days, the local time and the time zone.
        last_handled_at: The latest due instant the scheduler has dealt with (run or skipped), or the instant the
            schedule was set; only a due instant after it can start a run.
        last_due_at: The latest due instant the scheduler dealt with, or ``None`` before the first one. Setting the
            schedule again clears it.
        last_due_result: What the scheduler did with ``last_due_at``; ``None`` exactly when ``last_due_at`` is.
        last_refresh_id: The refresh that ``last_due_at`` started; ``None`` unless the result is ``started``.
    """

    watchlist_id: UUID
    watchlist_name: str
    spec: ScheduleSpec
    last_handled_at: datetime
    last_due_at: datetime | None = None
    last_due_result: DueResult | None = None
    last_refresh_id: UUID | None = None


def _due_on(spec: ScheduleSpec, day_offset: int, anchor: datetime) -> datetime:
    """Return the due instant of the local date ``day_offset`` days after the local date of ``anchor``."""
    zone = ZoneInfo(spec.time_zone)
    date = anchor.astimezone(zone).date() + timedelta(days=day_offset)
    return datetime.combine(date, spec.local_time, tzinfo=zone).astimezone(UTC)


def _is_scheduled_day(spec: ScheduleSpec, day_offset: int, anchor: datetime) -> bool:
    """Return whether the local date ``day_offset`` days after the local date of ``anchor`` is a scheduled day."""
    zone = ZoneInfo(spec.time_zone)
    date = anchor.astimezone(zone).date() + timedelta(days=day_offset)
    return tuple(Weekday)[date.weekday()] in spec.days


def latest_due(spec: ScheduleSpec, now: datetime) -> datetime | None:
    """Return the latest due instant at or before ``now``, looking back eight days, or ``None`` when there is none."""
    for offset in range(0, -9, -1):
        if _is_scheduled_day(spec, offset, now):
            due = _due_on(spec, offset, now)
            if due <= now:
                return due
    return None


def next_due(spec: ScheduleSpec, after: datetime) -> datetime:
    """Return the first due instant strictly after ``after``."""
    for offset in range(9):
        if _is_scheduled_day(spec, offset, after):
            due = _due_on(spec, offset, after)
            if due > after:
                return due
    raise AssertionError("A schedule names a day, so a due instant lies within eight days.")  # pragma: no cover


__all__ = [
    "DUE_RESULT_TERMS",
    "MAX_LATE",
    "SCHEDULE_SCHEMA_VERSION",
    "DueResult",
    "Schedule",
    "ScheduleNotFoundError",
    "ScheduleSpec",
    "Weekday",
    "latest_due",
    "next_due",
]
