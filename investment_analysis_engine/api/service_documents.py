"""The status document of a running engine: what ``GET /v1/service`` answers."""

from collections.abc import Sequence
from uuid import UUID

from investment_analysis_engine.api.documents import installed_engine_version
from investment_analysis_engine.api.request_log import ServiceActivity
from investment_analysis_engine.workspace_documents.service import EngineStatusDocument, LatestErrorDocument


def build_engine_status(
    running: UUID | None, queued: Sequence[UUID], activity: ServiceActivity
) -> EngineStatusDocument:
    """Build the engine's status from its refresh queue and the requests it has served.

    ``next_scheduled_run`` is always null: the engine has no schedules yet.
    """
    error = activity.latest_error
    return EngineStatusDocument(
        engine_version=installed_engine_version(),
        started_at=activity.started_at,
        running_refresh_id=running,
        queued_refresh_ids=tuple(queued),
        next_scheduled_run=None,
        latest_error=(
            None
            if error is None
            else LatestErrorDocument(
                reason_code=error.reason_code.value, occurred_at=error.occurred_at, request_id=error.request_id
            )
        ),
    )


__all__ = ["build_engine_status"]
