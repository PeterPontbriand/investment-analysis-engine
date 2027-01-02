"""The application factory: the route table, the request checks and the error answers, assembled."""

import logging
import threading
from collections.abc import Callable, Collection
from dataclasses import replace
from uuid import UUID

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from investment_analysis_engine.api.authentication import (
    launch_token_authenticator,
    open_request_caller,
    peer_notice,
    service_authenticator,
)
from investment_analysis_engine.api.checks import ORIGIN_STATE_KEY, RequestChecks, add_cors_headers
from investment_analysis_engine.api.handlers import (
    Endpoint,
    PortfolioJobsOfServer,
    RefreshJobsOfServer,
    endpoint_for,
    error_response,
    operations,
)
from investment_analysis_engine.api.locale_negotiation import LocaleNegotiation, add_locale_headers, locale_of
from investment_analysis_engine.api.portfolio_documents import event_recorder as portfolio_event_recorder
from investment_analysis_engine.api.refresh_documents import event_recorder
from investment_analysis_engine.api.request_context import REQUEST_ID_HEADER, record_of, serving
from investment_analysis_engine.api.request_log import RequestLog, ServiceActivity
from investment_analysis_engine.api.responses import failure_of
from investment_analysis_engine.api.routes import ROUTES, RouteSpec
from investment_analysis_engine.api.workspace_header import WorkspaceHeader, add_workspace_headers
from investment_analysis_engine.application.backup_checks import NO_BACKUP_CHECKS, BackupChecker
from investment_analysis_engine.application.backup_copies import BackupCopyError
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.engine_host import HostStateUnreadableError, read_host
from investment_analysis_engine.application.forwarding import HostForwarder
from investment_analysis_engine.application.host_connection import active_connection
from investment_analysis_engine.application.host_move import HostSync
from investment_analysis_engine.application.jobs import JobLane
from investment_analysis_engine.application.portfolio_jobs import PortfolioJobs
from investment_analysis_engine.application.refresh import prepare_refresh
from investment_analysis_engine.application.refresh_jobs import MAX_QUEUED_REFRESHES, RefreshJobs
from investment_analysis_engine.application.scheduler import Scheduler, StartScheduledRefresh
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace.refresh import DEFAULT_WORKERS
from investment_analysis_engine.workspace.refresh_records import ORIGIN_SCHEDULE
from investment_analysis_engine.workspace.watchlists import WatchlistId

logger = logging.getLogger(__name__)

ENDPOINT_NOT_FOUND_MESSAGE = "No such endpoint, or the endpoint does not accept this method."
"""The message of a request to a path or method the API does not serve."""


def _not_found(_request: Request, exception: Exception) -> Response:
    """Answer an unrouted request, 404 or 405 as the router decided, with the failure envelope."""
    status = exception.status_code if isinstance(exception, HTTPException) else 404
    headers = dict(exception.headers) if isinstance(exception, HTTPException) and exception.headers else None
    return failure_of(FailureReasonCode.ENDPOINT_NOT_FOUND, ENDPOINT_NOT_FOUND_MESSAGE, status=status, headers=headers)


def _unexpected_of() -> Callable[[Request, Exception], Response]:
    """Return the handler of an exception raised outside an endpoint handler, which states the workspace too."""

    def handler(request: Request, exception: Exception) -> Response:
        record = record_of(request.scope)
        if record is None:
            response = _unexpected(request, exception)
        else:
            with serving(record):
                response = _unexpected(request, exception)
            response.headers[REQUEST_ID_HEADER] = record.request_id
        add_workspace_headers(response.headers, request.scope)
        return response

    return handler


def _unexpected(request: Request, exception: Exception) -> Response:
    """Answer an exception raised outside an endpoint handler with the fixed-message ``execution_error``.

    The server-error layer sends this answer outside both middleware, so it adds what they would have: the CORS headers
    when the checks had accepted an origin, and the locale the negotiation had chosen, in the order every response has.
    """
    response = error_response(exception)
    origin = request.scope.get("state", {}).get(ORIGIN_STATE_KEY)
    if isinstance(origin, str):
        add_cors_headers(response.headers, origin)
    add_locale_headers(response.headers, locale_of(request))
    return response


def _route(route: RouteSpec, endpoint: Endpoint) -> Route:
    """Build the route serving exactly the method the table declares, without the HEAD that Starlette adds to GET."""
    served = Route(route.path, endpoint, methods=[route.method])
    served.methods = {route.method}
    return served


def _origin_source(
    allowed_origins: Collection[str] | Callable[[], Collection[str]],
) -> Callable[[], Collection[str]]:
    """Return a function that gives the allowed origins: ``allowed_origins`` itself, or a fixed set of them."""
    if callable(allowed_origins):
        return allowed_origins
    fixed = frozenset(allowed_origins)
    return lambda: fixed


def _scheduled_start(jobs: RefreshJobsOfServer, gate: threading.Lock) -> StartScheduledRefresh:
    """Return the function that starts a scheduled refresh: it takes the gate, as a refresh a client starts does."""

    def start(context: ApplicationContext, watchlist_id: UUID) -> UUID:
        with gate:
            prepared = prepare_refresh(
                context,
                WatchlistId(watchlist_id),
                workers=DEFAULT_WORKERS,
                save=True,
                provider_check=context.settings.provider_check,
                origin=ORIGIN_SCHEDULE,
            )
            return jobs.start(context, prepared).refresh_id

    return start


