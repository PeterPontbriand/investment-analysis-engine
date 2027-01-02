"""Which API operations the adapter offers as tools, and the scope each one needs.

Every other operation stays out: the user's name and email, the client list, the API description, the stored run
record and the stored portfolio analysis record, the database state and its backups, and every operation that needs
``admin`` or ``engine_admin``. The scope of each tool is the scope the engine's route needs. An integration test
checks each one against a real engine.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class Scope(StrEnum):
    """The client scopes the adapter can hold. It never holds ``admin`` or ``engine_admin``."""

    READ = "read"
    ANALYZE = "analyze"
    EDIT = "edit"


class Change(StrEnum):
    """What a tool changes, which decides whether the investor confirms it first."""

    NOTHING = "nothing"
    """The tool changes no stored data and starts no work."""

    CACHE = "cache"
    """The tool may fetch provider data into the engine's cache, but changes none of the investor's records."""

    RECORDS = "records"
    """The tool changes the investor's records or starts or stops work."""

    RECORDS_WHEN_SAVED = "records_when_saved"
    """The tool changes the investor's records only when its ``save`` input is true."""


@dataclass(frozen=True)
class ToolRule:
    """The scope a tool needs and what it changes."""

    scope: Scope
    change: Change
    destructive: bool = False
    records: bool = False
    """Whether the tool reads or returns the investor's watchlists, saved runs or portfolio analyses."""


TOOL_RULES: Final[Mapping[str, ToolRule]] = MappingProxyType(
    {
        # Scope read: no tool changes a record.
        "get_info": ToolRule(Scope.READ, Change.NOTHING),
        "get_service_status": ToolRule(Scope.READ, Change.NOTHING),
        "list_strategies": ToolRule(Scope.READ, Change.NOTHING),
        "get_selection_form": ToolRule(Scope.READ, Change.NOTHING),
        "list_portfolio_strategies": ToolRule(Scope.READ, Change.NOTHING),
        "get_portfolio_selection_form": ToolRule(Scope.READ, Change.NOTHING),
        "list_portfolio_analyses": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_portfolio_analysis": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_portfolio_analysis_job": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "list_workspaces": ToolRule(Scope.READ, Change.NOTHING),
        "list_watchlists": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_watchlist": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "list_watchlist_entries": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "list_schedules": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_schedule": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "list_runs": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_run": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_run_overview": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_run_text": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "list_refreshes": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_refresh": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "compare_refresh": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_refresh_job": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_latest_refresh_job": ToolRule(Scope.READ, Change.NOTHING, records=True),
        "get_instrument_profile": ToolRule(Scope.READ, Change.NOTHING),
        "get_company_about": ToolRule(Scope.READ, Change.NOTHING),
        "get_help_index": ToolRule(Scope.READ, Change.NOTHING),
        "get_help_term": ToolRule(Scope.READ, Change.NOTHING),
        "get_help_document": ToolRule(Scope.READ, Change.NOTHING),
        "get_help_references": ToolRule(Scope.READ, Change.NOTHING),
        # Scope read, but a price the engine fetches is kept in its cache, as GET /v1/prices describes.
        "get_prices": ToolRule(Scope.READ, Change.CACHE),
        # Scope read, but a rate the engine reads is kept in the workspace's database, as GET /v1/exchange-rates
        # describes.
        "get_exchange_rates": ToolRule(Scope.READ, Change.CACHE),
        # It asks OpenFIGI and stores nothing.
        "get_listing_match": ToolRule(Scope.READ, Change.NOTHING),
        # Scope analyze.
        "analyze": ToolRule(Scope.ANALYZE, Change.RECORDS_WHEN_SAVED),
        "look_up_instrument_profile": ToolRule(Scope.ANALYZE, Change.CACHE),
        "look_up_company_about": ToolRule(Scope.ANALYZE, Change.CACHE),
        "start_refresh": ToolRule(Scope.ANALYZE, Change.RECORDS, records=True),
        "stop_refresh_job": ToolRule(Scope.ANALYZE, Change.RECORDS, records=True),
        "start_portfolio_analysis": ToolRule(Scope.ANALYZE, Change.RECORDS_WHEN_SAVED, records=True),
        "stop_portfolio_analysis_job": ToolRule(Scope.ANALYZE, Change.RECORDS, records=True),
        # Scope edit.
        "create_watchlist": ToolRule(Scope.EDIT, Change.RECORDS, records=True),
        "rename_watchlist": ToolRule(Scope.EDIT, Change.RECORDS, records=True),
        "delete_watchlist": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True, records=True),
        "add_watchlist_entries": ToolRule(Scope.EDIT, Change.RECORDS, records=True),
        "remove_watchlist_entry": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True, records=True),
        "remove_watchlist_tickers": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True, records=True),
        "remove_watchlist_method": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True, records=True),
        "set_schedule": ToolRule(Scope.EDIT, Change.RECORDS, records=True),
        "remove_schedule": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True, records=True),
        "create_workspace": ToolRule(Scope.EDIT, Change.RECORDS),
        "delete_workspace": ToolRule(Scope.EDIT, Change.RECORDS, destructive=True),
    }
)
"""The tools the adapter offers, keyed by the ``operationId`` each one calls."""
