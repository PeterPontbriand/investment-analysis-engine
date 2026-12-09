"""SQLite-backed store of refresh records: write when a refresh is queued or starts, complete it when it ends.

A record is written in three steps: :meth:`SQLiteRefreshRecordRepository.queue` or
:meth:`SQLiteRefreshRecordRepository.start` creates it, and :meth:`SQLiteRefreshRecordRepository.end` completes it.
:meth:`SQLiteRefreshRecordRepository.interrupt_unfinished` ends the records of a refresh that the engine's stop left
unfinished. A record is never deleted. The read that serves a refresh with its saved runs is in
``analysis_runs``; this module reads one record by its ID.
"""

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import RowMapping, insert, select, update
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.data.repositories.schema import refresh_records
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import (
    REFRESH_RECORD_SCHEMA_VERSION,
    NewRefreshRecord,
    RefreshRecord,
    RefreshRecordState,
)

_UNFINISHED = (RefreshRecordState.QUEUED.value, RefreshRecordState.RUNNING.value)


class RefreshRecordConflictError(ValueError):
    """A record with the same refresh ID already exists in a state that does not allow the write; a defect causes it."""


def encode_instant(value: datetime) -> str:
    """Encode a timezone-aware instant as the fixed-width UTC text the table stores."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _decode_instant(value: str | None) -> datetime | None:
    """Decode a stored instant; an empty column stays ``None``."""
    return None if value is None else datetime.fromisoformat(value)


def record_of(row: RowMapping, prefix: str = "") -> RefreshRecord:
    """Decode one row of the record table, whose columns may carry ``prefix`` in the row's keys."""
    queued_at = _decode_instant(row[f"{prefix}queued_at"])
    assert queued_at is not None  # the column is NOT NULL
    watchlist_id = row[f"{prefix}watchlist_id"]
    return RefreshRecord(
        refresh_id=UUID(row[f"{prefix}refresh_id"]),
        watchlist_id=None if watchlist_id is None else UUID(watchlist_id),
        watchlist_name=row[f"{prefix}watchlist_name"],
        origin=row[f"{prefix}origin"],
        state=RefreshRecordState(row[f"{prefix}state"]),
        queued_at=queued_at,
        started_at=_decode_instant(row[f"{prefix}started_at"]),
        ended_at=_decode_instant(row[f"{prefix}ended_at"]),
        entry_count=row[f"{prefix}entry_count"],
        unexpected_problem_count=row[f"{prefix}unexpected_problem_count"],
        not_started_count=row[f"{prefix}not_started_count"],
    )


def _new_values(new: NewRefreshRecord, state: RefreshRecordState, now: datetime) -> dict[str, Any]:
    """Return the columns of a record that is just created in ``state`` at ``now``."""
    return {
        "refresh_id": str(new.refresh_id),
        "watchlist_id": None if new.watchlist_id is None else str(new.watchlist_id),
        "watchlist_name": new.watchlist_name,
        "origin": new.origin,
        "state": state.value,
        "queued_at": encode_instant(now),
        "started_at": encode_instant(now) if state is RefreshRecordState.RUNNING else None,
        "entry_count": new.entry_count,
        "schema_version": REFRESH_RECORD_SCHEMA_VERSION,
    }


