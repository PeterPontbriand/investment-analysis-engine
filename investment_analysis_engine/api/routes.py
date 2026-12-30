"""The route table: every endpoint's method, path, parameters, request body and response model for each status code.

The application and the OpenAPI generator both read this table, and a test checks that the application serves exactly
the routes it lists. A response model is a document type; a status with several models is any one of them.
"""

from dataclasses import dataclass, field
from string import Formatter
from typing import Any, Final, Literal

from pydantic import BaseModel

from investment_analysis_engine.api.documents import (
    AnalysisDocument,
    InfoDocument,
    OpenApiDocument,
    ReplayTextDocument,
    ServiceStopDocument,
    StrategiesDocument,
)
from investment_analysis_engine.api.help_documents import (
    HelpDocumentDocument,
    HelpIndexDocument,
    HelpReferencesDocument,
    HelpTermDocument,
)
from investment_analysis_engine.api.portfolio_documents import PortfolioAnalysisDocument, PortfolioJobDocument
from investment_analysis_engine.api.refresh_documents import RefreshJobDocument
from investment_analysis_engine.api.request_bodies import (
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
)
from investment_analysis_engine.api.selection_forms import SelectionFormDocument
from investment_analysis_engine.core.scopes import Scope
from investment_analysis_engine.data.price_lookup import MAX_PRICE_TICKERS
from investment_analysis_engine.reporting.documents.company_about import CompanyAboutDocument
from investment_analysis_engine.reporting.documents.exchange_rates import RATE_RULE_TEXT, ExchangeRatesDocument
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.reporting.documents.instrument_profile import InstrumentProfileDocument
from investment_analysis_engine.reporting.documents.prices import PricesDocument
from investment_analysis_engine.strategy_wiring import PORTFOLIO_STRATEGIES, STRATEGIES
from investment_analysis_engine.workspace.runs import RUN_QUERY_MAX_LIMIT
from investment_analysis_engine.workspace.watchlists import WATCHLIST_PAGE_DEFAULT_LIMIT, WATCHLIST_PAGE_MAX_LIMIT
from investment_analysis_engine.workspace_documents.database_care import (
    BackupDocument,
    BackupListDocument,
    DatabaseStatusDocument,
    DatabaseUpgradeDocument,
)
from investment_analysis_engine.workspace_documents.group import (
    GroupDocument,
    GroupMemberDocument,
    JoinStartedDocument,
    JoinStateDocument,
    PairingHelloDocument,
    PairingResultDocument,
    PairingRevealDocument,
    PairingWindowDocument,
)
from investment_analysis_engine.workspace_documents.group_backups import (
    GroupBackupListDocument,
    GroupStateDocument,
)
from investment_analysis_engine.workspace_documents.portfolio_analyses import (
    PortfolioAnalysesListDocument,
    PortfolioAnalysisRecordDocument,
)
from investment_analysis_engine.workspace_documents.refreshes import RefreshesListDocument, StoredRefreshDocument
from investment_analysis_engine.workspace_documents.run_overview import RunOverviewDocument
from investment_analysis_engine.workspace_documents.run_record import RunRecordDocument
from investment_analysis_engine.workspace_documents.runs import RunsListDocument
from investment_analysis_engine.workspace_documents.runs_compare import RunsCompareDocument
from investment_analysis_engine.workspace_documents.sample_workspace import WorkspaceDocument, WorkspacesDocument
from investment_analysis_engine.workspace_documents.schedules import ScheduleDocument, ScheduleListDocument
from investment_analysis_engine.workspace_documents.service import DiagnosticReportDocument, EngineStatusDocument
from investment_analysis_engine.workspace_documents.users import (
    ClientDocument,
    ClientListDocument,
    ClientRegisteredDocument,
    UserDocument,
)
from investment_analysis_engine.workspace_documents.watchlist import (
    EntriesAddedDocument,
    WatchlistDeleteDocument,
    WatchlistDocument,
    WatchlistEntriesDocument,
    WatchlistListDocument,
    WatchlistRemovalDocument,
    WatchlistRenameDocument,
)

DEFAULT_RUNS_LIMIT: Final = 20
"""The page size of the runs list when ``limit`` is not given; the command line's default."""

DEFAULT_RUNS_OFFSET: Final = 0
"""The rows the runs list skips when ``offset`` is not given; the command line's default."""

DEFAULT_AFTER: Final = 0
"""The event sequence a refresh job poll starts after when ``after`` is not given: every event."""

SUCCESS_STATUS_LIMIT: Final = 300
"""The first status that is not a success."""

LOCATION_FIELDS: Final = ("refresh_id", "portfolio_analysis_id")
"""The document fields a ``Location`` template may name."""

