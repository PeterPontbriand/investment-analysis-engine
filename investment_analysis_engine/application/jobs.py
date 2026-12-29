"""The job core: work that runs on its own thread, one job at a time, with the rest waiting in a queue.

A kind of job (a refresh, for example) supplies a :class:`JobWork`: what runs, how its progress becomes totals, what its
result is and what it does when it is queued, stopped in the queue or failed. The core knows no kind. It holds the parts
that every kind shares:

* :class:`Job` runs one :class:`JobWork` on a daemon thread, records the events of its progress and answers a
  :class:`JobView` of it at any moment.
* :class:`JobLane` is the lane of one server: one job runs, the others wait in order of arrival, and a start past the
  queue's size is refused. Every kind of job on a server shares one lane, so the server runs one job at a time, whatever
  its kind.
* :class:`JobRegistry` is the view of one kind on the lane: it finds a job by its ID, knows the latest job and keeps the
  jobs that have ended, up to the number the kind chooses.

The jobs are generic over the event the caller keeps. A caller supplies the function that builds an event, and measures
its serialized size, from a progress event; it is called once per event, when the event is recorded, never on a view, so
a poll builds nothing and copies the recorded events; the caller's response encodes the events a poll returns. The core
never learns what an event is. An event that cannot be built fails the job: no more work is admitted, and when the work
returns the job is ``failed`` with that exception, keeping the events recorded before it.
"""

import logging
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

logger = logging.getLogger(__name__)


class JobState(StrEnum):
    """Where a job is: the vocabulary is open, so a client treats a value it does not know as unfinished.

    ``queued`` is the state of a job that waits for the job before it; it has recorded no event yet.
    """

    QUEUED = "queued"
    RUNNING = "running"
    STOPPING = "stopping"
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED = "failed"


type EventRecorder[EventT, ProgressT] = Callable[[int, ProgressT], tuple[EventT, int]]
"""Builds the event of a progress event, given its sequence number, and returns it with its serialized size in bytes."""


@dataclass(frozen=True)
class RecordedEvent[EventT]:
    """One recorded event: the caller's event, built once, and the size in bytes of its serialization."""

    sequence: int
    event: EventT
    size: int


@dataclass(frozen=True)
class JobView[EventT, ResultT, TotalsT]:
    """A consistent reading of a job at one moment.

    Attributes:
        job_id: The job's ID.
        state: Where the job is.
        totals: How much work the job admitted, finished and has still to admit, as its kind counts it.
        events: The recorded events after the requested sequence, up to the size budget.
        next_after: The last sequence in ``events``, or the requested one when there are none.
        has_more: Whether recorded events remain after ``events``.
        result: The job's result, for a job that completed or stopped (a job stopped in the queue has its kind's
            unstarted result); ``None`` otherwise.
        failure: The exception that ended a failed job; ``None`` otherwise.
    """

    job_id: UUID
    state: JobState
    totals: TotalsT
    events: tuple[RecordedEvent[EventT], ...]
    next_after: int
    has_more: bool
    result: ResultT | None
    failure: BaseException | None


class JobWork[ProgressT, ResultT, TotalsT](Protocol):
    """What a kind of job supplies: the work, and what the job does about it at each turn of its life."""

    @property
    def job_id(self) -> UUID:
        """The job's ID, which the kind chooses before the job exists."""

    @property
    def thread_name(self) -> str:
        """The name of the thread the work runs on."""

    def initial_totals(self) -> TotalsT:
        """Return the totals of a job that has done nothing yet."""

    def totals_of(self, progress: ProgressT) -> TotalsT:
        """Return the totals that a progress event reports."""

    def run(self, cancellation: threading.Event, on_progress: Callable[[ProgressT], None]) -> ResultT:
        """Run the work to its end, or until ``cancellation`` is set, and return its result.

        ``on_progress`` is called on the thread that calls this method.
        """

    def stopped_early(self, result: ResultT) -> bool:
        """Return whether the work stopped before it admitted all of its work, which makes the job ``stopped``."""

    def unstarted_result(self) -> ResultT:
        """Return the result of a job that was stopped in the queue before it began."""

    def when_queued(self) -> None:
        """Do what the kind does when the job waits in the queue; a failure refuses the start."""

    def when_ended_in_queue(self) -> None:
        """Do what the kind does when the job is stopped in the queue; a failure is logged."""

    def when_failed(self) -> None:
        """Do what the kind does when the work raised an exception; a failure is logged."""

    def when_recording_failed(self) -> None:
        """Do what the kind does when an event could not be built; a failure is logged."""


