"""The ``serve`` command: run the local HTTP interface until standard input closes.

The command validates its options, checks the database (a database that is not ready does not stop it: the server
then serves its description and the database care operations while every other endpoint answers with the database's
code), binds its own loopback socket, and hands that socket to uvicorn. It writes one JSON line holding the port and
the per-launch bearer token to standard output once uvicorn reports that it has started, and exits when standard input
reaches end of file, on Ctrl+C or on ``POST /v1/service/stop``. Every launch failure is a failure envelope on standard
output and exit code 1. :func:`run_server` and :func:`prepare_database` are shared with ``ian service run``.
"""

import json
import logging
import os
import secrets
import socket
import sys
import threading
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from contextlib import contextmanager
from types import FrameType
from typing import Annotated, NoReturn, Protocol

import typer
import uvicorn

from investment_analysis_engine.api.app import (
    backup_checker_of,
    create_app,
    lan_app_of,
    lan_status_of,
    refresh_jobs_of,
    scheduler_of,
)
from investment_analysis_engine.api.origins import normalize_origin
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.refresh import interrupt_unfinished_refreshes
from investment_analysis_engine.cli_database_target import file_backed_settings
from investment_analysis_engine.cli_lan_server import LanServer, lan_binding
from investment_analysis_engine.cli_support import operator_message, report_failure
from investment_analysis_engine.core.failure_classification import classify_failure
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.reporting.failure_envelope import failure_envelope

logger = logging.getLogger(__name__)

LOOPBACK_ADDRESS = "127.0.0.1"
"""The only address the server binds."""

MAX_PORT = 65535
"""The highest port number."""

GRACEFUL_SHUTDOWN_SECONDS = 5
"""How long a request in flight, and a refresh job running, may take to finish once the server is asked to stop."""

_STDIN_CHUNK = 4096


class _AnnouncingServer(uvicorn.Server):
    """A uvicorn server that runs a callback once its startup has completed, and another when it is asked to stop."""

    def __init__(
        self, config: uvicorn.Config, *, on_started: Callable[[], None], on_stopping: Callable[[], None]
    ) -> None:
        """Keep the callbacks that announce a completed startup and a request to stop."""
        super().__init__(config)
        self._on_started = on_started
        self._on_stopping = on_stopping

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        """Tell the callback that the server is stopping, then let uvicorn begin to stop (Ctrl+C or a signal)."""
        self._on_stopping()
        super().handle_exit(sig, frame)

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        """Start serving, then run the callback; a startup that failed does not announce."""
        await super().startup(sockets=sockets)
        if self.started:
            self._on_started()


def _fail(code: FailureReasonCode, message: str) -> NoReturn:
    """Write a launch failure's envelope to standard output and exit 1."""
    report_failure(failure_envelope(code, message), json_output=True)


@contextmanager
def _launch_failures() -> Iterator[None]:
    """Report an exception raised while launching as a failure envelope on standard output and exit 1.

    An exception that declares its own failure code keeps its message; any other is an ``execution_error`` with one
    fixed message, and its detail and traceback go to the log.
    """
    try:
        yield
    except (typer.Exit, typer.Abort):
        raise
    except Exception as exc:
        if isinstance(getattr(exc, "reason_code", None), FailureReasonCode):
            report_failure(
                failure_envelope(classify_failure(exc).reason_code, operator_message(exc), cause=exc), json_output=True
            )
        logger.exception("Unexpected failure while launching 'ian serve'.")
        _fail(FailureReasonCode.EXECUTION_ERROR, "serve failed unexpectedly.")


def allowed_origins(values: Sequence[str], *, parameter: str = "--allow-origin") -> tuple[str, ...]:
    """Return the normalized origins, rejecting any that is not ``scheme://host[:port]``.

    ``parameter`` names the option or argument the values came from, in a rejection.
    """
    origins: list[str] = []
    for value in values:
        canonical = normalize_origin(value)
        if canonical is None:
            raise InvalidParameterError(
                f"{parameter} {value!r} must be scheme://host or scheme://host:port, with no path; "
                "* and null are not accepted.",
                parameters=(parameter,),
            )
        origins.append(canonical)
    return tuple(dict.fromkeys(origins))


def bind_loopback(port: int) -> socket.socket:
    """Bind a listening socket on the loopback address, or exit 1 with ``port_unavailable``."""
    if not 0 <= port <= MAX_PORT:
        raise InvalidParameterError(f"--port must be between 0 and {MAX_PORT}.", parameters=("--port",))
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind((LOOPBACK_ADDRESS, port))
        listener.listen()
    except OSError as exc:
        listener.close()
        logger.warning("Could not bind %s:%d: %s", LOOPBACK_ADDRESS, port, exc)
        _fail(FailureReasonCode.PORT_UNAVAILABLE, f"Port {port} on {LOOPBACK_ADDRESS} is not available.")
    return listener


