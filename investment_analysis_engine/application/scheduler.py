"""The engine's scheduler: it starts the refreshes that the schedules of the user's own workspace call for.

The scheduler runs inside the engine service and nowhere else, so a schedule runs only while the service runs. It wakes
on a fixed interval and calls :meth:`Scheduler.tick`. Each tick reads the schedules, finds for each the latest due
instant that has passed, and starts one refresh for it when the scheduler has not dealt with that instant. It starts the
refresh through a function the caller gives, so a scheduled refresh joins the same queue as any other and gets a
refresh record with the origin ``schedule``.

A due instant is dealt with once. A run that is less than 24 hours late runs, and a later one is skipped and logged;
either way the schedule remembers the instant, so a run is never repeated. It also remembers the result (``started``,
``skipped_late`` or ``not_started``) and the refresh a started run began, so a client can tell that a run did not
happen. Only when the queue is full is the instant
left for the next tick, so the refresh still runs when a place frees within the 24 hours. When several due instants of
one schedule passed while the service was off, only the latest counts, so a missed run runs once.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.refresh_jobs import RefreshJobRunningError
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.workspace.refresh import EmptyRefreshTargetError
from investment_analysis_engine.workspace.repositories.schedules import SQLiteScheduleRepository
from investment_analysis_engine.workspace.schedules import MAX_LATE, DueResult, Schedule, latest_due, next_due
from investment_analysis_engine.workspace.watchlists import WatchlistNotFoundError

logger = logging.getLogger(__name__)

TICK_SECONDS: Final = 30.0
"""How often the scheduler looks at the schedules; a run starts at most this long after its due instant."""

type StartScheduledRefresh = Callable[[ApplicationContext, UUID], UUID]
"""Prepares and starts the refresh of a watchlist with the origin ``schedule`` and returns the refresh's ID; it raises
what a start raises."""


class Scheduler:
    """Starts the scheduled refreshes of the user's own workspace."""

    def __init__(
        self,
        context: ApplicationContext,
        start_refresh: StartScheduledRefresh,
        *,
        clock: Callable[[], datetime] = utc_now,
        tick_seconds: float = TICK_SECONDS,
        paused: Callable[[], bool] = lambda: False,
    ) -> None:
        """Keep what the scheduler needs; nothing runs until :meth:`start`.

        Args:
            context: What the refresh needs from its caller. It names the user's own workspace, never a sample.
            start_refresh: Starts the refresh of one watchlist; see :data:`StartScheduledRefresh`.
            clock: The clock that tells the present.
            tick_seconds: The pause between two ticks.
            paused: Whether schedules wait now, as they do while the apps use an Engine host.
        """
        self._context = context
        self._start_refresh = start_refresh
        self._clock = clock
        self._tick_seconds = tick_seconds
        self._paused = paused
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None
        self._unreadable_reported = False

    def start(self) -> None:
        """Start the scheduler's thread; its first tick runs at once, so a run missed while the service was off runs."""
        if self._thread is not None:
            raise RuntimeError("The scheduler already started.")
        self._thread = threading.Thread(target=self._run, name="scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the scheduler's thread to end and wait for it; a refresh it started keeps running in the queue."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join()

    def next_run(self, now: datetime | None = None) -> datetime | None:
        """Return the earliest instant after ``now`` at which a schedule starts a refresh, or ``None`` when none will.

        The answer is ``None`` too when the database cannot be read; the service status then shows no next run.
        """
        present = self._clock() if now is None else now
        if self._paused():
            return None
        try:
            schedules = self._schedules()
        except DatabaseError:
            return None
        return min((next_due(schedule.spec, present) for schedule in schedules), default=None)

    def tick(self, now: datetime | None = None) -> None:
        """Deal with every schedule whose due instant has passed since the scheduler last dealt with it."""
        present = self._clock() if now is None else now
        if self._paused():
            return
        try:
            schedules = self._schedules()
        except DatabaseError as exc:
            if not self._unreadable_reported:
                logger.warning("The scheduler skips its schedules while the database is not ready (%s).", exc.reason)
                self._unreadable_reported = True
            return
        self._unreadable_reported = False
        for schedule in schedules:
            self._deal_with(schedule, present)

    def _schedules(self) -> tuple[Schedule, ...]:
        with open_database(self._context) as database:
            return SQLiteScheduleRepository(database).list()

    def _deal_with(self, schedule: Schedule, now: datetime) -> None:
        """Start the refresh a schedule calls for, if one is due, and remember the due instant."""
        due = latest_due(schedule.spec, now)
        if due is None or due <= schedule.last_handled_at:
            return
        refresh_id: UUID | None = None
        result = DueResult.STARTED
        if now - due >= MAX_LATE:
            result = DueResult.SKIPPED_LATE
            logger.info(
                "The scheduled refresh of watchlist %r, due %s, is 24 hours or more late and is skipped.",
                schedule.watchlist_name,
                due.astimezone(UTC).isoformat(timespec="minutes"),
            )
        else:
            try:
                refresh_id = self._start_refresh(self._context, schedule.watchlist_id)
            except RefreshJobRunningError:
                logger.warning(
                    "The refresh queue is full; the scheduled refresh of watchlist %r waits for a place.",
                    schedule.watchlist_name,
                )
                return
            except (EmptyRefreshTargetError, WatchlistNotFoundError) as exc:
                result = DueResult.NOT_STARTED
                logger.warning(
                    "The scheduled refresh of watchlist %r could not start: %s", schedule.watchlist_name, exc
                )
            except Exception:
                result = DueResult.NOT_STARTED
                logger.exception("The scheduled refresh of watchlist %r could not start.", schedule.watchlist_name)
        self._remember(schedule, due, result, refresh_id)

    def _remember(self, schedule: Schedule, due: datetime, result: DueResult, refresh_id: UUID | None) -> None:
        """Record that ``due`` is dealt with; a failure to write leaves the instant to the next tick."""
        try:
            with open_database(self._context) as database:
                SQLiteScheduleRepository(database).mark_handled(
                    schedule.watchlist_id, schedule.last_handled_at, due, result, refresh_id
                )
        except Exception:
            logger.exception("The scheduler could not record its progress on watchlist %r.", schedule.watchlist_name)

    def _run(self) -> None:
        """Tick until stopped; a tick that fails is logged and the next one still runs."""
        while not self._stopping.is_set():
            try:
                self.tick()
            except Exception:
                logger.exception("The scheduler's tick failed.")
            self._stopping.wait(self._tick_seconds)


__all__ = ["TICK_SECONDS", "Scheduler", "StartScheduledRefresh"]
