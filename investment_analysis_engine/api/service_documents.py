"""The status document of a running engine: what ``GET /v1/service`` answers."""

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from investment_analysis_engine.api.documents import installed_engine_version
from investment_analysis_engine.api.request_log import ServiceActivity
from investment_analysis_engine.data.price_lookup import PRICE_LOOKUP_COUNTS
from investment_analysis_engine.workspace_documents.service import (
    EngineStatusDocument,
    LatestErrorDocument,
    PriceLookupCountsDocument,
)


def build_engine_status(
    running: UUID | None, queued: Sequence[UUID], activity: ServiceActivity, next_scheduled_run: datetime | None
) -> EngineStatusDocument:
    """Build the engine's status from its refresh queue, the requests it has served and its next scheduled run.

    ``next_scheduled_run`` is ``None`` when the engine runs no scheduler (``ian serve``) or no schedule is set.
    """
    error = activity.latest_error
    counts = PRICE_LOOKUP_COUNTS.snapshot()
    return EngineStatusDocument(
        engine_version=installed_engine_version(),
        started_at=activity.started_at,
        running_refresh_id=running,
        queued_refresh_ids=tuple(queued),
        next_scheduled_run=next_scheduled_run,
        latest_error=(
            None
            if error is None
            else LatestErrorDocument(
                reason_code=error.reason_code.value, occurred_at=error.occurred_at, request_id=error.request_id
            )
        ),
        price_lookups=PriceLookupCountsDocument(
            provider_calls=counts.provider_calls,
            provider_requests=counts.provider_requests,
            cache_hits=counts.cache_hits,
            shared_requests=counts.shared_requests,
        ),
    )


__all__ = ["build_engine_status"]
