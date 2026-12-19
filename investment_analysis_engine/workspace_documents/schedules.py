"""The schedule documents: when the engine service refreshes a watchlist on its own.

They are the documents of ``ian schedule`` and of the API's schedule endpoints. Each carries a ``schema_version``. A
schedule is stored in the workspace's database with its watchlist; only the schedules of the workspace ``default`` run.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace.schedules import Schedule, next_due

type DueResultName = Literal["started", "skipped_late", "not_started"]
"""What the scheduler did with a due instant: it started a refresh, skipped a run 24 hours or more late, or could not
start the refresh."""


class ScheduleDocument(BaseModel):
    """The schedule of one watchlist.

    Version 2 adds ``last_due_at``, ``last_due_result`` and ``last_refresh_id``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    watchlist_id: UUID = Field(description="The watchlist the schedule refreshes.")
    watchlist_name: str = outside_text("The watchlist's display name now.")
    days: tuple[str, ...] = Field(
        description=(
            "The days of the week on which the engine refreshes the watchlist, in week order, Monday first: each one "
            "of mon, tue, wed, thu, fri, sat and sun."
        )
    )
    local_time: str = Field(
        description="The time of day of the refresh in the time zone, written HH:MM on a 24-hour clock."
    )
    time_zone: str = Field(description="The name of the time zone that local_time is read in, such as America/Toronto.")
    next_run_at: DocumentTimestamp = Field(
        description=(
            "The next instant at which the engine service starts the refresh, in UTC. The service starts it only "
            "while the service runs; a run missed while it was off runs once at the next start when it is less than "
            "24 hours late."
        )
    )
    last_due_at: DocumentTimestamp | None = Field(
        description=(
            "The latest due instant that the scheduler dealt with, in UTC; null before the first one, and after the "
            "schedule is set again."
        )
    )
    last_due_result: DueResultName | None = Field(
        description=(
            "What the scheduler did with last_due_at: started (it started a refresh), skipped_late (the run was 24 "
            "hours or more late, as when the computer was off or asleep) or not_started (the refresh could not "
            "start: the watchlist was empty or gone, or an unexpected error stopped it). Null when last_due_at is. "
            "A client treats a value it does not know as not_started."
        )
    )
    last_refresh_id: UUID | None = Field(
        description="The refresh that last_due_at started; null unless last_due_result is started."
    )


class ScheduleListDocument(BaseModel):
    """One page of a workspace's schedules, ordered by watchlist name.

    Version 2 makes it a page: ``schedules`` becomes ``items``, and ``has_more`` is added. Version 3 carries version 2
    schedule documents.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    items: tuple[ScheduleDocument, ...] = Field(description="The page's schedules, ordered by watchlist name.")
    has_more: bool = Field(description="True when at least one more schedule follows this page.")


def build_schedule_document(schedule: Schedule, now: datetime) -> ScheduleDocument:
    """Build one schedule's document, with its next run counted from ``now``."""
    return ScheduleDocument(
        watchlist_id=schedule.watchlist_id,
        watchlist_name=schedule.watchlist_name,
        days=tuple(day.value for day in schedule.spec.days),
        local_time=schedule.spec.local_time_text,
        time_zone=schedule.spec.time_zone,
        next_run_at=next_due(schedule.spec, now),
        last_due_at=schedule.last_due_at,
        last_due_result=None if schedule.last_due_result is None else schedule.last_due_result.value,
        last_refresh_id=schedule.last_refresh_id,
    )


def build_schedule_list_document(
    schedules: Sequence[Schedule], now: datetime, *, has_more: bool
) -> ScheduleListDocument:
    """Build one page of the list document from schedules, keeping their order."""
    return ScheduleListDocument(
        items=tuple(build_schedule_document(item, now) for item in schedules), has_more=has_more
    )


__all__ = [
    "DueResultName",
    "ScheduleDocument",
    "ScheduleListDocument",
    "build_schedule_document",
    "build_schedule_list_document",
]
