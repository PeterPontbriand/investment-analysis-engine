"""Versioned, immutable run envelope and watchlist models for the workspace.

These frozen Pydantic models capture a single terminal analysis attempt (identity,
request snapshot, timing, versions, outcome, evidence) plus the query/summary
projections and the ordered watchlist aggregate described by the Slice B2 field
spec. They are pure types and validation: no SQLite persistence, codec, execution,
or adapter behavior is introduced here. Selection values reuse B1's discriminated
``AnalysisSelection`` union so request/effective configs keep their canonical
identifiers and finite-value guarantees.
"""

from collections.abc import Mapping
from typing import Any, ClassVar, Final, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    Field,
    SerializerFunctionWrapHandler,
    field_serializer,
    field_validator,
    model_validator,
)

from investment_analysis_engine.analysis.run_models import (
    RunOutcome,
    StrictJsonMapping,
    _FrozenModel,
)
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.workspace.refresh_records import RefreshRecord
from investment_analysis_engine.workspace.strategy_types import AnalysisSelection

RunSchemaVersion = Literal[4, 5]
RUN_SCHEMA_VERSION: Final[RunSchemaVersion] = 5
"""The run envelope version this code writes."""

SUPPORTED_RUN_SCHEMA_VERSIONS: Final[tuple[RunSchemaVersion, ...]] = (4, 5)
"""Every run envelope version this code reads; a stored run of any other version is refused by version.

Version 4 is the shape of the first pre-releases. Version 5 drops four fields that no code ever filled
(``telemetry_run_id``, ``effective_boundary``, ``source_observation_dates`` and ``source_retrieval_at``) and stores the
envelope compressed. A version 4 run is read as it was stored and is never rewritten.
"""


def reads_run_schema_version(version: int) -> bool:
    """Return whether this code reads a stored run of envelope version ``version``."""
    return version in SUPPORTED_RUN_SCHEMA_VERSIONS


ProjectionVersion = Literal[1]
PROJECTION_VERSION: Final[ProjectionVersion] = 1
"""The replay projection version this code writes and reads."""