class JobBase:
    """What the lane and the registry need of a job, whatever its kind and its events.

    A subclass sets ``_state`` and ``_lock`` and implements the methods. The lane calls :meth:`bind` once, before
    :meth:`begin`.
    """

    def __init__(self, job_id: UUID, on_settled: Callable[["JobBase"], None]) -> None:
        """Keep the job's ID and the function that is called once the job's state is final.

        Args:
            job_id: The job's ID.
            on_settled: Called once, outside the lane's lock, with the job after its state is final, so that its kind
                can keep it as a job that has ended.
        """
        self._job_id = job_id
        self._on_settled = on_settled
        self._on_ended: Callable[[JobBase], None] | None = None

    @property
    def job_id(self) -> UUID:
        """The job's ID."""
        return self._job_id

    def bind(self, on_ended: Callable[["JobBase"], None]) -> None:
        """Keep the function the job calls on its own thread once its state is final; the lane sets it."""
        self._on_ended = on_ended

    def settled(self) -> None:
        """Tell the job's kind that the job's state is final, so that it can keep the job."""
        self._on_settled(self)

    def begin(self) -> None:
        """Start the job's thread; the job's state becomes ``running``. Call it once, on a queued job."""
        raise NotImplementedError

    def when_queued(self) -> None:
        """Do what the job's kind does when the job has to wait in the queue; a failure refuses the start."""
        raise NotImplementedError

    def end_in_queue(self) -> None:
        """End a queued job without running it; a job that is not queued is left as it is."""
        raise NotImplementedError

    def stop(self) -> None:
        """Ask the running work to stop admitting work; idempotent, and without effect on a job that has ended."""
        raise NotImplementedError

    def is_running(self) -> bool:
        """Whether the job's thread is alive."""
        raise NotImplementedError

    def is_queued(self) -> bool:
        """Whether the job waits in the queue."""
        raise NotImplementedError

    def has_not_ended(self) -> bool:
        """Whether the job's state is ``queued``, ``running`` or ``stopping``: a job that is still to end."""
        raise NotImplementedError

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job's thread to end; return whether it has."""
        raise NotImplementedError