TEXT_MODES: Final = ("concise", "details", "diagnostics")
"""The values of the replay text endpoint's ``mode`` parameter."""


@dataclass(frozen=True)
class ParameterSpec:
    """One path or query parameter of an endpoint."""

    name: str
    location: Literal["path", "query"]
    required: bool
    description: str
    schema: tuple[tuple[str, Any], ...]

    def schema_dict(self) -> dict[str, Any]:
        """Return the parameter's JSON Schema fragment."""
        return dict(self.schema)


@dataclass(frozen=True)
class RouteSpec:
    """One endpoint: how it is called and every response it can give."""

    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    path: str
    operation_id: str
    summary: str
    parameters: tuple[ParameterSpec, ...]
    responses: tuple[tuple[int, tuple[type[BaseModel], ...]], ...]
    request: type[RequestBody] | None = None
    request_optional: bool = False
    """True when the body may be left out, which is the same as an empty object."""
    location: str | None = None
    scope: Scope = field(kw_only=True)
    """The scope a caller must hold to use the endpoint."""
    deprecated: bool = field(default=False, kw_only=True)
    """True for an endpoint that is to go away; the description marks it, and it stays for the overlap period."""
    download: bool = field(default=False, kw_only=True)
    """True when the success answer is a file's bytes (``application/octet-stream``), not a document."""

    def location_of(self, document: BaseModel) -> str | None:
        """Return the ``Location`` header of the success response, or ``None`` for a route that has none.

        ``location`` is a path template whose placeholders name fields of the response document.
        """
        if self.location is None:
            return None
        names = {name for _text, name, _spec, _conversion in Formatter().parse(self.location) if name is not None}
        return self.location.format(**{name: getattr(document, name) for name in names})

    @property
    def success_status(self) -> int:
        """Return the status of the endpoint's success response: the one below 300."""
        return next(status for status, _models in self.responses if status < SUCCESS_STATUS_LIMIT)

    @property
    def query_names(self) -> frozenset[str]:
        """Return the names of the query parameters the endpoint accepts."""
        return frozenset(item.name for item in self.parameters if item.location == "query")


def _name_path(name: str, description: str) -> ParameterSpec:
    return ParameterSpec(name, "path", True, description, (("type", "string"),))


def _uuid_path(name: str, description: str) -> ParameterSpec:
    return ParameterSpec(name, "path", True, description, (("type", "string"), ("format", "uuid")))


def _help_path(name: str, description: str) -> ParameterSpec:
    return ParameterSpec(name, "path", True, description, (("type", "string"),))


def _ticker_path() -> ParameterSpec:
    return ParameterSpec("ticker", "path", True, "The ticker, which is trimmed and upper-cased.", (("type", "string"),))


def _after(description: str) -> ParameterSpec:
    return ParameterSpec("after", "query", False, description, (("type", "integer"), ("minimum", 0)))


def _limit(default: int, maximum: int) -> ParameterSpec:
    return ParameterSpec(
        "limit",
        "query",
        False,
        f"Maximum rows (1 to {maximum}); {default} when absent.",
        (("type", "integer"), ("minimum", 1), ("maximum", maximum), ("default", default)),
    )


def _offset() -> ParameterSpec:
    return ParameterSpec(
        "offset",
        "query",
        False,
        "Rows to skip, from 0; 0 when absent.",
        (("type", "integer"), ("minimum", 0), ("default", 0)),
    )


def _watchlist_page() -> tuple[ParameterSpec, ParameterSpec]:
    """Return the page parameters of the watchlists, a watchlist's entries and the schedules."""
    return (_limit(WATCHLIST_PAGE_DEFAULT_LIMIT, WATCHLIST_PAGE_MAX_LIMIT), _offset())


def _query(name: str, description: str, *schema: tuple[str, Any], required: bool = False) -> ParameterSpec:
    return ParameterSpec(name, "query", required, description, (("type", "string"), *schema))


def _responses(  # noqa: PLR0913
    success: tuple[type[BaseModel], ...],
    *,
    database: bool,
    status: int = 200,
    conflict: bool = False,
    provider: bool = False,
) -> tuple[tuple[int, tuple[type[BaseModel], ...]], ...]:
    """Return the responses of an endpoint by status: its success document and each failure status it can give.

    Every endpoint can answer 400 (the Host and Origin checks, or a rejected parameter), 401, 403 (a scope the caller
    lacks), 404 (a workspace the IAN-Workspace header names that the user does not have, or a missing resource), 405
    and 500.
    ``conflict`` adds 409 for a change the stored data refuses, ``database`` adds 503 for a database that is busy or
    not ready and ``provider`` adds 429 and 502 for a request that asks a data provider and fails with its failure (a
    request limit, no usable answer). ``status`` is the success status.
    """
    failure = (FailureEnvelope,)
    statuses: list[tuple[int, tuple[type[BaseModel], ...]]] = [
        (status, success),
        (400, failure),
        (401, failure),
        (403, failure),
        (404, failure),
    ]
    if conflict:
        statuses.append((409, failure))
    if provider:
        statuses.extend([(429, failure), (502, failure)])
    statuses.append((405, failure))
    statuses.append((500, failure))
    if database:
        statuses.append((503, failure))
    return tuple(sorted(statuses))


