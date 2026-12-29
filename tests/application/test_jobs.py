"""The job core: states, events, the shared lane and the registry of a kind, driven by a fake kind of job."""

import threading
from collections.abc import Callable
from uuid import UUID, uuid4

import pytest

from investment_analysis_engine.application.jobs import (
    Job,
    JobBase,
    JobLane,
    JobRegistry,
    JobState,
)

type Event = tuple[int, int]
"""What the test recorder builds: the sequence and the step."""


class _Work:
    """A fake kind's work: it runs ``steps`` steps, can wait at a gate, and counts what the job does about its life."""

    thread_name = "fake-job"

    def __init__(
        self,
        *,
        steps: int = 2,
        gate: threading.Event | None = None,
        entered: threading.Event | None = None,
        fail: bool = False,
        refuse_queue: bool = False,
    ) -> None:
        self.job_id = uuid4()
        self._steps = steps
        self._gate = gate
        self._entered = entered
        self._fail = fail
        self._refuse_queue = refuse_queue
        self.hooks: list[str] = []

    def initial_totals(self) -> int:
        return 0

    def totals_of(self, progress: int) -> int:
        return progress

    def run(self, cancellation: threading.Event, on_progress: Callable[[int], None]) -> str:
        if self._entered is not None:
            self._entered.set()
        if self._gate is not None:
            assert self._gate.wait(30)
        if self._fail:
            raise RuntimeError("the work failed")
        for step in range(1, self._steps + 1):
            if cancellation.is_set():
                return "cancelled"
            on_progress(step)
        return "done"

    def stopped_early(self, result: str) -> bool:
        return result == "cancelled"

    def unstarted_result(self) -> str:
        return "unstarted"

    def when_queued(self) -> None:
        if self._refuse_queue:
            raise RuntimeError("the queue record cannot be written")
        self.hooks.append("queued")

    def when_ended_in_queue(self) -> None:
        self.hooks.append("ended_in_queue")

    def when_failed(self) -> None:
        self.hooks.append("failed")

    def when_recording_failed(self) -> None:
        self.hooks.append("recording_failed")


type FakeJob = Job[Event, int, str, int]


class _NotFoundError(Exception):
    pass


class _FullError(Exception):
    pass


def _record(sequence: int, progress: int) -> tuple[Event, int]:
    return (sequence, progress), 10


def _registry(lane: JobLane, *, keep_ended: int = 1) -> JobRegistry[FakeJob]:
    return JobRegistry(
        lane,
        keep_ended,
        not_found=lambda job_id: _NotFoundError(str(job_id)),
        none_started=lambda: _NotFoundError("none started"),
    )


def _refuse(running: JobBase | None, queued: int) -> Exception:
    return _FullError(f"{running.job_id if running else None} {queued}")


def _job(
    registry: JobRegistry[FakeJob], work: _Work, record: Callable[[int, int], tuple[Event, int]] = _record
) -> FakeJob:
    return Job(work, record, registry.settle)


def _wait(condition: Callable[[], bool]) -> None:
    for _ in range(3000):
        if condition():
            return
        threading.Event().wait(0.01)
    raise AssertionError("the condition did not hold")


def _ended(job: FakeJob) -> None:
    _wait(lambda: not job.is_running())


def test_a_job_runs_records_its_events_and_completes() -> None:
    registry = _registry(JobLane(3))
    job = registry.start(_job(registry, _Work(steps=2)), _refuse)
    _ended(job)

    view = job.read(0, 1_000)
    assert view.state is JobState.COMPLETED
    assert view.result == "done"
    assert view.totals == 2
    assert [item.event for item in view.events] == [(1, 1), (2, 2)]
    assert (view.next_after, view.has_more, view.failure) == (2, False, None)
    assert job.read(1, 1_000).events[0].sequence == 2


def test_a_view_holds_events_to_the_budget_and_returns_at_least_one() -> None:
    registry = _registry(JobLane(3))
    job = registry.start(_job(registry, _Work(steps=3)), _refuse)
    _ended(job)

    first = job.read(0, 15)
    assert [item.sequence for item in first.events] == [1]
    assert first.has_more is True
    assert [item.sequence for item in job.read(first.next_after, 1_000).events] == [2, 3]


def test_work_that_raises_fails_the_job_and_runs_the_failure_hook() -> None:
    registry = _registry(JobLane(3))
    work = _Work(fail=True)
    job = registry.start(_job(registry, work), _refuse)
    _ended(job)

    view = job.read(0, 1_000)
    assert view.state is JobState.FAILED
    assert isinstance(view.failure, RuntimeError)
    assert work.hooks == ["failed"]


def test_an_event_that_cannot_be_built_fails_the_job_and_stops_the_work(caplog: pytest.LogCaptureFixture) -> None:
    registry = _registry(JobLane(3))
    work = _Work(steps=4)

    def record(sequence: int, progress: int) -> tuple[Event, int]:
        if sequence == 2:
            raise RuntimeError("cannot build event 2")
        return _record(sequence, progress)

    with caplog.at_level("ERROR"):
        job = registry.start(_job(registry, work, record), _refuse)
        _ended(job)

    view = job.read(0, 1_000)
    assert view.state is JobState.FAILED
    assert [item.sequence for item in view.events] == [1]
    assert work.hooks == ["recording_failed"]
    assert any("could not be recorded" in message.getMessage() for message in caplog.records)


