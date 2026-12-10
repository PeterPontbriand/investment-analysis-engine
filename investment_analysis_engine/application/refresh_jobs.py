"""The refresh jobs: refreshes that run on their own threads, one at a time, with the rest waiting in a queue.

:class:`RefreshJobs` holds the jobs of one server. Starting a job runs a prepared refresh on a daemon thread when none
runs, and queues it otherwise; a queued job runs after the one before it ends, in order of arrival. A job that has ended
stays until a newer job ends. A caller follows a job by asking for a :meth:`RefreshJob.view` of it, which reads the
recorded events after a sequence number, and stops it with :meth:`RefreshJobs.stop`, which sets the running refresh's
cancellation or removes a queued one from the queue.

The jobs are generic over the event the caller keeps. A caller supplies the function that builds an event, and measures
its serialized size, from a progress event; it is called once per event, when the event is recorded, never on a view,
so a poll builds nothing and copies the recorded events; the caller's response encodes the events a poll returns. The
application never learns what an event is. An event that cannot be built fails the job: no more entries are admitted,
and when the refresh returns the job is ``failed`` with that exception, keeping the events recorded before it.
"""

import logging
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.refresh import (
    PreparedRefresh,
    RefreshOutcome,
    end_queued_refresh_record,
    end_refresh_record_failed,
    fail_refresh_record,
    queue_refresh_record,
    run_refresh,
    unstarted_outcome,
)
from investment_analysis_engine.application.strategy_run import StrategyRun
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace.refresh import RefreshProgress, RefreshTotals

logger = logging.getLogger(__name__)


class RefreshJobNotFoundError(ValueError):
    """No refresh job with the given ID is kept: it never existed, or a newer job replaced it."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.REFRESH_JOB_NOT_FOUND


MAX_QUEUED_REFRESHES: Final = 10
"""The most refreshes that wait in the queue; a start past it is refused, so the queue cannot grow without end."""


class RefreshJobRunningError(ValueError):
    """A refresh job is running and the queue behind it is full; the server runs one at a time."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.REFRESH_JOB_RUNNING


class RefreshJobState(StrEnum):
    """Where a refresh job is: the vocabulary is open, so a client treats a value it does not know as unfinished.

    ``queued`` is the state of a job that waits for the job before it; it has recorded no event yet.
    """

    QUEUED = "queued"
    RUNNING = "running"
    STOPPING = "stopping"
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED = "failed"


type EventRecorder[EventT] = Callable[[int, RefreshProgress[StrategyRun]], tuple[EventT, int]]
"""Builds the event of a progress event, given its sequence number, and returns it with its serialized size in bytes."""


@dataclass(frozen=True)
class RecordedEvent[EventT]:
    """One recorded event: the caller's event, built once, and the size in bytes of its serialization."""

    sequence: int
    event: EventT
    size: int


@dataclass(frozen=True)
class RefreshJobView[EventT]:
    """A consistent reading of a job at one moment.

    Attributes:
        refresh_id: The refresh's ID, which is the job's.
        watchlist_id: The watchlist refreshed, or ``None`` for a refresh of a list of entries.
        origin: What started the refresh: ``command_line``, ``api`` or the name a client gave.
        state: Where the job is.
        totals: How many jobs of the refresh were admitted, finished and are still to be admitted.
        events: The recorded events after the requested sequence, up to the size budget.
        next_after: The last sequence in ``events``, or the requested one when there are none.
        has_more: Whether recorded events remain after ``events``.
        outcome: The refresh's outcome, for a job that completed or stopped (a job stopped in the queue has an empty
            one); ``None`` otherwise.
        failure: The exception that ended a failed job; ``None`` otherwise.
    """

    refresh_id: UUID
    watchlist_id: UUID | None
    origin: str
    state: RefreshJobState
    totals: RefreshTotals
    events: tuple[RecordedEvent[EventT], ...]
    next_after: int
    has_more: bool
    outcome: RefreshOutcome | None
    failure: BaseException | None


