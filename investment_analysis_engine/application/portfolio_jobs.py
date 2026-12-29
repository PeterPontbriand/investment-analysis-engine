"""The portfolio analysis jobs: portfolio analyses that run on their own threads, on the same lane as refreshes.

A portfolio analysis job is one kind of job on the job core (:mod:`investment_analysis_engine.application.jobs`). This
module adds what only a portfolio analysis knows: the work a job runs, how its progress becomes totals, and the
failures and the view of the kind. The kind keeps no record in the database while it runs, because a portfolio analysis
has no partial result worth keeping: it saves one record when it completes, if the caller asked for that.

The jobs live in memory only. A server that restarts forgets them, and a poll then finds no job. The job's ID is the ID
the saved analysis has, chosen before the job starts.

:class:`PortfolioJobs` holds the jobs of one server. It shares one job lane (``JobLane``) with every other kind of
job, so a refresh and a portfolio analysis never run together. It keeps the latest :data:`KEPT_ENDED_PORTFOLIO_JOBS`
jobs that have ended.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Final
from uuid import UUID

from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.application.jobs import (
    Job,
    JobBase,
    JobLane,
    JobRegistry,
    JobState,
    RecordedEvent,
)
from investment_analysis_engine.core.failure_codes import FailureReasonCode

KEPT_ENDED_PORTFOLIO_JOBS: Final = 10
"""How many portfolio analysis jobs that have ended stay known, so a client that polls late still finds its job."""


class PortfolioJobNotFoundError(ValueError):
    """No portfolio analysis job with the given ID is kept: it never existed, or the server restarted since."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.PORTFOLIO_JOB_NOT_FOUND


class PortfolioJobRunningError(ValueError):
    """A job runs and the queue behind it is full; the server runs one job at a time, whatever its kind."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.PORTFOLIO_JOB_RUNNING


@dataclass(frozen=True)
class PortfolioTotals:
    """How far a portfolio analysis has come, counted in holdings.

    Attributes:
        total: The number of holdings the analysis reads. It is an estimate until the first holding finishes, and exact
            from then on.
        finished: The number of holdings read so far.
        remaining: The number of holdings not read yet; above zero after a stop.
    """

    total: int
    finished: int
    remaining: int


@dataclass(frozen=True)
class PortfolioOutcome:
    """What a portfolio analysis job returns.

    Attributes:
        result: The strategy's result, or ``None`` when a stop ended the analysis before it had one.
        saved: Whether the result was saved as a portfolio analysis record.
    """

    result: object | None
    saved: bool


type PortfolioExecution = Callable[[threading.Event, Callable[[HoldingProgress], None]], PortfolioOutcome]
"""Runs one prepared portfolio analysis: reads the holdings, calculates and saves when asked."""

type EventRecorder[EventT] = Callable[[int, HoldingProgress], tuple[EventT, int]]
"""Builds the event of a progress event, given its sequence number, and returns it with its serialized size in bytes."""


@dataclass(frozen=True)
class PortfolioJobView[EventT]:
    """A consistent reading of a portfolio analysis job at one moment.

    Attributes:
        portfolio_analysis_id: The analysis's ID, which is the job's.
        method_id: The strategy's method identifier.
        origin: What started the analysis: ``api`` or the name a client gave.
        save: Whether the analysis is saved when it completes.
        state: Where the job is.
        totals: How many holdings the analysis reads, has read and has still to read.
        events: The recorded events after the requested sequence, up to the size budget.
        next_after: The last sequence in ``events``, or the requested one when there are none.
        has_more: Whether recorded events remain after ``events``.
        outcome: The job's outcome, for a job that completed or stopped; ``None`` otherwise.
        failure: The exception that ended a failed job; ``None`` otherwise.
    """

    portfolio_analysis_id: UUID
    method_id: str
    origin: str
    save: bool
    state: JobState
    totals: PortfolioTotals
    events: tuple[RecordedEvent[EventT], ...]
    next_after: int
    has_more: bool
    outcome: PortfolioOutcome | None
    failure: BaseException | None


class PortfolioWork:
    """What a portfolio analysis job runs; the kind keeps no record, so each hook of the job's life does nothing."""

    thread_name = "portfolio-analysis-job"

    def __init__(self, portfolio_analysis_id: UUID, holdings: int, execute: PortfolioExecution) -> None:
        """Keep the analysis's ID, the estimate of its holdings and the function that runs it."""
        self._job_id = portfolio_analysis_id
        self._holdings = holdings
        self._execute = execute

    @property
    def job_id(self) -> UUID:
        """The analysis's ID, which is the job's."""
        return self._job_id

    def initial_totals(self) -> PortfolioTotals:
        """Return the totals of an analysis that has read nothing: every holding still to be read."""
        return PortfolioTotals(total=self._holdings, finished=0, remaining=self._holdings)

    def totals_of(self, progress: HoldingProgress) -> PortfolioTotals:
        """Return the totals that a progress event reports."""
        return PortfolioTotals(
            total=progress.total, finished=progress.finished, remaining=progress.total - progress.finished
        )

    def run(self, cancellation: threading.Event, on_progress: Callable[[HoldingProgress], None]) -> PortfolioOutcome:
        """Run the analysis with its cancellation and progress callback."""
        return self._execute(cancellation, on_progress)

    def stopped_early(self, result: PortfolioOutcome) -> bool:
        """Return whether a stop ended the analysis before it had a result, which makes the job ``stopped``."""
        return result.result is None

    def unstarted_result(self) -> PortfolioOutcome:
        """Return the outcome of an analysis that was stopped in the queue: no result, nothing saved."""
        return PortfolioOutcome(result=None, saved=False)

    def when_queued(self) -> None:
        """Do nothing: the kind keeps no record while a job waits."""

    def when_ended_in_queue(self) -> None:
        """Do nothing: a job stopped in the queue leaves no record."""

    def when_failed(self) -> None:
        """Do nothing: a failed job leaves no record; the job's failure says why."""

    def when_recording_failed(self) -> None:
        """Do nothing: an event that could not be built leaves no record to mark."""


