"""The workspace documents built from the application's workspace and sample objects."""

from investment_analysis_engine.application.sample_builds import SampleBuildView
from investment_analysis_engine.application.workspaces import SampleStatus, WorkspaceStatus
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.workspace_documents.sample_workspace import (
    SampleBuildDocument,
    SampleDocument,
    SampleStatusDocument,
    WorkspaceDocument,
)


def _build_document(build: SampleBuildView | None, failure: FailureEnvelope | None) -> SampleBuildDocument | None:
    if build is None:
        return None
    return SampleBuildDocument(
        state=build.state.value,
        completed_steps=build.completed_steps,
        total_steps=build.total_steps,
        failure=failure,
    )


def _status_fields(
    status: SampleStatus, build: SampleBuildView | None, failure: FailureEnvelope | None
) -> dict[str, object]:
    return {
        "state": status.state.value,
        "definition_version": status.definition_version,
        "current_definition_version": status.current_definition_version,
        "build": _build_document(build, failure),
    }


def build_sample_document(
    status: SampleStatus, build: SampleBuildView | None, failure: FailureEnvelope | None
) -> SampleDocument:
    """Build the sample document; ``failure`` is the envelope of a failed build."""
    return SampleDocument.model_validate(_status_fields(status, build, failure))


def build_workspace_document(
    status: WorkspaceStatus, build: SampleBuildView | None, failure: FailureEnvelope | None
) -> WorkspaceDocument:
    """Build the workspace document; ``failure`` is the envelope of a failed build."""
    return WorkspaceDocument(
        active=status.active.value,
        sample=SampleStatusDocument.model_validate(_status_fields(status.sample, build, failure)),
    )


__all__ = ["build_sample_document", "build_workspace_document"]
