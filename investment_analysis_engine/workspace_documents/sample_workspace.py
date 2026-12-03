"""The workspace document: the active workspace and the shipped sample's availability.

It is the document of ``ian workspace`` and of the API's workspace endpoints.

The document carries a ``schema_version``. The sample's status is that of the sample the engine ships, never of the
working copy.
"""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

type WorkspaceName = Literal["user", "sample"]
"""The workspaces: the user's own and the sample."""


WORKSPACE_TERMS: Final[Mapping[str, str]] = MappingProxyType({"user": "own-workspace", "sample": "sample-workspace"})
"""The glossary term that explains each workspace."""


class SampleStatusDocument(BaseModel):
    """The sample this engine ships."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    available: bool = Field(
        description="Whether the sample can be opened; false only when this installation lacks it or it is damaged."
    )
    definition_version: int | None = Field(
        description="The version of the sample definition the sample was prepared from; null when not available."
    )
    built_on: date | None = Field(description="The date the sample was prepared; null when not available.")


class WorkspaceDocument(BaseModel):
    """The active workspace and the shipped sample's status."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = 2
    active: WorkspaceName = Field(description="The workspace every operation works on: user or sample.")
    sample: SampleStatusDocument = Field(description="The sample this engine ships.")


__all__ = ["WORKSPACE_TERMS", "SampleStatusDocument", "WorkspaceDocument", "WorkspaceName"]
