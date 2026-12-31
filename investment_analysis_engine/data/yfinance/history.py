"""Let yfinance's errors reach the caller while a daily price history is read.

``yf.download`` catches every error and returns an empty frame, so a request limit, a lost connection and a changed
response all look like a ticker without data. ``Ticker.history`` raises them, but only while yfinance's
``debug.hide_exceptions`` setting is off. That setting is one value for the whole process, and turning it off would
also change the quote and company reads. The dictionary below turns it off for the calling thread only, and only
while a history is read.
"""

import contextlib
import threading
from collections.abc import Iterator

from yfinance.config import YfConfig

_HIDE_EXCEPTIONS = "hide_exceptions"


class _DebugOptions(dict[str, object]):
    """yfinance's debug options, in which a thread that reads a history sees ``hide_exceptions`` turned off."""

    def __init__(self, options: dict[str, object]) -> None:
        super().__init__(options)
        self.reading = threading.local()

    def get(self, key: str, default: object = None) -> object:
        """Return an option as this thread sees it."""
        if key == _HIDE_EXCEPTIONS and getattr(self.reading, "active", False):
            return False
        return super().get(key, default)


def _debug_options() -> _DebugOptions:
    """Return the per-thread debug options, installing them in yfinance's configuration on first use."""
    _ = YfConfig.debug  # makes yfinance load its defaults
    options = YfConfig.options["debug"]
    if not isinstance(options, _DebugOptions):
        options = _DebugOptions(options)
        YfConfig.options["debug"] = options
    return options


_OPTIONS = _debug_options()


@contextlib.contextmanager
def errors_raised() -> Iterator[None]:
    """Make yfinance raise its errors in the calling thread."""
    _OPTIONS.reading.active = True
    try:
        yield
    finally:
        _OPTIONS.reading.active = False


__all__ = ["errors_raised"]