def _uses_a_host(context: ApplicationContext) -> Callable[[], bool]:
    """Return the question the scheduler asks: whether local schedules pause.

    They pause while the apps use an Engine host, and on a host that another computer replaced.
    """

    def paused() -> bool:
        try:
            if read_host(context.settings.config_dir).replaced is not None:
                return True  # a replaced Engine host holds still until the user says what to do
            return active_connection(context.settings.config_dir) is not None
        except (BackupCopyError, HostStateUnreadableError) as exc:
            logger.warning("%s", exc)
            return False

    return paused


def create_app(  # noqa: PLR0913 - each argument is one part of the server the caller chose
    *,
    context: ApplicationContext,
    token: str,
    port: int,
    stop_server: Callable[[], None],
    allowed_origins: Collection[str] | Callable[[], Collection[str]] = (),
    clients: bool = False,
) -> Starlette:
    """Build the API application.

    Args:
        context: What every operation needs from its caller, read once at launch. The API never reads
            ``SEC_USER_AGENT``: only the user's name and email are sent to SEC.
        token: The launch token of ``ian serve``, which stands for the administrator with every scope; with
            ``clients``, the service's administrator credential, which opens client registration, the description and
            the stop only.
        port: The port the server listens on, which the ``Host`` check names.
        stop_server: Asks the server that runs the application to stop; ``POST /v1/service/stop`` calls it.
        allowed_origins: The origins, normalized by :func:`~investment_analysis_engine.api.origins.normalize_origin`,
            whose browsers may call the API, or a function that returns them for each request that names an origin;
            empty by default.
        clients: Whether registered clients' tokens are accepted, as the engine service accepts them.

    Returns:
        The ASGI application. It serves exactly the routes of the route table, and keeps one latest refresh job. With
        ``clients`` it also holds a scheduler, a backup checker and the Engine host job, which the caller starts and
        stops (see :func:`scheduler_of`, :func:`backup_checker_of` and :func:`host_sync_of`).
    """
    context = replace(context, environment_sec_identity=False)
    folder = context.settings.config_dir
    authenticate = service_authenticator(token, folder) if clients else launch_token_authenticator(token, folder)
    lane = JobLane(MAX_QUEUED_REFRESHES)  # one lane: a refresh and a portfolio analysis never run together
    refresh_jobs: RefreshJobsOfServer = RefreshJobs(event_recorder(), lane)
    portfolio_jobs: PortfolioJobsOfServer = PortfolioJobs(portfolio_event_recorder(), lane)
    activity = ServiceActivity()
    gate = threading.Lock()
    scheduler = (
        Scheduler(context, _scheduled_start(refresh_jobs, gate), paused=_uses_a_host(context)) if clients else None
    )
    backup_checker = BackupChecker(context.settings) if clients else None
    host_sync = HostSync(context.settings, port) if clients else None
    forwarder = HostForwarder(context.settings) if clients else None
    handlers = operations(
        refresh_jobs,
        stop_server,
        activity,
        gate,
        (lambda: None) if scheduler is None else scheduler.next_run,
        portfolio_jobs=portfolio_jobs,
        backup_checks=(lambda: NO_BACKUP_CHECKS) if backup_checker is None else backup_checker.report,
        forwarder=forwarder,
        busy=lane.is_busy,
    )
    app = Starlette(
        routes=[
            _route(route, endpoint_for(route, handlers[route.operation_id], context, forwarder)) for route in ROUTES
        ],
        middleware=[
            Middleware(RequestLog, activity=activity),
            Middleware(WorkspaceHeader),
            Middleware(LocaleNegotiation),
            Middleware(
                RequestChecks,
                authenticate=authenticate,
                port=port,
                allowed_origins=_origin_source(allowed_origins),
                open_caller=open_request_caller(folder) if clients else (lambda _method, _path: None),
                notice_peer=peer_notice(context.settings) if clients else (lambda _caller, _headers: False),
            ),
        ],
        exception_handlers={HTTPException: _not_found, Exception: _unexpected_of()},
    )
    app.router.redirect_slashes = False
    app.state.refresh_jobs = refresh_jobs
    app.state.scheduler = scheduler
    app.state.backup_checker = backup_checker
    app.state.host_sync = host_sync
    return app


def refresh_jobs_of(app: Starlette) -> RefreshJobsOfServer:
    """Return the latest refresh job holder of a server built by :func:`create_app`."""
    jobs = app.state.refresh_jobs
    assert isinstance(jobs, RefreshJobs)  # create_app sets it
    return jobs


def host_sync_of(app: Starlette) -> HostSync | None:
    """Return the Engine host job of a server built with ``clients``, or ``None`` when the server has none."""
    host_sync = app.state.host_sync
    assert host_sync is None or isinstance(host_sync, HostSync)  # create_app sets it
    return host_sync


def backup_checker_of(app: Starlette) -> BackupChecker | None:
    """Return the backup checker of a server built with ``clients``, or ``None`` when the server has none."""
    checker = app.state.backup_checker
    assert checker is None or isinstance(checker, BackupChecker)  # create_app sets it
    return checker


def scheduler_of(app: Starlette) -> Scheduler | None:
    """Return the scheduler of a server built by :func:`create_app` with ``clients``, or ``None`` when it has none."""
    scheduler = app.state.scheduler
    assert scheduler is None or isinstance(scheduler, Scheduler)  # create_app sets it
    return scheduler


__all__ = [
    "ENDPOINT_NOT_FOUND_MESSAGE",
    "backup_checker_of",
    "create_app",
    "host_sync_of",
    "refresh_jobs_of",
    "scheduler_of",
]