class AnalysisRunNotFoundError(ValueError):
    """No Analysis Run exists with the requested ID, or no run is stored for the requested refresh."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.ANALYSIS_RUN_NOT_FOUND


class AnalysisRun(_FrozenModel):
    """Immutable terminal record of one workspace analysis attempt.

    The envelope freezes the requested and (when materialized) effective selection,
    canonical identifiers, timing, schema/method versions, outcome, and evidence for
    a single run. Cross-field invariants enforce time ordering, outcome-dependent
    requirements, identifier consistency with the embedded configs, and paired-field
    presence; all financial floats inside evidence/presentation must be finite JSON
    primitives.
    """

    # Identity
    analysis_run_id: UUID
    refresh_id: UUID | None = None
    batch_position: int | None = Field(default=None, ge=0)
    watchlist_id: UUID | None = None
    watchlist_name: str | None = None

    # Request
    ticker: str
    analysis_id: str
    method_id: str
    config_schema_version: int = Field(ge=1)
    requested_config: AnalysisSelection
    effective_config: AnalysisSelection | None = None

    # Time
    started_at: AwareDatetime
    completed_at: AwareDatetime
    requested_as_of: AwareDatetime | None = None

    # Versions
    run_schema_version: RunSchemaVersion = RUN_SCHEMA_VERSION
    method_version: int = Field(ge=1)
    result_schema_version: int = Field(ge=1)
    evidence_codec_version: int = Field(ge=1)
    projection_version: ProjectionVersion = PROJECTION_VERSION

    # Outcome
    outcome: RunOutcome
    native_status: CalculationStatus | None = None
    native_reason: str | None = None
    failure_reason_code: str | None = None

    # Evidence / Presentation
    result_evidence: StrictJsonMapping | None = None
    presentation_inputs: StrictJsonMapping | None = None
    instrument_profile: InstrumentProfile | None = None

    @field_serializer("instrument_profile", mode="wrap")
    def _omit_quote_currency(self, value: InstrumentProfile | None, handler: SerializerFunctionWrapHandler) -> Any:
        """Write the retained profile without its quote currency, so the stored envelope keeps its shape.

        The quote currency is a property of the ticker's current profile, which the instrument-profile cache stores;
        a run does not retain it, and a stored run is read back with none.
        """
        dumped = handler(value)
        if isinstance(dumped, dict):
            dumped.pop("quote_currency", None)
        return dumped

    @field_validator("ticker")
    @classmethod
    def _normalize_ticker(cls, value: str) -> str:
        """Normalize the ticker and reject blank values, as B1 selections do."""
        return normalize_ticker(value)

    @field_validator(
        "config_schema_version",
        "method_version",
        "result_schema_version",
        "evidence_codec_version",
        mode="before",
    )
    @classmethod
    def _require_integer_versions(cls, value: object) -> object:
        """Reject boolean/float/string lookalikes before validating the version."""
        if type(value) is not int:
            raise ValueError("version fields must be integers.")
        return value

    @model_validator(mode="after")
    def _validate_envelope(self) -> "AnalysisRun":
        """Enforce cross-field invariants across time, outcome, and identity."""
        if self.completed_at < self.started_at:
            raise ValueError("completed_at must be on or after started_at.")

        if (self.refresh_id is None) != (self.batch_position is None):
            raise ValueError("refresh_id and batch_position must both be set or both null.")
        if (self.watchlist_id is None) != (self.watchlist_name is None):
            raise ValueError("watchlist_id and watchlist_name must both be set or both null.")

        requested = self.requested_config
        if (
            self.analysis_id != requested.analysis_id
            or self.method_id != requested.method_id
            or not requested.reads_config_schema_version(self.config_schema_version, requested.config_schema_version)
        ):
            raise ValueError("analysis/method identifiers and version must match requested_config.")
        effective = self.effective_config
        if effective is not None and (
            self.analysis_id != effective.analysis_id
            or self.method_id != effective.method_id
            or not effective.reads_config_schema_version(self.config_schema_version, effective.config_schema_version)
        ):
            raise ValueError("analysis/method identifiers and version must match effective_config.")

        if self.outcome is RunOutcome.FAILED and not (self.failure_reason_code and self.failure_reason_code.strip()):
            raise ValueError("failure_reason_code is required when outcome is failed.")
        if self.outcome is RunOutcome.COMPLETED and self.result_evidence is None:
            raise ValueError("result_evidence is required when outcome is completed.")

        if self.instrument_profile is not None and self.instrument_profile.ticker != self.ticker:
            raise ValueError("instrument_profile ticker must match ticker.")

        return self


class AnalysisRunSummary(_FrozenModel):
    """Indexed projection of a run envelope, carrying only the summary columns."""

    analysis_run_id: UUID
    ticker: str
    method_id: str
    outcome: RunOutcome
    completed_at: AwareDatetime
    refresh_id: UUID | None = None


RUN_QUERY_MIN_LIMIT = 1
RUN_QUERY_MAX_LIMIT = 100
"""The bounds of a run query's row limit, shared by the model and the command's own check."""


class RunQuery(_FrozenModel):
    """Bounded filter set for querying run summaries."""

    ticker: str | None = None
    method_id: str | None = None
    outcome: RunOutcome | None = None
    refresh_id: UUID | None = None
    limit: int = Field(default=20, ge=RUN_QUERY_MIN_LIMIT, le=RUN_QUERY_MAX_LIMIT)
    offset: int = Field(default=0, ge=0)


class RunPage(_FrozenModel):
    """One page of run summaries and whether more rows follow it for the same filters."""

    summaries: tuple[AnalysisRunSummary, ...]
    has_more: bool


class RefreshQuery(_FrozenModel):
    """Bounded filter set for querying refresh summaries."""

    watchlist_id: UUID | None = None
    limit: int = Field(default=20, ge=RUN_QUERY_MIN_LIMIT, le=RUN_QUERY_MAX_LIMIT)
    offset: int = Field(default=0, ge=0)


class RefreshSummary(_FrozenModel):
    """One refresh as its stored runs and its stored record show it.

    The watchlist fields are the id and name recorded when the refresh ran, both ``None`` for a refresh of a list of
    entries or one whose stored envelopes and record name no watchlist. ``outcome_counts`` has one count for every
    outcome and counts stored runs only. A refresh with a record and no stored run has ``run_count`` 0 and no
    completion times. ``record`` is ``None`` for a refresh from before the engine stored records, and for any refresh
    that saved its runs under an older engine.
    """

    refresh_id: UUID
    watchlist_id: UUID | None = None
    watchlist_name: str | None = None
    first_completed_at: AwareDatetime | None = None
    last_completed_at: AwareDatetime | None = None
    run_count: int = Field(ge=0)
    outcome_counts: Mapping[RunOutcome, int]
    record: RefreshRecord | None = None

    @model_validator(mode="after")
    def _has_runs_or_record(self) -> Self:
        """Require a refresh with no stored run to have a record, and a refresh with runs to say when they ended."""
        if self.run_count == 0 and self.record is None:
            raise ValueError("A refresh with no stored run must have a record.")
        if (self.run_count == 0) != (self.first_completed_at is None) or (self.first_completed_at is None) != (
            self.last_completed_at is None
        ):
            raise ValueError("The completion times are set if and only if the refresh has stored runs.")
        return self


class RefreshPage(_FrozenModel):
    """One page of refresh summaries and whether more rows follow it for the same filter."""

    summaries: tuple[RefreshSummary, ...]
    has_more: bool


class WatchlistEntry(_FrozenModel):
    """One (ticker, selection) pair within a watchlist.

    An entry's position is its index within its watchlist's ``entries`` tuple. ``entry_id`` is the stable ID a stored
    entry keeps for its whole life, whatever happens to the entries before it; it is ``None`` for an entry that is not
    stored, such as one of a refresh of a list of entries. The same ``selection.method_id`` may appear on more than one
    entry, whether for different tickers or for the same ticker with a different configuration.
    """

    ticker: str
    selection: AnalysisSelection
    entry_id: UUID | None = None


class Watchlist(_FrozenModel):
    """Ordered watchlist aggregate: a name plus one ordered list of entries.

    ``display_name`` preserves the user's spelling while ``normalized_name`` is its
    trimmed/casefolded form used for uniqueness. ``entries`` is the watchlist's
    single property (Amendment A1, §12): each entry independently pairs one
    ticker with one selection, so a watchlist no longer forces every member to
    receive every selection.
    """

    watchlist_id: UUID
    display_name: str
    normalized_name: str
    created_at: AwareDatetime
    updated_at: AwareDatetime | None = None
    entries: tuple[WatchlistEntry, ...] = ()

    @model_validator(mode="after")
    def _validate_watchlist(self) -> "Watchlist":
        """Enforce name normalization invariants (W1-W2)."""
        derived = self.display_name.strip().casefold()
        if not derived:
            raise ValueError("display_name must not be blank.")
        if self.normalized_name != derived:
            raise ValueError("normalized_name must equal display_name.strip().casefold().")
        return self


class WatchlistSummary(_FrozenModel):
    """Lightweight projection of a watchlist with an entry count and its latest refresh.

    ``latest_refresh`` is the watchlist's refresh with the latest activity, or ``None`` when the watchlist has had
    none. The repository that lists watchlists does not fill it; the application does.
    """

    watchlist_id: UUID
    display_name: str
    entry_count: int = Field(ge=0)
    created_at: AwareDatetime
    updated_at: AwareDatetime | None = None
    latest_refresh: RefreshSummary | None = None


class WatchlistEntryPage(_FrozenModel):
    """One page of a stored watchlist's entries, in watchlist order, with the watchlist's summary.

    ``first_index`` is the 1-based position of the first entry of the page; the page's entries follow it without a gap.
    """

    summary: WatchlistSummary
    first_index: int = Field(ge=1)
    entries: tuple[WatchlistEntry, ...]
    has_more: bool


class WatchlistSummaryPage(_FrozenModel):
    """One page of watchlist summaries and whether more follow it."""

    summaries: tuple[WatchlistSummary, ...]
    has_more: bool


__all__ = [
    "PROJECTION_VERSION",
    "RUN_QUERY_MAX_LIMIT",
    "RUN_QUERY_MIN_LIMIT",
    "RUN_SCHEMA_VERSION",
    "SUPPORTED_RUN_SCHEMA_VERSIONS",
    "AnalysisRun",
    "AnalysisRunNotFoundError",
    "AnalysisRunSummary",
    "ProjectionVersion",
    "RefreshPage",
    "RefreshQuery",
    "RefreshSummary",
    "RunPage",
    "RunQuery",
    "RunSchemaVersion",
    "Watchlist",
    "WatchlistEntry",
    "WatchlistEntryPage",
    "WatchlistSummary",
    "WatchlistSummaryPage",
    "reads_run_schema_version",
]
