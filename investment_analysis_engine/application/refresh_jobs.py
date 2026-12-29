"""The refresh jobs: refreshes that run on their own threads, one at a time, with the rest waiting in a queue.

A refresh job is one kind of job on the job core (:mod:`investment_analysis_engine.application.jobs`). This module adds
what only a refresh knows: the work a job runs (a prepared refresh), how its progress becomes totals, the refresh record
that a queued, stopped or failed job leaves, and the refresh's own failures and view.

:class:`RefreshJobs` holds the refresh jobs of one server. Starting a job runs a prepared refresh on a daemon thread
when no job runs, and queues it otherwise; a queued job runs after the one before it ends, in order of arrival. A job
that has ended stays until a newer job ends. A caller follows a job by asking for a :meth:`RefreshJob.view` of it, which
reads the recorded events after a sequence number, and stops it with :meth:`RefreshJobs.stop`, which sets the running
refresh's cancellation or removes a queued one from the queue.

The jobs are generic over the event the caller keeps, as the job core's are: a caller supplies the function that builds
an event from a progress event, and the application never learns what an event is.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.jobs import (
    Job,
    JobBase,
    JobLane,
    JobRegistry,
    JobState,
    RecordedEvent,
)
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


class RefreshJobNotFoundError(ValueError):
    """No refresh job with the given ID is kept: it never existed, or a newer job replaced it."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.REFRESH_JOB_NOT_FOUND


MAX_QUEUED_REFRESHES: Final = 10
"""The most refreshes that wait in the queue; a start past it is refused, so the queue cannot grow without end."""

KEPT_ENDED_REFRESHES: Final = 1
"""How many refresh jobs that have ended stay known: the latest one, until a newer job ends."""


class RefreshJobRunningError(ValueError):
    """A refresh job is running and the queue behind it is full; the server runs one at a time."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.REFRESH_JOB_RUNNING


type EventRecorder[EventT] = Callable[[int, RefreshProgress[StrategyRun]], tuple[EventT, int]]
"""Builds the event of a progress event, given its sequence number, and returns it with its serialized size in bytes."""


@dataclass(frozen=True)
class RefreshJobView[EventT]:
    """A consistent reading of a refresh job at one moment.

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
    state: JobState
    totals: RefreshTotals
    events: tuple[RecordedEvent[EventT], ...]
    next_after: int
    has_more: bool
    outcome: RefreshOutcome | None
    failure: BaseException | None


class RefreshWork:
    """What a refresh job runs, and what it does to the refresh's record at each turn of the job's life."""

    thread_name = "refresh-job"

    def __init__(self, context: ApplicationContext, prepared: PreparedRefresh) -> None:
        """Keep the context and the prepared refresh the job runs."""
        self._context = context
        self._prepared = prepared

    @property
    def job_id(self) -> UUID:
        """The refresh's ID, which is the job's."""
        return self._prepared.snapshot.refresh_id

    def initial_totals(self) -> RefreshTotals:
        """Return the totals of a refresh that has admitted nothing: every entry still to be admitted."""
        return RefreshTotals(admitted=0, finished=0, remaining=len(self._prepared.snapshot.entries))

    def totals_of(self, progress: RefreshProgress[StrategyRun]) -> RefreshTotals:
        """Return the totals that a progress event reports."""
        return progress.totals

    def run(
        self, cancellation: threading.Event, on_progress: Callable[[RefreshProgress[StrategyRun]], None]
    ) -> RefreshOutcome:
        """Run the prepared refresh, with its cancellation and progress callback."""
        return run_refresh(self._context, self._prepared, cancellation=cancellation, on_progress=on_progress)

    def stopped_early(self, result: RefreshOutcome) -> bool:
        """Return whether the refresh never admitted some of its entries, which makes the job ``stopped``."""
        return len(result.document.results) < len(self._prepared.snapshot.entries)

    def unstarted_result(self) -> RefreshOutcome:
        """Return the outcome of a refresh that was stopped in the queue: every entry not started."""
        return unstarted_outcome(self._prepared)

    def when_queued(self) -> None:
        """Write the record of a refresh that saves its runs and has to wait, in state ``queued``."""
        queue_refresh_record(self._context, self._prepared)

    def when_ended_in_queue(self) -> None:
        """End the record of a queued refresh as ``stopped``, with every entry not started."""
        end_queued_refresh_record(self._context, self._prepared)

    def when_failed(self) -> None:
        """End the record of a refresh that raised an exception as failed."""
        end_refresh_record_failed(self._context, self._prepared)

    def when_recording_failed(self) -> None:
        """Mark the record of a refresh whose event could not be built as failed."""
        fail_refresh_record(self._context, self._prepared)