class Job[EventT, ProgressT, ResultT, TotalsT](JobBase):
    """One job: its state, its recorded events and the thread it runs on.

    Every read and write of the job's state holds one lock; the work itself runs outside it. A job starts queued and
    runs when :meth:`begin` is called.
    """

    def __init__(
        self,
        work: JobWork[ProgressT, ResultT, TotalsT],
        record: EventRecorder[EventT, ProgressT],
        on_settled: Callable[[JobBase], None],
    ) -> None:
        """Keep what the job needs; nothing runs until :meth:`begin`.

        Args:
            work: The kind's work and its hooks.
            record: Builds each event and its size; see :data:`EventRecorder`.
            on_settled: See :class:`JobBase`.
        """
        super().__init__(work.job_id, on_settled)
        self._work = work
        self._record = record
        self._lock = threading.Lock()
        self._cancellation = threading.Event()
        self._state = JobState.QUEUED
        self._totals = work.initial_totals()
        self._events: list[RecordedEvent[EventT]] = []
        self._result: ResultT | None = None
        self._failure: BaseException | None = None
        self._recording_error: Exception | None = None
        self._thread = threading.Thread(target=self._run, name=work.thread_name, daemon=True)

    def begin(self) -> None:
        """Start the job's thread; the job's state becomes ``running``. Call it once, on a queued job."""
        with self._lock:
            self._state = JobState.RUNNING
        self._thread.start()

    def when_queued(self) -> None:
        """Run the kind's hook for a job that has to wait in the queue; a failure refuses the start."""
        self._work.when_queued()

    def end_in_queue(self) -> None:
        """End a queued job without running it: its state becomes ``stopped`` and its result is the unstarted one.

        The kind's hook for a job stopped in the queue runs after the state changes. A job that is not queued is left
        as it is.
        """
        with self._lock:
            if self._state is not JobState.QUEUED:
                return
            self._state = JobState.STOPPED
            self._result = self._work.unstarted_result()
        try:
            self._work.when_ended_in_queue()
        except Exception:
            logger.exception("The record of queued job %s could not be ended.", self.job_id)

    def is_running(self) -> bool:
        """Whether the job's thread is alive; the shutdown wait and cancellation use this."""
        return self._thread.is_alive()

    def is_queued(self) -> bool:
        """Whether the job waits in the queue."""
        with self._lock:
            return self._state is JobState.QUEUED

    def has_not_ended(self) -> bool:
        """Whether the job's state is ``queued``, ``running`` or ``stopping``: a job that is still to end.

        The state becomes final only after the work has returned, so the coordinator of an ended job is done even while
        its thread is still winding down.
        """
        with self._lock:
            return self._state in (JobState.QUEUED, JobState.RUNNING, JobState.STOPPING)

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job's thread to end; return whether it has.

        A job that has not begun has no thread to wait for, so it returns at once with the answer true.
        """
        if self._thread.ident is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def stop(self) -> None:
        """Ask the running work to stop admitting work; idempotent, and without effect on a job that has ended.

        A queued job is not stopped here: :meth:`JobRegistry.stop` removes it from the queue.
        """
        with self._lock:
            self._cancellation.set()
            if self._state is JobState.RUNNING:
                self._state = JobState.STOPPING

    def read(self, after: int, budget: int) -> JobView[EventT, ResultT, TotalsT]:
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
            return JobView(
                job_id=self.job_id,
                state=self._state,
                totals=self._totals,
                events=tuple(taken),
                next_after=taken[-1].sequence if taken else after,
                has_more=len(taken) < len(waiting),
                result=self._result,
                failure=self._failure,
            )

    def _on_progress(self, progress: ProgressT) -> None:
        """Record one progress event: build and size it once, and count it. It never raises.

        Only the work's coordinating thread calls this, so the next sequence is known without the lock, and the event
        is built before the lock is taken: a view never waits for a document to be built.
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
                logger.exception("An event could not be recorded; the job stops admitting work and will fail.")
        with self._lock:
            self._totals = self._work.totals_of(progress)
            if recorded is not None:
                self._events.append(recorded)

    def _run(self) -> None:
        """Run the work and settle the job's state; the one place a running job ends."""
        try:
            self._run_work()
        finally:
            if self._on_ended is not None:
                self._on_ended(self)

    def _run_work(self) -> None:
        """Run the work, then set the final state and, when the work could not report it, correct the kind's record."""
        try:
            result = self._work.run(self._cancellation, self._on_progress)
        except Exception as exc:
            logger.exception("The job failed.")
            with self._lock:
                self._failure = exc
                self._state = JobState.FAILED
            self._settle_record(self._work.when_failed)
            return
        with self._lock:
            if self._recording_error is not None:
                self._failure = self._recording_error
                self._state = JobState.FAILED
            else:
                self._result = result
                self._state = JobState.STOPPED if self._work.stopped_early(result) else JobState.COMPLETED
            failed = self._state is JobState.FAILED
        if failed:
            self._settle_record(self._work.when_recording_failed)

    def _settle_record(self, correct: Callable[[], None]) -> None:
        """Run ``correct``; a failure to write the kind's record is logged, as the job already failed."""
        try:
            correct()
        except Exception:
            logger.exception("The record of job %s could not be corrected.", self.job_id)


