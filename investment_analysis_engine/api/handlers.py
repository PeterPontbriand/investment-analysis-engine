"""The endpoint handlers: each reads its parameters, calls one application operation and returns a document.

A handler is a plain function, so Starlette runs it in its thread pool; each operation opens its own database
connection, as every application operation does. Failures never escape a handler: they leave as failure envelopes.
"""

import logging
import re
import threading
from collections.abc import Awaitable, Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from uuid import UUID

from pydantic import BaseModel, ConfigDict, JsonValue
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import FileResponse, Response

from investment_analysis_engine.api.checks import CALLER_STATE_KEY
from investment_analysis_engine.api.client_header import record_client
from investment_analysis_engine.api.documents import (
    AnalysisDocument,
    OpenApiDocument,
    ServiceStopDocument,
    build_analysis_text_document,
    build_info_document,
    build_portfolio_strategies_document,
    build_replay_text_document,
    build_strategies_document,
    installed_engine_version,
)
from investment_analysis_engine.api.help_documents import (
    build_help_document_document,
    build_help_index_document,
    build_help_references_document,
    build_help_term_document,
)
from investment_analysis_engine.api.locale_negotiation import locale_of
from investment_analysis_engine.api.openapi import openapi_description
from investment_analysis_engine.api.origins import normalize_origin
from investment_analysis_engine.api.portfolio_documents import (
    PortfolioEventDocument,
    PortfolioJobDocument,
    build_portfolio_analysis_document,
    build_portfolio_job_document,
)
from investment_analysis_engine.api.refresh_documents import (
    RefreshEventDocument,
    RefreshJobDocument,
    build_job_document,
)
from investment_analysis_engine.api.request_bodies import (
    MAX_REQUEST_BODY_BYTES,
    AddEntriesRequest,
    AnalysisRequest,
    ClientRegistrationRequest,
    ClientScopesRequest,
    ConfirmJoinRequest,
    CreateGroupRequest,
    EraseRequest,
    GroupListeningRequest,
    JoinGroupRequest,
    PairingDecisionRequest,
    PairingHelloRequest,
    PairingResultRequest,
    PairingRevealRequest,
    PortfolioAnalysisRequest,
    RefreshRequest,
    RemoveMethodRequest,
    RemoveTickersRequest,
    RequestBody,
    RestoreRequest,
    ScheduleRequest,
    StopRequest,
    UserRequest,
    WatchlistNameRequest,
    WorkspaceRequest,
    read_body,
    read_json_object,
    read_request,
)
from investment_analysis_engine.api.request_log import ServiceActivity
from investment_analysis_engine.api.responses import (
    DescribedFailure,
    document_response,
    failure_response,
)
from investment_analysis_engine.api.routes import (
    DEFAULT_AFTER,
    DEFAULT_RUNS_LIMIT,
    DEFAULT_RUNS_OFFSET,
    TEXT_MODES,
    RouteSpec,
)
from investment_analysis_engine.api.selection_forms import (
    build_portfolio_selection_form_document,
    build_selection_form_document,
)
from investment_analysis_engine.api.service_documents import build_engine_status
from investment_analysis_engine.api.workspace_header import WORKSPACE_HEADER, record_workspace
from investment_analysis_engine.application.analysis import analyze
from investment_analysis_engine.application.backup_checks import BackupChecksReport
from investment_analysis_engine.application.clients import (
    Caller,
    ScopeNotGrantedError,
    build_client_document,
    build_client_list_document,
    build_registered_document,
    change_client_scopes,
    clients_of,
    register_client,
    remove_client,
)
from investment_analysis_engine.application.company_about import get_company_about, lookup_company_about
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.database_care import (
    DatabaseCareStatus,
    OperationInProgressError,
    backups,
    build_backup_document,
    build_backup_list_document,
    build_database_status_document,
    build_upgrade_document,
    database_status,
    erase,
    make_backup,
    remove_backup,
    restore,
    upgrade,
)
from investment_analysis_engine.application.database_identity import follow_database_identity
from investment_analysis_engine.application.diagnostics import build_diagnostic_report
from investment_analysis_engine.application.entry_check import add_watchlist_entries_checked
from investment_analysis_engine.application.exchange_rates import look_up_exchange_rates
from investment_analysis_engine.application.failures import SavingFailureError, describe_failure
from investment_analysis_engine.application.group import (
    DEFAULT_LISTEN_PORT,
    PairingFailedError,
    certificate_fingerprint,
    create_group,
    leave_group,
    prepare_to_add_a_computer,
    read_group,
    remove_member,
    require_group,
    set_listening,
)
from investment_analysis_engine.application.group_backups import build_group_backup_list, build_group_state
from investment_analysis_engine.application.group_documents import (
    LanStatus,
    build_group_document,
    build_member_document,
)
from investment_analysis_engine.application.group_join import PendingJoin, collect_join, start_join
from investment_analysis_engine.application.group_pairing import (
    REFUSED_MESSAGE,
    accept_reveal,
    answer_hello,
    answer_result,
    decide,
    parse_hex,
)
from investment_analysis_engine.application.instrument_profiles import (
    get_instrument_profile,
    lookup_instrument_profile,
)
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.portfolio_analyses import (
    execute_portfolio_analysis,
    get_portfolio_analysis,
    get_portfolio_analysis_record,
    list_portfolio_analyses,
    prepare_portfolio_analysis,
)
from investment_analysis_engine.application.portfolio_jobs import PortfolioJob, PortfolioJobs, PortfolioJobView
from investment_analysis_engine.application.portfolio_selections import portfolio_descriptor
from investment_analysis_engine.application.prices import look_up_prices
from investment_analysis_engine.application.refresh import (
    RefreshEntries,
    RefreshEntry,
    RefreshTarget,
    prepare_refresh,
)
from investment_analysis_engine.application.refresh_jobs import (
    RefreshJob,
    RefreshJobs,
    RefreshJobView,
)
from investment_analysis_engine.application.runs import (
    RefreshQueryNames,
    RunQueryNames,
    build_refresh_query,
    build_run_query,
    compare_refresh_runs,
    declared_method_id,
    get_refresh_summary,
    get_run_overview,
    get_run_record,
    list_refreshes,
    list_runs,
    parse_refresh_id,
    replay_run_document,
    replay_run_marked_text,
)
from investment_analysis_engine.application.sample_documents import build_workspace_document, build_workspaces_document
from investment_analysis_engine.application.schedules import (
    get_schedule,
    list_schedules,
    remove_schedule,
    set_schedule,
)
from investment_analysis_engine.application.sec_identity import sec_identity_configured
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.application.service_store import ServiceStoreUnreadableError, load_store
from investment_analysis_engine.application.users import build_user_document, set_name_and_email
from investment_analysis_engine.application.watchlists import (
    PageQueryNames,
    check_page,
    create_watchlist,
    delete_watchlist,
    get_watchlist_entries,
    get_watchlist_summary,
    list_watchlists,
    remove_watchlist_entry_by_id,
    remove_watchlist_method,
    remove_watchlist_tickers,
    rename_watchlist,
)
from investment_analysis_engine.application.workspaces import (
    WorkspaceSwitchRefusedError,
    create_workspace,
    delete_workspace,
    resolve_workspace,
    workspace_status,
)
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_classification import classify_failure
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.database_identity import read_database_facts
from investment_analysis_engine.data.repositories.fetched_backups import offered_file
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind
from investment_analysis_engine.help.bundle import load_help_bundle
from investment_analysis_engine.help.locales import DEFAULT_LOCALE
from investment_analysis_engine.reporting.documents.company_about import build_company_about_document
from investment_analysis_engine.reporting.documents.exchange_rates import build_exchange_rates_document
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.reporting.documents.instrument_profile import build_instrument_profile_document
from investment_analysis_engine.reporting.documents.prices import build_prices_document
from investment_analysis_engine.reporting.failure_envelope import failure_envelope
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.reporting.replay_inputs import TextPresentationMode
from investment_analysis_engine.workspace.strategy_types import SelectionMember
from investment_analysis_engine.workspace.watchlists import WATCHLIST_PAGE_DEFAULT_LIMIT, WatchlistId
from investment_analysis_engine.workspace_documents.group import (
    GroupDocument,
    JoinStartedDocument,
    JoinStateDocument,
    PairingWindowDocument,
)
from investment_analysis_engine.workspace_documents.portfolio_analyses import (
    build_portfolio_analyses_list_document,
    build_portfolio_record_document,
)
from investment_analysis_engine.workspace_documents.refreshes import (
    build_refreshes_list_document,
    build_stored_refresh_document,
)
from investment_analysis_engine.workspace_documents.runs import build_runs_list_document
from investment_analysis_engine.workspace_documents.schedules import (
    build_schedule_document,
    build_schedule_list_document,
)
from investment_analysis_engine.workspace_documents.service import EngineStatusDocument
from investment_analysis_engine.workspace_documents.watchlist import (
    build_delete_document,
    build_entries_added_document,
    build_removal_document,
    build_rename_document,
    build_watchlist_document,
    build_watchlist_entries_document,
    build_watchlist_list_document,
)