class RefreshJob[EventT](Job[EventT, RefreshProgress[StrategyRun], RefreshOutcome, RefreshTotals]):
    """One refresh job: its state, its recorded events and the thread it runs on."""

    def __init__(
        self,
        context: ApplicationContext,
        prepared: PreparedRefresh,
        record: EventRecorder[EventT],
        on_settled: Callable[[JobBase], None],
    ) -> None:
        """Keep what the job needs; nothing runs until the lane begins it.

        Args:
            context: What the refresh needs from its caller.
            prepared: The prepared refresh the job runs.
            record: Builds each event and its size; see :data:`EventRecorder`.
            on_settled: Called once, with the job, after its state is final.
        """
        super().__init__(RefreshWork(context, prepared), record, on_settled)
        self._prepared = prepared

    @property
    def refresh_id(self) -> UUID:
        """The refresh's ID, which is the job's."""
        return self.job_id

    @property
    def prepared(self) -> PreparedRefresh:
        """The prepared refresh the job runs."""
        return self._prepared

    def view(self, after: int, budget: int) -> RefreshJobView[EventT]:
        """Return the job as it is now, with the events after the sequence ``after``.

        Args:
            after: The last sequence the caller has seen; 0 for none. A value past the last event returns none.
            budget: The most bytes of events to return: events are taken in order until the next would take the total
                past it, and at least one is returned when one is waiting.
        """
        reading = self.read(after, budget)
        return RefreshJobView(
            refresh_id=reading.job_id,
            watchlist_id=self._prepared.snapshot.watchlist_id,
            origin=self._prepared.origin,
            state=reading.state,
            totals=reading.totals,
            events=reading.events,
            next_after=reading.next_after,
            has_more=reading.has_more,
            outcome=reading.result,
            failure=reading.failure,
        )


class RefreshJobs[EventT]:
    """The refresh jobs of one server: the one that runs, the queue behind it, and the latest job that ended.

    The refresh jobs run on a lane. A server that has jobs of other kinds gives every kind the same lane, so that one
    job runs at a time, whatever its kind; a caller that gives no lane gets one of its own.
    """

    def __init__(self, record: EventRecorder[EventT], lane: JobLane | None = None) -> None:
        """Keep the event recorder and the lane.

        Args:
            record: Builds each event and its size; see :data:`EventRecorder`.
            lane: The lane the refresh jobs run on; when ``None``, a lane that queues :data:`MAX_QUEUED_REFRESHES` jobs.
        """
        self._record = record
        self._lane = JobLane(MAX_QUEUED_REFRESHES) if lane is None else lane
        self._registry: JobRegistry[RefreshJob[EventT]] = JobRegistry(
            self._lane,
            KEPT_ENDED_REFRESHES,
            not_found=lambda refresh_id: RefreshJobNotFoundError(
                f"No refresh job with refresh ID {refresh_id} is kept."
            ),
            none_started=lambda: RefreshJobNotFoundError("This server has not started a refresh job."),
        )

    def start(self, context: ApplicationContext, prepared: PreparedRefresh) -> RefreshJob[EventT]:
        """Start a job for a prepared refresh, or queue it when a job runs.

        A refresh that saves its runs gets its record when it is queued, in state ``queued``; the refresh itself writes
        it when it starts otherwise. The job is the latest job either way.

        Raises:
            RefreshJobRunningError: If a job runs and the queue holds :data:`MAX_QUEUED_REFRESHES` jobs.
            DatabaseError: If the record of a refresh that must wait cannot be written.
        """
        job: RefreshJob[EventT] = RefreshJob(context, prepared, self._record, self._registry.settle)
        return self._registry.start(job, _refuse)

    def stop(self, refresh_id: UUID) -> RefreshJob[EventT]:
        """Stop the job with ``refresh_id``: remove it from the queue when it waits, else stop the running refresh.

        Idempotent, and without effect on a job that has ended.

        Raises:
            RefreshJobNotFoundError: If no job with that ID is kept.
        """
        return self._registry.stop(refresh_id)

    def get(self, refresh_id: UUID) -> RefreshJob[EventT]:
        """Return the kept job with ``refresh_id``: the running job, a queued job or the latest job that ended.

        Raises:
            RefreshJobNotFoundError: If no such job is kept: it never existed, or a newer job that ended replaced it.
        """
        return self._registry.get(refresh_id)

    def latest(self) -> RefreshJob[EventT]:
        """Return the latest job: the one started or queued most recently.

        Raises:
            RefreshJobNotFoundError: If the server has not started a job.
        """
        return self._registry.latest()

    def is_running(self) -> bool:
        """Return whether a job has not ended: one runs or stops, or one waits in the queue, whatever its kind."""
        return self._lane.is_busy()

    def queue(self) -> tuple[UUID | None, tuple[UUID, ...]]:
        """Return the ID of the refresh job that runs or stops, or ``None``, and the IDs of the queued refresh jobs."""
        running, waiting = self._lane.snapshot()
        running_id = None if running is None or not self._registry.owns(running) else running.job_id
        return running_id, tuple(job.job_id for job in waiting if self._registry.owns(job))

    def begin_shutdown(self) -> None:
        """Stop the running job from admitting more jobs and end every queued job unstarted; the server is stopping."""
        self._lane.begin_shutdown()

    def wait_for_job(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the latest begun job's thread to end; return whether it has.

        A job's state is final before its thread ends, so this waits for the thread: the answer is true with no job.
        """
        return self._lane.wait_for_job(timeout)


def _refuse(running: JobBase | None, queued: int) -> Exception:
    """Build the failure for a start that finds a job running and the queue full."""
    running_id = "another" if running is None else str(running.job_id)
    return RefreshJobRunningError(
        f"Refresh {running_id} is running and {queued} refreshes wait behind it; wait for one to end or stop one."
    )


__all__ = [
    "KEPT_ENDED_REFRESHES",
    "MAX_QUEUED_REFRESHES",
    "EventRecorder",
    "RefreshJob",
    "RefreshJobNotFoundError",
    "RefreshJobRunningError",
    "RefreshJobView",
    "RefreshJobs",
    "RefreshWork",
]
