"""SQLite-backed append-only repository of saved portfolio analyses: insert, get, list.

Like the Analysis Run repository, it only reads and writes against a caller-owned, migrated database. A saved portfolio
analysis is immutable: insertion is the only write, a duplicate ID is a conflict, and there is no update or delete.
``list`` reads only the indexed columns, so one corrupt envelope cannot break listing; ``get`` decodes the envelope and
cross-checks it against its own indexed columns.
"""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any, ClassVar
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.personal_use_mark import mark_personal_use_data, provider_ids_in
from investment_analysis_engine.data.repositories.schema import portfolio_analysis_runs
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.codecs import UnsupportedRunVersionError
from investment_analysis_engine.workspace.portfolio_runs import (
    SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS,
    PortfolioAnalysisPage,
    PortfolioAnalysisRun,
    PortfolioAnalysisSummary,
)
from investment_analysis_engine.workspace.repositories.run_envelope import (
    FIRST_COMPRESSED_VERSION,
    compress_envelope,
    envelope_text,
)

_ADAPTER: TypeAdapter[PortfolioAnalysisRun] = TypeAdapter(PortfolioAnalysisRun)


class PortfolioAnalysisConflictError(ValueError):
    """A saved portfolio analysis with the same ID exists already; only a defect can cause it."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.EXECUTION_ERROR


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant as fixed-width UTC text."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _text(run: PortfolioAnalysisRun) -> str:
    """Encode the envelope as canonical JSON text."""
    return json.dumps(
        run.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def portfolio_envelope_text(row: Mapping[str, Any]) -> str:
    """Return the envelope JSON text of a stored row; every portfolio envelope is stored compressed.

    Raises:
        StoredEnvelopeError: If the stored value is not a compressed envelope, or does not expand to a JSON text.
    """
    return envelope_text({**row, "run_schema_version": FIRST_COMPRESSED_VERSION})


def _columns(run: PortfolioAnalysisRun) -> dict[str, Any]:
    """Encode the indexed columns."""
    return {
        "portfolio_analysis_id": str(run.portfolio_analysis_id),
        "analysis_id": run.analysis_id,
        "method_id": run.method_id,
        "outcome": run.outcome.value,
        "completed_at": _utc(run.completed_at),
        "return_currency": run.return_currency,
        "run_schema_version": run.run_schema_version,
        "config_schema_version": run.config_schema_version,
        "method_version": run.method_version,
        "result_schema_version": run.result_schema_version,
        "evidence_codec_version": run.evidence_codec_version,
    }


class SQLitePortfolioAnalysisRepository:
    """Persist saved portfolio analyses in a borrowed migrated database."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned database without opening it or migrating."""
        self._database = database

    def insert(self, run: PortfolioAnalysisRun) -> None:
        """Atomically append one saved portfolio analysis and mark the database when its data is personal-use only.

        Raises:
            PortfolioAnalysisConflictError: If the ID exists already.
        """
        text = _text(run)
        row = {**_columns(run), "envelope_json": compress_envelope(text)}
        try:
            with self._database.transaction() as connection:
                connection.execute(portfolio_analysis_runs.insert().values(**row))
                mark_personal_use_data(connection, provider_ids_in(json.loads(text)))
        except IntegrityError as exc:
            raise PortfolioAnalysisConflictError(f"Portfolio analysis {run.portfolio_analysis_id} exists.") from exc

    def get_row(self, portfolio_analysis_id: UUID) -> Mapping[str, Any] | None:
        """Return the stored row of one analysis, or ``None`` for an exact-ID miss."""
        with self._database.read() as connection:
            row = (
                connection.execute(
                    select(portfolio_analysis_runs).where(
                        portfolio_analysis_runs.c.portfolio_analysis_id == str(portfolio_analysis_id)
                    )
                )
                .mappings()
                .one_or_none()
            )
        return None if row is None else dict(row)

    def get(self, portfolio_analysis_id: UUID) -> PortfolioAnalysisRun | None:
        """Return one fully decoded saved analysis, or ``None`` for an exact-ID miss.

        Raises:
            UnsupportedRunVersionError: If the analysis was stored under another envelope version.
            ValueError: If the stored envelope is malformed or disagrees with its own indexed columns.
        """
        row = self.get_row(portfolio_analysis_id)
        return None if row is None else self.decode_row(row)

    def list(self, limit: int, offset: int) -> PortfolioAnalysisPage:
        """Return a page of summaries, newest first, and whether more follow it; only indexed columns are read."""
        statement = (
            select(
                portfolio_analysis_runs.c.portfolio_analysis_id,
                portfolio_analysis_runs.c.analysis_id,
                portfolio_analysis_runs.c.method_id,
                portfolio_analysis_runs.c.outcome,
                portfolio_analysis_runs.c.completed_at,
                portfolio_analysis_runs.c.return_currency,
            )
            .order_by(
                portfolio_analysis_runs.c.completed_at.desc(), portfolio_analysis_runs.c.portfolio_analysis_id.desc()
            )
            .limit(limit + 1)
            .offset(offset)
        )
        with self._database.read() as connection:
            rows = connection.execute(statement).mappings().all()
        return PortfolioAnalysisPage(
            summaries=tuple(
                PortfolioAnalysisSummary(
                    portfolio_analysis_id=UUID(row["portfolio_analysis_id"]),
                    analysis_id=row["analysis_id"],
                    method_id=row["method_id"],
                    outcome=RunOutcome(row["outcome"]),
                    completed_at=datetime.fromisoformat(row["completed_at"]),
                    return_currency=row["return_currency"],
                )
                for row in rows[:limit]
            ),
            has_more=len(rows) > limit,
        )

    @staticmethod
    def decode_row(row: Mapping[str, Any]) -> PortfolioAnalysisRun:
        """Validate a stored row's envelope and confirm that it equals its own indexed columns and canonical text."""
        version = row["run_schema_version"]
        if version not in SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS:
            raise UnsupportedRunVersionError(
                f"Unsupported portfolio analysis version {version}; this engine reads "
                f"{', '.join(str(read) for read in SUPPORTED_PORTFOLIO_RUN_SCHEMA_VERSIONS)}."
            )
        text = portfolio_envelope_text(row)
        run = _ADAPTER.validate_json(text)
        stored = {name: value for name, value in dict(row).items() if name != "envelope_json"}
        if _columns(run) != stored or _text(run) != text:
            raise ValueError("Malformed or inconsistent portfolio analysis encoding.")
        return run


__all__ = ["PortfolioAnalysisConflictError", "SQLitePortfolioAnalysisRepository", "portfolio_envelope_text"]
