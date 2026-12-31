"""Stop asking a data source that keeps failing, for the rest of one batch of analyses.

A refresh gives one breaker to every client it builds for a provider. More requests cannot help a service that is
down or has changed, and they can make a request limit worse.
"""

import threading
from collections.abc import Callable

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError

FAILURES_BEFORE_TEST_REQUEST = 3
"""How many requests must fail in a row, for a reason other than ``no_data``, before the source is tested."""


class RequestBreaker:
    """Counts one provider's failures in a row and refuses further requests once a test request has failed too."""

    def __init__(self, provider_id: str, *, test_fails: Callable[[], bool]) -> None:
        """Start closed.

        Args:
            provider_id: The provider whose requests are counted.
            test_fails: Makes, or recalls, one test request and returns whether it failed. It is called only after
                :data:`FAILURES_BEFORE_TEST_REQUEST` failures in a row.
        """
        self._provider_id = provider_id
        self._test_fails = test_fails
        self._lock = threading.Lock()
        self._failures = 0
        self._refusal: ProviderFailureKind | None = None

    def admit(self) -> None:
        """Let a request through, or refuse it.

        Raises:
            DataFetchError: Once the breaker is open, of the kind of the failure that opened it.
        """
        with self._lock:
            kind = self._refusal
        if kind is not None:
            raise DataFetchError(
                f"Not asked: {self._provider_id} kept failing earlier in this refresh.",
                kind=kind,
                provider_id=self._provider_id,
            )

    def succeeded(self) -> None:
        """Record a request the provider answered."""
        with self._lock:
            self._failures = 0

    def failed(self, kind: ProviderFailureKind | None) -> None:
        """Record a failed request; ``no_data`` is an answer, so it ends a row of failures."""
        with self._lock:
            if kind is None or kind is ProviderFailureKind.NO_DATA:
                self._failures = 0
                return
            self._failures += 1
            if self._failures < FAILURES_BEFORE_TEST_REQUEST or self._refusal is not None:
                return
        # The test request runs outside the lock, so other jobs are not held while it waits.
        if self._test_fails():
            with self._lock:
                self._refusal = kind


__all__ = ["FAILURES_BEFORE_TEST_REQUEST", "RequestBreaker"]
