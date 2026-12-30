"""The table of ``--json`` documents that no single strategy owns, and the commands that write each.

Every command that offers ``--json`` writes one typed document on success and a ``FailureEnvelope`` on failure.
This table lists the failure, workspace and database documents with their published schema file and the commands
that write them. Every strategy command and ``runs show`` write strategy documents; each strategy's model is
its descriptor's ``json_envelope``, which this generic module cannot import, so the schema generator and the
conformance tests add them from the composition root.
"""

from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from pydantic import BaseModel

from investment_analysis_engine.reporting.documents.about import AboutDocument
from investment_analysis_engine.reporting.documents.company_about import CompanyAboutDocument
from investment_analysis_engine.reporting.documents.database import DatabaseMaintenanceReport
from investment_analysis_engine.reporting.documents.exchange_rates import ExchangeRatesDocument
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.reporting.documents.health import ProviderHealthDocument
from investment_analysis_engine.reporting.documents.instrument_profile import InstrumentProfileDocument
from investment_analysis_engine.reporting.documents.prices import PricesDocument
from investment_analysis_engine.workspace_documents.database_care import (
    BackupDocument,
    BackupListDocument,
    DatabaseStatusDocument,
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
from investment_analysis_engine.workspace_documents.group_backups import GroupPullDocument
from investment_analysis_engine.workspace_documents.refresh import RefreshSummaryDocument
from investment_analysis_engine.workspace_documents.refreshes import RefreshesListDocument
from investment_analysis_engine.workspace_documents.run_overview import RunOverviewDocument
from investment_analysis_engine.workspace_documents.run_record import RunRecordDocument
from investment_analysis_engine.workspace_documents.runs import RunsListDocument
from investment_analysis_engine.workspace_documents.runs_compare import RunsCompareDocument
from investment_analysis_engine.workspace_documents.sample_workspace import WorkspaceDocument, WorkspacesDocument
from investment_analysis_engine.workspace_documents.schedules import ScheduleDocument, ScheduleListDocument
from investment_analysis_engine.workspace_documents.service import (
    DiagnosticReportDocument,
    EngineStatusDocument,
    ServiceFileDocument,
    ServiceOriginsDocument,
    ServiceStatusDocument,
    ServiceUninstallDocument,
)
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


@dataclass(frozen=True)
class JsonDocument:
    """One published document: its schema file, its typed model and the commands that write it on success."""

    schema_file: str
    model: type[BaseModel]
    commands: tuple[str, ...]


FAILURE_DOCUMENT: Final = JsonDocument("failure.schema.json", FailureEnvelope, ())
"""The document every ``--json`` command writes on failure; it names no command because all of them write it."""

DOCUMENTS: Final = (
    FAILURE_DOCUMENT,
    JsonDocument("database-maintenance-report.schema.json", DatabaseMaintenanceReport, ("db status", "db upgrade")),
    JsonDocument("watchlist-list.schema.json", WatchlistListDocument, ("watchlist list",)),
    JsonDocument("watchlist.schema.json", WatchlistDocument, ("watchlist create",)),
    JsonDocument("watchlist-entries.schema.json", WatchlistEntriesDocument, ("watchlist show",)),
    JsonDocument("entries-added.schema.json", EntriesAddedDocument, ("watchlist add-selection",)),
    JsonDocument("watchlist-rename.schema.json", WatchlistRenameDocument, ("watchlist rename",)),
    JsonDocument(
        "watchlist-removal.schema.json",
        WatchlistRemovalDocument,
        ("watchlist remove-entry", "watchlist remove-ticker", "watchlist remove-method"),
    ),
    JsonDocument("watchlist-delete.schema.json", WatchlistDeleteDocument, ("watchlist delete",)),
    JsonDocument("runs-list.schema.json", RunsListDocument, ("runs list",)),
    JsonDocument("refreshes-list.schema.json", RefreshesListDocument, ("runs refreshes",)),
    JsonDocument("runs-compare.schema.json", RunsCompareDocument, ("runs compare",)),
    JsonDocument("run-overview.schema.json", RunOverviewDocument, ()),
    JsonDocument("run-record.schema.json", RunRecordDocument, ()),
    JsonDocument("refresh-summary.schema.json", RefreshSummaryDocument, ("refresh",)),
    JsonDocument("provider-health.schema.json", ProviderHealthDocument, ("health",)),
    JsonDocument("about.schema.json", AboutDocument, ("about",)),
    JsonDocument("instrument-profile.schema.json", InstrumentProfileDocument, ("instrument show",)),
    JsonDocument("company-about.schema.json", CompanyAboutDocument, ("instrument about",)),
    JsonDocument("exchange-rates.schema.json", ExchangeRatesDocument, ("exchange-rates",)),
    JsonDocument("prices.schema.json", PricesDocument, ("prices",)),
    JsonDocument("workspaces.schema.json", WorkspacesDocument, ("workspace list",)),
    JsonDocument("workspace.schema.json", WorkspaceDocument, ("workspace create", "workspace delete")),
    JsonDocument("schedule.schema.json", ScheduleDocument, ("schedule show", "schedule set", "schedule remove")),
    JsonDocument("schedule-list.schema.json", ScheduleListDocument, ("schedule list",)),
    JsonDocument("user.schema.json", UserDocument, ("user show", "user set")),
    JsonDocument("client.schema.json", ClientDocument, ("client scopes", "client remove")),
    JsonDocument("client-list.schema.json", ClientListDocument, ("client list",)),
    JsonDocument("client-registered.schema.json", ClientRegisteredDocument, ("client add",)),
    JsonDocument(
        "group.schema.json",
        GroupDocument,
        ("host group", "host status", "host members", "host leave", "host listen"),
    ),
    JsonDocument("group-member.schema.json", GroupMemberDocument, ("host remove",)),
    JsonDocument("pairing-window.schema.json", PairingWindowDocument, ()),
    JsonDocument("group-pull.schema.json", GroupPullDocument, ("host pull",)),
    JsonDocument("pairing-hello.schema.json", PairingHelloDocument, ()),
    JsonDocument("pairing-reveal.schema.json", PairingRevealDocument, ()),
    JsonDocument("pairing-result.schema.json", PairingResultDocument, ()),
    JsonDocument("join-started.schema.json", JoinStartedDocument, ()),
    JsonDocument("join-state.schema.json", JoinStateDocument, ()),
    JsonDocument("database-status.schema.json", DatabaseStatusDocument, ("db restore", "db erase")),
    JsonDocument("backup.schema.json", BackupDocument, ("db backup",)),
    JsonDocument("backup-list.schema.json", BackupListDocument, ("db backups", "db backup-delete")),
    JsonDocument(
        "service-status.schema.json",
        ServiceStatusDocument,
        ("service start", "service stop", "service status", "service enable", "service disable"),
    ),
    JsonDocument("service-uninstall.schema.json", ServiceUninstallDocument, ("service uninstall",)),
    JsonDocument("service-file.schema.json", ServiceFileDocument, ()),
    JsonDocument("engine-status.schema.json", EngineStatusDocument, ()),
    JsonDocument("diagnostic-report.schema.json", DiagnosticReportDocument, ("service diagnostics",)),
    JsonDocument(
        "service-origins.schema.json",
        ServiceOriginsDocument,
        ("service origins list", "service origins add", "service origins remove"),
    ),
)
"""Every document this module lists, in the order the schemas are published."""

JSON_DOCUMENTS: Final = MappingProxyType({command: document for document in DOCUMENTS for command in document.commands})
"""The document each listed command writes on success, keyed by the command's space-separated path."""

STRATEGY_REPLAY_COMMANDS: Final = ("runs show",)
"""The commands that write a stored run's own strategy document, whichever strategy the run belongs to."""

__all__ = ["DOCUMENTS", "FAILURE_DOCUMENT", "JSON_DOCUMENTS", "STRATEGY_REPLAY_COMMANDS", "JsonDocument"]
