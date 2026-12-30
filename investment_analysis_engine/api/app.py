"""The application factory: the route table, the request checks and the error answers, assembled."""

import threading
from collections.abc import Callable, Collection
from dataclasses import replace
from typing import Any
from uuid import UUID

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from investment_analysis_engine.api.authentication import launch_token_authenticator, service_authenticator
from investment_analysis_engine.api.checks import ORIGIN_STATE_KEY, RequestChecks, add_cors_headers
from investment_analysis_engine.api.handlers import (
    Endpoint,
    PortfolioJobsOfServer,
    RefreshJobsOfServer,
    endpoint_for,
    error_response,
    operations,
)
from investment_analysis_engine.api.lan import LAN_OPERATIONS, LanBinding, LanChecks, LanStatusHolder
from investment_analysis_engine.api.locale_negotiation import LocaleNegotiation, add_locale_headers, locale_of
from investment_analysis_engine.api.portfolio_documents import event_recorder as portfolio_event_recorder
from investment_analysis_engine.api.refresh_documents import event_recorder
from investment_analysis_engine.api.request_context import REQUEST_ID_HEADER, record_of, serving
from investment_analysis_engine.api.request_log import RequestLog, ServiceActivity
from investment_analysis_engine.api.responses import failure_of
from investment_analysis_engine.api.routes import ROUTES, RouteSpec
from investment_analysis_engine.api.workspace_header import WorkspaceHeader, add_workspace_headers
from investment_analysis_engine.application.backup_checks import NO_BACKUP_CHECKS, BackupChecker
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group_backups import GroupSync
from investment_analysis_engine.application.jobs import JobLane
from investment_analysis_engine.application.portfolio_jobs import PortfolioJobs
from investment_analysis_engine.application.refresh import prepare_refresh
from investment_analysis_engine.application.refresh_jobs import MAX_QUEUED_REFRESHES, RefreshJobs
from investment_analysis_engine.application.scheduler import Scheduler, StartScheduledRefresh
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace.refresh import DEFAULT_WORKERS
from investment_analysis_engine.workspace.refresh_records import ORIGIN_SCHEDULE
from investment_analysis_engine.workspace.watchlists import WatchlistId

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


def create_app(  # noqa: PLR0913 - each argument is one part of the server the caller chose
    *,
    context: ApplicationContext,
    token: str,
    port: int,
    stop_server: Callable[[], None],
    allowed_origins: Collection[str] | Callable[[], Collection[str]] = (),
    clients: bool = False,
    lan: LanBinding | None = None,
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
        lan: The private address and port of the local network server, or ``None`` for a server with none. With it,
            the application also holds a second application for that server (see :func:`lan_app_of`).

    Returns:
        The ASGI application. It serves exactly the routes of the route table, and keeps one latest refresh job. With
        ``clients`` it also holds a scheduler, a backup checker and the group's backups job, which the caller starts
        and stops (see :func:`scheduler_of`, :func:`backup_checker_of` and :func:`group_sync_of`).
    """
    context = replace(context, environment_sec_identity=False)
    folder = context.settings.config_dir
    authenticate = service_authenticator(token, folder) if clients else launch_token_authenticator(token, folder)
    lan_status = LanStatusHolder()
    lane = JobLane(MAX_QUEUED_REFRESHES)  # one lane: a refresh and a portfolio analysis never run together
    refresh_jobs: RefreshJobsOfServer = RefreshJobs(event_recorder(), lane)
    portfolio_jobs: PortfolioJobsOfServer = PortfolioJobs(portfolio_event_recorder(), lane)
    activity = ServiceActivity()
    gate = threading.Lock()
    scheduler = Scheduler(context, _scheduled_start(refresh_jobs, gate)) if clients else None
    backup_checker = BackupChecker(context.settings) if clients else None
    group_sync = GroupSync(context.settings) if clients else None
    handlers = operations(
        refresh_jobs,
        stop_server,
        activity,
        gate,
        (lambda: None) if scheduler is None else scheduler.next_run,
        portfolio_jobs=portfolio_jobs,
        backup_checks=(lambda: NO_BACKUP_CHECKS) if backup_checker is None else backup_checker.report,
        lan_status=lan_status.get,
    )
    exception_handlers: dict[Any, Callable[[Request, Exception], Response]] = {
        HTTPException: _not_found,
        Exception: _unexpected_of(),
    }
    app = Starlette(
        routes=[_route(route, endpoint_for(route, handlers[route.operation_id], context)) for route in ROUTES],
        middleware=[
            Middleware(RequestLog, activity=activity),
            Middleware(WorkspaceHeader),
            Middleware(LocaleNegotiation),
            Middleware(
                RequestChecks, authenticate=authenticate, port=port, allowed_origins=_origin_source(allowed_origins)
            ),
        ],
        exception_handlers=exception_handlers,
    )
    app.router.redirect_slashes = False
    app.state.lan_status = lan_status
    app.state.lan_app = None
    if lan is not None:
        lan_app = Starlette(
            routes=[
                _route(route, endpoint_for(route, handlers[route.operation_id], context))
                for route in ROUTES
                if route.operation_id in LAN_OPERATIONS
            ],
            middleware=[
                Middleware(RequestLog, activity=activity),
                Middleware(WorkspaceHeader),
                Middleware(LocaleNegotiation),
                Middleware(LanChecks, host=lan.host, folder=folder),
            ],
            exception_handlers=exception_handlers,
        )
        lan_app.router.redirect_slashes = False
        app.state.lan_app = lan_app
    app.state.refresh_jobs = refresh_jobs
    app.state.scheduler = scheduler
    app.state.backup_checker = backup_checker
    app.state.group_sync = group_sync
    return app


def lan_app_of(app: Starlette) -> Starlette | None:
    """Return the application of the local network server of a server built with ``lan``, or ``None``."""
    lan_app = app.state.lan_app
    assert lan_app is None or isinstance(lan_app, Starlette)  # create_app sets it
    return lan_app


def lan_status_of(app: Starlette) -> LanStatusHolder:
    """Return the holder of what the local network server reports of itself."""
    holder = app.state.lan_status
    assert isinstance(holder, LanStatusHolder)  # create_app sets it
    return holder


def refresh_jobs_of(app: Starlette) -> RefreshJobsOfServer:
    """Return the latest refresh job holder of a server built by :func:`create_app`."""
    jobs = app.state.refresh_jobs
    assert isinstance(jobs, RefreshJobs)  # create_app sets it
    return jobs


def backup_checker_of(app: Starlette) -> BackupChecker | None:
    """Return the backup checker of a server built with ``clients``, or ``None`` when the server has none."""
    checker = app.state.backup_checker
    assert checker is None or isinstance(checker, BackupChecker)  # create_app sets it
    return checker


def group_sync_of(app: Starlette) -> GroupSync | None:
    """Return the job that makes and copies the group's backups, or ``None`` when the server has none."""
    group_sync = app.state.group_sync
    assert group_sync is None or isinstance(group_sync, GroupSync)  # create_app sets it
    return group_sync


def scheduler_of(app: Starlette) -> Scheduler | None:
    """Return the scheduler of a server built by :func:`create_app` with ``clients``, or ``None`` when it has none."""
    scheduler = app.state.scheduler
    assert scheduler is None or isinstance(scheduler, Scheduler)  # create_app sets it
    return scheduler


__all__ = [
    "ENDPOINT_NOT_FOUND_MESSAGE",
    "backup_checker_of",
    "create_app",
    "group_sync_of",
    "refresh_jobs_of",
    "scheduler_of",
]
