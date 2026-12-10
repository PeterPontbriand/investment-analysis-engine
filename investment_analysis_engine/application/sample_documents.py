"""The workspace documents built from the application's workspace objects."""

from investment_analysis_engine.application.service_store import StoredWorkspace
from investment_analysis_engine.application.workspaces import WorkspaceStatus
from investment_analysis_engine.workspace_documents.sample_workspace import (
    SampleStatusDocument,
    WorkspaceDocument,
    WorkspacesDocument,
)


def build_workspace_document(entry: StoredWorkspace) -> WorkspaceDocument:
    """Build the document of one workspace."""
    return WorkspaceDocument(name=entry.name, kind=entry.kind.value)


def build_workspaces_document(status: WorkspaceStatus) -> WorkspacesDocument:
    """Build the document of a user's workspaces."""
    return WorkspacesDocument(
        items=tuple(build_workspace_document(entry) for entry in status.workspaces),
        sample=SampleStatusDocument(
            available=status.sample.available,
            definition_version=status.sample.definition_version,
            built_on=status.sample.built_on,
        ),
    )


__all__ = ["build_workspace_document", "build_workspaces_document"]
