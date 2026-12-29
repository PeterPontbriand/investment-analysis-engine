"""The documents of a portfolio analysis job: its events, its progress and the document a poll returns.

A portfolio analysis job records one event each time a holding has been read. An event is built, and its serialized size
measured, once, when the application records it (:func:`event_recorder`); a poll builds nothing and selects among the
recorded events. The job's finished analysis is the strategy's own document with its text, as
``GET /v1/portfolio-analyses/{portfolio_analysis_id}`` returns a saved one.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SerializeAsAny, model_validator

from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.api.documents import AnalysisTextDocument, build_analysis_text_document
from investment_analysis_engine.api.responses import document_body
from investment_analysis_engine.application.portfolio_jobs import EventRecorder, PortfolioJobView
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import (
    METHOD_ID_TEXT,
    SCHEMA_VERSION_TEXT,
    TICKER_TEXT,
)
from investment_analysis_engine.reporting.documents.strategy_document import document_license_classes
from investment_analysis_engine.strategy_wiring import PortfolioStrategyDescriptor
from investment_analysis_engine.workspace_documents.portfolio_analyses import PORTFOLIO_ANALYSIS_ID_TEXT


class PortfolioAnalysisDocument(BaseModel):
    """One portfolio analysis: the strategy's document and its text.

    An analysis that is unavailable or not applicable is still an analysis document, because ``document`` reports it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    portfolio_analysis_id: UUID = Field(description=PORTFOLIO_ANALYSIS_ID_TEXT)
    document: SerializeAsAny[BaseModel] = Field(
        description="The strategy's document, as its command's --json writes it; its analysis key says which strategy."
    )
    text: AnalysisTextDocument = Field(description="The same analysis as text, in each presentation mode.")


class PortfolioEventDocument(BaseModel):
    """One event of a portfolio analysis job: a holding was read.

    ``sequence`` counts the job's events from 1 in the order they were recorded. ``position`` is the holding's 0-based
    place among the holdings the analysis reads, in the order of the request.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    sequence: int = Field(ge=1, description="The number of the event within the job, from 1.")
    position: int = Field(ge=0, description="The place of the holding among those the analysis reads, from 0.")
    ticker: str = Field(description=TICKER_TEXT)
    finished: int = Field(ge=1, description="How many holdings were read when this one finished, this one included.")
    total: int = Field(ge=1, description="How many holdings the analysis reads.")


class PortfolioTotalsDocument(BaseModel):
    """How far the analysis has come, counted in holdings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total: int = Field(
        ge=0,
        description=(
            "The number of holdings the analysis reads. It is the number of lines with a ticker that the request did "
            "not leave out until the first holding finishes, and the number the analysis itself counts from then on."
        ),
    )
    finished: int = Field(ge=0, description="Holdings that have been read.")
    remaining: int = Field(ge=0, description="Holdings not yet read; above zero after a stop.")


