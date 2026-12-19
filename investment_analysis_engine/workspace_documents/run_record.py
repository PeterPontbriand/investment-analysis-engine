"""The run record document: the stored record of one saved run, for any run, readable by this engine or not.

The record is the export of a run. It holds the stored envelope exactly as the engine reads it back, the versions the
run stores and the identity of the database that holds it. An app may keep the document beside its own record of the
run. The engine imports no record: an imported run would claim a history the engine did not make. Nothing here is
recalculated, and no strategy's codec is called.
"""

import json
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from investment_analysis_engine.reporting.documents.shared_fields import SCHEMA_VERSION_TEXT
from investment_analysis_engine.workspace.codecs import InvalidStoredRunError, stored_versions
from investment_analysis_engine.workspace.repositories.analysis_runs import StoredRun
from investment_analysis_engine.workspace.repositories.run_envelope import envelope_text
from investment_analysis_engine.workspace_documents.runs_compare import CompareColumn, run_is_readable


class RunRecordVersions(BaseModel):
    """The six version numbers a saved run stores in its row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_schema_version: int = Field(description="The version of the run envelope.")
    config_schema_version: int = Field(description="The version of the strategy's configuration.")
    method_version: int = Field(description="The version of the strategy's method.")
    result_schema_version: int = Field(description="The version of the strategy's result.")
    evidence_codec_version: int = Field(description="The version of the strategy's stored evidence.")
    projection_version: int = Field(description="The version of the replay projection.")


class RunRecordDocument(BaseModel):
    """The stored record of one saved run.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    engine_version: str = Field(description="The version of the engine that wrote this document.")
    database_id: UUID | None = Field(
        description=(
            "The identity of the database that holds the run, as GET /v1/database shows it. A reference to the run is "
            "this ID with analysis_run_id. Null if the database comes from a version that wrote no identity."
        )
    )
    analysis_run_id: UUID = Field(description="The run's ID. It never changes and is never reused.")
    versions: RunRecordVersions = Field(description="The versions the run stores.")
    readable: bool = Field(
        description=(
            "Whether this engine reads the run: every stored version is one it reads, and it declares the run's "
            "strategy. When false, GET /v1/runs/{analysis_run_id} and the other run documents refuse the run, and "
            "this record is the way to see what it said."
        )
    )
    envelope: dict[str, JsonValue] = Field(
        description=(
            "The stored run envelope, as written. Its fields are those of its run_schema_version; the engine "
            "does not convert them."
        )
    )


def build_run_record(
    record: StoredRun, column: CompareColumn | None, *, engine_version: str, database_id: UUID | None
) -> RunRecordDocument:
    """Build the record of one stored run.

    Raises:
        InvalidStoredRunError: If the stored envelope cannot be read as a JSON object, naming the run.
    """
    try:
        envelope = json.loads(envelope_text(record.row))
        if not isinstance(envelope, dict):
            raise ValueError("The stored envelope is not an object.")
    except ValueError as exc:
        raise InvalidStoredRunError(
            f"Analysis Run {record.analysis_run_id} could not be read: "
            "its stored record is malformed or does not match its summary."
        ) from exc
    versions = stored_versions(record.row)
    return RunRecordDocument(
        engine_version=engine_version,
        database_id=database_id,
        analysis_run_id=record.analysis_run_id,
        versions=RunRecordVersions(**vars(versions)),
        readable=run_is_readable(record.row, column),
        envelope=envelope,
    )


__all__ = ["RunRecordDocument", "RunRecordVersions", "build_run_record"]