logger = logging.getLogger(__name__)

UNEXPECTED_FAILURE_MESSAGE = "The request failed unexpectedly."
"""The one message of an unexpected failure; the detail goes to the log with its traceback."""

_RUN_QUERY_NAMES = RunQueryNames(
    ticker="ticker", method="method_id", outcome="outcome", refresh_id="refresh_id", limit="limit", offset="offset"
)
_REFRESH_QUERY_NAMES = RefreshQueryNames(watchlist="watchlist_id", limit="limit", offset="offset")
_PAGE_QUERY_NAMES = PageQueryNames(limit="limit", offset="offset")
_TEXT_MODES: Mapping[str, TextPresentationMode] = {
    "concise": PresentationMode.CONCISE,
    "details": PresentationMode.DETAILS,
    "diagnostics": PresentationMode.DIAGNOSTICS,
}
_INTEGER = re.compile(r"-?[0-9]+")

type Endpoint = Callable[[Request], Response] | Callable[[Request], Awaitable[Response]]


@dataclass(frozen=True)
class RequestParameters:
    """The checked parameters of one request: the path's, the query's with each name given once, and the body.

    ``locale`` is the tag the request negotiated; only the help operations read it. ``caller`` is who makes the
    request, as its bearer token says; the operations that act for a user or record a client read it.
    """

    path: Mapping[str, str]
    query: Mapping[str, str]
    request: RequestBody | None = None
    locale: str = DEFAULT_LOCALE
    caller: Caller | None = None


type Operation = Callable[[ApplicationContext, RequestParameters], BaseModel]


def _uuid(parameters: RequestParameters, name: str, kind: str) -> UUID:
    """Return the path parameter ``name`` as a UUID; ``kind`` names the sort of ID in the message."""
    value = parameters.path[name]
    try:
        return UUID(value)
    except ValueError as exc:
        raise InvalidParameterError(f"{name} {value!r} is not a valid {kind} ID.", parameters=(name,)) from exc


def _integer(parameters: RequestParameters, name: str, default: int) -> int:
    """Return the query parameter ``name`` as an integer, or ``default`` when it is absent."""
    value = parameters.query.get(name)
    if value is None:
        return default
    if _INTEGER.fullmatch(value) is None:
        raise InvalidParameterError(f"{name} must be an integer.", parameters=(name,))
    return int(value)


def _query_values(request: Request, route: RouteSpec) -> Mapping[str, str]:
    """Return the query parameters, rejecting an unknown name and a name given more than once."""
    values: dict[str, str] = {}
    allowed = route.query_names
    for name, value in request.query_params.multi_items():
        label = name or "query"
        if name not in allowed:
            raise InvalidParameterError(f"{label} is not a parameter of this endpoint.", parameters=(label,))
        if name in values:
            raise InvalidParameterError(f"{name} must be given at most once.", parameters=(name,))
        values[name] = value
    return values


def failure_envelope_of(exception: Exception) -> FailureEnvelope:
    """Return the failure envelope of an exception raised while serving a request or running a job.

    An exception that declares its own failure code keeps its message; any other is an ``execution_error`` with one
    fixed message, and its detail and traceback go to the log, so no library text reaches the client.
    """
    if isinstance(exception, DescribedFailure):
        return failure_envelope(exception.code, exception.message, cause=exception.cause)
    if isinstance(getattr(exception, "reason_code", None), FailureReasonCode):
        classification = classify_failure(exception)
        try:
            return failure_envelope(classification.reason_code, str(exception), cause=exception)
        except ValueError:
            # The exception declares a code whose envelope needs facts the exception does not carry.
            logger.exception("A failure could not be described by its own code.")
            return failure_envelope(FailureReasonCode.EXECUTION_ERROR, UNEXPECTED_FAILURE_MESSAGE)
    logger.error("Unexpected failure while serving a request.", exc_info=exception)
    return failure_envelope(FailureReasonCode.EXECUTION_ERROR, UNEXPECTED_FAILURE_MESSAGE)