class JobLane:
    """The lane of one server: the job that runs, the queue behind it and the job that began last.

    One job runs at a time, whatever its kind. A job that starts while another runs waits in the queue, which holds at
    most ``max_queued`` jobs, and runs after the job before it ends, in order of arrival.
    """

    def __init__(self, max_queued: int) -> None:
        """Keep the size of the queue.

        Args:
            max_queued: The most jobs that wait in the queue; a start past it is refused, so the queue cannot grow
                without end.
        """
        self._max_queued = max_queued
        self._lock = threading.Lock()
        self._queue: deque[JobBase] = deque()
        self._running: JobBase | None = None
        self._begun: JobBase | None = None
        self._shutting_down = False

    def submit(self, job: JobBase, refuse: Callable[[JobBase | None, int], Exception]) -> None:
        """Run the job now when none runs, and queue it otherwise.

        A job that has to wait gets its kind's hook (:meth:`JobBase.when_queued`) before it joins the queue; an
        exception the hook raises refuses the start and leaves the queue as it was.

        Args:
            job: The job to run or queue.
            refuse: Builds the exception to raise when a job runs and the queue is full; it receives the job that runs
                and the size of the queue.

        Raises:
            Exception: What ``refuse`` builds, or what the job's hook raises.
        """
        with self._lock:
            job.bind(self._on_job_ended)
            if self._running is not None and not self._shutting_down:
                if len(self._queue) >= self._max_queued:
                    raise refuse(self._running, self._max_queued)
                job.when_queued()
                self._queue.append(job)
                return
            self._running = job
            self._begun = job
            job.begin()

    def withdraw(self, job: JobBase) -> bool:
        """Remove the job from the queue; return whether it was waiting there."""
        with self._lock:
            for waiting in self._queue:
                if waiting is job:
                    self._queue.remove(waiting)
                    return True
        return False

    def is_busy(self) -> bool:
        """Return whether a job has not ended: one runs or stops, or one waits in the queue."""
        with self._lock:
            return self._running is not None or bool(self._queue)

    def snapshot(self) -> tuple[JobBase | None, tuple[JobBase, ...]]:
        """Return the job that runs or stops, or ``None``, and the queued jobs in running order."""
        with self._lock:
            return self._running, tuple(self._queue)

    def begin_shutdown(self) -> None:
        """Stop the running job from admitting more work and end every queued job unstarted; the server is stopping."""
        with self._lock:
            self._shutting_down = True
            running = self._running
            waiting = list(self._queue)
            self._queue.clear()
        for job in waiting:
            job.end_in_queue()
        for job in waiting:
            job.settled()
        if running is not None and running.is_running():
            running.stop()

    def wait_for_job(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job that began last to end its thread; return whether it has.

        A job's state is final before its thread ends, so this waits for the thread: the answer is true with no job.
        """
        with self._lock:
            begun = self._begun
        return True if begun is None else begun.wait(timeout)

    def _on_job_ended(self, ended: JobBase) -> None:
        """Settle the end of the running job on its thread: begin the next job, then tell the ended job's kind."""
        with self._lock:
            if self._running is ended:
                self._running = None
            following = None if self._shutting_down or not self._queue else self._queue.popleft()
            if following is not None:
                self._running = following
                self._begun = following
                following.begin()
        ended.settled()


class JobRegistry[JobT: JobBase]:
    """The jobs of one kind on a lane: find a job by its ID, the latest job, and the jobs that have ended.

    A job that has ended stays among the last ``keep_ended`` jobs of its kind that ended; an older one is forgotten.
    """

    def __init__(
        self,
        lane: JobLane,
        keep_ended: int,
        not_found: Callable[[UUID], Exception],
        none_started: Callable[[], Exception],
    ) -> None:
        """Keep the lane and the rules of the kind.

        Args:
            lane: The lane the kind's jobs run on.
            keep_ended: How many jobs that have ended stay known.
            not_found: Builds the exception for a job ID that is not kept.
            none_started: Builds the exception for a server that has started no job of this kind.
        """
        self._lane = lane
        self._keep_ended = keep_ended
        self._not_found = not_found
        self._none_started = none_started
        self._lock = threading.Lock()
        self._jobs: dict[UUID, JobT] = {}
        self._ended: deque[JobT] = deque()
        self._latest: JobT | None = None

    def start(self, job: JobT, refuse: Callable[[JobBase | None, int], Exception]) -> JobT:
        """Start a job on the lane, or queue it when a job runs; the job is the latest job either way.

        Raises:
            Exception: What ``refuse`` builds when the queue is full, or what the job's queue hook raises.
        """
        with self._lock:
            self._lane.submit(job, refuse)
            self._jobs[job.job_id] = job
            self._latest = job
            return job

    def stop(self, job_id: UUID) -> JobT:
        """Stop the job with ``job_id``: remove it from the queue when it waits, else stop the running work.

        Idempotent, and without effect on a job that has ended.

        Raises:
            Exception: What ``not_found`` builds, if no job with that ID is kept.
        """
        job = self.get(job_id)
        if self._lane.withdraw(job):
            job.end_in_queue()
            job.settled()
        else:
            job.stop()
        return job

    def get(self, job_id: UUID) -> JobT:
        """Return the kept job with ``job_id``: the running job, a queued job or one of the jobs that ended.

        Raises:
            Exception: What ``not_found`` builds, if no such job is kept.
        """
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            raise self._not_found(job_id)
        return job

    def latest(self) -> JobT:
        """Return the latest job: the one started or queued most recently.

        Raises:
            Exception: What ``none_started`` builds, if the server has not started a job of this kind.
        """
        with self._lock:
            latest = self._latest
        if latest is None:
            raise self._none_started()
        return latest

    def owns(self, job: JobBase | None) -> bool:
        """Return whether ``job`` is one of this kind's kept jobs."""
        if job is None:
            return False
        with self._lock:
            return self._jobs.get(job.job_id) is job

    def settle(self, job: JobBase) -> None:
        """Keep an ended job among the last ``keep_ended`` that ended, and forget the one it pushes out.

        A job that is not this kind's, or that was kept already, is left as it is.
        """
        with self._lock:
            kept = self._jobs.get(job.job_id)
            if kept is None or kept is not job or any(item is kept for item in self._ended):
                return
            self._ended.append(kept)
            while len(self._ended) > self._keep_ended:
                self._jobs.pop(self._ended.popleft().job_id, None)


__all__ = [
    "EventRecorder",
    "Job",
    "JobBase",
    "JobLane",
    "JobRegistry",
    "JobState",
    "JobView",
    "JobWork",
    "RecordedEvent",
]