def _stop_when_stdin_closes(server: uvicorn.Server, on_stopping: Callable[[], None]) -> None:
    """Read standard input to its end, then tell the callback that the server is stopping and ask it to stop."""
    try:
        stream = getattr(sys.stdin, "buffer", None)
        if stream is not None:
            while stream.read(_STDIN_CHUNK):
                pass
    except (OSError, ValueError):
        logger.debug("Standard input could not be read; stopping the server.", exc_info=True)
    on_stopping()
    server.should_exit = True


class StoppableJobs(Protocol):
    """What the stop of the server needs from the refresh job: to cancel it, and to wait for its thread."""

    def begin_shutdown(self) -> None:
        """Cancel the job if it is running."""
        ...

    def wait_for_job(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job's thread to end; return whether it has."""
        ...


class _ShutdownClock:
    """Remembers when the server was first asked to stop, so the refresh job's grace runs beside uvicorn's.

    A refresh job gets :data:`GRACEFUL_SHUTDOWN_SECONDS` from the moment the stop begins, the same as a request in
    flight, so the grace is not spent after uvicorn's own.
    """

    def __init__(self, jobs: StoppableJobs, clock: Callable[[], float] = time.monotonic) -> None:
        """Keep the jobs whose cancellation a stop sets and the clock that times the grace."""
        self._jobs = jobs
        self._clock = clock
        self._lock = threading.Lock()
        self._began: float | None = None

    def begin(self) -> None:
        """Note that the server is stopping and set the running job's cancellation at once; later calls do nothing."""
        with self._lock:
            if self._began is not None:
                return
            self._began = self._clock()
        self._jobs.begin_shutdown()

    def remaining(self) -> float:
        """Return the seconds left of the grace; the whole of it if no stop was noted."""
        with self._lock:
            began = self._clock() if self._began is None else self._began
        return max(0.0, GRACEFUL_SHUTDOWN_SECONDS - (self._clock() - began))


def finish_refresh_job(jobs: StoppableJobs, shutdown: _ShutdownClock, *, exit_process: Callable[[int], object]) -> None:
    """Wait out the rest of the refresh job's grace; if the job's thread is still alive, end the process.

    A ``ThreadPoolExecutor`` worker holds up the interpreter's exit until its call returns, nothing times out a
    provider fetch, and a coordinator still alive at exit could save a run after the grace. So a job that has not
    ended is abandoned: one line says its unfinished jobs were not saved, logging is flushed and the process ends with
    ``exit_process(0)`` at once. A job that ended, or no job, does nothing.

    Args:
        jobs: The server's latest job.
        shutdown: When the stop began, which says how much of the grace is left.
        exit_process: Ends the process at once with an exit code, as ``os._exit`` does; a test supplies its own.
    """
    if jobs.wait_for_job(shutdown.remaining()):
        return
    logger.warning("The refresh did not finish before the server stopped; its unfinished jobs were not saved.")
    logging.shutdown()
    exit_process(0)


def _announce(port: int, token: str) -> None:
    """Write the ready line: the port and the token, as one line of JSON."""
    sys.stdout.write(json.dumps({"port": port, "token": token}, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def prepare_database(context: ApplicationContext) -> None:
    """Check the database once before the server starts, and end the refreshes an earlier process left unfinished.

    A server starts in every database state, so a client can always read the engine's description and use the
    database care operations. A database that is not ready is logged here, and every request that needs it answers
    with its ``database_*`` code. Unfinished refreshes are recorded as interrupted only when the database is ready.
    """
    try:
        with open_database(context):
            pass
    except DatabaseError as exc:
        if exc.reason is DatabaseReason.UPGRADE_REQUIRED:
            logger.warning("The database needs its one-time upgrade; serving only the database care operations.")
        else:
            logger.warning("The database is not ready (%s); serving only the database care operations.", exc.reason)
        return
    interrupted = interrupt_unfinished_refreshes(context)
    if interrupted:
        logger.warning(
            "%d refresh(es) of an earlier engine process did not end; they are recorded as interrupted.",
            interrupted,
        )


def run_server(  # noqa: PLR0913 - each argument is one independent part of a launch
    context: ApplicationContext,
    *,
    listener: socket.socket,
    token: str,
    allowed_origins: tuple[str, ...] | Callable[[], Collection[str]],
    on_started: Callable[[], None],
    stop_on_stdin_end: bool,
    on_stopped: Callable[[], None] = lambda: None,
    clients: bool = False,
) -> None:
    """Serve the API on ``listener`` until the server is asked to stop, then wait out the refresh job's grace.

    The server stops on Ctrl+C or a signal, on ``POST /v1/service/stop`` and, when ``stop_on_stdin_end`` is true, when
    standard input reaches end of file. ``listener`` is closed when the server has stopped.

    Args:
        context: What every operation needs.
        listener: The bound, listening loopback socket.
        token: The launch token of ``ian serve``, or, with ``clients``, the service's administrator credential.
        allowed_origins: The normalized origins whose pages may call the API, or a function that returns them for
            each request that names an origin.
        on_started: Runs once, when the server has started.
        stop_on_stdin_end: Whether the end of standard input stops the server, as ``ian serve`` does.
        on_stopped: Runs once, when the server has stopped listening and before the refresh job's grace is waited
            out, so it runs even when the process then ends at once.
        clients: Whether registered clients' tokens are accepted, as the engine service accepts them.
    """
    bound_port = int(listener.getsockname()[1])
    server_holder: list[uvicorn.Server] = []
    shutdown_holder: list[_ShutdownClock] = []

    def stop_server() -> None:
        shutdown_holder[0].begin()
        server_holder[0].should_exit = True

    app = create_app(
        context=context,
        token=token,
        port=bound_port,
        stop_server=stop_server,
        allowed_origins=allowed_origins,
        clients=clients,
        lan=lan_binding(context) if clients else None,
    )
    config = uvicorn.Config(
        app,
        log_config=None,
        access_log=False,
        server_header=False,
        lifespan="off",
        timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
    )
    jobs = refresh_jobs_of(app)
    scheduler = scheduler_of(app)
    backup_checker = backup_checker_of(app)
    lan_app = lan_app_of(app)
    lan_server = None
    if lan_app is not None:
        binding = lan_binding(context)
        assert binding is not None  # create_app built the application from this binding
        lan_server = LanServer(lan_app, binding, context.settings.config_dir, lan_status_of(app))
    shutdown = _ShutdownClock(jobs)
    server = _AnnouncingServer(config, on_started=on_started, on_stopping=shutdown.begin)
    shutdown_holder.append(shutdown)
    server_holder.append(server)
    if stop_on_stdin_end:
        threading.Thread(
            target=_stop_when_stdin_closes, args=(server, shutdown.begin), name="serve-stdin", daemon=True
        ).start()
    if scheduler is not None:
        scheduler.start()
    if backup_checker is not None:
        backup_checker.start()
    if lan_server is not None:
        lan_server.start()
    try:
        server.run(sockets=[listener])
    except KeyboardInterrupt:
        logger.info("Interrupted; the server has stopped.")
    finally:
        if lan_server is not None:
            lan_server.stop()
        if backup_checker is not None:
            backup_checker.stop()
        if scheduler is not None:
            scheduler.stop()
        listener.close()
        on_stopped()
    shutdown.begin()
    finish_refresh_job(jobs, shutdown, exit_process=os._exit)


def serve(
    *,
    port: Annotated[int, typer.Option("--port", help="Loopback port to listen on; 0 lets the system choose.")] = 0,
    allow_origin: Annotated[
        list[str] | None,
        typer.Option("--allow-origin", help="An origin allowed to call the API, as scheme://host[:port]; repeatable."),
    ] = None,
    database_url: Annotated[str | None, typer.Option(help="Override the configured SQLite target.")] = None,
) -> None:
    """Serve the read API on loopback until standard input closes.

    Once the server is listening it writes one JSON line holding the port and a bearer token to standard output.
    """
    with _launch_failures():
        origins = allowed_origins(allow_origin or [])
        selected = file_backed_settings(database_url)
        context = ApplicationContext(settings=selected)
        prepare_database(context)
        listener = bind_loopback(port)
    token = secrets.token_urlsafe(32)
    bound_port = int(listener.getsockname()[1])
    run_server(
        context,
        listener=listener,
        token=token,
        allowed_origins=origins,
        on_started=lambda: _announce(bound_port, token),
        stop_on_stdin_end=True,
    )


def register(app: typer.Typer) -> None:
    """Register the ``serve`` command on the root Typer app."""
    app.command(name="serve")(serve)


__all__ = [
    "GRACEFUL_SHUTDOWN_SECONDS",
    "LOOPBACK_ADDRESS",
    "allowed_origins",
    "bind_loopback",
    "finish_refresh_job",
    "prepare_database",
    "register",
    "run_server",
    "serve",
]
