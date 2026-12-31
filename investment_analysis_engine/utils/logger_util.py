import atexit
import contextlib
import logging
import os
import re
import sys
import threading
import time
import traceback
import zipfile
from collections.abc import Iterator
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from queue import Queue
from types import TracebackType
from typing import ClassVar, Final, override

from investment_analysis_engine.config import (
    LOG_BACKUP_COUNT,
    LOG_ENCODING,
    LOG_FILE_NAME,
    LOG_MAX_BYTES,
    settings,
)

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# --- GLOBAL LOGGING SYSTEM STATE ---

_global_logging_initialized: bool = False
# Create a queue for logging records
_log_queue: Queue[logging.LogRecord] = Queue()
_listeners: list[QueueListener] = []
_fmt_str = "%(asctime)s | %(name)s | %(levelname)s | %(message)s"
_datefmt = "%Y-%m-%d %H:%M:%S"


# --- INTER-PROCESS LOCK ---
_LOCK_TIMEOUT_SECONDS: Final = 5.0
"""The longest wait for another process to finish its write or rotation."""

_LOCK_PAUSE_SECONDS: Final = 0.01
"""The pause between two attempts to take the lock."""


def _try_lock(descriptor: int) -> None:
    """Take the exclusive lock without waiting; raise ``OSError`` when another process holds it."""
    if sys.platform == "win32":
        os.lseek(descriptor, 0, os.SEEK_SET)
        msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextlib.contextmanager
def _log_lock(path: Path) -> Iterator[bool]:
    """Hold the lock that all processes of one log folder share, for the block.

    Yields ``False`` when the lock cannot be taken in time. The caller then writes its record but must not
    rotate. Closing the descriptor releases the lock.
    """
    descriptor: int | None = None
    held = False
    try:
        with contextlib.suppress(OSError):
            descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
        while descriptor is not None and not held:
            try:
                _try_lock(descriptor)
                held = True
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(_LOCK_PAUSE_SECONDS)
        yield held
    finally:
        if descriptor is not None:
            os.close(descriptor)


# --- CUSTOM CROSS-PLATFORM COMPRESSION FILE HANDLER ---
_RECORD_DATE: Final = re.compile(r"\d{4}-\d{2}-\d{2}(?= )")
"""The date that starts every line :data:`_fmt_str` writes."""


def _local_date(timestamp: float) -> str:
    """Return the local date of ``timestamp`` as ``YYYY-MM-DD``."""
    return time.strftime("%Y-%m-%d", time.localtime(timestamp))


