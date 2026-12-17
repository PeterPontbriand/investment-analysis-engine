"""The watchlist operations: reads, and the actions that create, rename, delete and edit a watchlist.

Each action checks its arguments before it opens the database (so a rejected argument is reported even when the
database is not ready), then does its write and reads the watchlist's summary back in one transaction. A summary
decodes no entry, so a write never depends on an entry this version cannot read. Each summary that an operation
returns carries the watchlist's latest refresh.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final
from uuid import UUID

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.strategy_errors import find, require
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.strategy_wiring import BY_METHOD_ID
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from investment_analysis_engine.workspace.repositories.watchlists import (
    DuplicateEntryError,
    RemovedEntries,
    SQLiteWatchlistRepository,
)
from investment_analysis_engine.workspace.runs import (
    RefreshQuery,
    Watchlist,
    WatchlistEntryPage,
    WatchlistSummary,
    WatchlistSummaryPage,
)
from investment_analysis_engine.workspace.strategy_types import AnalysisSelection
from investment_analysis_engine.workspace.watchlists import (
    WATCHLIST_PAGE_MAX_LIMIT,
    WATCHLIST_PAGE_MIN_LIMIT,
    WatchlistId,
    WatchlistNotFoundError,
    WatchlistRef,
    WatchlistSpec,
    encode_selection,
)


class DuplicateTwin(StrEnum):
    """Where a duplicate entry's twin is; it selects the message template of ``entries.duplicate``."""

    REQUEST = "request"
    """The twin is another entry of the same request."""

    WATCHLIST = "watchlist"
    """The twin is an entry the watchlist already holds."""


_DUPLICATE_TEMPLATES: Final[Mapping[DuplicateTwin, str]] = MappingProxyType(
    {
        DuplicateTwin.REQUEST: "is listed twice for {strategy} with the same as-of date and options.",
        DuplicateTwin.WATCHLIST: "is already in the watchlist for {strategy} with the same as-of date and options.",
    }
)
"""The text after ``{ticker}`` in the message of each kind of duplicate."""


def _stored_method_alias(method_id: str) -> str | None:
    """Return the alias of a stored method identifier, or ``None`` if this version declares no such method."""
    descriptor = find(BY_METHOD_ID, method_id)
    return None if descriptor is None else descriptor.alias


def alias_for_method_id(method_id: str) -> str:
    """Return the CLI alias of a declared method; an undeclared one is a programming error, not a fallback."""
    return require(BY_METHOD_ID, method_id, what="method id").alias


def watchlist_repository(database: SQLiteDatabase) -> SQLiteWatchlistRepository:
    """Compose the watchlist repository with the declared strategies' alias vocabulary."""
    return SQLiteWatchlistRepository(database, alias_for=_stored_method_alias)


@dataclass(frozen=True)
class PageQueryNames:
    """The caller's spelling of a page's two parameters, used in every message and in ``parameters``."""

    limit: str
    offset: str


def check_page(names: PageQueryNames, *, limit: int, offset: int) -> None:
    """Reject a page of watchlists, of a watchlist's entries or of schedules that is out of bounds.

    Raises:
        InvalidParameterError: If ``limit`` is outside its bounds or ``offset`` is negative; the limit is checked
            first.
    """
    if not WATCHLIST_PAGE_MIN_LIMIT <= limit <= WATCHLIST_PAGE_MAX_LIMIT:
        raise InvalidParameterError(
            f"{names.limit} must be between {WATCHLIST_PAGE_MIN_LIMIT} and {WATCHLIST_PAGE_MAX_LIMIT}.",
            parameters=(names.limit,),
        )
    if offset < 0:
        raise InvalidParameterError(f"{names.offset} must be 0 or greater.", parameters=(names.offset,))