class SQLiteRefreshRecordRepository:
    """Write and read refresh records in a borrowed migrated database."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned database without opening it or migrating."""
        self._database = database

    def queue(self, new: NewRefreshRecord, now: datetime) -> None:
        """Create the record of a refresh that waits for another one, in state ``queued``.

        Raises:
            RefreshRecordConflictError: If a record with this refresh ID exists.
        """
        self._insert(new, RefreshRecordState.QUEUED, now)

    def start(self, new: NewRefreshRecord, now: datetime) -> None:
        """Record that a refresh runs: move its queued record to ``running``, or create the record in that state.

        Raises:
            RefreshRecordConflictError: If the refresh's record exists in a state other than ``queued``.
        """
        with self._database.transaction() as connection:
            moved = connection.execute(
                update(refresh_records)
                .where(
                    refresh_records.c.refresh_id == str(new.refresh_id),
                    refresh_records.c.state == RefreshRecordState.QUEUED.value,
                )
                .values(state=RefreshRecordState.RUNNING.value, started_at=encode_instant(now))
            )
            if moved.rowcount == 1:
                return
            try:
                connection.execute(insert(refresh_records).values(**_new_values(new, RefreshRecordState.RUNNING, now)))
            except IntegrityError as exc:
                raise RefreshRecordConflictError(f"Refresh {new.refresh_id} already has a record.") from exc

    def end(
        self,
        refresh_id: UUID,
        state: RefreshRecordState,
        now: datetime,
        *,
        unexpected_problem_count: int | None,
        not_started_count: int | None,
    ) -> None:
        """Complete the record of a queued or running refresh with its end state and counts.

        The counts may be ``None`` only for ``failed``: a refresh that raised before it settled its entries cannot say
        how many stopped or never started. A record that is already ended is left as it is.

        Raises:
            ValueError: If ``state`` is not an end state, or is ``interrupted`` (use :meth:`interrupt_unfinished`).
        """
        if not state.is_end_state or state is RefreshRecordState.INTERRUPTED:
            raise ValueError(f"{state.value} is not an end state that a refresh reports.")
        if state is not RefreshRecordState.FAILED and (unexpected_problem_count is None or not_started_count is None):
            raise ValueError(f"A refresh that ended {state.value} must report both counts.")
        with self._database.transaction() as connection:
            connection.execute(
                update(refresh_records)
                .where(refresh_records.c.refresh_id == str(refresh_id), refresh_records.c.state.in_(_UNFINISHED))
                .values(
                    state=state.value,
                    ended_at=encode_instant(now),
                    unexpected_problem_count=unexpected_problem_count,
                    not_started_count=not_started_count,
                )
            )

    def fail(self, refresh_id: UUID) -> None:
        """Change a refresh that ended ``completed`` or ``stopped`` to ``failed``, keeping its end time and counts.

        The engine calls this when it finds after the refresh ended that the refresh's job could not report it, for
        example because a progress event could not be recorded. Any other record, and a refresh that never started, is
        left as it is.
        """
        with self._database.transaction() as connection:
            connection.execute(
                update(refresh_records)
                .where(
                    refresh_records.c.refresh_id == str(refresh_id),
                    refresh_records.c.state.in_((RefreshRecordState.COMPLETED.value, RefreshRecordState.STOPPED.value)),
                    refresh_records.c.started_at.is_not(None),
                )
                .values(state=RefreshRecordState.FAILED.value)
            )

    def interrupt_unfinished(self, now: datetime) -> int:
        """End every queued or running record as ``interrupted``, with its counts empty; return how many.

        The engine calls this when it starts: a refresh that is queued or running then belongs to an engine that no
        longer exists.
        """
        with self._database.transaction() as connection:
            result = connection.execute(
                update(refresh_records)
                .where(refresh_records.c.state.in_(_UNFINISHED))
                .values(state=RefreshRecordState.INTERRUPTED.value, ended_at=encode_instant(now))
            )
            return int(result.rowcount)

    def get(self, refresh_id: UUID) -> RefreshRecord | None:
        """Return one record by its refresh ID, or ``None`` when the refresh has none."""
        with self._database.read() as connection:
            row = (
                connection.execute(select(refresh_records).where(refresh_records.c.refresh_id == str(refresh_id)))
                .mappings()
                .one_or_none()
            )
        return None if row is None else record_of(row)

    def _insert(self, new: NewRefreshRecord, state: RefreshRecordState, now: datetime) -> None:
        """Insert a new record, reporting a repeated refresh ID as a conflict."""
        try:
            with self._database.transaction() as connection:
                connection.execute(insert(refresh_records).values(**_new_values(new, state, now)))
        except IntegrityError as exc:
            raise RefreshRecordConflictError(f"Refresh {new.refresh_id} already has a record.") from exc


__all__ = ["RefreshRecordConflictError", "SQLiteRefreshRecordRepository", "encode_instant", "record_of"]
