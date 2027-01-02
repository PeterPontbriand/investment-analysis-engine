"""Which computer answers each API operation while this computer uses an Engine host.

Every operation of the API is in exactly one of these sets, and a test checks it, so a new operation is placed on
purpose.
"""

from typing import Final

from investment_analysis_engine.core.scopes import Scope

FORWARDED_OPERATIONS: Final = frozenset(
    {
        # watchlists and schedules
        "list_watchlists",
        "get_watchlist",
        "list_watchlist_entries",
        "create_watchlist",
        "rename_watchlist",
        "delete_watchlist",
        "add_watchlist_entries",
        "remove_watchlist_entry",
        "remove_watchlist_tickers",
        "remove_watchlist_method",
        "list_schedules",
        "get_schedule",
        "set_schedule",
        "remove_schedule",
        # analyses, runs and refreshes
        "analyze",
        "list_strategies",
        "get_selection_form",
        "list_runs",
        "get_run",
        "get_run_overview",
        "get_run_record",
        "get_run_text",
        "start_refresh",
        "list_refreshes",
        "get_refresh",
        "compare_refresh",
        "get_latest_refresh_job",
        "get_refresh_job",
        "stop_refresh_job",
        # portfolio analyses
        "list_portfolio_strategies",
        "get_portfolio_selection_form",
        "start_portfolio_analysis",
        "list_portfolio_analyses",
        "get_portfolio_analysis",
        "get_portfolio_analysis_record",
        "get_portfolio_analysis_job",
        "stop_portfolio_analysis_job",
        # lookups
        "get_instrument_profile",
        "look_up_instrument_profile",
        "get_company_about",
        "look_up_company_about",
        "get_prices",
        "get_exchange_rates",
        "get_listing_match",
        # the user and the database
        "get_user",
        "set_user",
        "get_database",
        "list_backups",
        "create_backup",
        "upgrade_database",
    }
)
"""The operations the Engine host answers."""

HOST_ONLY_OPERATIONS: Final = frozenset({"restore_database", "erase_database", "delete_backup"})
"""The operations that are run on the Engine host itself, and refused from a computer that uses it."""

LOCAL_OPERATIONS: Final = frozenset(
    {
        "get_info",
        "get_openapi",
        "get_help_index",
        "get_help_term",
        "get_help_document",
        "get_help_references",
        "register_client",
        "list_clients",
        "change_client_scopes",
        "remove_client",
        "create_workspace",
        "delete_workspace",
        "request_host_connection",
        "get_host_connection",
        "get_host_role",
        "get_host_work",
        "list_host_backups",
        "get_host_backup",
        "get_host_state",
        "get_service_status",
        "get_diagnostics",
        "stop_service",
    }
)
"""The operations this computer answers itself. A sample workspace stays here, so it is created and deleted here."""

MERGED_OPERATIONS: Final = frozenset({"list_workspaces"})
"""The operations whose answer holds data of both: the host's workspaces and this computer's sample workspaces."""

USER_OPERATIONS: Final = frozenset({"get_user", "set_user"})
"""The forwarded operations that concern the user and no workspace, so a sample workspace does not keep them here."""

COMPUTER_SCOPES: Final = frozenset({Scope.READ, Scope.ANALYZE, Scope.EDIT, Scope.ADMIN})
"""The most a paired computer may do on the Engine host; the operation sets limit which routes that reaches."""

__all__ = [
    "COMPUTER_SCOPES",
    "FORWARDED_OPERATIONS",
    "HOST_ONLY_OPERATIONS",
    "LOCAL_OPERATIONS",
    "MERGED_OPERATIONS",
    "USER_OPERATIONS",
]
