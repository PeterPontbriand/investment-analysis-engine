"""The failure code every classified exception reports, written out as literals.

This table is the reference for the classifier: it is not derived from the code under test, so a change to any
class's declared code, or to the classifier's fallbacks, fails a test that reads it. It was recorded from the
central rule table before each exception stated its own code, and it must keep its meaning across any change to
where or how a code is declared.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from investment_analysis_engine.api.help_documents import HelpDocumentNotFoundError, HelpTermNotFoundError
from investment_analysis_engine.application.backup_copies import BackupCopyError
from investment_analysis_engine.application.clients import ClientNotFoundError, ScopeNotGrantedError
from investment_analysis_engine.application.company_about import CompanyAboutNotFoundError
from investment_analysis_engine.application.database_care import OperationInProgressError
from investment_analysis_engine.application.engine_host import (
    ComputerNotFoundError,
    HostConnectionNotFoundError,
    HostConnectionWaitingError,
    HostStateUnreadableError,
)
from investment_analysis_engine.application.failures import InternalDefectError
from investment_analysis_engine.application.forwarding import HostNotReachedError
from investment_analysis_engine.application.host_connection import (
    ConnectionNotAllowedError,
    HostRefusedError,
    HostUnreachableError,
)
from investment_analysis_engine.application.host_move import HostMoveError
from investment_analysis_engine.application.instrument_profiles import InstrumentProfileNotFoundError
from investment_analysis_engine.application.link import LinkError
from investment_analysis_engine.application.login_start import LoginStartUnavailableError
from investment_analysis_engine.application.portfolio_jobs import PortfolioJobNotFoundError, PortfolioJobRunningError
from investment_analysis_engine.application.refresh_jobs import RefreshJobNotFoundError, RefreshJobRunningError
from investment_analysis_engine.application.service import ServiceAlreadyRunningError
from investment_analysis_engine.application.service_store import (
    ServiceStoreUnreadableError,
    WorkspaceNameConflictError,
    WorkspaceNotFoundError,
)
from investment_analysis_engine.application.users import UserLimitReachedError
from investment_analysis_engine.application.workspaces import WorkspaceSwitchRefusedError
from investment_analysis_engine.cli import CommandWaitsForHostError
from investment_analysis_engine.cli_service import ServiceStartFailedError
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError, InvalidParameterError
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.market_data import (
    HistoricalMarketData,
    MarketDataContext,
    NoEligibleObservationsError,
)
from investment_analysis_engine.data.quality import (
    HistoricalDataQualityError,
    QualityContext,
    evaluate_historical_quality,
)
from investment_analysis_engine.data.repositories.backups import (
    BackupFailedError,
    BackupIncompatibleError,
    BackupNotFoundError,
)
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.workspaces import SampleUnavailableError
from investment_analysis_engine.reporting.replay_inputs import UnsupportedProjectionError
from investment_analysis_engine.workspace.codecs import InvalidStoredRunError, UnsupportedRunVersionError
from investment_analysis_engine.workspace.portfolio_runs import PortfolioAnalysisNotFoundError
from investment_analysis_engine.workspace.refresh import EmptyRefreshTargetError
from investment_analysis_engine.workspace.repositories.analysis_runs import AnalysisRunConflictError
from investment_analysis_engine.workspace.repositories.portfolio_analysis_runs import PortfolioAnalysisConflictError
from investment_analysis_engine.workspace.repositories.watchlists import (
    WatchlistConflictError,
    WatchlistEntryNotFoundError,
)
from investment_analysis_engine.workspace.runs import AnalysisRunNotFoundError
from investment_analysis_engine.workspace.schedules import ScheduleNotFoundError
from investment_analysis_engine.workspace.watchlists import StoredSelectionError, WatchlistNotFoundError
from investment_analysis_engine.workspace_documents.runs_compare import DuplicateRefreshRunsError


@dataclass(frozen=True)
class PinnedClassification:
    """One exception instance and the code and status the classifier must report for it."""

    label: str
    exception_type: type[BaseException]
    build: Callable[[], BaseException]
    reason_code: str
    status: str


def _historical_quality_error() -> HistoricalDataQualityError:
    frame = pd.DataFrame({"Close": [1.0, float("nan")]}, index=pd.date_range("2026-09-09", periods=2))
    decisions = evaluate_historical_quality(
        HistoricalMarketData(frame, MarketDataContext()),
        context=QualityContext("ACME", datetime(2026, 9, 11, tzinfo=UTC)),
    )
    return HistoricalDataQualityError(decisions, frame)


def _plain(exception_type: type[BaseException]) -> Callable[[], BaseException]:
    return lambda: exception_type("x")


def _readiness(reason: DatabaseReason) -> Callable[[], BaseException]:
    return lambda: DatabaseError(reason, Path("x.sqlite3"))


def _provider(
    exception_type: type[DataFetchError] | type[FinancialProviderError], kind: ProviderFailureKind | None
) -> Callable[[], BaseException]:
    if kind is None:
        return lambda: exception_type("x")
    return lambda: exception_type("x", kind=kind, provider_id="p")


def _row(
    exception_type: type[BaseException], reason_code: str, status: str, *, label: str | None = None
) -> PinnedClassification:
    return PinnedClassification(
        label or exception_type.__name__, exception_type, _plain(exception_type), reason_code, status
    )


def _readiness_row(reason: DatabaseReason, reason_code: str) -> PinnedClassification:
    return PinnedClassification(
        f"DatabaseError[{reason.name}]", DatabaseError, _readiness(reason), reason_code, "error"
    )


def _provider_row(
    exception_type: type[DataFetchError] | type[FinancialProviderError],
    kind: ProviderFailureKind | None,
    reason_code: str,
) -> PinnedClassification:
    suffix = "no kind" if kind is None else kind.name
    return PinnedClassification(
        f"{exception_type.__name__}[{suffix}]",
        exception_type,
        _provider(exception_type, kind),
        reason_code,
        "input_unavailable",
    )


PINNED_CLASSIFICATIONS: tuple[PinnedClassification, ...] = (
    PinnedClassification(
        "HistoricalDataQualityError",
        HistoricalDataQualityError,
        _historical_quality_error,
        "historical_quality",
        "input_unavailable",
    ),
    _row(AnalysisConfigurationError, "configuration_error", "error"),
    _row(NoEligibleObservationsError, "no_eligible_observations", "input_unavailable"),
    PinnedClassification(
        "InvalidParameterError",
        InvalidParameterError,
        lambda: InvalidParameterError("x", parameters=("--x",)),
        "invalid_parameter",
        "error",
    ),
    _row(UnsupportedRunVersionError, "unsupported_run_version", "error"),
    _row(InvalidStoredRunError, "invalid_stored_run", "error"),
    _row(AnalysisRunNotFoundError, "analysis_run_not_found", "error"),
    _row(DuplicateRefreshRunsError, "invalid_input", "error"),
    _row(UnsupportedProjectionError, "unsupported_projection", "error"),
    _row(StoredSelectionError, "stored_selection_unreadable", "error"),
    _row(WatchlistNotFoundError, "watchlist_not_found", "error"),
    _row(EmptyRefreshTargetError, "watchlist_empty", "error"),
    _row(WatchlistEntryNotFoundError, "watchlist_entry_not_found", "error"),
    _row(RefreshJobNotFoundError, "refresh_job_not_found", "error"),
    _row(RefreshJobRunningError, "refresh_job_running", "error"),
    _row(PortfolioJobNotFoundError, "portfolio_job_not_found", "error"),
    _row(PortfolioJobRunningError, "portfolio_job_running", "error"),
    _row(PortfolioAnalysisNotFoundError, "portfolio_analysis_not_found", "error"),
    _row(SampleUnavailableError, "sample_unavailable", "error"),
    _row(WorkspaceSwitchRefusedError, "workspace_switch_refused", "error"),
    _row(BackupNotFoundError, "backup_not_found", "error"),
    _row(BackupIncompatibleError, "backup_incompatible", "error"),
    _row(BackupFailedError, "database_backup_failed", "error"),
    _row(OperationInProgressError, "operation_in_progress", "error"),
    _row(ServiceAlreadyRunningError, "service_already_running", "error"),
    _row(ServiceStartFailedError, "service_start_failed", "error"),
    _row(LoginStartUnavailableError, "login_start_unavailable", "error"),
    _row(ScopeNotGrantedError, "scope_not_granted", "error"),
    _row(ClientNotFoundError, "client_not_found", "error"),
    _row(WorkspaceNotFoundError, "workspace_not_found", "error"),
    _row(ScheduleNotFoundError, "schedule_not_found", "error"),
    _row(WorkspaceNameConflictError, "workspace_name_conflict", "error"),
    _row(UserLimitReachedError, "user_limit_reached", "error"),
    _row(ServiceStoreUnreadableError, "configuration_error", "error"),
    _row(BackupCopyError, "configuration_error", "error"),
    _row(HostUnreachableError, "configuration_error", "error"),
    _row(HostNotReachedError, "host_unreachable", "error"),
    _row(CommandWaitsForHostError, "configuration_error", "error"),
    _row(HostRefusedError, "configuration_error", "error"),
    _row(HostMoveError, "configuration_error", "error"),
    _row(ConnectionNotAllowedError, "configuration_error", "error"),
    _row(LinkError, "configuration_error", "error"),
    _row(HostStateUnreadableError, "configuration_error", "error"),
    _row(ComputerNotFoundError, "invalid_parameter", "error"),
    _row(HostConnectionNotFoundError, "endpoint_not_found", "error"),
    _row(HostConnectionWaitingError, "operation_in_progress", "error"),
    _row(HelpTermNotFoundError, "help_term_not_found", "error"),
    _row(HelpDocumentNotFoundError, "help_document_not_found", "error"),
    _row(InstrumentProfileNotFoundError, "instrument_profile_not_found", "error"),
    _row(CompanyAboutNotFoundError, "company_about_not_found", "error"),
    _row(WatchlistConflictError, "watchlist_name_conflict", "error"),
    _row(AnalysisRunConflictError, "execution_error", "error"),
    _row(PortfolioAnalysisConflictError, "execution_error", "error"),
    _row(InternalDefectError, "execution_error", "error"),
    _readiness_row(DatabaseReason.UPGRADE_REQUIRED, "database_upgrade_required"),
    _readiness_row(DatabaseReason.INCOMPATIBLE_SCHEMA, "database_incompatible_schema"),
    _readiness_row(DatabaseReason.BUSY, "database_busy"),
    _readiness_row(DatabaseReason.PERMISSION_DENIED, "database_permission_denied"),
    _readiness_row(DatabaseReason.INVALID_FILE, "database_invalid_file"),
    _readiness_row(DatabaseReason.IO_ERROR, "database_io_error"),
    _readiness_row(DatabaseReason.RESOURCES_UNAVAILABLE, "database_resources_unavailable"),
    _readiness_row(DatabaseReason.INITIALIZATION_FAILED, "database_initialization_failed"),
    _readiness_row(DatabaseReason.MIGRATION_FAILED, "database_migration_failed"),
    _provider_row(DataFetchError, None, "provider_error"),
    _provider_row(DataFetchError, ProviderFailureKind.UNREACHABLE, "provider_unreachable"),
    _provider_row(DataFetchError, ProviderFailureKind.RATE_LIMITED, "provider_rate_limited"),
    _provider_row(DataFetchError, ProviderFailureKind.UNEXPECTED_RESPONSE, "provider_unexpected_response"),
    _provider_row(DataFetchError, ProviderFailureKind.NO_DATA, "provider_no_data"),
    _provider_row(FinancialProviderError, None, "provider_error"),
    _provider_row(FinancialProviderError, ProviderFailureKind.UNREACHABLE, "provider_unreachable"),
    _provider_row(FinancialProviderError, ProviderFailureKind.RATE_LIMITED, "provider_rate_limited"),
    _provider_row(FinancialProviderError, ProviderFailureKind.UNEXPECTED_RESPONSE, "provider_unexpected_response"),
    _provider_row(FinancialProviderError, ProviderFailureKind.NO_DATA, "provider_no_data"),
    _row(ValueError, "invalid_input", "error"),
    _row(RuntimeError, "execution_error", "error"),
    _row(Exception, "execution_error", "error"),
)