class ThreadSafeSizeAwareTimedRotatingFileHandler(logging.FileHandler):
    """A file handler that several processes can share, and that rotates daily and by size.

    The engine service and each command write to the same file. Windows cannot rename a file that another process
    holds open, so the handler holds a lock shared by all processes while it writes, and closes the file before it
    releases the lock. Whether a new day has started is read from the file itself, so every process agrees.
    """

    _active_compression_threads: ClassVar[list[threading.Thread]] = []
    _shutdown_lock = threading.Lock()

    def __init__(
        self,
        filename: str,
        max_bytes: int,
        backup_count: int,
        encoding: str | None = None,
    ) -> None:
        """Initialize the handler with filename, maxBytes, and backupCount."""
        super().__init__(filename=filename, encoding=encoding, delay=True)
        self.maxBytes = max_bytes
        self.backupCount = backup_count
        self._lock_path = Path(self.baseFilename).with_suffix(".lock")
        self._failure_reported = False

    @override
    def emit(self, record: logging.LogRecord) -> None:
        """Rotate when due, write the record and close the file, all under the shared lock."""
        try:
            with _log_lock(self._lock_path) as locked:
                try:
                    if locked and self.should_rollover(record):
                        self.do_rollover()
                    super().emit(record)
                finally:
                    self._close_stream()
        except Exception:
            self.handleError(record)

    def _close_stream(self) -> None:
        """Close the file so that any process can rename it."""
        if self.stream:
            self.stream.close()
            self.stream = None

    def _start_date(self) -> str:
        """Return the local date of the first record in the current file."""
        with open(self.baseFilename, "rb") as handle:
            first = handle.read(11).decode("ascii", errors="replace")
        match = _RECORD_DATE.match(first)
        return match.group() if match else _local_date(os.path.getmtime(self.baseFilename))

    def should_rollover(self, record: logging.LogRecord) -> bool:
        """Determine if the log should be rolled over because of its size or because a new day has started."""
        if not os.path.exists(self.baseFilename):
            return False
        current_size = os.path.getsize(self.baseFilename)
        if current_size == 0:
            return False
        if self.maxBytes > 0 and current_size + len(self.format(record).encode("utf-8")) >= self.maxBytes:
            return True
        return self._start_date() < _local_date(record.created)

    def _safe_compress(self, source_path: str) -> None:
        """Safely compress a source file using threading to avoid blocking."""
        current_thread = threading.current_thread()
        try:
            if not os.path.exists(source_path):
                return
            zip_path = f"{source_path}.zip"
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(source_path, os.path.basename(source_path))
            os.remove(source_path)
        except Exception as e:
            # Delayed import to avoid circular dependency trees
            import sys  # noqa: PLC0415

            print(f"Error compressing log file {source_path}: {e}", file=sys.stderr)
        finally:
            with self._shutdown_lock:
                if current_thread in self._active_compression_threads:
                    self._active_compression_threads.remove(current_thread)

    def do_rollover(self) -> None:
        """Rename the current file after the day it started, then compress it and remove old backups.

        The caller holds the shared lock. A rename that fails, because a program outside this handler holds the
        file, is noted once in the log itself and tried again at the next record.
        """
        self._close_stream()
        if not os.path.exists(self.baseFilename) or os.path.getsize(self.baseFilename) == 0:
            return
        dst_file = f"{self.baseFilename}.{self._start_date()}"
        if os.path.exists(dst_file) or os.path.exists(f"{dst_file}.zip"):
            dst_file = self._get_unique_index_path(dst_file)
        try:
            os.rename(self.baseFilename, dst_file)
        except OSError as error:
            self._report_failure(error)
            return
        self._failure_reported = False
        thread = threading.Thread(target=self._safe_compress, args=(dst_file,), daemon=True)
        with self._shutdown_lock:
            self._active_compression_threads.append(thread)
        thread.start()
        if self.backupCount > 0:
            self.handle_backup_count()

    def _report_failure(self, error: OSError) -> None:
        """Write one warning about a failed rotation into the current file."""
        if self._failure_reported:
            return
        self._failure_reported = True
        warning = logging.LogRecord(
            __name__, logging.WARNING, __file__, 0, "Failed to rotate log file: %s", (error,), None
        )
        super().emit(warning)

    def _get_unique_index_path(self, base_target: str) -> str:
        """Get a unique index path for the log file."""
        index = 1
        while True:
            dst_file = f"{base_target}.{index}"
            if not os.path.exists(dst_file) and not os.path.exists(f"{dst_file}.zip"):
                return dst_file
            index += 1

    def handle_backup_count(self) -> None:
        """Handle the backup count by removing old log files if necessary."""
        dir_name, base_name = os.path.split(self.baseFilename)
        if not os.path.exists(dir_name):
            return
        all_files = os.listdir(dir_name)
        matches = []
        for f in all_files:
            if f.startswith(base_name) and f != base_name:
                full_path = os.path.join(dir_name, f)
                try:
                    matches.append((full_path, os.path.getmtime(full_path)))
                except OSError:
                    continue
        matches.sort(key=lambda x: x[1])
        if len(matches) > self.backupCount:
            for i in range(len(matches) - self.backupCount):
                with contextlib.suppress(OSError):
                    os.remove(matches[i][0])


# --- LIFECYCLE ROUTINES ---
def wait_for_log_compression_shutdown() -> None:
    """Block exits cleanly until background compression jobs finish."""
    with ThreadSafeSizeAwareTimedRotatingFileHandler._shutdown_lock:
        threads_to_join = list(ThreadSafeSizeAwareTimedRotatingFileHandler._active_compression_threads)
    for thread in threads_to_join:
        if thread.is_alive():
            thread.join(timeout=10.0)