class RefreshJob[EventT]:
    """One refresh job: its state, its recorded events and the thread it runs on.

    Every read and write of the job's state holds one lock; the refresh itself runs outside it. A job starts queued and
    runs when :meth:`begin` is called.
    """

    def __init__(
        self,
        context: ApplicationContext,
        prepared: PreparedRefresh,
        record: EventRecorder[EventT],
        on_ended: Callable[[], None],
    ) -> None:
        """Keep what the job needs; nothing runs until :meth:`begin`.

        Args:
            context: What the refresh needs from its caller.
            prepared: The prepared refresh the job runs.
            record: Builds each event and its size; see :data:`EventRecorder`.
            on_ended: Called on the job's thread once the job's state is final, so the next queued job can begin.
        """
        self._context = context
        self._prepared = prepared
        self._record = record
        self._on_ended = on_ended
        self._lock = threading.Lock()
        self._cancellation = threading.Event()
        self._state = RefreshJobState.QUEUED
        self._totals = RefreshTotals(admitted=0, finished=0, remaining=len(prepared.snapshot.entries))
        self._events: list[RecordedEvent[EventT]] = []
        self._outcome: RefreshOutcome | None = None
        self._failure: BaseException | None = None
        self._recording_error: Exception | None = None
        self._thread = threading.Thread(target=self._run, name="refresh-job", daemon=True)

    @property
    def refresh_id(self) -> UUID:
        """The refresh's ID, which is the job's."""
        return self._prepared.snapshot.refresh_id

    @property
    def prepared(self) -> PreparedRefresh:
        """The prepared refresh the job runs."""
        return self._prepared

    def begin(self) -> None:
        """Start the job's thread; the job's state becomes ``running``. Call it once, on a queued job."""
        with self._lock:
            self._state = RefreshJobState.RUNNING
        self._thread.start()

    def end_in_queue(self) -> None:
        """End a queued job without running it: its state becomes ``stopped`` and its outcome has no result.

        The job's record, if it has one, ends ``stopped`` with every entry not started. A job that is not queued is
        left as it is.
        """
        with self._lock:
            if self._state is not RefreshJobState.QUEUED:
                return
            self._state = RefreshJobState.STOPPED
            self._outcome = unstarted_outcome(self._prepared)
        try:
            end_queued_refresh_record(self._context, self._prepared)
        except Exception:
            logger.exception("The record of queued refresh %s could not be ended.", self.refresh_id)

    def is_running(self) -> bool:
        """Whether the job's thread is alive; the shutdown wait and cancellation use this."""
        return self._thread.is_alive()

    def is_queued(self) -> bool:
        """Whether the job waits in the queue."""
        with self._lock:
            return self._state is RefreshJobState.QUEUED

    def has_not_ended(self) -> bool:
        """Whether the job's state is ``queued``, ``running`` or ``stopping``: a job that is still to end.

        The state becomes final only after the refresh has returned, so the coordinator of an ended job is done even
        while its thread is still winding down.
        """
        with self._lock:
            return self._state in (RefreshJobState.QUEUED, RefreshJobState.RUNNING, RefreshJobState.STOPPING)

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job's thread to end; return whether it has.

        A job that has not begun has no thread to wait for, so it returns at once with the answer true.
        """
        if self._thread.ident is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def stop(self) -> None:
        """Ask the running refresh to stop admitting jobs; idempotent, and without effect on a job that has ended.

        A queued job is not stopped here: :meth:`RefreshJobs.stop` removes it from the queue.
        """
        with self._lock:
            self._cancellation.set()
            if self._state is RefreshJobState.RUNNING:
                self._state = RefreshJobState.STOPPING

    def view(self, after: int, budget: int) -> RefreshJobView[EventT]:
        """Return the job as it is now, with the events after the sequence ``after``.

        Args:
            after: The last sequence the caller has seen; 0 for none. A value past the last event returns none.
            budget: The most bytes of events to return: events are taken in order until the next would take the total
                past it, and at least one is returned when one is waiting.
        """
        with self._lock:
            waiting = self._events[after:]
            taken: list[RecordedEvent[EventT]] = []
            total = 0
            for item in waiting:
                if taken and total + item.size > budget:
                    break
                taken.append(item)
                total += item.size
            return RefreshJobView(
                refresh_id=self.refresh_id,
                watchlist_id=self._prepared.snapshot.watchlist_id,
                origin=self._prepared.origin,
                state=self._state,
                totals=self._totals,
                events=tuple(taken),
                next_after=taken[-1].sequence if taken else after,
                has_more=len(taken) < len(waiting),
                outcome=self._outcome,
                failure=self._failure,
            )

    def _on_progress(self, progress: RefreshProgress[StrategyRun]) -> None:
        """Record one progress event: build and size it once, and count it. It never raises.

        Only the refresh's coordinating thread calls this, so the next sequence is known without the lock, and the
        event is built before the lock is taken: a view never waits for a document to be built.
        """
        recorded: RecordedEvent[EventT] | None = None
        if self._recording_error is None:
            sequence = len(self._events) + 1
            try:
                event, size = self._record(sequence, progress)
                recorded = RecordedEvent(sequence=sequence, event=event, size=size)
            except Exception as exc:
                self._recording_error = exc
                self._cancellation.set()
                logger.exception(
                    "A refresh event could not be recorded; the job stops admitting entries and will fail."
                )
        with self._lock:
            self._totals = progress.totals
            if recorded is not None:
                self._events.append(recorded)

    def _run(self) -> None:
        """Run the refresh and settle the job's state; the one place a running job ends."""
        try:
            self._run_refresh()
        finally:
            self._on_ended()

    def _run_refresh(self) -> None:
        """Run the refresh, then set the final state and, when the refresh could not report it, correct the record."""
        try:
            outcome = run_refresh(
                self._context,
                self._prepared,
                cancellation=self._cancellation,
                on_progress=self._on_progress,
            )
        except Exception as exc:
            logger.exception("The refresh job failed.")
            with self._lock:
                self._failure = exc
                self._state = RefreshJobState.FAILED
            self._settle_record(end_refresh_record_failed)
            return
        with self._lock:
            if self._recording_error is not None:
                self._failure = self._recording_error
                self._state = RefreshJobState.FAILED
            else:
                self._outcome = outcome
                never_admitted = len(outcome.document.results) < len(self._prepared.snapshot.entries)
                self._state = RefreshJobState.STOPPED if never_admitted else RefreshJobState.COMPLETED
            failed = self._state is RefreshJobState.FAILED
        if failed:
            self._settle_record(fail_refresh_record)

    def _settle_record(self, correct: Callable[[ApplicationContext, PreparedRefresh], None]) -> None:
        """Run ``correct`` on the refresh's record; a failure to write it is logged, as the job already failed."""
        try:
            correct(self._context, self._prepared)
        except Exception:
            logger.exception("The record of refresh %s could not be corrected.", self.refresh_id)