class PortfolioJobDocument(BaseModel):
    """A portfolio analysis job as it is now, with the events recorded after the sequence the poll named.

    ``state`` is an open vocabulary: ``queued``, ``running``, ``stopping``, ``completed``, ``stopped`` and ``failed``.
    ``analysis`` is set for ``completed``, ``failure`` for ``failed``; a ``stopped`` job has neither, because a stop
    ends the analysis before it has a result. The job lives in the server's memory only: after a restart a poll finds
    no job, and a saved analysis is read from ``GET /v1/portfolio-analyses/{portfolio_analysis_id}``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    portfolio_analysis_id: UUID = Field(description=PORTFOLIO_ANALYSIS_ID_TEXT)
    method_id: str = Field(description=METHOD_ID_TEXT)
    origin: str = outside_text("What started the analysis: api or the name a client gave.")
    state: str = Field(
        description=(
            "queued, running, stopping, completed, stopped or failed; treat any other value as running. A queued job "
            "waits for the job before it and has no events yet."
        )
    )
    save: bool = Field(description="Whether the analysis is saved when it completes, as the request asked.")
    saved: bool = Field(
        description="Whether the analysis was saved. True only for a completed job whose request asked to save it."
    )
    totals: PortfolioTotalsDocument
    events: tuple[PortfolioEventDocument, ...] = Field(
        description="The events after the requested sequence, up to 1,048,576 bytes; at least one when one is waiting."
    )
    next_after: int = Field(description="The last sequence in events, or the requested one when there are none.")
    has_more: bool = Field(description="Whether recorded events remain after those returned; poll again at once.")
    analysis: PortfolioAnalysisDocument | None = Field(
        description="The finished analysis once the job completed; null otherwise."
    )
    failure: FailureEnvelope | None = Field(description="Why the job failed after it was accepted; null otherwise.")

    @model_validator(mode="after")
    def _consistent(self) -> "PortfolioJobDocument":
        """Require the analysis or the failure to match the state."""
        if (self.analysis is not None) != (self.state == "completed"):
            raise ValueError("analysis is set if and only if the state is completed.")
        if (self.failure is not None) != (self.state == "failed"):
            raise ValueError("failure is set if and only if the state is failed.")
        if self.saved and self.state != "completed":
            raise ValueError("saved is true only when the state is completed.")
        return self


def build_portfolio_analysis_document(
    descriptor: PortfolioStrategyDescriptor, result: object, portfolio_analysis_id: UUID
) -> PortfolioAnalysisDocument:
    """Build the analysis document of a result: the strategy's document and its text in every mode."""
    behavior = descriptor.behavior
    identifier = str(portfolio_analysis_id)
    document = behavior.document_of(result, identifier)
    return PortfolioAnalysisDocument(
        portfolio_analysis_id=portfolio_analysis_id,
        document=document,
        text=build_analysis_text_document(document, lambda mode: behavior.render_of(result, mode, identifier)),
    )


def _event_of(sequence: int, progress: HoldingProgress) -> PortfolioEventDocument:
    """Build the event document of one finished holding."""
    return PortfolioEventDocument(
        sequence=sequence,
        position=progress.position,
        ticker=progress.ticker,
        finished=progress.finished,
        total=progress.total,
    )


def event_recorder() -> EventRecorder[PortfolioEventDocument]:
    """Return the function that builds an event and measures it, which the job calls once per event."""

    def record(sequence: int, progress: HoldingProgress) -> tuple[PortfolioEventDocument, int]:
        event = _event_of(sequence, progress)
        return event, len(document_body(event))

    return record


def build_portfolio_job_document(
    view: PortfolioJobView[PortfolioEventDocument],
    descriptor: PortfolioStrategyDescriptor,
    failure: FailureEnvelope | None,
) -> PortfolioJobDocument:
    """Build the job document of a view; ``failure`` is the envelope of the view's failure, when it has one."""
    outcome = view.outcome
    analysis = (
        None
        if outcome is None or outcome.result is None
        else build_portfolio_analysis_document(descriptor, outcome.result, view.portfolio_analysis_id)
    )
    # A document that carries no license marks cannot be told to a client; refuse it here, not at a later poll.
    if analysis is not None:
        document_license_classes(analysis.document)
    return PortfolioJobDocument(
        portfolio_analysis_id=view.portfolio_analysis_id,
        method_id=view.method_id,
        origin=view.origin,
        state=view.state.value,
        save=view.save,
        saved=outcome is not None and outcome.saved,
        totals=PortfolioTotalsDocument(
            total=view.totals.total, finished=view.totals.finished, remaining=view.totals.remaining
        ),
        events=tuple(item.event for item in view.events),
        next_after=view.next_after,
        has_more=view.has_more,
        analysis=analysis,
        failure=failure,
    )


__all__ = [
    "PortfolioAnalysisDocument",
    "PortfolioEventDocument",
    "PortfolioJobDocument",
    "PortfolioTotalsDocument",
    "build_portfolio_analysis_document",
    "build_portfolio_job_document",
    "event_recorder",
]
