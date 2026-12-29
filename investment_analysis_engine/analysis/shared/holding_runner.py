"""The holding runner: it runs one instrument analysis for each holding of a portfolio.

A portfolio strategy that needs per-holding evidence receives a runner at construction. The runner owns the plumbing
every such strategy needs: bounded concurrency, cancellation and one progress event for each finished holding. It does
not know what an instrument analysis is: the caller injects the function that runs one, so each instrument strategy's
own analyzer decides point-in-time, currency and provenance rules.
"""

import threading
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from typing import Final

DEFAULT_WORKERS: Final = 2
MAX_WORKERS: Final = 4
"""The most holdings analyzed at once, as for a refresh: the providers share one request limiter."""


@dataclass(frozen=True)
class HoldingProgress:
    """One finished holding.

    Attributes:
        position: The index of the holding in the order the caller gave.
        ticker: The holding's ticker.
        finished: The number of holdings finished so far, this one included.
        total: The number of holdings the run was asked to analyze.
    """

    position: int
    ticker: str
    finished: int
    total: int


@dataclass(frozen=True)
class HoldingRun[ResultT]:
    """What a run produced.

    Attributes:
        results: The result of each analyzed holding, by position; a holding that was never started is absent.
        stopped_early: Whether cancellation stopped the run before every holding was started.
    """

    results: dict[int, ResultT]
    stopped_early: bool


class HoldingRunner[ResultT]:
    """Run an injected per-ticker analysis for many tickers."""

    def __init__(self, analyze: Callable[[str], ResultT], *, workers: int = DEFAULT_WORKERS) -> None:
        """Take the analysis of one ticker and the number of holdings analyzed at once.

        Args:
            analyze: Runs the instrument analysis of one ticker and returns its typed result. It reports a provider
                failure in the result; an exception it raises is a defect and stops the run.
            workers: How many holdings run at once, from 1 to ``MAX_WORKERS``.
        """
        if not 1 <= workers <= MAX_WORKERS:
            raise ValueError(f"workers must be between 1 and {MAX_WORKERS}.")
        self._analyze = analyze
        self._workers = workers

    def run(
        self,
        tickers: Sequence[str],
        cancellation: threading.Event | None = None,
        on_progress: Callable[[HoldingProgress], None] | None = None,
    ) -> HoldingRun[ResultT]:
        """Analyze ``tickers`` with bounded concurrency.

        Once ``cancellation`` is set, no further holding starts; holdings already started finish. Progress is reported
        from the calling thread only, in the order the holdings finish.

        Raises:
            Exception: The first exception ``analyze`` raised, after the started holdings finish.
        """
        total = len(tickers)
        results: dict[int, ResultT] = {}
        pending: dict[Future[ResultT], int] = {}
        queue = iter(enumerate(tickers))
        failure: BaseException | None = None
        with ThreadPoolExecutor(max_workers=self._workers) as pool:

            def admit() -> None:
                if failure is not None or (cancellation is not None and cancellation.is_set()):
                    return
                item = next(queue, None)
                if item is not None:
                    pending[pool.submit(self._analyze, item[1])] = item[0]

            for _ in range(min(self._workers, total)):
                admit()
            while pending:
                done, _ = wait(pending, return_when=FIRST_COMPLETED)
                for future in done:
                    position = pending.pop(future)
                    error = future.exception()
                    if error is not None:
                        failure = failure or error
                        continue
                    results[position] = future.result()
                    if on_progress is not None:
                        on_progress(HoldingProgress(position, tickers[position], len(results), total))
                    admit()
        if failure is not None:
            raise failure
        return HoldingRun(results=results, stopped_early=len(results) < total)