class RefreshJobs[EventT]:
    """The jobs of one server: the one that runs, the queue behind it, and the latest job that ended."""

    def __init__(
        self,
        record: EventRecorder[EventT],
    ) -> None:
        """Keep the event recorder.

        Args:
            record: Builds each event and its size; see :data:`EventRecorder`.
        """
        self._record = record
        self._lock = threading.Lock()
        self._jobs: dict[UUID, RefreshJob[EventT]] = {}
        self._queue: deque[RefreshJob[EventT]] = deque()
        self._running: RefreshJob[EventT] | None = None
        self._ended: RefreshJob[EventT] | None = None
        self._begun: RefreshJob[EventT] | None = None
        self._latest: RefreshJob[EventT] | None = None
        self._shutting_down = False

    def start(self, context: ApplicationContext, prepared: PreparedRefresh) -> RefreshJob[EventT]:
        """Start a job for a prepared refresh, or queue it when a job runs.

        A refresh that saves its runs gets its record when it is queued, in state ``queued``; the refresh itself writes
        it when it starts otherwise. The job is the latest job either way.

        Raises:
            RefreshJobRunningError: If a job runs and the queue holds :data:`MAX_QUEUED_REFRESHES` jobs.
            DatabaseError: If the record of a refresh that must wait cannot be written.
        """
        with self._lock:
            job: RefreshJob[EventT] = RefreshJob(context, prepared, self._record, self._on_job_ended)
            if self._running is not None and not self._shutting_down:
                if len(self._queue) >= MAX_QUEUED_REFRESHES:
                    raise RefreshJobRunningError(
                        f"Refresh {self._running.refresh_id} is running and {MAX_QUEUED_REFRESHES} refreshes wait "
                        "behind it; wait for one to end or stop one."
                    )
                queue_refresh_record(context, prepared)
                self._queue.append(job)
            else:
                self._running = job
            self._jobs[job.refresh_id] = job
            self._latest = job
            if self._running is job:
                self._begun = job
                job.begin()
            return job

    def stop(self, refresh_id: UUID) -> RefreshJob[EventT]:
        """Stop the job with ``refresh_id``: remove it from the queue when it waits, else stop the running refresh.

        Idempotent, and without effect on a job that has ended.

        Raises:
            RefreshJobNotFoundError: If no job with that ID is kept.
        """
        with self._lock:
            job = self._jobs.get(refresh_id)
            if job is None:
                raise RefreshJobNotFoundError(f"No refresh job with refresh ID {refresh_id} is kept.")
            queued = job in self._queue
            if queued:
                self._queue.remove(job)
        if queued:
            job.end_in_queue()
            with self._lock:
                self._remember_ended(job)
        else:
            job.stop()
        return job

    def get(self, refresh_id: UUID) -> RefreshJob[EventT]:
        """Return the kept job with ``refresh_id``: the running job, a queued job or the latest job that ended.

        Raises:
            RefreshJobNotFoundError: If no such job is kept: it never existed, or a newer job that ended replaced it.
        """
        with self._lock:
            job = self._jobs.get(refresh_id)
        if job is None:
            raise RefreshJobNotFoundError(f"No refresh job with refresh ID {refresh_id} is kept.")
        return job

    def latest(self) -> RefreshJob[EventT]:
        """Return the latest job: the one started or queued most recently.

        Raises:
            RefreshJobNotFoundError: If the server has not started a job.
        """
        with self._lock:
            latest = self._latest
        if latest is None:
            raise RefreshJobNotFoundError("This server has not started a refresh job.")
        return latest

    def is_running(self) -> bool:
        """Return whether a job has not ended: one runs or stops, or one waits in the queue."""
        with self._lock:
            return self._running is not None or bool(self._queue)

    def queue(self) -> tuple[UUID | None, tuple[UUID, ...]]:
        """Return the ID of the job that runs or stops, or ``None``, and the IDs of the queued jobs in running order."""
        with self._lock:
            running = None if self._running is None else self._running.refresh_id
            return running, tuple(job.refresh_id for job in self._queue)

    def begin_shutdown(self) -> None:
        """Stop the running job from admitting more jobs and end every queued job unstarted; the server is stopping."""
        with self._lock:
            self._shutting_down = True
            running = self._running
            waiting = list(self._queue)
            self._queue.clear()
        for job in waiting:
            job.end_in_queue()
        with self._lock:
            for job in waiting:
                self._remember_ended(job)
        if running is not None and running.is_running():
            running.stop()

    def wait_for_job(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the latest begun job's thread to end; return whether it has.

        A job's state is final before its thread ends, so this waits for the thread: the answer is true with no job.
        """
        with self._lock:
            begun = self._begun
        return True if begun is None else begun.wait(timeout)

    def _on_job_ended(self) -> None:
        """Settle the end of the running job on its thread: keep it as the latest ended job and begin the next one."""
        with self._lock:
            ended = self._running
            self._running = None
            if ended is not None:
                self._remember_ended(ended)
            following = None if self._shutting_down or not self._queue else self._queue.popleft()
            if following is not None:
                self._running = following
                self._begun = following
                following.begin()

    def _remember_ended(self, job: RefreshJob[EventT]) -> None:
        """Keep ``job`` as the latest job that ended, and forget the one it replaces. The caller holds the lock."""
        previous = self._ended
        self._ended = job
        if previous is not None and previous is not job:
            self._jobs.pop(previous.refresh_id, None)


__all__ = [
    "EventRecorder",
    "RecordedEvent",
    "RefreshJob",
    "RefreshJobNotFoundError",
    "RefreshJobRunningError",
    "RefreshJobState",
    "RefreshJobView",
    "RefreshJobs",
]
