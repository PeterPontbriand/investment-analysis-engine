"""The ``runs refreshes --json`` document: one versioned JSON object holding a page of refresh summaries.

Version 2 adds the facts of a refresh's stored record (its origin, start, end, end state and counts) to each item, lists
a refresh that has a record and no stored run, and lets ``first_completed_at`` and ``last_completed_at`` be null for it.
Version 3 adds ``origin_kind``, the origin as a code.
"""

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Annotated, Final, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import REFRESH_ID_TEXT, SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace.refresh_records import (
    ORIGIN_API,
    ORIGIN_COMMAND_LINE,
    ORIGIN_SCHEDULE,
    RefreshRecord,
    RefreshRecordState,
)
from investment_analysis_engine.workspace.runs import RefreshSummary

type RefreshEndState = Literal["queued", "completed", "stopped", "failed", "interrupted"]
"""Where a refresh is, or how it ended, as its record says; a client treats a value it does not know as unfinished."""

REFRESH_END_STATE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "queued": "refresh-queued",
        "completed": "refresh-completed",
        "stopped": "refresh-stopped",
        "failed": "refresh-failed",
        "interrupted": "refresh-interrupted",
    }
)
"""The glossary term that explains each end state."""

type RefreshOriginKind = Literal["schedule", "client", "api", "command_line"]
"""What kind of starter began a refresh: the schedule, a registered client, an API caller that named no client, or the
command line."""

REFRESH_ORIGIN_KIND_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "schedule": "refresh-origin-schedule",
        "client": "refresh-origin-client",
        "api": "refresh-origin-api",
        "command_line": "refresh-origin-command-line",
    }
)
"""The glossary term that explains each origin kind."""

_ORIGIN_KINDS: Final[Mapping[str, RefreshOriginKind]] = MappingProxyType(
    {ORIGIN_SCHEDULE: "schedule", ORIGIN_API: "api", ORIGIN_COMMAND_LINE: "command_line"}
)
"""The origin kind of each origin word the engine itself writes; every other origin is a client's name."""


def origin_kind_of(origin: str) -> RefreshOriginKind:
    """Return the kind of starter that ``origin`` names.

    The engine refuses the three words ``schedule``, ``api`` and ``command_line`` as client names, so a refresh whose
    origin is any other text was started by a client.
    """
    return _ORIGIN_KINDS.get(origin, "client")


_END_STATES: Final[Mapping[RefreshRecordState, RefreshEndState]] = MappingProxyType(
    {
        RefreshRecordState.QUEUED: "queued",
        RefreshRecordState.COMPLETED: "completed",
        RefreshRecordState.STOPPED: "stopped",
        RefreshRecordState.FAILED: "failed",
        RefreshRecordState.INTERRUPTED: "interrupted",
    }
)
"""The end state each stored state serves as; ``running`` has none, as the refresh has not ended."""

# The descriptions of the summary fields the refreshes list and the runs comparison both carry, defined once.
WATCHLIST_ID_DESCRIPTION = (
    "The watchlist the refresh ran, as recorded when it ran; null for a refresh of a list of entries."
)
WATCHLIST_NAME_DESCRIPTION = (
    "The watchlist's name when the refresh ran, not its current name; null when watchlist_id is null."
)
FIRST_COMPLETED_DESCRIPTION = "When the refresh's earliest stored run completed; null when it has no stored run."
LAST_COMPLETED_DESCRIPTION = "When the refresh's latest stored run completed; null when it has no stored run."
RUN_COUNT_DESCRIPTION = "The number of stored runs; a stopped refresh stores fewer, and a refresh can store none."


class RefreshOutcomeCountsDocument(BaseModel):
    """How many of a refresh's stored runs ended in each outcome; one count for every outcome."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    completed: int = Field(ge=0, description="Stored runs that ended completed.")
    unavailable: int = Field(ge=0, description="Stored runs that ended unavailable.")
    not_applicable: int = Field(ge=0, description="Stored runs that ended not applicable.")
    failed: int = Field(ge=0, description="Stored runs that ended failed.")


type OriginField = Annotated[
    str | None,
    outside_text("What started the refresh: command_line, api or the name a client gave; null without a record."),
]
type OriginKindField = Annotated[
    RefreshOriginKind | None,
    Field(
        description=(
            "What kind of starter began the refresh: schedule, client, api (a caller that named no client) or "
            "command_line; null without a record. Read this field to tell a scheduled refresh from one a client "
            "started, because origin holds a client's own name."
        )
    ),
]
type StartedAtField = Annotated[
    DocumentTimestamp | None,
    Field(description="When the refresh's first entry began; null while it is queued, and without a record."),
]
type EndedAtField = Annotated[
    DocumentTimestamp | None,
    Field(description="When the refresh ended; null while it is queued or running, and without a record."),
]
type EndStateField = Annotated[
    RefreshEndState | None,
    Field(
        description=(
            "queued, completed, stopped, failed or interrupted; null while the refresh runs, and without a record. "
            "queued is not an end: the refresh waits to start. A client treats a value it does not know as unfinished."
        )
    ),
]
type EntryCountField = Annotated[
    int | None, Field(ge=1, description="The number of entries in the refresh; null without a record.")
]
type UnexpectedProblemCountField = Annotated[
    int | None,
    Field(
        ge=0,
        description=(
            "The number of entries that stopped because of an unexpected problem, before they produced an outcome; "
            "null until the refresh ends, for an interrupted refresh, and without a record."
        ),
    ),
]
type NotStartedCountField = Annotated[
    int | None,
    Field(
        ge=0,
        description=(
            "The number of entries that a stop left not started; null until the refresh ends, for an interrupted "
            "refresh, and without a record."
        ),
    ),
]


class RefreshRecordFieldsDocument(BaseModel):
    """The facts of a refresh's stored record, which the refreshes list and the runs comparison both carry.

    Each field is null when the refresh has no record: a refresh from before the engine stored records. A refresh that
    saved no run has no record either, because it saves nothing. A document that carries these facts declares the same
    fields with the same types, so that its own ``schema_version`` stays its first key; this class builds their values.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: OriginField
    origin_kind: OriginKindField
    started_at: StartedAtField
    ended_at: EndedAtField
    end_state: EndStateField
    entry_count: EntryCountField
    unexpected_problem_count: UnexpectedProblemCountField
    not_started_count: NotStartedCountField


