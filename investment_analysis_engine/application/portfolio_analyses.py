"""The portfolio analysis operations: prepare one, run it on a job, save it, and read the saved ones.

A portfolio analysis is one run of a portfolio strategy over a whole portfolio. :func:`prepare_portfolio_analysis`
checks the request before any job exists, so a bad request never starts one. :func:`execute_portfolio_analysis` is what
a job runs: it reads the holdings, calculates and, when the caller asked for it, saves one record. The reads
(:func:`list_portfolio_analyses`, :func:`get_portfolio_analysis` and :func:`get_portfolio_analysis_record`) serve the
saved records and never calculate.

The analysis's ID is chosen when the request is prepared. It is the ID of the job and, when the analysis is saved,
the ID of the saved record.
"""

import json
import logging
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from types import MappingProxyType
from uuid import UUID, uuid4

from pydantic import BaseModel, JsonValue

from investment_analysis_engine.analysis.base_portfolio_analyzer import PortfolioAnalysisStopped
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.application.portfolio_jobs import PortfolioOutcome
from investment_analysis_engine.application.portfolio_selections import build_portfolio_selection, portfolio_descriptor
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.data.repositories.database_identity import read_open_database_id
from investment_analysis_engine.data.repositories.exchange_rates import SQLiteExchangeRateRepository
from investment_analysis_engine.data.repositories.filing_facts import SQLiteFilingFactsRepository
from investment_analysis_engine.data.repositories.listing_links import SQLiteListingLinkRepository
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import workspace_settings
from investment_analysis_engine.strategies.portfolio_beta.application import run as run_portfolio_beta
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA, PORTFOLIO_STRATEGIES, PortfolioStrategyDescriptor
from investment_analysis_engine.workspace.codecs import InvalidStoredRunError, UnsupportedRunVersionError
from investment_analysis_engine.workspace.portfolio_runs import (
    PORTFOLIO_RUN_SCHEMA_VERSION,
    SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS,
    PortfolioAnalysisNotFoundError,
    PortfolioAnalysisPage,
    PortfolioAnalysisRun,
)
from investment_analysis_engine.workspace.repositories.portfolio_analysis_runs import (
    SQLitePortfolioAnalysisRepository,
    portfolio_envelope_text,
)

logger = logging.getLogger(__name__)

type PortfolioRunner = Callable[..., object]
"""Runs one portfolio strategy: ``(context, portfolio, selection, /, *, executed_at, cancellation, on_progress)``."""

_RUNNERS: Mapping[str, PortfolioRunner] = MappingProxyType({PORTFOLIO_BETA.method_id: run_portfolio_beta})
"""The function that runs each declared portfolio strategy, by method identifier: a fixed table."""


@dataclass(frozen=True)
class PreparedPortfolioAnalysis:
    """A checked portfolio analysis request, ready to run.

    Attributes:
        portfolio_analysis_id: The ID of the job and of the saved record.
        descriptor: The strategy that runs it.
        portfolio: The holdings, the cash and the return currency.
        selection: The strategy's validated selection.
        save: Whether the analysis is saved when it completes.
        origin: What started it: ``api`` or the name a client gave.
        holdings: How many holdings the analysis reads, as far as the request shows; the
            first progress event corrects it.
    """

    portfolio_analysis_id: UUID
    descriptor: PortfolioStrategyDescriptor
    portfolio: PortfolioInput
    selection: PortfolioBetaSelection
    save: bool
    origin: str
    holdings: int


@dataclass(frozen=True)
class StoredPortfolioAnalysis:
    """A saved portfolio analysis read back: the record and the strategy's result decoded from its evidence."""

    run: PortfolioAnalysisRun
    descriptor: PortfolioStrategyDescriptor
    result: object


def prepare_portfolio_analysis(  # noqa: PLR0913 - each argument is one part of the request
    context: ApplicationContext,
    method_id: str,
    selection_fields: Mapping[str, JsonValue],
    portfolio: PortfolioInput,
    *,
    save: bool,
    origin: str,
) -> PreparedPortfolioAnalysis:
    """Check a request and return it ready to run, with the ID the analysis will have.

    Raises:
        ActionParameterError: If ``method_id`` is not a declared portfolio method, or a selection field is unknown or
            breaks a rule; the parameters are the model's field names.
    """
    descriptor = portfolio_descriptor(method_id)
    selection = build_portfolio_selection(context, method_id, selection_fields)
    holdings = sum(1 for line in portfolio.lines if line.ticker is not None and not line.left_out)
    return PreparedPortfolioAnalysis(
        portfolio_analysis_id=uuid4(),
        descriptor=descriptor,
        portfolio=portfolio,
        selection=selection,
        save=save,
        origin=origin,
        holdings=holdings,
    )


