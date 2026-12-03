"""The workspace document built from the application's workspace objects."""

from investment_analysis_engine.application.workspaces import WorkspaceStatus
from investment_analysis_engine.workspace_documents.sample_workspace import SampleStatusDocument, WorkspaceDocument


def build_workspace_document(status: WorkspaceStatus) -> WorkspaceDocument:
    """Build the workspace document."""
    return WorkspaceDocument(
        active=status.active.value,
        sample=SampleStatusDocument(
            available=status.sample.available,
            definition_version=status.sample.definition_version,
            built_on=status.sample.built_on,
        ),
    )


__all__ = ["build_workspace_document"]