def error_response(exception: Exception) -> Response:
    """Return the failure response of an exception raised while serving a request."""
    return failure_response(failure_envelope_of(exception))


CREDENTIAL_REFUSED_MESSAGE = (
    "The administrator credential opens only client registration, the engine description, the service status and the "
    "service stop. "
    "Register a client with POST /v1/clients and use its token."
)
"""The message of a request the service's administrator credential does not open."""


def _workspace_context(context: ApplicationContext, caller: Caller, request: Request) -> ApplicationContext:
    """Return the context of the workspace the request names, and record that workspace for the response headers.

    A request without the ``IAN-Workspace`` header uses ``default`` and reads nothing to find it.

    Raises:
        WorkspaceNotFoundError: If the header names a workspace the caller's user does not have.
    """
    name = request.headers.get(WORKSPACE_HEADER)
    if name is None:
        return context
    chosen, entry = resolve_workspace(context, caller.user_id, name)
    record_workspace(request.scope, entry.name, entry.kind)
    return chosen


def _authorized_caller(route: RouteSpec, request: Request) -> Caller:
    """Return the request's caller once it may use ``route``.

    Raises:
        ScopeNotGrantedError: If the caller lacks the route's scope, or is the administrator credential and the route
            is not one it opens.
    """
    caller = request.scope.get("state", {}).get(CALLER_STATE_KEY)
    assert isinstance(caller, Caller)  # the request checks store the caller before any route runs
    if caller.operations is not None and route.operation_id not in caller.operations:
        raise ScopeNotGrantedError(CREDENTIAL_REFUSED_MESSAGE)
    if route.scope not in caller.scopes:
        raise ScopeNotGrantedError(f"This request needs the scope {route.scope.value}, which the token does not hold.")
    return caller


def _caller(parameters: RequestParameters) -> Caller:
    """Return the request's caller, which :func:`endpoint_for` has already checked."""
    caller = parameters.caller
    assert caller is not None  # every served request has one
    return caller


class FileDownload(BaseModel):
    """The answer of a download route: the file whose bytes are sent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: Path


def _serve(
    route: RouteSpec,
    operation: Operation,
    context: ApplicationContext,
    request: Request,
    document: Mapping[str, object] | None,
) -> Response:
    """Check a request's parameters and body, run ``operation`` and answer with its document or its failure."""
    try:
        caller = _authorized_caller(route, request)
        record_client(request)
        context = _workspace_context(context, caller, request)
        body = None if route.request is None or document is None else read_request(route.request, document)
        parameters = RequestParameters(
            path=request.path_params,
            query=_query_values(request, route),
            request=body,
            locale=locale_of(request),
            caller=caller,
        )
        result = operation(context, parameters)
        if isinstance(result, FileDownload):
            return FileResponse(
                result.path, media_type="application/octet-stream", headers={"Cache-Control": "no-store"}
            )
        location = route.location_of(result)
        return document_response(
            result,
            status=route.success_status,
            headers=None if location is None else {"Location": location},
        )
    except Exception as exc:
        return error_response(exc)


def endpoint_for(route: RouteSpec, operation: Operation, context: ApplicationContext) -> Endpoint:
    """Build the handler of ``route``: check its parameters and body, run ``operation`` and answer with its document.

    The operation is synchronous and runs in the thread pool; a route that takes a body reads it first, which is the
    one asynchronous step.
    """
    if route.request is None:

        def endpoint(request: Request) -> Response:
            return _serve(route, operation, context, request, None)

        return endpoint

    async def body_endpoint(request: Request) -> Response:
        try:
            raw = await read_body(request)
            document = (
                {}
                if route.request_optional and not raw.strip()
                else read_json_object(request.headers.get("content-type"), raw)
            )
        except Exception as exc:
            return error_response(exc)
        return await run_in_threadpool(_serve, route, operation, context, request, document)

    return body_endpoint


