"""The workspace documents: a user's workspaces with the shipped sample's availability, and one workspace.

They are the documents of ``ian workspace`` and of the API's workspace endpoints. A workspace's kind is ``user`` for a
workspace that holds the user's own data, and ``sample`` for one that holds a copy of the sample the engine ships,
whose changes are discarded when the workspace is deleted.

Each document carries a ``schema_version``. The sample's status is that of the sample the engine ships, never of a
workspace's copy.
"""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT

type WorkspaceKindName = Literal["user", "sample"]
"""The kinds of workspace: one that holds the user's own data, and one that holds a copy of the sample."""


WORKSPACE_TERMS: Final[Mapping[str, str]] = MappingProxyType({"user": "own-workspace", "sample": "sample-workspace"})
"""The glossary term that explains each kind of workspace."""


class SampleStatusDocument(BaseModel):
    """The sample this engine ships."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    available: bool = Field(
        description="Whether a sample workspace can be created; false only when this installation lacks the sample or "
        "it is damaged."
    )
    definition_version: int | None = Field(
        description="The version of the sample definition the sample was prepared from; null when not available."
    )
    built_on: date | None = Field(description="The date the sample was prepared; null when not available.")


class WorkspaceDocument(BaseModel):
    """One workspace: its name and its kind."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    name: str = outside_text(
        "The workspace's name, which a request names in the IAN-Workspace header; default is your own."
    )
    kind: WorkspaceKindName = Field(
        description="user for a workspace of the user's own data, sample for a sample copy."
    )


class WorkspacesDocument(BaseModel):
    """The user's workspaces and the shipped sample's status."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    items: tuple[WorkspaceDocument, ...] = Field(
        description="The user's workspaces: default first, then the others by name."
    )
    sample: SampleStatusDocument = Field(description="The sample this engine ships.")


__all__ = [
    "WORKSPACE_TERMS",
    "SampleStatusDocument",
    "WorkspaceDocument",
    "WorkspaceKindName",
    "WorkspacesDocument",
]
