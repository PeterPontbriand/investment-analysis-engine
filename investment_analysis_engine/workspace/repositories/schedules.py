"""SQLite-backed store of schedules: one row for each watchlist that the engine refreshes on its own.

Each public method is one short transaction on a caller-owned, migrated database. A watchlist has at most one
schedule; setting it again replaces the days, the time and the time zone, and the scheduler's progress starts again
from the instant of the change, so a change never runs a refresh for a due instant that is already past. A schedule
is deleted with its watchlist.
"""

from datetime import datetime, time
from typing import cast
from uuid import UUID

from sqlalchemy import Select, delete, insert, select, update
from sqlalchemy.engine import Connection, RowMapping

from investment_analysis_engine.data.repositories.schema import schedules, watchlists
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.repositories.refresh_records import encode_instant
from investment_analysis_engine.workspace.schedules import (
    SCHEDULE_SCHEMA_VERSION,
    DueResult,
    Schedule,
    ScheduleNotFoundError,
    ScheduleSpec,
    Weekday,
)
from investment_analysis_engine.workspace.watchlists import (
    WatchlistId,
    WatchlistName,
    WatchlistNotFoundError,
    WatchlistRef,
    not_found_message,
)

_DAY_SEPARATOR = ","


def _schedule_of(row: RowMapping) -> Schedule:
    """Decode one joined row of ``schedules`` and ``watchlists``."""
    return Schedule(
        watchlist_id=UUID(row["watchlist_id"]),
        watchlist_name=row["display_name"],
        spec=ScheduleSpec(
            days=tuple(Weekday(day) for day in row["days"].split(_DAY_SEPARATOR)),
            local_time=time.fromisoformat(row["local_time"]),
            time_zone=row["time_zone"],
        ),
        last_handled_at=datetime.fromisoformat(row["last_handled_at"]),
        last_due_at=None if row["last_due_at"] is None else datetime.fromisoformat(row["last_due_at"]),
        last_due_result=None if row["last_due_result"] is None else DueResult(row["last_due_result"]),
        last_refresh_id=None if row["last_refresh_id"] is None else UUID(row["last_refresh_id"]),
    )


def _joined() -> Select[tuple[str, ...]]:
    """Return the select of a schedule with its watchlist's name."""
    return select(
        schedules.c.watchlist_id,
        watchlists.c.display_name,
        schedules.c.days,
        schedules.c.local_time,
        schedules.c.time_zone,
        schedules.c.last_handled_at,
        schedules.c.last_due_at,
        schedules.c.last_due_result,
        schedules.c.last_refresh_id,
    ).select_from(schedules.join(watchlists, watchlists.c.watchlist_id == schedules.c.watchlist_id))


class SQLiteScheduleRepository:
    """Read and write schedules in a borrowed migrated database."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned database without opening it or migrating."""
        self._database = database

    def set(self, ref: WatchlistRef, spec: ScheduleSpec, now: datetime) -> Schedule:
        """Create the watchlist's schedule or replace it, and return it.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            values = {
                "watchlist_id": watchlist_id,
                "days": _DAY_SEPARATOR.join(day.value for day in spec.days),
                "local_time": spec.local_time_text,
                "time_zone": spec.time_zone,
                "last_handled_at": encode_instant(now),
                "last_due_at": None,
                "last_due_result": None,
                "last_refresh_id": None,
                "schema_version": SCHEDULE_SCHEMA_VERSION,
            }
            changed = connection.execute(
                update(schedules)
                .where(schedules.c.watchlist_id == watchlist_id)
                .values({key: value for key, value in values.items() if key != "watchlist_id"})
            )
            if not changed.rowcount:
                connection.execute(insert(schedules).values(**values))
            return self._read(connection, watchlist_id)

    def get(self, ref: WatchlistRef) -> Schedule:
        """Return the watchlist's schedule.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            ScheduleNotFoundError: If the watchlist has no schedule.
        """
        with self._database.read() as connection:
            return self._read(connection, self._find_id(connection, ref))

    def list(self) -> tuple[Schedule, ...]:
        """Return every schedule, ordered by its watchlist's name and ID."""
        with self._database.read() as connection:
            rows = (
                connection.execute(_joined().order_by(watchlists.c.normalized_name, watchlists.c.watchlist_id))
                .mappings()
                .all()
            )
        return tuple(_schedule_of(row) for row in rows)

    def list_page(self, *, limit: int, offset: int) -> tuple[tuple[Schedule, ...], bool]:
        """Return one page of schedules, ordered as :meth:`list` orders them, and whether more follow it.

        Raises:
            ValueError: If ``limit`` is less than 1 or ``offset`` is negative.
        """
        if limit < 1 or offset < 0:
            raise ValueError("limit must be 1 or more and offset 0 or more.")
        with self._database.read() as connection:
            rows = (
                connection.execute(
                    _joined()
                    .order_by(watchlists.c.normalized_name, watchlists.c.watchlist_id)
                    .limit(limit + 1)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
        return tuple(_schedule_of(row) for row in rows[:limit]), len(rows) > limit

    def remove(self, ref: WatchlistRef) -> Schedule:
        """Delete the watchlist's schedule and return what it was.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            ScheduleNotFoundError: If the watchlist has no schedule.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            removed = self._read(connection, watchlist_id)
            connection.execute(delete(schedules).where(schedules.c.watchlist_id == watchlist_id))
            return removed

    def mark_handled(  # noqa: PLR0913 - each argument is one fact of the due instant
        self,
        watchlist_id: UUID,
        previous: datetime,
        handled: datetime,
        result: DueResult,
        refresh_id: UUID | None = None,
    ) -> bool:
        """Record that the scheduler dealt with the due instant ``handled``; return whether the row changed.

        The instant, its ``result`` and the refresh it started (only for ``started``) are kept as the schedule's
        latest due result.

        The write applies only while the row still holds ``previous``, so a schedule that a user replaced meanwhile
        keeps the progress of its replacement.
        """
        with self._database.transaction() as connection:
            changed = connection.execute(
                update(schedules)
                .where(
                    schedules.c.watchlist_id == str(watchlist_id),
                    schedules.c.last_handled_at == encode_instant(previous),
                )
                .values(
                    last_handled_at=encode_instant(handled),
                    last_due_at=encode_instant(handled),
                    last_due_result=result.value,
                    last_refresh_id=None if refresh_id is None else str(refresh_id),
                )
            )
            return bool(changed.rowcount)

    @staticmethod
    def _find_id(connection: Connection, ref: WatchlistRef) -> str:
        """Resolve a name or an ID to the stored watchlist ID."""
        match ref:
            case WatchlistName(name=name):
                condition = watchlists.c.normalized_name == name.strip().casefold()
            case WatchlistId(watchlist_id=stored_id):
                condition = watchlists.c.watchlist_id == str(stored_id)
        found = connection.execute(select(watchlists.c.watchlist_id).where(condition)).scalar_one_or_none()
        if found is None:
            raise WatchlistNotFoundError(not_found_message(ref))
        return cast(str, found)

    @staticmethod
    def _read(connection: Connection, watchlist_id: str) -> Schedule:
        """Read the schedule of a watchlist that exists."""
        row = connection.execute(_joined().where(schedules.c.watchlist_id == watchlist_id)).mappings().one_or_none()
        if row is None:
            raise ScheduleNotFoundError("The watchlist has no schedule.")
        return _schedule_of(row)


__all__ = ["SQLiteScheduleRepository"]
