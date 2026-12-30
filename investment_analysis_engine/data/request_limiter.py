"""One request limiter for each provider, shared by every engine process on the computer.

A provider's terms cap how fast one user may send requests. Several engine processes of one user (the service,
``ian serve`` and the command line) share one cap, so each provider's limiter keeps its state in a file in the data
folder. The state is one number: the time at which the next request may start. A caller reserves its start time under
a file lock, which spaces the requests of all processes evenly, and then waits for that time outside the lock.
"""

from __future__ import annotations

import errno
import logging
import os
import sys
import threading
import time
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Final

from investment_analysis_engine.core.clock import utc_now

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

_LOGGER = logging.getLogger(__name__)

LIMITER_FOLDER: Final = "limiters"
"""The folder of the data folder that holds one state file for each provider."""

_MAX_RESERVED_SECONDS: Final = 60.0
"""A reserved start time further ahead than this is a clock that moved back, so the reservation starts again."""

_LOCK_POLL_SECONDS: Final = 0.005
_LOCK_DEADLINE_SECONDS: Final = 5.0


def _epoch_seconds() -> float:
    """Return the shared wall-clock time in seconds since the epoch, which every process agrees on."""
    return utc_now().timestamp()


def limiter_state_path(data_dir: Path, provider_id: str) -> Path:
    """Return the state file of *provider_id*'s limiter in *data_dir*."""
    return data_dir / LIMITER_FOLDER / f"{provider_id}.state"


class RequestLimiter:
    """Spaces the requests of one provider at *requests_per_second* across every process that shares *state_file*.

    :meth:`wait_for_slot` never refuses a request: it makes the caller wait; :meth:`try_wait_for_slot` gives up when
    the wait would be too long. If the state file cannot be used (a read-only
    folder, for example), the limiter logs one warning and spaces only the requests of this process, so an analysis
    is not stopped by a limiter fault.
    """

    def __init__(
        self,
        state_file: Path,
        *,
        requests_per_second: float,
        clock: Callable[[], float] = _epoch_seconds,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        """Create the limiter; *clock* gives seconds since the epoch, which every process shares."""
        if requests_per_second <= 0:
            raise ValueError("requests_per_second must be positive.")
        self._state_file = state_file
        self._spacing = 1.0 / requests_per_second
        self._clock = clock
        self._sleep = sleep
        self._thread_lock = threading.Lock()
        self._local_next = 0.0
        self._warned = False

    def wait_for_slot(self) -> None:
        """Return when the caller may send one request, after waiting for its reserved start time."""
        self.try_wait_for_slot(float("inf"))

    def try_wait_for_slot(self, max_seconds: float) -> bool:
        """Wait for a slot no more than *max_seconds* ahead, or reserve nothing and return ``False``."""
        with self._thread_lock:
            try:
                start = self._reserve_shared(max_seconds)
            except OSError as error:
                self._warn(error)
                start = self._reserve(self._local_next)
                if start - self._clock() > max_seconds:
                    return False
                self._local_next = start + self._spacing
        if start is None:
            return False
        delay = start - self._clock()
        if delay > 0:
            self._sleep(delay)
        return True

    def _reserve(self, next_free: float) -> float:
        """Return the start time for a request, given the earliest free time recorded so far."""
        now = self._clock()
        if next_free - now > _MAX_RESERVED_SECONDS:
            next_free = now
        return max(now, next_free)

    def _reserve_shared(self, max_seconds: float) -> float | None:
        """Reserve a start time in the shared state file, holding its file lock only while it is read and written.

        Returns ``None``, and reserves nothing, when the start time is more than *max_seconds* ahead.
        """
        self._state_file.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(str(self._state_file) + ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        try:
            self._take_lock(descriptor)
            start = self._reserve(self._read_state())
            if start - self._clock() > max_seconds:
                return None
            self._state_file.write_text(repr(start + self._spacing), encoding="utf-8")
            return start
        finally:
            os.close(descriptor)  # closing the handle releases the lock, also after an exception

    def _read_state(self) -> float:
        """Return the recorded earliest free time, or 0 when the file is absent or does not hold a number."""
        try:
            return float(self._state_file.read_text(encoding="utf-8"))
        except (FileNotFoundError, ValueError):
            return 0.0

    def _take_lock(self, descriptor: int) -> None:
        """Take the exclusive lock on *descriptor*, polling until the deadline; raise ``OSError`` after it."""
        deadline = time.monotonic() + _LOCK_DEADLINE_SECONDS
        while True:
            try:
                if sys.platform == "win32":
                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError as error:
                if error.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK) or time.monotonic() >= deadline:
                    raise
                time.sleep(_LOCK_POLL_SECONDS)

    def _warn(self, error: OSError) -> None:
        """Log once that the shared state is not usable."""
        if not self._warned:
            self._warned = True
            _LOGGER.warning(
                "The request limiter state %s cannot be used (%s). Requests of this process are spaced alone.",
                self._state_file,
                error,
            )


def limited[**P, R](call: Callable[P, R], limiter: RequestLimiter) -> Callable[P, R]:
    """Return *call* so that each call first waits for a slot of *limiter*."""

    @wraps(call)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        limiter.wait_for_slot()
        return call(*args, **kwargs)

    return wrapper