def _info() -> Operation:
    engine_version = installed_engine_version()

    def operation(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
        try:
            database_id = read_database_facts(context.settings).database_id
        except DatabaseError as exc:
            logger.warning(
                "The engine description left out the database's identity, which answered %s.", exc.reason.value
            )
            database_id = None
        follow_database_identity(context.settings.config_dir, database_id)
        try:
            configured = sec_identity_configured(context)
        except ServiceStoreUnreadableError:
            logger.warning("The engine description left out the user, whose service store cannot be read.")
            configured = False
        return build_info_document(
            engine_version=engine_version,
            sec_identity_configured=configured,
            database_id=database_id,
        )

    return operation


def _get_user(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    user = load_store(context.settings.config_dir).user(_caller(parameters).user_id)
    assert user is not None  # a caller acts for a user of the store it was read from
    return build_user_document(user)


def _put_user(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, UserRequest)
    return build_user_document(
        set_name_and_email(context.settings.config_dir, _caller(parameters).user_id, body.name, body.email)
    )


def _register_client(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, ClientRegistrationRequest)
    origin = None
    if body.origin is not None:
        origin = normalize_origin(body.origin)
        if origin is None:
            raise InvalidParameterError(
                "origin must be exactly scheme://host or scheme://host:port.", parameters=("origin",)
            )
    registered = register_client(
        context.settings.config_dir, _caller(parameters), name=body.name, scopes=tuple(body.scopes), origin=origin
    )
    return build_registered_document(registered)


def _list_clients(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    store = load_store(context.settings.config_dir)
    return build_client_list_document(clients_of(store, _caller(parameters).user_id))


def _change_client_scopes(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    scopes = tuple(_body(parameters, ClientScopesRequest).scopes)
    client = change_client_scopes(
        context.settings.config_dir, _caller(parameters), _uuid(parameters, "client_id", "client"), scopes
    )
    return build_client_document(client)


def _remove_client(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    client = remove_client(
        context.settings.config_dir, _caller(parameters).user_id, _uuid(parameters, "client_id", "client")
    )
    return build_client_document(client)


def _strategies(_context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_strategies_document()


def _help_index(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_help_index_document(load_help_bundle(parameters.locale))


def _help_term(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_help_term_document(load_help_bundle(parameters.locale), parameters.path["term_id"])


def _help_document(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_help_document_document(load_help_bundle(parameters.locale), parameters.path["document_id"])


def _help_references() -> Operation:
    """Return the operation that serves the references document, built once when the application is created."""
    document = build_help_references_document()
    return lambda _context, _parameters: document


def _page(parameters: RequestParameters) -> tuple[int, int]:
    """Return the checked ``limit`` and ``offset`` of a page of watchlists, entries or schedules."""
    limit = _integer(parameters, "limit", WATCHLIST_PAGE_DEFAULT_LIMIT)
    offset = _integer(parameters, "offset", 0)
    check_page(_PAGE_QUERY_NAMES, limit=limit, offset=offset)
    return limit, offset


def _watchlists(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    limit, offset = _page(parameters)
    page = list_watchlists(context, limit=limit, offset=offset)
    return build_watchlist_list_document(page.summaries, has_more=page.has_more)


def _watchlist(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_watchlist_document(get_watchlist_summary(context, _watchlist_ref(parameters)))


def _watchlist_entries(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    limit, offset = _page(parameters)
    return build_watchlist_entries_document(get_watchlist_entries(context, ref, limit=limit, offset=offset))


def _runs(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    query = build_run_query(
        names=_RUN_QUERY_NAMES,
        resolve_method=lambda value: declared_method_id(value, name="method_id"),
        ticker=parameters.query.get("ticker"),
        method=parameters.query.get("method_id"),
        outcome=parameters.query.get("outcome"),
        refresh_id=parameters.query.get("refresh_id"),
        limit=_integer(parameters, "limit", DEFAULT_RUNS_LIMIT),
        offset=_integer(parameters, "offset", DEFAULT_RUNS_OFFSET),
    )
    page = list_runs(context, query)
    return build_runs_list_document(page.summaries, has_more=page.has_more)


def _refreshes(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    query = build_refresh_query(
        names=_REFRESH_QUERY_NAMES,
        watchlist_id=parameters.query.get("watchlist_id"),
        limit=_integer(parameters, "limit", DEFAULT_RUNS_LIMIT),
        offset=_integer(parameters, "offset", DEFAULT_RUNS_OFFSET),
    )
    page = list_refreshes(context, query)
    return build_refreshes_list_document(page.summaries, has_more=page.has_more)


def _run(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return replay_run_document(context, _uuid(parameters, "analysis_run_id", "Analysis Run"))


def _run_overview(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return get_run_overview(context, _uuid(parameters, "analysis_run_id", "Analysis Run"))


def _run_record(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return get_run_record(context, _uuid(parameters, "analysis_run_id", "Analysis Run"))


def _run_text(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    run_id = _uuid(parameters, "analysis_run_id", "Analysis Run")
    value = parameters.query.get("mode")
    if value is None:
        raise InvalidParameterError("mode is required.", parameters=("mode",))
    mode = _TEXT_MODES.get(value)
    if mode is None:
        raise InvalidParameterError(f"mode must be one of: {', '.join(TEXT_MODES)}.", parameters=("mode",))
    replayed = replay_run_marked_text(context, run_id, mode)
    return build_replay_text_document(mode, replayed.text, replayed.license_classes)


def _prices(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    tickers_text = parameters.query.get("tickers")
    if tickers_text is None:
        raise InvalidParameterError("tickers is required.", parameters=("tickers",))
    tickers = tickers_text.split(",")
    as_of_text = parameters.query.get("as_of")
    as_of: date | None = None
    if as_of_text is not None:
        try:
            as_of = date.fromisoformat(as_of_text)
        except ValueError:
            raise InvalidParameterError("as_of must be a date written YYYY-MM-DD.", parameters=("as_of",)) from None
    max_age = parameters.query.get("max_age_seconds")
    return build_prices_document(
        look_up_prices(
            context,
            tickers,
            as_of=as_of,
            max_age_seconds=None if max_age is None else _integer(parameters, "max_age_seconds", 0),
        )
    )


def _date_parameter(parameters: RequestParameters, name: str) -> date | None:
    """Return the query parameter ``name`` as a date, or ``None`` when it is not given."""
    text = parameters.query.get(name)
    if text is None:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise InvalidParameterError(f"{name} must be a date written YYYY-MM-DD.", parameters=(name,)) from None


def _exchange_rates(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_exchange_rates_document(
        look_up_exchange_rates(
            context, start=_date_parameter(parameters, "start"), end=_date_parameter(parameters, "end")
        )
    )


def _instrument_profile(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_instrument_profile_document(get_instrument_profile(context, parameters.path["ticker"]))


def _company_about(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_company_about_document(get_company_about(context, parameters.path["ticker"]))


def _company_about_lookup(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_company_about_document(lookup_company_about(context, parameters.path["ticker"]))


def _instrument_profile_lookup(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_instrument_profile_document(lookup_instrument_profile(context, parameters.path["ticker"]))


def _get_refresh(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_stored_refresh_document(
        get_refresh_summary(context, parse_refresh_id(parameters.path["refresh_id"], name="refresh_id"))
    )


def _compare(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return compare_refresh_runs(context, parse_refresh_id(parameters.path["refresh_id"], name="refresh_id"))


def _body[BodyT: RequestBody](parameters: RequestParameters, model: type[BodyT]) -> BodyT:
    """Return the request body the route declared, which :func:`endpoint_for` has already checked."""
    body = parameters.request
    assert isinstance(body, model)  # the route table declares this model for the route
    return body


def _watchlist_ref(parameters: RequestParameters) -> WatchlistId:
    """Return the path's watchlist as the reference the actions take."""
    return WatchlistId(_uuid(parameters, "watchlist_id", "watchlist"))


@contextmanager
def _api_names(names: Mapping[str, str]) -> Iterator[None]:
    """Report an action's parameter error under the request's names for the action's parameters."""
    try:
        yield
    except ActionParameterError as exc:
        raise exc.named(names) from None


def _selection_names(error: ActionParameterError) -> dict[str, str]:
    """Return the request's name for each parameter a selection error names.

    A field of the selection is ``selection.<field>``; an undeclared method is the body's ``method_id``.
    """
    return {
        parameter: "method_id" if item.rule == "selection.undeclared_method" else f"selection.{parameter}"
        for item in error.errors
        for parameter in item.action_parameters
    }


def _selection(context: ApplicationContext, method_id: str, fields: Mapping[str, JsonValue]) -> SelectionMember:
    """Build the selection a request describes; its errors are named by their path in the request."""
    try:
        return build_selection(context, method_id, fields)
    except ActionParameterError as error:
        raise error.named(_selection_names(error)) from None


def _create(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_watchlist_document(create_watchlist(context, _body(parameters, WatchlistNameRequest).name))


def _rename(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    name = _body(parameters, WatchlistNameRequest).name
    with _api_names({"new_name": "name"}):
        return build_rename_document(rename_watchlist(context, ref, name))


def _delete(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_delete_document(delete_watchlist(context, _watchlist_ref(parameters)))


def _schedules(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    limit, offset = _page(parameters)
    schedules, has_more = list_schedules(context, limit=limit, offset=offset)
    return build_schedule_list_document(schedules, utc_now(), has_more=has_more)


def _get_schedule(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_schedule_document(get_schedule(context, _watchlist_ref(parameters)), utc_now())


def _set_schedule(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, ScheduleRequest)
    schedule = set_schedule(
        context, _watchlist_ref(parameters), days=body.days, local_time=body.local_time, time_zone=body.time_zone
    )
    return build_schedule_document(schedule, utc_now())


def _remove_schedule(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_schedule_document(remove_schedule(context, _watchlist_ref(parameters)), utc_now())


def _add_entries(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    body = _body(parameters, AddEntriesRequest)
    selection = _selection(context, body.method_id, body.selection)
    with _api_names({"entries": "tickers", "tickers": "tickers"}):
        added = add_watchlist_entries_checked(context, ref, [(ticker, selection) for ticker in body.tickers])
    return build_entries_added_document(added.watchlist, added.warnings)


def _remove_entry(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    entry_id = _uuid(parameters, "entry_id", "entry")
    return build_removal_document(remove_watchlist_entry_by_id(context, ref, entry_id))


def _remove_tickers(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    return build_removal_document(
        remove_watchlist_tickers(context, ref, _body(parameters, RemoveTickersRequest).tickers)
    )


def _remove_method(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    ref = _watchlist_ref(parameters)
    return build_removal_document(
        remove_watchlist_method(context, ref, _body(parameters, RemoveMethodRequest).method_id)
    )


def _selection_form(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_selection_form_document(context, parameters.path["method_id"])


def _analyze(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, AnalysisRequest)
    selection = _selection(context, body.method_id, body.selection)
    provider_check = context.settings.provider_check if body.provider_check is None else body.provider_check
    try:
        outcome = analyze(context, body.ticker, selection, save=body.save, provider_check=provider_check)
    except SavingFailureError as exc:
        # The analysis finished but its result could not be saved: describe it as the command line does, by ticker.
        description = describe_failure(exc.cause, normalize_ticker(body.ticker), saving=True)
        raise DescribedFailure(description.code, description.message, exc.cause) from exc
    return AnalysisDocument(
        analysis_run_id=outcome.analysis_run_id,
        document=outcome.document,
        text=build_analysis_text_document(outcome.document, outcome.render_text),
    )


type RefreshJobsOfServer = RefreshJobs[RefreshEventDocument]
"""The latest refresh job of one server, whose events are the API's event documents."""


def _job_document(view: RefreshJobView[RefreshEventDocument]) -> RefreshJobDocument:
    """Build a job's document; a failed job's exception becomes its failure envelope."""
    failure = None if view.failure is None else failure_envelope_of(_as_exception(view.failure))
    return build_job_document(view, failure)


def _as_exception(failure: BaseException) -> Exception:
    """Return a job's recorded failure as an ``Exception``; a job records only ``Exception`` subclasses."""
    assert isinstance(failure, Exception)  # the job's thread catches ``Exception`` and nothing else
    return failure


def _refresh_target(body: RefreshRequest) -> RefreshTarget:
    """Return the watchlist or the list of entries a start request names.

    Raises:
        InvalidParameterError: If neither or both of ``watchlist_id`` and ``entries`` are given, or the ID is not one.
    """
    if (body.watchlist_id is None) == (body.entries is None):
        raise InvalidParameterError(
            "Exactly one of watchlist_id and entries must be given.", parameters=("watchlist_id", "entries")
        )
    if body.entries is not None:
        return RefreshEntries(tuple(RefreshEntry(item.ticker, item.method_id, item.selection) for item in body.entries))
    assert body.watchlist_id is not None  # exactly one of the two is given
    try:
        return WatchlistId(UUID(body.watchlist_id))
    except ValueError:
        raise InvalidParameterError(
            f"watchlist_id {body.watchlist_id!r} is not a valid watchlist ID.", parameters=("watchlist_id",)
        ) from None


def _start_refresh(jobs: RefreshJobsOfServer, gate: threading.Lock) -> Operation:
    """Return the operation that prepares a refresh and starts its job; the 202 is a view of the job at ``after`` 0."""

    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        body = _body(parameters, RefreshRequest)
        with gate:
            prepared = prepare_refresh(
                context,
                _refresh_target(body),
                workers=body.workers,
                save=body.save,
                provider_check=context.settings.provider_check if body.provider_check is None else body.provider_check,
                origin=_caller(parameters).name,
            )
            job = jobs.start(context, prepared)
        return _job_document(job.view(DEFAULT_AFTER, MAX_REQUEST_BODY_BYTES))

    return operation


def _after(parameters: RequestParameters) -> int:
    """Return the ``after`` query parameter: the last event sequence the client has seen, 0 when absent."""
    after = _integer(parameters, "after", DEFAULT_AFTER)
    if after < 0:
        raise InvalidParameterError("after must be 0 or greater.", parameters=("after",))
    return after


def _poll(job: RefreshJob[RefreshEventDocument], parameters: RequestParameters) -> BaseModel:
    """Return a job's document with the events after the poll's ``after``."""
    return _job_document(job.view(_after(parameters), MAX_REQUEST_BODY_BYTES))


def _get_refresh_job(jobs: RefreshJobsOfServer) -> Operation:
    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        return _poll(jobs.get(_uuid(parameters, "refresh_id", "refresh")), parameters)

    return operation


def _get_latest_refresh_job(jobs: RefreshJobsOfServer) -> Operation:
    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        return _poll(jobs.latest(), parameters)

    return operation


def _stop_refresh_job(jobs: RefreshJobsOfServer) -> Operation:
    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        refresh_id = _uuid(parameters, "refresh_id", "refresh")
        jobs.get(refresh_id)  # an unknown job is refused before the request's other parameters are read
        after = _after(parameters)  # checked before the job is stopped: a rejected request changes nothing
        job = jobs.stop(refresh_id)
        return _job_document(job.view(after, MAX_REQUEST_BODY_BYTES))

    return operation


type PortfolioJobsOfServer = PortfolioJobs[PortfolioEventDocument]
"""The portfolio analysis jobs of one server, whose events are the API's event documents."""

_PORTFOLIO_SELECTION_RULE = "selection.undeclared_portfolio_method"


def _portfolio_selection_names(error: ActionParameterError) -> dict[str, str]:
    """Return the request's name for each parameter a portfolio selection error names.

    A field of the selection is ``selection.<field>``; an undeclared method is the body's ``method_id``.
    """
    return {
        parameter: "method_id" if item.rule == _PORTFOLIO_SELECTION_RULE else f"selection.{parameter}"
        for item in error.errors
        for parameter in item.action_parameters
    }


def _portfolio_job_document(view: PortfolioJobView[PortfolioEventDocument]) -> PortfolioJobDocument:
    """Build a portfolio job's document; a failed job's exception becomes its failure envelope."""
    failure = None if view.failure is None else failure_envelope_of(_as_exception(view.failure))
    return build_portfolio_job_document(view, portfolio_descriptor(view.method_id), failure)


def _start_portfolio_analysis(jobs: PortfolioJobsOfServer, gate: threading.Lock) -> Operation:
    """Return the operation that checks a portfolio analysis request and starts its job; the 202 is a poll at 0."""

    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        body = _body(parameters, PortfolioAnalysisRequest)
        with gate:
            try:
                prepared = prepare_portfolio_analysis(
                    context,
                    body.method_id,
                    body.selection,
                    body.portfolio,
                    save=body.save,
                    origin=_caller(parameters).name,
                )
            except ActionParameterError as error:
                raise error.named(_portfolio_selection_names(error)) from None
            if prepared.save:
                with open_database(context):
                    pass  # a database that is missing, busy or not ready is refused before any job exists
            job = jobs.start(
                prepared.portfolio_analysis_id,
                method_id=prepared.descriptor.method_id,
                origin=prepared.origin,
                save=prepared.save,
                holdings=prepared.holdings,
                execute=lambda cancellation, on_progress: execute_portfolio_analysis(
                    context, prepared, cancellation, on_progress
                ),
            )
        return _portfolio_job_document(job.view(DEFAULT_AFTER, MAX_REQUEST_BODY_BYTES))

    return operation


def _poll_portfolio(job: PortfolioJob[PortfolioEventDocument], parameters: RequestParameters) -> BaseModel:
    """Return a portfolio job's document with the events after the poll's ``after``."""
    return _portfolio_job_document(job.view(_after(parameters), MAX_REQUEST_BODY_BYTES))


def _get_portfolio_analysis_job(jobs: PortfolioJobsOfServer) -> Operation:
    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        return _poll_portfolio(jobs.get(_uuid(parameters, "portfolio_analysis_id", "portfolio analysis")), parameters)

    return operation


def _stop_portfolio_analysis_job(jobs: PortfolioJobsOfServer) -> Operation:
    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        portfolio_analysis_id = _uuid(parameters, "portfolio_analysis_id", "portfolio analysis")
        jobs.get(portfolio_analysis_id)  # an unknown job is refused before the request's other parameters are read
        after = _after(parameters)  # checked before the job is stopped: a rejected request changes nothing
        job = jobs.stop(portfolio_analysis_id)
        return _portfolio_job_document(job.view(after, MAX_REQUEST_BODY_BYTES))

    return operation


def _portfolio_strategies(_context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_portfolio_strategies_document()


def _portfolio_selection_form(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_portfolio_selection_form_document(context, parameters.path["method_id"])


def _list_portfolio_analyses(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    limit, offset = _page(parameters)
    page = list_portfolio_analyses(context, limit, offset)
    return build_portfolio_analyses_list_document(page.summaries, has_more=page.has_more)


def _get_portfolio_analysis(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    stored = get_portfolio_analysis(context, _uuid(parameters, "portfolio_analysis_id", "portfolio analysis"))
    return build_portfolio_analysis_document(stored.descriptor, stored.result, stored.run.portfolio_analysis_id)


def _get_portfolio_analysis_record(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    record = get_portfolio_analysis_record(context, _uuid(parameters, "portfolio_analysis_id", "portfolio analysis"))
    return build_portfolio_record_document(
        portfolio_analysis_id=record.portfolio_analysis_id,
        engine_version=record.engine_version,
        database_id=record.database_id,
        readable=record.readable,
        versions=record.versions,
        envelope=record.envelope,
    )


def _list_workspaces(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_workspaces_document(workspace_status(context, _caller(parameters).user_id))


def _create_workspace(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, WorkspaceRequest)
    return build_workspace_document(
        create_workspace(context, _caller(parameters).user_id, body.name, WorkspaceKind(body.kind))
    )


def _delete_workspace(jobs: RefreshJobsOfServer, gate: threading.Lock) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        name = parameters.path["name"]
        user_id = _caller(parameters).user_id
        with gate:
            if jobs.is_running():
                raise WorkspaceSwitchRefusedError("A workspace cannot be deleted while a refresh is running.")
            _, entry = resolve_workspace(context, user_id, name)
            delete_workspace(context, user_id, name)
        return build_workspace_document(entry)

    return operation


def _get_openapi(_context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return OpenApiDocument(openapi_description())


def _followed(context: ApplicationContext, status: DatabaseCareStatus) -> DatabaseCareStatus:
    """Return ``status`` after the registry entry has taken the identity the database file holds."""
    follow_database_identity(context.settings.config_dir, status.database_id)
    return status


def _get_database(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_database_status_document(_followed(context, database_status(context)))


def _list_backups(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_backup_list_document(backups(context))


def _create_backup(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_backup_document(make_backup(context))


def _delete_backup(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    remove_backup(context, parameters.path["backup_id"])
    return build_backup_list_document(backups(context))


def _while_no_refresh_runs(
    jobs: RefreshJobsOfServer,
    gate: threading.Lock,
    action: Callable[[ApplicationContext, RequestParameters], BaseModel],
) -> Operation:
    """Return ``action`` as an operation that is refused while a refresh runs, checked under the one gate."""

    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        with gate:
            if jobs.is_running():
                raise OperationInProgressError("This cannot be done while a refresh is running.")
            return action(context, parameters)

    return operation


def _upgrade_database(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    result = upgrade(context)
    follow_database_identity(context.settings.config_dir, read_database_facts(context.settings).database_id)
    return build_upgrade_document(result)


def _restore_database(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_database_status_document(
        _followed(context, restore(context, _body(parameters, RestoreRequest).backup_id))
    )


def _erase_database(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_database_status_document(
        _followed(context, erase(context, delete_backups=_body(parameters, EraseRequest).delete_backups))
    )


type LanStatusSource = Callable[[], LanStatus | None]
"""Returns what the running service knows about its listening on the local network, or ``None`` when it has none."""

_NONCE_BYTES = 16
"""The bytes of a pairing nonce, which the first step of a pairing checks."""

_CREDENTIAL_HASH_BYTES = 32
"""The bytes of the SHA-256 of a paired credential."""


@dataclass
class PendingJoinHolder:
    """The one pairing this server started that waits for its person to confirm the number."""

    current: PendingJoin | None = None


def _group_document(context: ApplicationContext, lan: LanStatusSource) -> GroupDocument:
    folder = context.settings.config_dir
    return build_group_document(
        read_group(folder), fingerprint=certificate_fingerprint(folder), lan=lan(), now=utc_now()
    )


def _get_group(lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
        return _group_document(context, lan)

    return operation


def _create_group(lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        create_group(context.settings.config_dir, name=_body(parameters, CreateGroupRequest).name)
        return _group_document(context, lan)

    return operation


def _join_group(pending: PendingJoinHolder) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        body = _body(parameters, JoinGroupRequest)
        started = start_join(
            context.settings.config_dir,
            address=body.address,
            port=DEFAULT_LISTEN_PORT if body.port is None else body.port,
            name=body.name,
        )
        pending.current = started
        return JoinStartedDocument(host_name=started.host_name, number=started.number)

    return operation


def _confirm_join(pending: PendingJoinHolder, lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        started = pending.current
        if started is None:
            raise PairingFailedError("No pairing is waiting. Start joining again.")
        state = "cancelled"
        if _body(parameters, ConfirmJoinRequest).accept:
            joined = collect_join(context.settings.config_dir, started)
            state = "waiting" if joined is None else "joined"
        if state != "waiting":
            pending.current = None
        return JoinStateDocument(state=state, group=_group_document(context, lan))

    return operation


def _leave_group(lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
        leave_group(context.settings.config_dir)
        return _group_document(context, lan)

    return operation


def _open_pairing_window(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    _, opened = prepare_to_add_a_computer(context.settings.config_dir)
    return PairingWindowDocument(expires_at=opened.expires_at)


def _decide_pairing(lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        body = _body(parameters, PairingDecisionRequest)
        try:
            request_id = UUID(body.request_id)
        except ValueError:
            raise InvalidParameterError("request_id is not a valid ID.", parameters=("request_id",)) from None
        decide(context.settings.config_dir, request_id, accept=body.accept)
        return _group_document(context, lan)

    return operation


def _remove_group_member(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    return build_member_document(remove_member(context.settings.config_dir, _uuid(parameters, "member_id", "member")))


def _set_group_listening(lan: LanStatusSource) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        body = _body(parameters, GroupListeningRequest)
        set_listening(context.settings.config_dir, body.address, body.port)
        return _group_document(context, lan)

    return operation


def _request_id(text: str) -> UUID:
    try:
        return UUID(text)
    except ValueError:
        raise PairingFailedError(REFUSED_MESSAGE) from None


def _pairing_hello(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    committed = parse_hex(_body(parameters, PairingHelloRequest).commitment, _CREDENTIAL_HASH_BYTES)
    return answer_hello(context.settings.config_dir, committed)


def _pairing_reveal(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, PairingRevealRequest)
    return accept_reveal(
        context.settings.config_dir,
        request_id=_request_id(body.request_id),
        nonce_joiner=parse_hex(body.nonce_joiner, _NONCE_BYTES),
        credential_hash=parse_hex(body.credential_hash, _CREDENTIAL_HASH_BYTES),
        name=body.name,
    )


def _pairing_result(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    body = _body(parameters, PairingResultRequest)
    return answer_result(
        context.settings.config_dir, request_id=_request_id(body.request_id), credential=body.credential
    )


def _list_group_backups(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_group_backup_list(context.settings)


def _get_group_backup(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
    require_group(context.settings.config_dir)
    return FileDownload(
        path=offered_file(context.settings, parameters.path["backup_id"], parameters.query.get("source"))
    )


def _get_group_state(context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
    return build_group_state(context.settings)


def _stop_service(jobs: RefreshJobsOfServer, gate: threading.Lock, stop_server: Callable[[], None]) -> Operation:
    """Return the stop; with ``when_idle`` it checks for a refresh and asks the server to stop under the one gate."""

    def operation(_context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        if _body(parameters, StopRequest).when_idle:
            with gate:
                if jobs.is_running():
                    raise OperationInProgressError("The service is not stopped while a refresh runs or waits.")
                stop_server()
        else:
            stop_server()
        return ServiceStopDocument(state="stopping")

    return operation


type NextRun = Callable[[], datetime | None]
"""Returns the instant of the next scheduled refresh, or ``None`` when the engine has none."""


type BackupChecksSource = Callable[[], BackupChecksReport]
"""Returns what the engine reports about the automatic checks of its own backups."""


@dataclass(frozen=True)
class StatusSources:
    """Where the engine's status gets what only the running service knows.

    Attributes:
        jobs: The server's latest refresh job holder, which says what runs and what waits.
        activity: What the request log learned.
        next_run: The next scheduled refresh.
        backup_checks: The report of the automatic backup checks.
    """

    jobs: RefreshJobsOfServer
    activity: ServiceActivity
    next_run: NextRun
    backup_checks: BackupChecksSource


def _engine_status(sources: StatusSources) -> EngineStatusDocument:
    """Return what this engine reports about itself."""
    running, queued = sources.jobs.queue()
    return build_engine_status(running, queued, sources.activity, sources.next_run(), sources.backup_checks())


def _get_service_status(sources: StatusSources) -> Operation:
    def operation(_context: ApplicationContext, _parameters: RequestParameters) -> BaseModel:
        return _engine_status(sources)

    return operation


def _get_diagnostics(sources: StatusSources) -> Operation:
    def operation(context: ApplicationContext, parameters: RequestParameters) -> BaseModel:
        return build_diagnostic_report(context, _caller(parameters).user_id, _engine_status(sources))

    return operation


def operations(  # noqa: PLR0913 - each argument is one part of the server the caller built
    refresh_jobs: RefreshJobsOfServer,
    stop_server: Callable[[], None],
    activity: ServiceActivity,
    gate: threading.Lock,
    next_run: NextRun,
    *,
    portfolio_jobs: PortfolioJobsOfServer,
    backup_checks: BackupChecksSource,
    lan_status: LanStatusSource = lambda: None,
) -> Mapping[str, Operation]:
    """Return the operation of each route in the table, keyed by the route's operation ID.

    ``refresh_jobs`` is the server's one latest refresh job, which the four refresh routes share. ``portfolio_jobs``
    holds the portfolio analysis jobs, which run on the same lane. ``gate`` is one lock
    that makes the check of a running refresh and the start of a refresh or a workspace switch one step, so they never
    overlap; the scheduler holds it to start a refresh too. ``next_run`` gives the next scheduled run for the status,
    and ``backup_checks`` the report of the automatic backup checks.
    ``lan_status`` says whether the running service listens on the local network, for the group document.
    ``stop_server`` asks the server to stop; the server finishes the requests in flight, so the stop request still
    gets its answer. ``activity`` is what the request log learned, which the status and the diagnostic report state.
    """
    sources = StatusSources(refresh_jobs, activity, next_run, backup_checks)
    pending_join = PendingJoinHolder()
    return {
        "get_info": _info(),
        "get_openapi": _get_openapi,
        "get_user": _get_user,
        "set_user": _put_user,
        "list_strategies": _strategies,
        "list_watchlists": _watchlists,
        "get_watchlist": _watchlist,
        "list_watchlist_entries": _watchlist_entries,
        "list_runs": _runs,
        "list_refreshes": _refreshes,
        "get_refresh": _get_refresh,
        "get_run": _run,
        "get_run_overview": _run_overview,
        "get_run_record": _run_record,
        "get_run_text": _run_text,
        "compare_refresh": _compare,
        "get_selection_form": _selection_form,
        "list_portfolio_strategies": _portfolio_strategies,
        "get_portfolio_selection_form": _portfolio_selection_form,
        "list_portfolio_analyses": _list_portfolio_analyses,
        "get_portfolio_analysis": _get_portfolio_analysis,
        "get_portfolio_analysis_record": _get_portfolio_analysis_record,
        "get_instrument_profile": _instrument_profile,
        "look_up_instrument_profile": _instrument_profile_lookup,
        "get_company_about": _company_about,
        "get_prices": _prices,
        "get_exchange_rates": _exchange_rates,
        "look_up_company_about": _company_about_lookup,
        "get_help_index": _help_index,
        "get_help_term": _help_term,
        "get_help_document": _help_document,
        "get_help_references": _help_references(),
        "create_watchlist": _create,
        "rename_watchlist": _rename,
        "delete_watchlist": _delete,
        "list_schedules": _schedules,
        "get_schedule": _get_schedule,
        "set_schedule": _set_schedule,
        "remove_schedule": _remove_schedule,
        "add_watchlist_entries": _add_entries,
        "remove_watchlist_entry": _remove_entry,
        "remove_watchlist_tickers": _remove_tickers,
        "remove_watchlist_method": _remove_method,
        "analyze": _analyze,
        "start_refresh": _start_refresh(refresh_jobs, gate),
        "get_latest_refresh_job": _get_latest_refresh_job(refresh_jobs),
        "get_refresh_job": _get_refresh_job(refresh_jobs),
        "stop_refresh_job": _stop_refresh_job(refresh_jobs),
        "start_portfolio_analysis": _start_portfolio_analysis(portfolio_jobs, gate),
        "get_portfolio_analysis_job": _get_portfolio_analysis_job(portfolio_jobs),
        "stop_portfolio_analysis_job": _stop_portfolio_analysis_job(portfolio_jobs),
        "list_workspaces": _list_workspaces,
        "create_workspace": _create_workspace,
        "delete_workspace": _delete_workspace(refresh_jobs, gate),
        "get_database": _get_database,
        "list_backups": _list_backups,
        "create_backup": _create_backup,
        "delete_backup": _delete_backup,
        "upgrade_database": _while_no_refresh_runs(refresh_jobs, gate, _upgrade_database),
        "restore_database": _while_no_refresh_runs(refresh_jobs, gate, _restore_database),
        "erase_database": _while_no_refresh_runs(refresh_jobs, gate, _erase_database),
        "register_client": _register_client,
        "list_clients": _list_clients,
        "change_client_scopes": _change_client_scopes,
        "remove_client": _remove_client,
        "get_group": _get_group(lan_status),
        "list_group_backups": _list_group_backups,
        "get_group_backup": _get_group_backup,
        "get_group_state": _get_group_state,
        "create_group": _create_group(lan_status),
        "join_group": _join_group(pending_join),
        "confirm_join": _confirm_join(pending_join, lan_status),
        "leave_group": _leave_group(lan_status),
        "open_pairing_window": _open_pairing_window,
        "decide_pairing": _decide_pairing(lan_status),
        "remove_group_member": _remove_group_member,
        "set_group_listening": _set_group_listening(lan_status),
        "pairing_hello": _pairing_hello,
        "pairing_reveal": _pairing_reveal,
        "pairing_result": _pairing_result,
        "get_service_status": _get_service_status(sources),
        "get_diagnostics": _get_diagnostics(sources),
        "stop_service": _stop_service(refresh_jobs, gate, stop_server),
    }


__all__ = [
    "UNEXPECTED_FAILURE_MESSAGE",
    "Endpoint",
    "Operation",
    "PortfolioJobsOfServer",
    "RefreshJobsOfServer",
    "RequestParameters",
    "endpoint_for",
    "error_response",
    "failure_envelope_of",
    "operations",
]
