"""The sample build an API server keeps: one build running on its own thread, which a caller starts and follows.

Like the refresh job, it holds the latest build of one server; a build that has ended stays until a new one replaces
it or the sample is removed. A caller follows it by asking for a :meth:`SampleBuilds.view`.
"""

import logging
import threading
from dataclasses import dataclass
from enum import StrEnum

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample import build_sample
from investment_analysis_engine.application.sample_definition import SAMPLE_BUILD_STEPS
from investment_analysis_engine.application.workspaces import SampleBuildRunningError

logger = logging.getLogger(__name__)


class SampleBuildState(StrEnum):
    """Where a build is; a client treats a value it does not know as unfinished."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass(frozen=True)
class SampleBuildView:
    """A snapshot of a build: its state, its progress and, when it failed, the exception."""

    state: SampleBuildState
    completed_steps: int
    total_steps: int
    failure: Exception | None


class SampleBuilds:
    """The latest sample build of one server, and the one operation that replaces it."""

    def __init__(self) -> None:
        """Start with no build."""
        self._lock = threading.Lock()
        self._state: SampleBuildState | None = None
        self._completed = 0
        self._total = SAMPLE_BUILD_STEPS
        self._failure: Exception | None = None
        self._thread: threading.Thread | None = None

    def start(self, context: ApplicationContext) -> SampleBuildView:
        """Start a build, replacing the latest build if it has ended.

        Raises:
            SampleBuildRunningError: If a build is still running.
        """
        with self._lock:
            if self._state is SampleBuildState.RUNNING:
                raise SampleBuildRunningError("A sample build is already running; wait for it to end.")
            self._state = SampleBuildState.RUNNING
            self._completed = 0
            self._total = SAMPLE_BUILD_STEPS
            self._failure = None
            thread = threading.Thread(target=self._run, args=(context,), name="sample-build", daemon=True)
            self._thread = thread
            try:
                thread.start()
            except RuntimeError:
                self._state = None
                raise
            return self._snapshot()

    def _run(self, context: ApplicationContext) -> None:
        try:
            build_sample(context, self._on_step)
        except BaseException as exc:
            with self._lock:
                self._failure = exc if isinstance(exc, Exception) else RuntimeError("The sample build was interrupted.")
                self._state = SampleBuildState.FAILED
            if not isinstance(exc, Exception):
                raise
            return
        with self._lock:
            self._completed = self._total
            self._state = SampleBuildState.COMPLETED

    def _on_step(self, done: int, total: int) -> None:
        with self._lock:
            self._completed = done
            self._total = total

    def _snapshot(self) -> SampleBuildView:
        assert self._state is not None  # callers check
        return SampleBuildView(
            state=self._state, completed_steps=self._completed, total_steps=self._total, failure=self._failure
        )

    def view(self) -> SampleBuildView | None:
        """Return the latest build as it is now, or ``None`` when this server has not started one."""
        with self._lock:
            return None if self._state is None else self._snapshot()

    def is_running(self) -> bool:
        """Return whether a build is running."""
        with self._lock:
            return self._state is SampleBuildState.RUNNING

    def clear(self) -> None:
        """Forget an ended build, so a removed sample is not reported as a failed one."""
        with self._lock:
            if self._state is not SampleBuildState.RUNNING:
                self._state = None
                self._failure = None
                self._completed = 0
                self._total = SAMPLE_BUILD_STEPS

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the build's thread to end; return whether it has (true with none)."""
        with self._lock:
            thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()


__all__ = ["SampleBuildState", "SampleBuildView", "SampleBuilds"]