class PortfolioJob[EventT](Job[EventT, HoldingProgress, PortfolioOutcome, PortfolioTotals]):
    """One portfolio analysis job: its state, its recorded events and the thread it runs on."""

    def __init__(  # noqa: PLR0913 - each argument is one part of the job
        self,
        portfolio_analysis_id: UUID,
        *,
        method_id: str,
        origin: str,
        save: bool,
        holdings: int,
        execute: PortfolioExecution,
        record: EventRecorder[EventT],
        on_settled: Callable[[JobBase], None],
    ) -> None:
        """Keep what the job needs; nothing runs until the lane begins it."""
        super().__init__(PortfolioWork(portfolio_analysis_id, holdings, execute), record, on_settled)
        self._method_id = method_id
        self._origin = origin
        self._save = save

    @property
    def portfolio_analysis_id(self) -> UUID:
        """The analysis's ID, which is the job's."""
        return self.job_id

    def view(self, after: int, budget: int) -> PortfolioJobView[EventT]:
        """Return the job as it is now, with the events after the sequence ``after``, up to ``budget`` bytes."""
        reading = self.read(after, budget)
        return PortfolioJobView(
            portfolio_analysis_id=reading.job_id,
            method_id=self._method_id,
            origin=self._origin,
            save=self._save,
            state=reading.state,
            totals=reading.totals,
            events=reading.events,
            next_after=reading.next_after,
            has_more=reading.has_more,
            outcome=reading.result,
            failure=reading.failure,
        )


class PortfolioJobs[EventT]:
    """The portfolio analysis jobs of one server, which run on a lane that other kinds of job share."""

    def __init__(self, record: EventRecorder[EventT], lane: JobLane) -> None:
        """Keep the event recorder and the lane the jobs run on."""
        self._record = record
        self._lane = lane
        self._registry: JobRegistry[PortfolioJob[EventT]] = JobRegistry(
            lane,
            KEPT_ENDED_PORTFOLIO_JOBS,
            not_found=lambda portfolio_analysis_id: PortfolioJobNotFoundError(
                f"No portfolio analysis job with ID {portfolio_analysis_id} is kept."
            ),
            none_started=lambda: PortfolioJobNotFoundError("This server has not started a portfolio analysis job."),
        )

    def start(  # noqa: PLR0913 - each argument is one part of the job
        self,
        portfolio_analysis_id: UUID,
        *,
        method_id: str,
        origin: str,
        save: bool,
        holdings: int,
        execute: PortfolioExecution,
    ) -> PortfolioJob[EventT]:
        """Start a job for a prepared analysis, or queue it when a job runs.

        Raises:
            PortfolioJobRunningError: If a job runs and the queue is full.
        """
        job: PortfolioJob[EventT] = PortfolioJob(
            portfolio_analysis_id,
            method_id=method_id,
            origin=origin,
            save=save,
            holdings=holdings,
            execute=execute,
            record=self._record,
            on_settled=self._registry.settle,
        )
        return self._registry.start(job, _refuse)

    def stop(self, portfolio_analysis_id: UUID) -> PortfolioJob[EventT]:
        """Stop the job: remove it from the queue when it waits, else stop the running analysis; idempotent.

        Raises:
            PortfolioJobNotFoundError: If no job with that ID is kept.
        """
        return self._registry.stop(portfolio_analysis_id)

    def get(self, portfolio_analysis_id: UUID) -> PortfolioJob[EventT]:
        """Return the kept job with that ID.

        Raises:
            PortfolioJobNotFoundError: If no such job is kept.
        """
        return self._registry.get(portfolio_analysis_id)


def _refuse(running: JobBase | None, queued: int) -> Exception:
    """Build the failure for a start that finds a job running and the queue full."""
    running_id = "another job" if running is None else f"Job {running.job_id}"
    return PortfolioJobRunningError(
        f"{running_id} is running and {queued} jobs wait behind it; wait for one to end or stop one."
    )


__all__ = [
    "KEPT_ENDED_PORTFOLIO_JOBS",
    "EventRecorder",
    "PortfolioExecution",
    "PortfolioJob",
    "PortfolioJobNotFoundError",
    "PortfolioJobRunningError",
    "PortfolioJobView",
    "PortfolioJobs",
    "PortfolioOutcome",
    "PortfolioTotals",
    "PortfolioWork",
]