def _record_of(
    prepared: PreparedPortfolioAnalysis, result: object, started_at: datetime, completed_at: datetime
) -> PortfolioAnalysisRun:
    """Build the record of a finished analysis."""
    descriptor = prepared.descriptor
    status = descriptor.behavior.native_status_of(result)
    selection = prepared.selection
    return PortfolioAnalysisRun(
        portfolio_analysis_id=prepared.portfolio_analysis_id,
        analysis_id=descriptor.analysis_id,
        method_id=descriptor.method_id,
        return_currency=prepared.portfolio.return_currency,  # type: ignore[arg-type]
        portfolio=prepared.portfolio,
        requested_selection=json.loads(selection.model_dump_json()),
        started_at=started_at,
        completed_at=completed_at,
        requested_as_of=selection.as_of,
        run_schema_version=PORTFOLIO_RUN_SCHEMA_VERSION,
        config_schema_version=descriptor.config_schema_version,
        method_version=descriptor.method_version,
        result_schema_version=descriptor.result_schema_version,
        evidence_codec_version=descriptor.evidence_codec_version,
        outcome=RunOutcome.from_status(status),
        native_status=status,
        result_evidence=descriptor.behavior.encode_object(result),
    )


def execute_portfolio_analysis(
    context: ApplicationContext,
    prepared: PreparedPortfolioAnalysis,
    cancellation: threading.Event,
    on_progress: Callable[[HoldingProgress], None],
) -> PortfolioOutcome:
    """Run a prepared analysis and save it when asked; a stop returns an outcome with no result.

    An analysis that is saved opens the database first and checks it, so a storage failure is reported before any
    provider call, and the exchange rates and listing links the run reads are kept in that database. An analysis that
    is not saved needs no database.

    Raises:
        DatabaseError: If the analysis is saved and the database is missing, busy or not at the expected revision.
        PortfolioAnalysisConflictError: If a record with the analysis's ID exists already.
    """
    if not prepared.save:
        return _run(context, prepared, cancellation, on_progress, None)
    database = SQLiteDatabase(workspace_settings(context.settings, context.sample_workspace))
    try:
        ensure_database_ready(database)
        stored = replace(
            context,
            listing_links=SQLiteListingLinkRepository(database),
            filing_facts=SQLiteFilingFactsRepository(database),
            exchange_rates=SQLiteExchangeRateRepository(database),
        )
        return _run(stored, prepared, cancellation, on_progress, SQLitePortfolioAnalysisRepository(database))
    finally:
        database.close()


def _run(
    context: ApplicationContext,
    prepared: PreparedPortfolioAnalysis,
    cancellation: threading.Event,
    on_progress: Callable[[HoldingProgress], None],
    repository: SQLitePortfolioAnalysisRepository | None,
) -> PortfolioOutcome:
    """Run the strategy and insert the record into ``repository`` when it is given."""
    started_at = utc_now()
    try:
        result = _RUNNERS[prepared.descriptor.method_id](
            context,
            prepared.portfolio,
            prepared.selection,
            executed_at=started_at,
            cancellation=cancellation,
            on_progress=on_progress,
        )
    except PortfolioAnalysisStopped as stopped:
        logger.info("Portfolio analysis %s was stopped: %s", prepared.portfolio_analysis_id, stopped)
        return PortfolioOutcome(result=None, saved=False)
    if repository is not None:
        repository.insert(_record_of(prepared, result, started_at, utc_now()))
    return PortfolioOutcome(result=result, saved=repository is not None)


def list_portfolio_analyses(context: ApplicationContext, limit: int, offset: int) -> PortfolioAnalysisPage:
    """Return a page of saved portfolio analyses, newest first, and whether more follow it."""
    with open_database(context) as database:
        return SQLitePortfolioAnalysisRepository(database).list(limit, offset)


def get_portfolio_analysis(context: ApplicationContext, portfolio_analysis_id: UUID) -> StoredPortfolioAnalysis:
    """Return one saved portfolio analysis with its result decoded from its own evidence; nothing is calculated.

    Raises:
        PortfolioAnalysisNotFoundError: If no saved analysis has that ID.
        UnsupportedRunVersionError: If the analysis was stored under a version this engine cannot read.
        InvalidStoredRunError: If the stored record is malformed or its strategy is not declared.
    """
    with open_database(context) as database:
        try:
            run = SQLitePortfolioAnalysisRepository(database).get(portfolio_analysis_id)
        except ValueError as exc:
            if isinstance(exc, InvalidStoredRunError | UnsupportedRunVersionError):
                raise
            logger.exception("Portfolio analysis %s could not be read.", portfolio_analysis_id)
            raise InvalidStoredRunError(
                f"Portfolio analysis {portfolio_analysis_id} could not be read: "
                "its stored record is malformed or does not match its summary."
            ) from exc
    if run is None:
        raise PortfolioAnalysisNotFoundError(f"No portfolio analysis with ID {portfolio_analysis_id} exists.")
    descriptor = portfolio_descriptor_of_run(run)
    return StoredPortfolioAnalysis(
        run=run, descriptor=descriptor, result=descriptor.behavior.decode(run.result_evidence)
    )