class RefreshSummaryItemDocument(BaseModel):
    """One refresh, summarized from its stored runs and its stored record."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    refresh_id: UUID = Field(description=REFRESH_ID_TEXT)
    watchlist_id: UUID | None = Field(description=WATCHLIST_ID_DESCRIPTION)
    watchlist_name: str | None = outside_text(WATCHLIST_NAME_DESCRIPTION)
    first_completed_at: DocumentTimestamp | None = Field(description=FIRST_COMPLETED_DESCRIPTION)
    last_completed_at: DocumentTimestamp | None = Field(description=LAST_COMPLETED_DESCRIPTION)
    run_count: int = Field(ge=0, description=RUN_COUNT_DESCRIPTION)
    outcome_counts: RefreshOutcomeCountsDocument
    origin: OriginField
    origin_kind: OriginKindField
    started_at: StartedAtField
    ended_at: EndedAtField
    end_state: EndStateField
    entry_count: EntryCountField
    unexpected_problem_count: UnexpectedProblemCountField
    not_started_count: NotStartedCountField


class RefreshesListDocument(BaseModel):
    """The whole ``runs refreshes --json`` output: one page of refreshes, latest activity first.

    Latest activity is the end of the refresh, else its latest run, else its start, else the time it was queued.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    has_more: bool = Field(description="True when at least one more refresh follows this page for the same filter.")
    items: tuple[RefreshSummaryItemDocument, ...] = Field(description="The refreshes of this page, newest first.")


def outcome_counts_document(summary: RefreshSummary) -> RefreshOutcomeCountsDocument:
    """Return a refresh summary's outcome counts as the served document, one count for every outcome."""
    return RefreshOutcomeCountsDocument(**{outcome.value: summary.outcome_counts[outcome] for outcome in RunOutcome})


def record_fields(record: RefreshRecord | None) -> RefreshRecordFieldsDocument:
    """Return the record fields of a document for ``record``: every field null when the refresh has no record.

    A refresh that runs has a null ``end_state``, as its record's ``running`` state is not an end state.
    """
    if record is None:
        return RefreshRecordFieldsDocument(
            origin=None,
            origin_kind=None,
            started_at=None,
            ended_at=None,
            end_state=None,
            entry_count=None,
            unexpected_problem_count=None,
            not_started_count=None,
        )
    return RefreshRecordFieldsDocument(
        origin=record.origin,
        origin_kind=origin_kind_of(record.origin),
        started_at=record.started_at,
        ended_at=record.ended_at,
        end_state=_END_STATES.get(record.state),
        entry_count=record.entry_count,
        unexpected_problem_count=record.unexpected_problem_count,
        not_started_count=record.not_started_count,
    )


def build_refresh_item_document(item: RefreshSummary) -> RefreshSummaryItemDocument:
    """Build one refresh's item from its summary, with the facts of its record."""
    return RefreshSummaryItemDocument(
        refresh_id=item.refresh_id,
        watchlist_id=item.watchlist_id,
        watchlist_name=item.watchlist_name,
        first_completed_at=item.first_completed_at,
        last_completed_at=item.last_completed_at,
        run_count=item.run_count,
        outcome_counts=outcome_counts_document(item),
        **record_fields(item.record).model_dump(),
    )


def build_refreshes_list_document(summaries: Sequence[RefreshSummary], *, has_more: bool) -> RefreshesListDocument:
    """Build the refreshes-list document from refresh summaries, keeping their order."""
    return RefreshesListDocument(
        has_more=has_more, items=tuple(build_refresh_item_document(item) for item in summaries)
    )


class StoredRefreshDocument(BaseModel):
    """One refresh read by its ID: the same item the refreshes list holds, with its own version.

    Version 2 adds ``origin_kind`` to the item.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    refresh: RefreshSummaryItemDocument


def build_stored_refresh_document(summary: RefreshSummary) -> StoredRefreshDocument:
    """Build the document of one refresh from its summary."""
    return StoredRefreshDocument(refresh=build_refresh_item_document(summary))


__all__ = [
    "REFRESH_END_STATE_TERMS",
    "REFRESH_ORIGIN_KIND_TERMS",
    "EndStateField",
    "EndedAtField",
    "EntryCountField",
    "NotStartedCountField",
    "OriginField",
    "OriginKindField",
    "RefreshEndState",
    "RefreshOriginKind",
    "StartedAtField",
    "UnexpectedProblemCountField",
    "FIRST_COMPLETED_DESCRIPTION",
    "LAST_COMPLETED_DESCRIPTION",
    "RUN_COUNT_DESCRIPTION",
    "WATCHLIST_ID_DESCRIPTION",
    "WATCHLIST_NAME_DESCRIPTION",
    "StoredRefreshDocument",
    "origin_kind_of",
    "RefreshOutcomeCountsDocument",
    "RefreshRecordFieldsDocument",
    "RefreshSummaryItemDocument",
    "RefreshesListDocument",
    "build_stored_refresh_document",
    "build_refresh_item_document",
    "build_refreshes_list_document",
    "outcome_counts_document",
    "record_fields",
]
