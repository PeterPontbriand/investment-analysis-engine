"""The stored record of one refresh: where it is, how it ended and how many entries it held.

A refresh that saves its runs leaves one :class:`RefreshRecord`, whatever happens to it. The saved runs stay in the
Analysis Run store; the record holds the facts that no saved run holds, such as an entry that stopped because of an
unexpected problem, or an entry that a stop left not started.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final
from uuid import UUID

from pydantic import AwareDatetime

from investment_analysis_engine.analysis.run_models import _FrozenModel

REFRESH_RECORD_SCHEMA_VERSION: Final = 1
"""The version of the stored record's shape; a change to the shape raises it."""

ORIGIN_COMMAND_LINE: Final = "command_line"
"""The origin of a refresh that the command line started."""

ORIGIN_API: Final = "api"
"""The origin of a refresh that an API client started and that named no client."""

ORIGIN_SCHEDULE: Final = "schedule"
"""The origin of a refresh that the engine's scheduler started."""


class RefreshRecordState(StrEnum):
    """Where a refresh is, or how it ended. A client treats a value it does not know as unfinished.

    ``queued`` and ``running`` are not end states: the refresh has no end time and no counts yet. ``interrupted`` means
    the engine stopped while the refresh was queued or running, which the next start of the engine found; its counts
    stay empty because the engine cannot know them. A ``failed`` refresh has empty counts when it raised before it
    settled its entries.
    """

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    STOPPED = "stopped"
    FAILED = "failed"
    INTERRUPTED = "interrupted"

    @property
    def is_end_state(self) -> bool:
        """Whether the refresh has ended in this state."""
        return self not in (RefreshRecordState.QUEUED, RefreshRecordState.RUNNING)


@dataclass(frozen=True)
class NewRefreshRecord:
    """What the engine knows about a refresh before it starts.

    Attributes:
        refresh_id: The refresh's ID.
        watchlist_id: The watchlist the refresh ran, or ``None`` for a list of entries.
        watchlist_name: The watchlist's name when the refresh began; ``None`` exactly when ``watchlist_id`` is.
        origin: What started the refresh: ``command_line``, ``api`` or the name a client gave.
        entry_count: How many entries the refresh holds.
    """

    refresh_id: UUID
    watchlist_id: UUID | None
    watchlist_name: str | None
    origin: str
    entry_count: int


class RefreshRecord(_FrozenModel):
    """One stored refresh record.

    Attributes:
        refresh_id: The refresh's ID.
        watchlist_id: The watchlist the refresh ran, or ``None`` for a list of entries.
        watchlist_name: The watchlist's name when the refresh began; ``None`` exactly when ``watchlist_id`` is.
        origin: What started the refresh.
        state: Where the refresh is, or how it ended.
        queued_at: When the engine recorded the refresh.
        started_at: When its first entry began; ``None`` while it is queued, and for a refresh that ended queued.
        ended_at: When it ended; ``None`` while it is queued or running.
        entry_count: How many entries it holds.
        unexpected_problem_count: How many entries stopped because of an unexpected problem; ``None`` until it ends,
            for an interrupted refresh, and for a refresh that failed before it settled its entries.
        not_started_count: How many entries a stop left not started; ``None`` in the same cases.
    """

    refresh_id: UUID
    watchlist_id: UUID | None
    watchlist_name: str | None
    origin: str
    state: RefreshRecordState
    queued_at: AwareDatetime
    started_at: AwareDatetime | None = None
    ended_at: AwareDatetime | None = None
    entry_count: int
    unexpected_problem_count: int | None = None
    not_started_count: int | None = None


__all__ = [
    "ORIGIN_API",
    "ORIGIN_COMMAND_LINE",
    "ORIGIN_SCHEDULE",
    "REFRESH_RECORD_SCHEMA_VERSION",
    "NewRefreshRecord",
    "RefreshRecord",
    "RefreshRecordState",
]