def setup_global_logging() -> None:
    """
    Set up global logging.

    Called EXACTLY ONCE at the absolute entry point of the application.
    Routes every record from every logger, ours and third-party, at ``settings.log_level`` and above
    through a queue to one rotating log file. There is no console handler: nothing is written to
    standard output or standard error by logging.
    """
    # global boolean gate; needed to prevent double-initialization hooks from attaching to root loggers.
    global _global_logging_initialized  # noqa: PLW0603
    if _global_logging_initialized:
        return

    # 1. Base File Formatter (Plain Text)
    file_formatter = logging.Formatter(fmt=_fmt_str, datefmt=_datefmt, style="%")

    # 2. Instantiate File Handler
    settings.log_dir.mkdir(parents=True, exist_ok=True)
    file_path = settings.log_dir / LOG_FILE_NAME
    file_handler = ThreadSafeSizeAwareTimedRotatingFileHandler(
        filename=str(file_path),
        max_bytes=LOG_MAX_BYTES,
        backup_count=LOG_BACKUP_COUNT,
        encoding=LOG_ENCODING,
    )
    file_handler.setFormatter(file_formatter)

    # 3. Attach QueueListener to write the file asynchronously
    listener = QueueListener(_log_queue, file_handler, respect_handler_level=True)
    listener.start()
    _listeners.append(listener)

    # 4. Send every logger's records to the queue through the root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(settings.log_level)
    root_logger.addHandler(QueueHandler(_log_queue))

    # 5. REGISTER THE UNCAUGHT EXCEPTION HOOK
    sys.excepthook = handle_uncaught_exception

    # Handle worker thread exceptions cleanly across Windows, Mac, and Linux
    def handle_thread_exception(args: threading.ExceptHookArgs) -> None:
        """Intercept unhandled thread exceptions and route them to the central logger."""
        if args.exc_type and args.exc_value and args.exc_traceback:
            handle_uncaught_exception(args.exc_type, args.exc_value, args.exc_traceback)
        else:
            # Fallback for empty exception structures to ensure visibility
            logger = logging.getLogger("system.crash")
            logger.critical(f"Thread exception occurred in thread: {args.thread}")

    threading.excepthook = handle_thread_exception

    _global_logging_initialized = True


def teardown_global_logging() -> None:
    """Stop execution hooks, flush pipelines, and join file handles cleanly across test runs."""
    global _global_logging_initialized  # noqa: PLW0603

    # 1. Stop all background listener threads completely
    for listener in _listeners:
        if hasattr(listener, "stop"):
            listener.stop()
    _listeners.clear()

    # 2. Clear any lingering records in the queue safely
    if _log_queue:
        with contextlib.suppress(AttributeError), _log_queue.mutex:
            _log_queue.queue.clear()

    # 3. Force-flush and close all handlers attached to the root logger to release file locks
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        try:
            handler.flush()
        except Exception:
            pass
        finally:
            handler.close()
            root_logger.removeHandler(handler)

    # 4. Shutdown the rest of the log subsystem and wait for worker compression threads
    logging.shutdown()
    wait_for_log_compression_shutdown()

    # 5. RESET THE GATE: Allow subsequent tests to completely re-initialize the logging pipeline
    _global_logging_initialized = False


# Automatic hook registration to protect Docker containers on sudden SIGTERM
atexit.register(teardown_global_logging)


def handle_uncaught_exception(
    exc_type: type[BaseException],
    exc_value: BaseException,
    exc_traceback: TracebackType | None,
) -> None:
    """
    Intercept uncaught exceptions globally.

    Log them with full stack traces to the log file, then print the standard traceback on standard error,
    before the application finishes crashing.
    """
    # Don't log KeyboardInterrupt (Ctrl+C) as a scary system crash error
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    # Fetch the root logger or a generic system logger to dispatch the record
    logger = logging.getLogger("system.crash")

    # Format the traceback into a clean, human-readable multi-line string
    error_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))

    # Log the crash at CRITICAL level so it stands out visually
    logger.critical(f"Uncaught exception encountered:\n{error_msg}")

    # Logging writes only to the file, so show the user the traceback on standard error as Python would
    sys.__excepthook__(exc_type, exc_value, exc_traceback)