def test_work_that_stops_early_makes_the_job_stopped() -> None:
    gate, entered = threading.Event(), threading.Event()
    registry = _registry(JobLane(3))
    job = registry.start(_job(registry, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)

    registry.stop(job.job_id)
    assert job.read(0, 10).state is JobState.STOPPING
    gate.set()
    _ended(job)
    assert job.read(0, 10).state is JobState.STOPPED
    assert job.read(0, 10).result == "cancelled"


def test_one_job_runs_at_a_time_and_the_rest_wait_in_order() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(3)
    registry = _registry(lane, keep_ended=3)
    first = registry.start(_job(registry, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)
    second_work, third_work = _Work(), _Work()
    second = registry.start(_job(registry, second_work), _refuse)
    third = registry.start(_job(registry, third_work), _refuse)

    running, waiting = lane.snapshot()
    assert running is first
    assert waiting == (second, third)
    assert second.read(0, 10).state is JobState.QUEUED
    assert second_work.hooks == ["queued"]
    gate.set()
    _wait(lambda: third.read(0, 10).state is JobState.COMPLETED)
    assert first.read(0, 10).state is JobState.COMPLETED
    assert registry.latest() is third
    _wait(lambda: not lane.is_busy())


def test_a_start_past_the_queue_is_refused_and_leaves_the_queue_as_it_was() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(1)
    registry = _registry(lane)
    first = registry.start(_job(registry, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)
    queued = registry.start(_job(registry, _Work()), _refuse)

    with pytest.raises(_FullError) as full:
        registry.start(_job(registry, _Work()), _refuse)
    assert str(first.job_id) in str(full.value)
    assert lane.snapshot()[1] == (queued,)
    gate.set()
    _wait(lambda: not lane.is_busy())


def test_a_queue_hook_that_raises_refuses_the_start() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(2)
    registry = _registry(lane)
    registry.start(_job(registry, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)

    with pytest.raises(RuntimeError, match="queue record"):
        registry.start(_job(registry, _Work(refuse_queue=True)), _refuse)
    assert lane.snapshot()[1] == ()
    gate.set()
    _wait(lambda: not lane.is_busy())


def test_stopping_a_queued_job_removes_it_and_it_never_runs() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(2)
    registry = _registry(lane)
    registry.start(_job(registry, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)
    waiting_work = _Work()
    waiting = registry.start(_job(registry, waiting_work), _refuse)

    stopped = registry.stop(waiting.job_id)
    assert stopped is waiting
    view = waiting.read(0, 10)
    assert (view.state, view.result, view.events) == (JobState.STOPPED, "unstarted", ())
    assert waiting_work.hooks == ["queued", "ended_in_queue"]
    assert lane.snapshot()[1] == ()
    gate.set()
    _wait(lambda: not lane.is_busy())
    assert waiting.read(0, 10).state is JobState.STOPPED


def test_a_registry_keeps_the_number_of_ended_jobs_it_is_given() -> None:
    lane = JobLane(2)
    registry = _registry(lane, keep_ended=2)
    jobs: list[FakeJob] = []
    for _ in range(3):
        job = registry.start(_job(registry, _Work()), _refuse)
        _ended(job)
        _wait(lambda: not lane.is_busy())
        jobs.append(job)
    _wait(lambda: _is_forgotten(registry, jobs[0].job_id))

    assert registry.get(jobs[1].job_id) is jobs[1]
    assert registry.get(jobs[2].job_id) is jobs[2]
    assert registry.latest() is jobs[2]


def _is_forgotten(registry: JobRegistry[FakeJob], job_id: UUID) -> bool:
    try:
        registry.get(job_id)
    except _NotFoundError:
        return True
    return False


def test_a_registry_with_no_job_has_no_latest_job() -> None:
    with pytest.raises(_NotFoundError, match="none started"):
        _registry(JobLane(1)).latest()


def test_two_kinds_share_one_lane_and_each_registry_knows_only_its_own_jobs() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(2)
    first_kind, second_kind = _registry(lane), _registry(lane)
    running = first_kind.start(_job(first_kind, _Work(gate=gate, entered=entered)), _refuse)
    assert entered.wait(30)
    waiting = second_kind.start(_job(second_kind, _Work()), _refuse)

    assert lane.is_busy()
    assert first_kind.owns(running)
    assert not second_kind.owns(running)
    assert second_kind.owns(waiting)
    assert not first_kind.owns(waiting)
    with pytest.raises(_NotFoundError):
        first_kind.get(waiting.job_id)
    gate.set()
    _wait(lambda: waiting.read(0, 10).state is JobState.COMPLETED)
    _wait(lambda: not lane.is_busy())


def test_a_shutdown_ends_the_queued_jobs_unstarted_and_stops_the_running_one() -> None:
    gate, entered = threading.Event(), threading.Event()
    lane = JobLane(3)
    registry = _registry(lane)
    running = registry.start(_job(registry, _Work(gate=gate, entered=entered, steps=5)), _refuse)
    assert entered.wait(30)
    waiting_work = _Work()
    waiting = registry.start(_job(registry, waiting_work), _refuse)

    lane.begin_shutdown()
    assert waiting.read(0, 10).state is JobState.STOPPED
    assert waiting_work.hooks == ["queued", "ended_in_queue"]
    assert running.read(0, 10).state is JobState.STOPPING
    gate.set()
    assert lane.wait_for_job(30) is True
    assert running.read(0, 10).state is JobState.STOPPED


def test_waiting_for_a_lane_that_began_no_job_answers_at_once() -> None:
    assert JobLane(1).wait_for_job(0.01) is True