def _with_latest_refresh(runs: SQLiteAnalysisRunRepository, summary: WatchlistSummary) -> WatchlistSummary:
    """Return ``summary`` with its latest refresh: the one with the latest activity, or none."""
    latest = next(iter(runs.list_refreshes(RefreshQuery(watchlist_id=summary.watchlist_id, limit=1)).summaries), None)
    return summary.model_copy(update={"latest_refresh": latest})


def _completed(database: SQLiteDatabase, summary: WatchlistSummary) -> WatchlistSummary:
    """Return a summary read in ``database`` with its latest refresh."""
    return _with_latest_refresh(SQLiteAnalysisRunRepository(database), summary)


def list_watchlists(context: ApplicationContext, *, limit: int, offset: int) -> WatchlistSummaryPage:
    """Return one page of watchlist summaries, each with its latest refresh, in creation order.

    The latest refresh is the one with the latest activity: its end, else its latest stored run, else its start.
    The caller checks the page with :func:`check_page`.
    """
    with open_database(context) as database:
        runs = SQLiteAnalysisRunRepository(database)
        page = watchlist_repository(database).list_page(limit=limit, offset=offset)
        return WatchlistSummaryPage(
            summaries=tuple(_with_latest_refresh(runs, summary) for summary in page.summaries),
            has_more=page.has_more,
        )


def get_watchlist_entries(
    context: ApplicationContext, ref: WatchlistRef, *, limit: int, offset: int
) -> WatchlistEntryPage:
    """Return one page of a watchlist's entries, with the watchlist's summary and its latest refresh.

    The caller checks the page with :func:`check_page`.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        StoredSelectionError: If an entry of the page cannot be read; it names the entry.
    """
    with open_database(context) as database:
        page = watchlist_repository(database).entries_page(ref, limit=limit, offset=offset)
        return page.model_copy(update={"summary": _completed(database, page.summary)})


def get_watchlist_by_name(context: ApplicationContext, name: str) -> Watchlist:
    """Return the watchlist named ``name``.

    Raises:
        WatchlistNotFoundError: If no watchlist has that name.
    """
    with open_database(context) as database:
        watchlist = watchlist_repository(database).get(name)
    if watchlist is None:
        raise WatchlistNotFoundError(f"No watchlist named {name!r} exists.")
    return watchlist


def get_watchlist_by_id(context: ApplicationContext, watchlist_id: UUID) -> Watchlist:
    """Return the watchlist with ID ``watchlist_id``.

    Raises:
        WatchlistNotFoundError: If no watchlist has that ID.
    """
    with open_database(context) as database:
        watchlist = watchlist_repository(database).get_by_id(watchlist_id)
    if watchlist is None:
        raise WatchlistNotFoundError(f"No watchlist with ID {watchlist_id} exists.")
    return watchlist


def _check_watchlist_name(name: str, *, parameter: str = "name") -> None:
    """Reject a blank watchlist name.

    Raises:
        ActionParameterError: If ``name`` is blank after trimming; ``parameter`` is the action's name for it.
    """
    if not name.strip():
        raise ActionParameterError(
            f"{{{parameter}}} must not be blank.", parameters=(parameter,), rule="watchlist.blank_name"
        )


def _check_tickers(tickers: Sequence[str]) -> None:
    """Reject a blank ticker.

    Raises:
        ActionParameterError: If any ticker is blank after trimming; the parameter is ``tickers``.
    """
    if any(not ticker.strip() for ticker in tickers):
        raise ActionParameterError(
            "{tickers} must not be empty.", parameters=("tickers",), rule="watchlist.blank_ticker"
        )


