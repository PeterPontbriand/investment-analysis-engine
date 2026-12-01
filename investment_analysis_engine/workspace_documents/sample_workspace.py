"""The workspace documents: the active workspace and the sample's state, for ``ian workspace`` and the API.

Both documents carry a ``schema_version``. The sample's state is the pristine sample's, not the working copy's; a
sample that failed to build carries the failure envelope of that build, which names a category and never a path.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.reporting.documents.failure import FailureEnvelope

type WorkspaceName = Literal["user", "sample"]
"""The workspaces: the user's own and the sample."""

type SampleStateName = Literal["absent", "building", "ready", "failed", "outdated"]
"""Where the pristine sample is; a client treats a value it does not know as not ready."""

type BuildStateName = Literal["running", "completed", "failed"]
"""Where a sample build is; a client treats a value it does not know as unfinished."""


WORKSPACE_TERMS: Final[Mapping[str, str]] = MappingProxyType({"user": "own-workspace", "sample": "sample-workspace"})
"""The glossary term that explains each workspace."""

SAMPLE_STATE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "absent": "sample-status",
        "building": "sample-status",
        "ready": "sample-status",
        "failed": "sample-status",
        "outdated": "sample-status",
    }
)
"""The glossary term that explains each state of the sample; the states share one entry."""

BUILD_STATE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {"running": "sample-status", "completed": "sample-status", "failed": "sample-status"}
)
"""The glossary term that explains each state of a sample build; they share the sample's entry."""


class SampleBuildDocument(BaseModel):
    """The latest sample build of this server."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: BuildStateName = Field(description="Where the build is.")
    completed_steps: int = Field(description="The steps done so far.")
    total_steps: int = Field(description="The steps in all.")
    failure: FailureEnvelope | None = Field(description="Why the build failed; null unless it did.")


class SampleStatusDocument(BaseModel):
    """The pristine sample's state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: SampleStateName = Field(description="Where the pristine sample is.")
    definition_version: int | None = Field(
        description="The version of the sample definition the pristine sample was built from; null when there is none."
    )
    current_definition_version: int = Field(description="The version of the sample definition this build offers.")
    build: SampleBuildDocument | None = Field(
        description="The latest build this server started; null when it has started none."
    )


class SampleDocument(SampleStatusDocument):
    """The pristine sample, as ``GET /v1/sample`` and ``ian sample`` commands report it."""

    schema_version: Literal[1] = 1


class WorkspaceDocument(BaseModel):
    """The active workspace and the pristine sample's state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    active: WorkspaceName = Field(description="The workspace every operation works on: user or sample.")
    sample: SampleStatusDocument = Field(description="The pristine sample's state.")


__all__ = [
    "BUILD_STATE_TERMS",
    "SAMPLE_STATE_TERMS",
    "WORKSPACE_TERMS",
    "BuildStateName",
    "SampleBuildDocument",
    "SampleDocument",
    "SampleStateName",
    "SampleStatusDocument",
    "WorkspaceDocument",
    "WorkspaceName",
]
