"""The documents of saved portfolio analyses: the list and the stored record.

The list shows the indexed columns only, so one damaged record never hides the others. The record is the export of an
analysis: the envelope as stored, the versions it stores and the identity of the database that holds it. Nothing here is
recalculated, and no strategy's codec is called.
"""

from collections.abc import Mapping
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.reporting.documents.shared_fields import METHOD_ID_TEXT, SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.workspace.portfolio_runs import PortfolioAnalysisSummary

PORTFOLIO_ANALYSIS_ID_TEXT = "The analysis's ID. It is the ID of its job, never changes and is never reused."


class PortfolioAnalysisSummaryDocument(BaseModel):
    """One saved portfolio analysis, summarized."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    portfolio_analysis_id: UUID = Field(description=PORTFOLIO_ANALYSIS_ID_TEXT)
    analysis_id: str = Field(description="The analysis identifier of the strategy that ran it.")
    method_id: str = Field(description=METHOD_ID_TEXT)
    outcome: RunOutcome
    completed_at: DocumentTimestamp
    return_currency: str = Field(description="The currency the analysis was measured in, USD or CAD.")


class PortfolioAnalysesListDocument(BaseModel):
    """One page of saved portfolio analyses, most recently completed first."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    has_more: bool = Field(description="True when at least one more analysis follows this page.")
    items: tuple[PortfolioAnalysisSummaryDocument, ...] = Field(description="The saved analyses of this page.")


class PortfolioRecordVersions(BaseModel):
    """The version numbers a saved portfolio analysis stores in its row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_schema_version: int = Field(description="The version of the record's envelope.")
    config_schema_version: int = Field(description="The version of the strategy's selection.")
    method_version: int = Field(description="The version of the strategy's method.")
    result_schema_version: int = Field(description="The version of the strategy's result.")
    evidence_codec_version: int = Field(description="The version of the strategy's stored evidence.")


class PortfolioAnalysisRecordDocument(BaseModel):
    """The stored record of one saved portfolio analysis.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    engine_version: str = Field(description="The version of the engine that wrote this document.")
    database_id: UUID | None = Field(
        description=(
            "The identity of the database that holds the analysis, as GET /v1/database shows it. A reference to the "
            "analysis is this ID with portfolio_analysis_id. Null if the database comes from a version that wrote no "
            "identity."
        )
    )
    portfolio_analysis_id: UUID = Field(description=PORTFOLIO_ANALYSIS_ID_TEXT)
    versions: PortfolioRecordVersions = Field(description="The versions the analysis stores.")
    readable: bool = Field(
        description=(
            "Whether this engine reads the analysis: every stored version is one it reads, and it declares the "
            "analysis's strategy. When false, GET /v1/portfolio-analyses/{portfolio_analysis_id} refuses it, and this "
            "record is the way to see what it said."
        )
    )
    envelope: dict[str, JsonValue] = Field(
        description=(
            "The stored envelope, as written: the portfolio as sent, the selection, the times and the strategy's "
            "evidence. Its fields are those of its run_schema_version; the engine does not convert them."
        )
    )


def build_portfolio_analyses_list_document(
    summaries: tuple[PortfolioAnalysisSummary, ...], *, has_more: bool
) -> PortfolioAnalysesListDocument:
    """Build the list document from summaries, keeping their order."""
    return PortfolioAnalysesListDocument(
        has_more=has_more,
        items=tuple(
            PortfolioAnalysisSummaryDocument(
                portfolio_analysis_id=item.portfolio_analysis_id,
                analysis_id=item.analysis_id,
                method_id=item.method_id,
                outcome=item.outcome,
                completed_at=item.completed_at,
                return_currency=item.return_currency,
            )
            for item in summaries
        ),
    )


def build_portfolio_record_document(  # noqa: PLR0913 - each argument is one part of the document
    *,
    portfolio_analysis_id: UUID,
    engine_version: str,
    database_id: UUID | None,
    readable: bool,
    versions: Mapping[str, int],
    envelope: dict[str, JsonValue],
) -> PortfolioAnalysisRecordDocument:
    """Build the record document of one saved portfolio analysis."""
    return PortfolioAnalysisRecordDocument(
        engine_version=engine_version,
        database_id=database_id,
        portfolio_analysis_id=portfolio_analysis_id,
        versions=PortfolioRecordVersions(**versions),
        readable=readable,
        envelope=envelope,
    )


__all__ = [
    "PORTFOLIO_ANALYSIS_ID_TEXT",
    "PortfolioAnalysesListDocument",
    "PortfolioAnalysisRecordDocument",
    "PortfolioAnalysisSummaryDocument",
    "PortfolioRecordVersions",
    "build_portfolio_analyses_list_document",
    "build_portfolio_record_document",
]