def portfolio_descriptor_of_run(run: PortfolioAnalysisRun) -> PortfolioStrategyDescriptor:
    """Return the strategy a saved analysis names, which this engine must still declare and read.

    Raises:
        InvalidStoredRunError: If the strategy is not declared or the stored versions are not the ones it reads.
    """
    descriptor = next((item for item in PORTFOLIO_STRATEGIES if item.method_id == run.method_id), None)
    if descriptor is None or descriptor.analysis_id != run.analysis_id:
        raise InvalidStoredRunError(
            f"Portfolio analysis {run.portfolio_analysis_id} names a strategy this engine lacks."
        )
    stored = (
        run.config_schema_version,
        run.method_version,
        run.result_schema_version,
        run.evidence_codec_version,
    )
    read = (
        descriptor.config_schema_version,
        descriptor.method_version,
        descriptor.result_schema_version,
        descriptor.evidence_codec_version,
    )
    if stored != read:
        raise InvalidStoredRunError(
            f"Portfolio analysis {run.portfolio_analysis_id} stores versions {stored} and this engine reads {read}."
        )
    return descriptor


@dataclass(frozen=True)
class PortfolioRecord:
    """The stored record of one saved portfolio analysis, as written, with the engine and database that hold it."""

    portfolio_analysis_id: UUID
    engine_version: str
    database_id: UUID | None
    readable: bool
    versions: Mapping[str, int]
    envelope: dict[str, JsonValue]


def get_portfolio_analysis_record(context: ApplicationContext, portfolio_analysis_id: UUID) -> PortfolioRecord:
    """Return the stored record of one analysis, built from its row alone.

    It answers for an analysis this engine cannot read.

    Raises:
        PortfolioAnalysisNotFoundError: If no saved analysis has that ID.
        InvalidStoredRunError: If the stored envelope cannot be read as a JSON object.
    """
    with open_database(context) as database:
        row = SQLitePortfolioAnalysisRepository(database).get_row(portfolio_analysis_id)
        database_id = read_open_database_id(database)
    if row is None:
        raise PortfolioAnalysisNotFoundError(f"No portfolio analysis with ID {portfolio_analysis_id} exists.")
    try:
        envelope = json.loads(portfolio_envelope_text(row))
        if not isinstance(envelope, dict):
            raise ValueError("The stored envelope is not an object.")
    except ValueError as exc:
        raise InvalidStoredRunError(
            f"Portfolio analysis {portfolio_analysis_id} could not be read: "
            "its stored record is malformed or does not match its summary."
        ) from exc
    versions = {
        name: row[name]
        for name in (
            "run_schema_version",
            "config_schema_version",
            "method_version",
            "result_schema_version",
            "evidence_codec_version",
        )
    }
    readable = _readable(row)
    return PortfolioRecord(
        portfolio_analysis_id=portfolio_analysis_id,
        engine_version=engine_version(),
        database_id=database_id,
        readable=readable,
        versions=versions,
        envelope=envelope,
    )


def _readable(row: Mapping[str, object]) -> bool:
    """Return whether this engine reads a stored row: its envelope version, its strategy and every version it stores."""
    descriptor = next((item for item in PORTFOLIO_STRATEGIES if item.method_id == row["method_id"]), None)
    return (
        row["run_schema_version"] in SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS
        and descriptor is not None
        and descriptor.analysis_id == row["analysis_id"]
        and (
            row["config_schema_version"],
            row["method_version"],
            row["result_schema_version"],
            row["evidence_codec_version"],
        )
        == (
            descriptor.config_schema_version,
            descriptor.method_version,
            descriptor.result_schema_version,
            descriptor.evidence_codec_version,
        )
    )


def document_of(stored: StoredPortfolioAnalysis) -> BaseModel:
    """Return the strategy's document of a saved analysis."""
    return stored.descriptor.behavior.document_of(stored.result, str(stored.run.portfolio_analysis_id))


def native_status_of(stored: StoredPortfolioAnalysis) -> CalculationStatus:
    """Return the status a saved analysis reports."""
    return stored.run.native_status


__all__ = [
    "PortfolioRecord",
    "PreparedPortfolioAnalysis",
    "StoredPortfolioAnalysis",
    "document_of",
    "execute_portfolio_analysis",
    "get_portfolio_analysis",
    "get_portfolio_analysis_record",
    "list_portfolio_analyses",
    "native_status_of",
    "portfolio_descriptor_of_run",
    "prepare_portfolio_analysis",
]