def duplicate_entry_error(parameter: str, ticker: str, method_id: str, twin: DuplicateTwin) -> ActionParameterError:
    """Return the error of an entry that repeats another: the same ticker with an equal selection.

    This is the one rule of a duplicate, ``entries.duplicate``, for a list of entries to refresh and for every add to a
    watchlist. The message names the strategy by its label.

    Args:
        parameter: The action's name for the offending entry or entries.
        ticker: The normalized ticker.
        method_id: The method identifier of a declared strategy.
        twin: Where the other entry is; it selects the message template.
    """
    strategy = require(BY_METHOD_ID, method_id, what="method id").label
    return ActionParameterError(
        f"{{{parameter}}} must not duplicate an entry: {{ticker}} {_DUPLICATE_TEMPLATES[twin]}",
        parameters=(parameter,),
        rule="entries.duplicate",
        arguments={"ticker": ticker, "strategy": strategy},
    )


def entry_key(ticker: str, selection: AnalysisSelection) -> tuple[str, str]:
    """Return what makes two entries equal: the normalized ticker and the canonical text of the selection."""
    return normalize_ticker(ticker), encode_selection(selection)


def create_watchlist(context: ApplicationContext, name: str) -> WatchlistSummary:
    """Create a watchlist with no entries and return its summary.

    Raises:
        ActionParameterError: If ``name`` is blank (parameter ``name``); nothing is opened or written.
        WatchlistConflictError: If a watchlist with the same normalized name exists.
    """
    _check_watchlist_name(name)
    with open_database(context) as database:
        repository = watchlist_repository(database)
        created = repository.create(WatchlistSpec(display_name=name))
        return repository.summary(WatchlistId(created.watchlist_id))


def rename_watchlist(context: ApplicationContext, ref: WatchlistRef, new_name: str) -> WatchlistSummary:
    """Rename a watchlist and return its summary, read back in the same transaction.

    Raises:
        ActionParameterError: If ``new_name`` is blank (parameter ``new_name``); nothing is opened or written.
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        WatchlistConflictError: If the new name belongs to a different watchlist.
    """
    _check_watchlist_name(new_name, parameter="new_name")
    with open_database(context) as database:
        return _completed(database, watchlist_repository(database).rename(ref, new_name))


def delete_watchlist(context: ApplicationContext, ref: WatchlistRef) -> WatchlistSummary:
    """Delete a watchlist and its entries, and return its summary as it was; saved Analysis Runs are kept.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
    """
    with open_database(context) as database:
        return _completed(database, watchlist_repository(database).delete(ref))


def get_watchlist_summary(context: ApplicationContext, ref: WatchlistRef) -> WatchlistSummary:
    """Return a watchlist's identity and stored entry count without decoding any entry.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
    """
    with open_database(context) as database:
        return _completed(database, watchlist_repository(database).summary(ref))


def add_watchlist_entries(
    context: ApplicationContext, ref: WatchlistRef, entries: Sequence[tuple[str, AnalysisSelection]]
) -> WatchlistSummary:
    """Append one entry per (ticker, selection) pair and return the watchlist's summary.

    Nothing is written when the watchlist holds an entry this version cannot read.

    Raises:
        ActionParameterError: If ``entries`` is empty (parameter ``entries``), a ticker is blank or an entry repeats
            another entry of the request or one the watchlist holds, the same ticker with an equal selection
            (parameter ``tickers``, rule ``entries.duplicate``); nothing is written, and a repeat within the request
            is found before anything is opened.
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        StoredSelectionError: If an entry of the watchlist cannot be read.
    """
    if not entries:
        raise ActionParameterError(
            "{entries} must hold at least one entry.", parameters=("entries",), rule="watchlist.no_entries"
        )
    _check_tickers([ticker for ticker, _ in entries])
    seen: set[tuple[str, str]] = set()
    repeated: list[ActionParameterError] = []
    for ticker, selection in entries:
        key = entry_key(ticker, selection)
        if key in seen:
            repeated.append(duplicate_entry_error("tickers", key[0], selection.method_id, DuplicateTwin.REQUEST))
        seen.add(key)
    if repeated:
        raise ActionParameterError.several(repeated)
    with open_database(context) as database:
        try:
            return _completed(database, watchlist_repository(database).add_entries(ref, entries))
        except DuplicateEntryError as exc:
            raise ActionParameterError.several(
                [
                    duplicate_entry_error("tickers", ticker, method_id, DuplicateTwin.WATCHLIST)
                    for ticker, method_id in exc.duplicates
                ]
            ) from None