def _portfolio_method_path(description: str) -> ParameterSpec:
    return ParameterSpec(
        "method_id",
        "path",
        True,
        description,
        (("type", "string"), ("enum", [item.method_id for item in PORTFOLIO_STRATEGIES])),
    )


def _method_path(description: str) -> ParameterSpec:
    return ParameterSpec(
        "method_id",
        "path",
        True,
        description,
        (("type", "string"), ("enum", [item.method_id for item in STRATEGIES])),
    )


ROUTES: Final[tuple[RouteSpec, ...]] = (
    RouteSpec(
        "GET",
        "/v1/info",
        "get_info",
        "Describe the engine this server runs.",
        (),
        _responses((InfoDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/strategies",
        "list_strategies",
        "List the strategies this engine supports.",
        (),
        _responses((StrategiesDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/watchlists",
        "list_watchlists",
        "List the watchlists one page at a time, oldest first.",
        _watchlist_page(),
        _responses((WatchlistListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/watchlists/{watchlist_id}",
        "get_watchlist",
        "Show one watchlist: its name, entry count and latest refresh. Its entries come one page at a time from "
        "GET /v1/watchlists/{watchlist_id}/entries.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((WatchlistDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/watchlists/{watchlist_id}/entries",
        "list_watchlist_entries",
        "List a watchlist's entries one page at a time, in watchlist order. A page that holds an entry this version "
        "cannot read is refused with stored_selection_unreadable, which names the entry.",
        (_uuid_path("watchlist_id", "The watchlist's ID."), *_watchlist_page()),
        _responses((WatchlistEntriesDocument,), database=True, conflict=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/runs",
        "list_runs",
        "List saved Analysis Runs, most recently completed first.",
        (
            _query("ticker", "Only runs of this ticker."),
            _query("method_id", "Only runs of this method."),
            _query("outcome", "Only runs with this outcome."),
            _query("refresh_id", "Only runs saved by this refresh.", ("format", "uuid")),
            _limit(DEFAULT_RUNS_LIMIT, RUN_QUERY_MAX_LIMIT),
            _offset(),
        ),
        _responses((RunsListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/runs/{analysis_run_id}",
        "get_run",
        "Show one saved run as its strategy's document.",
        (_uuid_path("analysis_run_id", "The run's ID."),),
        _responses(tuple(item.json_envelope for item in STRATEGIES), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/runs/{analysis_run_id}/overview",
        "get_run_overview",
        "Show one saved run's headline: its outcome and the cells its strategy offers for a table.",
        (_uuid_path("analysis_run_id", "The run's ID."),),
        _responses((RunOverviewDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/runs/{analysis_run_id}/record",
        "get_run_record",
        "Show one saved run's stored record, as written: its envelope, its versions and its database's ID. It "
        "answers for every run, including one the engine cannot read.",
        (_uuid_path("analysis_run_id", "The run's ID."),),
        _responses((RunRecordDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/runs/{analysis_run_id}/text",
        "get_run_text",
        "Show one saved run as text in one presentation mode.",
        (
            _uuid_path("analysis_run_id", "The run's ID."),
            _query("mode", "The presentation mode.", ("enum", list(TEXT_MODES)), required=True),
        ),
        _responses((ReplayTextDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/refreshes",
        "list_refreshes",
        (
            "List past refreshes, latest activity first: the end, else the latest run, else the start, else the time "
            "it was queued."
        ),
        (
            _query("watchlist_id", "Only refreshes that ran this watchlist.", ("format", "uuid")),
            _limit(DEFAULT_RUNS_LIMIT, RUN_QUERY_MAX_LIMIT),
            _offset(),
        ),
        _responses((RefreshesListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/refreshes/{refresh_id}/compare",
        "compare_refresh",
        "Compare the runs of one refresh: one row per ticker, one column group per strategy.",
        (_uuid_path("refresh_id", "The refresh's ID."),),
        _responses((RunsCompareDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/strategies/{method_id}/selection",
        "get_selection_form",
        "Describe the selection fields of one strategy, with their configured values.",
        (_method_path("The strategy's method identifier."),),
        _responses((SelectionFormDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/instrument-profiles/{ticker}",
        "get_instrument_profile",
        "Show the stored instrument profile of a ticker, however old, without contacting a data provider.",
        (_ticker_path(),),
        _responses((InstrumentProfileDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/company-about/{ticker}",
        "get_company_about",
        "Show the stored company details of a ticker, however old, without contacting a data source.",
        (_ticker_path(),),
        _responses((CompanyAboutDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/prices",
        "get_prices",
        "Show the current price of each ticker, or with as_of its price as of that date, without running an analysis. "
        "One request holds one kind of price; to get both, send two requests. A current price is the data source's "
        "latest price, which is the last close when the market is shut; the data source does not say when the market "
        "observed it, so its price_date is null and retrieved_at says when the data source gave it. A price as of a "
        "date is the close of the last finished session on or before that date, adjusted for later splits but not "
        "for dividends, from the history as the data source serves it now. Each price is in its quote_currency, "
        "exactly as the data source writes it and never converted: a code can name a smaller unit, such as GBp for "
        "pence. A price is reused from the engine's cache while the freshness rules allow and is otherwise asked of "
        "the data source; a fetched price is kept in that cache. A ticker whose price cannot be found gets an item "
        "with a reason code and never fails the request. Saves no run and changes no record. Through the MCP adapter "
        "in the data-use mode withhold, each price from a source whose terms allow personal use only is withheld.",
        (
            _query(
                "tickers",
                f"The tickers, separated by commas, at most {MAX_PRICE_TICKERS}; each is trimmed and upper-cased and "
                "may be given only once. The items keep this order.",
                required=True,
            ),
            _query(
                "as_of",
                "A date, as YYYY-MM-DD, no later than today in UTC: the price is the close of the last finished "
                "session on or before it. A session dated on the day the data source gave its history may not have "
                "ended, so a request for today gives the close of the last earlier session, with the reason "
                "earlier_session. Leave it out for current prices.",
                ("format", "date"),
            ),
            ParameterSpec(
                "max_age_seconds",
                "query",
                False,
                "For current prices, the oldest a price reused from the cache may be, in seconds; a shorter age than "
                "the freshness limit makes the engine ask the data source again. Leave it out to use the freshness "
                "limit. Not allowed with as_of.",
                (("type", "integer"), ("minimum", 0)),
            ),
        ),
        _responses((PricesDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/exchange-rates",
        "get_exchange_rates",
        "Show the newest published Bank of Canada rate of Canadian dollars for one US dollar (series FXUSDCAD, the "
        "indicative daily average), or with start and end every published daily rate of that range, oldest first. "
        "The newest rate is the newest dated before today in UTC. A day with no published rate, such as a weekend or "
        "a holiday, has no item, and a range before 2017-01-03, when the series begins, starts at the first "
        "published rate. The endpoint lists published rates and chooses none for a date. " + RATE_RULE_TEXT + " Each "
        "item has its rate_date, its usable_from (the day after) and when the engine read it. The engine reads only "
        "the days it has not read before and keeps them in the workspace's database; if the Bank of Canada cannot be "
        "read, the answer holds the stored rates and its reason_code is exchange_rate_unavailable, and a newest rate "
        "older than the rule allows gets exchange_rate_stale. Saves no run. Data from the Bank of Canada: its terms "
        "require attribution (license class attribution_required).",
        (
            _query(
                "start",
                "The first day of a range, as YYYY-MM-DD. Give it with end, or leave both out for the newest rate.",
                ("format", "date"),
            ),
            _query(
                "end",
                "The last day of a range, as YYYY-MM-DD, no later than today in UTC and at most 3653 days after "
                "start, both days counted. Give it with start, or leave both out for the newest rate.",
                ("format", "date"),
            ),
        ),
        _responses((ExchangeRatesDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/help",
        "get_help_index",
        "List the help terms by group and the help documents.",
        (),
        _responses((HelpIndexDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/help/terms/{term_id}",
        "get_help_term",
        "Show one help term with its full entry.",
        (_help_path("term_id", "The term's ID."),),
        _responses((HelpTermDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/help/documents/{document_id}",
        "get_help_document",
        "Show one help document with its sections.",
        (_help_path("document_id", "The document's ID."),),
        _responses((HelpDocumentDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/help/references",
        "get_help_references",
        "Show the help term that explains each value of each code set the API returns.",
        (),
        _responses((HelpReferencesDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/watchlists",
        "create_watchlist",
        "Create an empty watchlist.",
        (),
        _responses((WatchlistDocument,), database=True, status=201, conflict=True),
        WatchlistNameRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "PATCH",
        "/v1/watchlists/{watchlist_id}",
        "rename_watchlist",
        "Rename a watchlist. Saved runs keep the name it had when they ran.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((WatchlistRenameDocument,), database=True, conflict=True),
        WatchlistNameRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "DELETE",
        "/v1/watchlists/{watchlist_id}",
        "delete_watchlist",
        "Delete a watchlist and its entries. Saved runs are kept.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((WatchlistDeleteDocument,), database=True),
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "GET",
        "/v1/schedules",
        "list_schedules",
        "List the schedules of the watchlists that have one, one page at a time.",
        _watchlist_page(),
        _responses((ScheduleListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/watchlists/{watchlist_id}/schedule",
        "get_schedule",
        "Show the schedule of a watchlist.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((ScheduleDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "PUT",
        "/v1/watchlists/{watchlist_id}/schedule",
        "set_schedule",
        (
            "Set the schedule of a watchlist, or replace it. The engine service then refreshes the watchlist on the "
            "chosen days at the chosen local time while it runs."
        ),
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((ScheduleDocument,), database=True),
        ScheduleRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "DELETE",
        "/v1/watchlists/{watchlist_id}/schedule",
        "remove_schedule",
        "Remove the schedule of a watchlist. Refreshes already started are not affected.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((ScheduleDocument,), database=True),
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "POST",
        "/v1/watchlists/{watchlist_id}/entries",
        "add_watchlist_entries",
        "Add one entry per ticker for one strategy's selection, and warn of each ticker no data provider confirms.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((EntriesAddedDocument,), database=True, conflict=True),
        AddEntriesRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "DELETE",
        "/v1/watchlists/{watchlist_id}/entries/{entry_id}",
        "remove_watchlist_entry",
        "Remove one entry by its stable ID. The entries after it move up one place; their IDs stay.",
        (
            _uuid_path("watchlist_id", "The watchlist's ID."),
            _uuid_path("entry_id", "The entry's ID, as the entries list shows it."),
        ),
        _responses((WatchlistRemovalDocument,), database=True),
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "POST",
        "/v1/watchlists/{watchlist_id}/remove-tickers",
        "remove_watchlist_tickers",
        "Remove every entry for the given tickers.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((WatchlistRemovalDocument,), database=True),
        RemoveTickersRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "POST",
        "/v1/watchlists/{watchlist_id}/remove-method",
        "remove_watchlist_method",
        "Remove every entry of one strategy.",
        (_uuid_path("watchlist_id", "The watchlist's ID."),),
        _responses((WatchlistRemovalDocument,), database=True),
        RemoveMethodRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "POST",
        "/v1/analyses",
        "analyze",
        "Analyze one ticker under one selection, and keep the result when asked.",
        (),
        _responses((AnalysisDocument,), database=True),
        AnalysisRequest,
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "POST",
        "/v1/instrument-profiles/{ticker}/lookup",
        "look_up_instrument_profile",
        "Look up the instrument profile of a ticker as an analysis does: the stored one while it is fresh, else a "
        "live lookup.",
        (_ticker_path(),),
        _responses((InstrumentProfileDocument,), database=True, provider=True),
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "POST",
        "/v1/company-about/{ticker}/lookup",
        "look_up_company_about",
        "Look up the company details of a ticker: the stored ones while they are fresh, else a live lookup.",
        (_ticker_path(),),
        _responses((CompanyAboutDocument,), database=True, provider=True),
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "POST",
        "/v1/refreshes",
        "start_refresh",
        "Start a refresh job over a watchlist or a list of entries. One runs at a time; a refresh started while "
        "one runs waits in the queue. Answers 202 at once.",
        (),
        _responses((RefreshJobDocument,), database=True, status=202, conflict=True),
        RefreshRequest,
        location="/v1/refreshes/{refresh_id}/job",
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "GET",
        "/v1/refreshes/job",
        "get_latest_refresh_job",
        "Show this server's latest refresh job, with its events after the sequence given.",
        (_after(f"The last event sequence already seen, from 0; {DEFAULT_AFTER} when absent."),),
        _responses((RefreshJobDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/refreshes/{refresh_id}",
        "get_refresh",
        "Show one refresh by its ID, as the refreshes list shows it: from its stored record and its stored runs.",
        (_uuid_path("refresh_id", "The refresh's ID."),),
        _responses((StoredRefreshDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/refreshes/{refresh_id}/job",
        "get_refresh_job",
        "Show a refresh job, with its events after the sequence given.",
        (
            _uuid_path("refresh_id", "The refresh's ID."),
            _after(f"The last event sequence already seen, from 0; {DEFAULT_AFTER} when absent."),
        ),
        _responses((RefreshJobDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/refreshes/{refresh_id}/job/stop",
        "stop_refresh_job",
        "Stop a refresh job from starting more jobs, and show it as a poll does; the ones running finish. A refresh "
        "that waits in the queue is removed from it. Idempotent.",
        (
            _uuid_path("refresh_id", "The refresh's ID."),
            _after(f"The last event sequence already seen, from 0; {DEFAULT_AFTER} when absent."),
        ),
        _responses((RefreshJobDocument,), database=False),
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-strategies",
        "list_portfolio_strategies",
        "List the portfolio strategies this engine supports. A portfolio strategy measures a whole portfolio, not one "
        "ticker.",
        (),
        _responses((StrategiesDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-strategies/{method_id}/selection",
        "get_portfolio_selection_form",
        "Describe the selection of one portfolio strategy: the JSON Schema of its fields and the configured value of "
        "each field its settings fill.",
        (
            _portfolio_method_path(
                "The portfolio strategy's method identifier, as GET /v1/portfolio-strategies lists it."
            ),
        ),
        _responses((SelectionFormDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/portfolio-analyses",
        "start_portfolio_analysis",
        "Start a portfolio analysis job over a portfolio of holdings and cash. A request that is not valid is "
        "refused and starts no job. One job runs at a time, whatever its kind; a job started while one runs waits in "
        "the queue. Answers 202 at once, and the Location header names the job.",
        (),
        _responses((PortfolioJobDocument,), database=True, status=202, conflict=True),
        PortfolioAnalysisRequest,
        location="/v1/portfolio-analyses/{portfolio_analysis_id}/job",
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-analyses/{portfolio_analysis_id}/job",
        "get_portfolio_analysis_job",
        "Show a portfolio analysis job, with its events after the sequence given. The job lives in the server's "
        "memory: after a restart it is gone, and a saved analysis is read from its own endpoint.",
        (
            _uuid_path("portfolio_analysis_id", "The analysis's ID, which is its job's."),
            _after(f"The last event sequence already seen, from 0; {DEFAULT_AFTER} when absent."),
        ),
        _responses((PortfolioJobDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/portfolio-analyses/{portfolio_analysis_id}/job/stop",
        "stop_portfolio_analysis_job",
        "Stop a portfolio analysis job and show it as a poll does. A job that waits in the queue is removed from it. "
        "A stopped job has no result and saves nothing. Idempotent.",
        (
            _uuid_path("portfolio_analysis_id", "The analysis's ID, which is its job's."),
            _after(f"The last event sequence already seen, from 0; {DEFAULT_AFTER} when absent."),
        ),
        _responses((PortfolioJobDocument,), database=False),
        scope=Scope.ANALYZE,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-analyses",
        "list_portfolio_analyses",
        "List the saved portfolio analyses one page at a time, most recently completed first.",
        _watchlist_page(),
        _responses((PortfolioAnalysesListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-analyses/{portfolio_analysis_id}",
        "get_portfolio_analysis",
        "Show one saved portfolio analysis: the strategy's document and its text, read from the stored evidence "
        "without calculation.",
        (_uuid_path("portfolio_analysis_id", "The analysis's ID."),),
        _responses((PortfolioAnalysisDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/portfolio-analyses/{portfolio_analysis_id}/record",
        "get_portfolio_analysis_record",
        "Show the stored record of one saved portfolio analysis as written: its envelope, its versions and the "
        "identity of its database. It answers for an analysis this engine cannot read.",
        (_uuid_path("portfolio_analysis_id", "The analysis's ID."),),
        _responses((PortfolioAnalysisRecordDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/openapi.json",
        "get_openapi",
        "Show the description of this API in OpenAPI 3.1, as this engine version serves it.",
        (),
        _responses((OpenApiDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/users/me",
        "get_user",
        "Show the user the token acts for: the name and email that are the SEC identity of the user's databases.",
        (),
        _responses((UserDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "PUT",
        "/v1/users/me",
        "set_user",
        "Set the name and email of the user the token acts for. The next request to SEC uses them, with no restart.",
        (),
        _responses((UserDocument,), database=False),
        UserRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "GET",
        "/v1/workspaces",
        "list_workspaces",
        "List the user's workspaces, the default first, and say whether the sample this engine ships can be copied "
        "into a sample workspace. A request names the workspace it works in with the IAN-Workspace header.",
        (),
        _responses((WorkspacesDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/workspaces",
        "create_workspace",
        "Create a sample workspace: a fresh copy of the sample this engine ships, under a name the user chooses. A "
        "user may have several. Only a sample workspace can be created in this version.",
        (),
        _responses((WorkspaceDocument,), database=True, status=201, conflict=True),
        WorkspaceRequest,
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "DELETE",
        "/v1/workspaces/{name}",
        "delete_workspace",
        "Delete a sample workspace, which discards its copy and every change made in it. The default workspace cannot "
        "be deleted. Refused while a refresh runs.",
        (_name_path("name", "The workspace's name."),),
        _responses((WorkspaceDocument,), database=True, conflict=True),
        scope=Scope.EDIT,
    ),
    RouteSpec(
        "GET",
        "/v1/database",
        "get_database",
        "Show the state of the user's database, whether it needs its one-time upgrade, and how many backups it has. "
        "Answers also when the database needs an upgrade.",
        (),
        _responses((DatabaseStatusDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/database/backups",
        "list_backups",
        "List the backups of the user's database, newest first.",
        (),
        _responses((BackupListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/database/backups",
        "create_backup",
        "Make a verified backup of the user's database while the engine runs. It is kept until it is deleted.",
        (),
        _responses((BackupDocument,), database=True, status=201),
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "DELETE",
        "/v1/database/backups/{backup_id}",
        "delete_backup",
        "Delete one backup, and answer the backups that remain.",
        (_help_path("backup_id", "The backup's identifier, as the list gives it."),),
        _responses((BackupListDocument,), database=True),
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/database/upgrade",
        "upgrade_database",
        "Bring the user's database up to date after a verified backup of its data. A new database is created with no "
        "backup. Refused while a refresh runs.",
        (),
        _responses((DatabaseUpgradeDocument,), database=True, conflict=True),
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/database/restore",
        "restore_database",
        "Replace the user's database with a backup of it, after a backup of the data being replaced. Refused while a "
        "refresh runs.",
        (),
        _responses((DatabaseStatusDocument,), database=True, conflict=True),
        RestoreRequest,
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/database/erase",
        "erase_database",
        "Delete all the user's data and the sample workspace's files. It cannot be undone. The backups are kept "
        "unless the body asks for them to be deleted too. Refused while a refresh runs.",
        (),
        _responses((DatabaseStatusDocument,), database=True, conflict=True),
        EraseRequest,
        request_optional=True,
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/clients",
        "register_client",
        "Register an application to use the engine service, and answer its token once. The engine keeps only a hash "
        "of the token. A client of the user the caller acts for gets only scopes the caller holds.",
        (),
        _responses((ClientRegisteredDocument,), database=False, status=201),
        ClientRegistrationRequest,
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "GET",
        "/v1/clients",
        "list_clients",
        "List the applications registered for the user the token acts for, oldest first.",
        (),
        _responses((ClientListDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "PATCH",
        "/v1/clients/{client_id}",
        "change_client_scopes",
        "Replace the scopes of one client of the user. The caller can grant only scopes it holds.",
        (_uuid_path("client_id", "The client's ID."),),
        _responses((ClientDocument,), database=False),
        ClientScopesRequest,
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "DELETE",
        "/v1/clients/{client_id}",
        "remove_client",
        "Remove one client of the user, so its token stops working at once, and answer the client removed.",
        (_uuid_path("client_id", "The client's ID."),),
        _responses((ClientDocument,), database=False),
        scope=Scope.ADMIN,
    ),
    RouteSpec(
        "GET",
        "/v1/group",
        "get_group",
        "Report this Engine's group: whether it has one, its members, the Engine it joined, whether 'Add a computer' "
        "is open and whether it listens on the local network. No key or credential is in the answer. A computer "
        "that is a member of the group may call it on the local network with its paired credential.",
        (),
        _responses((GroupDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/group",
        "create_group",
        "Create this Engine's group, with a new certificate that every member pins by its fingerprint. Refused when "
        "the Engine already has a group.",
        (),
        _responses((GroupDocument,), database=False, status=201, conflict=True),
        CreateGroupRequest,
        request_optional=True,
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/join",
        "join_group",
        "Start joining the group of another Engine on the local network, while that Engine is adding a computer. The "
        "answer holds the number both computers show; confirm it with the confirm call. Refused when the Engine "
        "already has a group; answers pairing_failed when the other Engine does not answer or is not adding one.",
        (),
        _responses((JoinStartedDocument,), database=False, status=201, conflict=True),
        JoinGroupRequest,
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/join/confirm",
        "confirm_join",
        "Say whether both computers show the same number. When they do, this Engine asks the other one for the group "
        "once; while the person there has not confirmed, the state is waiting and the call is repeated.",
        (),
        _responses((JoinStateDocument,), database=False, conflict=True),
        ConfirmJoinRequest,
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/leave",
        "leave_group",
        "Remove this Engine's group state, certificate and key, and keep its data. Refused while other computers "
        "have joined this Engine.",
        (),
        _responses((GroupDocument,), database=False, conflict=True),
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/pairing-window",
        "open_pairing_window",
        "Start adding a computer: make the group when there is none, listen on the local network when no address is "
        "set and accept one computer for ten minutes.",
        (),
        _responses((PairingWindowDocument,), database=False, status=201, conflict=True),
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/pairing-window/decision",
        "decide_pairing",
        "Say whether the computer that is waiting shows the same number. A refusal closes Add a computer.",
        (),
        _responses((GroupDocument,), database=False),
        PairingDecisionRequest,
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "DELETE",
        "/v1/group/members/{member_id}",
        "remove_group_member",
        "Remove one member of the group, so its credential stops working at once, and answer the member removed.",
        (_uuid_path("member_id", "The member's ID."),),
        _responses((GroupMemberDocument,), database=False),
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "PUT",
        "/v1/group/listening",
        "set_group_listening",
        "Set the private address and port this Engine listens on, on the local network, or turn listening off. The "
        "running service uses the setting at its next start. Any address that is not private is refused.",
        (),
        _responses((GroupDocument,), database=False),
        GroupListeningRequest,
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/group/pairing/hello",
        "pairing_hello",
        "The first step of a pairing, served on the local network port without a token while the Engine is adding a "
        "computer: the joining Engine commits to its values and the Engine answers with its own.",
        (),
        _responses((PairingHelloDocument,), database=False),
        PairingHelloRequest,
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/group/pairing/reveal",
        "pairing_reveal",
        "The second step of a pairing, served on the local network port without a token: the joining Engine reveals "
        "what it committed to and both computers show the number.",
        (),
        _responses((PairingRevealDocument,), database=False),
        PairingRevealRequest,
        scope=Scope.READ,
    ),
    RouteSpec(
        "POST",
        "/v1/group/pairing/result",
        "pairing_result",
        "The third step of a pairing, served on the local network port without a token: once the person at the Engine "
        "confirmed the number, the Engine adds the member and answers with the group's certificate and key.",
        (),
        _responses((PairingResultDocument,), database=False),
        PairingResultRequest,
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/group/backups",
        "list_group_backups",
        "List the backups this Engine holds, newest first: its own and those copied from another Engine, each with its "
        "SHA-256. A computer that is a member of the group may call it on the local network with its paired "
        "credential.",
        (),
        _responses((GroupBackupListDocument,), database=True),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/group/backups/{backup_id}",
        "get_group_backup",
        "Send the database file of one backup this Engine holds. A computer that is a member of the group may call it "
        "on the local network with its paired credential.",
        (
            _help_path("backup_id", "The backup's identifier, as the group's list of backups gives it."),
            _query("source", "The source of a copied backup, as the list gives it; absent for the Engine's own."),
        ),
        _responses((), database=True),
        scope=Scope.READ,
        download=True,
    ),
    RouteSpec(
        "GET",
        "/v1/group/state",
        "get_group_state",
        "Report what travels with this Engine's backups: the group, the paired computers and the service store, with "
        "the hashes of their credentials and tokens and never one of them. A computer that is a member of the group "
        "may call it on the local network with its paired credential.",
        (),
        _responses((GroupStateDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/service",
        "get_service_status",
        "Report the engine's own state: its version, when it started, the refresh that runs and the refreshes that "
        "wait, the next scheduled run and the latest request that failed because of a problem on the engine's side.",
        (),
        _responses((EngineStatusDocument,), database=False),
        scope=Scope.READ,
    ),
    RouteSpec(
        "GET",
        "/v1/service/diagnostics",
        "get_diagnostics",
        "Make the diagnostic report: the versions, the user's workspaces, the state of the user's own database, the "
        "engine's status and the last 1,000 lines of its log, with every token, user name and email address removed. "
        "The engine sends the report nowhere; the person attaches it to a problem report.",
        (),
        _responses((DiagnosticReportDocument,), database=False),
        scope=Scope.ENGINE_ADMIN,
    ),
    RouteSpec(
        "POST",
        "/v1/service/stop",
        "stop_service",
        "Stop the engine process that answers. Requests in flight and a running refresh get five seconds to finish. "
        "A refresh that has not ended then, and every queued refresh, is recorded as interrupted at the next start. "
        "With when_idle in the body, the stop is refused while a refresh runs or waits.",
        (),
        _responses((ServiceStopDocument,), database=False, status=202, conflict=True),
        StopRequest,
        request_optional=True,
        scope=Scope.ENGINE_ADMIN,
    ),
)
"""Every endpoint, in the order the documentation lists them."""


__all__ = [
    "DEFAULT_AFTER",
    "DEFAULT_RUNS_LIMIT",
    "DEFAULT_RUNS_OFFSET",
    "LOCATION_FIELDS",
    "ROUTES",
    "TEXT_MODES",
    "ParameterSpec",
    "SUCCESS_STATUS_LIMIT",
    "RouteSpec",
]