def remove_watchlist_entry(context: ApplicationContext, ref: WatchlistRef, entry_number: int) -> RemovedEntries:
    """Remove the entry with the 1-based ``entry_number`` and read the summary back in the same transaction.

    Raises:
        ActionParameterError: If ``entry_number`` is below 1 (parameter ``entry_number``).
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        WatchlistEntryNotFoundError: If the watchlist has no entry with that number.
    """
    if entry_number < 1:
        raise ActionParameterError(
            "{entry_number} must be 1 or greater.",
            parameters=("entry_number",),
            rule="watchlist.entry_number_below_one",
        )
    with open_database(context) as database:
        return _removed(database, watchlist_repository(database).remove_entry(ref, entry_number - 1))


def remove_watchlist_entry_by_id(context: ApplicationContext, ref: WatchlistRef, entry_id: UUID) -> RemovedEntries:
    """Remove the entry with the stable ``entry_id`` and read the summary back in the same transaction.

    Raises:
        WatchlistNotFoundError: If no watchlist matches ``ref``.
        WatchlistEntryNotFoundError: If the watchlist has no entry with that ID.
    """
    with open_database(context) as database:
        return _removed(database, watchlist_repository(database).remove_entry_by_id(ref, entry_id))


def _removed(database: SQLiteDatabase, removed: RemovedEntries) -> RemovedEntries:
    """Return a removal's result with the summary's latest refresh."""
    return RemovedEntries(removed=removed.removed, summary=_completed(database, removed.summary))


def remove_watchlist_tickers(context: ApplicationContext, ref: WatchlistRef, tickers: Sequence[str]) -> RemovedEntries:
    """Remove every entry for the given tickers (idempotent) and read the summary back in the same transaction.

    Raises:
        ActionParameterError: If ``tickers`` is empty or holds a blank ticker (parameter ``tickers``); nothing is
            opened or written.
        WatchlistNotFoundError: If no watchlist matches ``ref``.
    """
    if not tickers:
        raise ActionParameterError(
            "{tickers} must name at least one ticker.", parameters=("tickers",), rule="watchlist.no_tickers"
        )
    _check_tickers(tickers)
    with open_database(context) as database:
        return _removed(database, watchlist_repository(database).remove_entries_for_ticker(ref, tickers))


def remove_watchlist_method(context: ApplicationContext, ref: WatchlistRef, method_id: str) -> RemovedEntries:
    """Remove every entry for ``method_id`` (idempotent) and read the summary back in the same transaction.

    Raises:
        ActionParameterError: If ``method_id`` is not a declared method (parameter ``method_id``); nothing is opened.
        WatchlistNotFoundError: If no watchlist matches ``ref``.
    """
    if find(BY_METHOD_ID, method_id) is None:
        raise ActionParameterError(
            "{method_id} is not a declared method.", parameters=("method_id",), rule="watchlist.undeclared_method"
        )
    with open_database(context) as database:
        return _removed(database, watchlist_repository(database).remove_entries_for_method(ref, method_id))


__all__ = [
    "DuplicateTwin",
    "PageQueryNames",
    "alias_for_method_id",
    "add_watchlist_entries",
    "check_page",
    "create_watchlist",
    "delete_watchlist",
    "duplicate_entry_error",
    "entry_key",
    "get_watchlist_by_id",
    "get_watchlist_by_name",
    "get_watchlist_entries",
    "get_watchlist_summary",
    "list_watchlists",
    "remove_watchlist_entry",
    "remove_watchlist_entry_by_id",
    "remove_watchlist_method",
    "remove_watchlist_tickers",
    "rename_watchlist",
    "watchlist_repository",
]
