"""SQLite-backed append-only Analysis Run repository: insert, get, list.

No provider, network, or analysis work occurs here; only reads/writes against
a caller-owned, already-migrated :class:`SQLiteDatabase`. Runs are immutable
and append-only: insertion is the only write this repository exposes, a
duplicate ID is a conflict, and there is no update or delete. ``list`` reads
only the indexed relational summary columns and never decodes a full stored
envelope, so one corrupt record cannot break listing; ``get`` decodes and
cross-checks the full envelope against its own relational columns.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import ColumnElement, Connection, RowMapping, Select, and_, case, func, or_, select, true, union
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.personal_use_mark import mark_personal_use_data, provider_ids_in
from investment_analysis_engine.data.repositories.schema import analysis_runs, refresh_records
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.codecs import UnsupportedRunVersionError, stored_versions, version_facts
from investment_analysis_engine.workspace.repositories.refresh_records import record_of
from investment_analysis_engine.workspace.repositories.run_envelope import compress_envelope, envelope_text
from investment_analysis_engine.workspace.runs import (
    SUPPORTED_RUN_SCHEMA_VERSIONS,
    AnalysisRun,
    AnalysisRunSummary,
    RefreshPage,
    RefreshQuery,
    RefreshSummary,
    RunPage,
    RunQuery,
)

_ENVELOPE_ADAPTER: TypeAdapter[AnalysisRun] = TypeAdapter(AnalysisRun)


@dataclass(frozen=True)
class StoredRefreshRun:
    """One run of a refresh as stored: its indexed identity, outcome and versions, with its envelope decoded on demand.

    The indexed fields are read without decoding the stored envelope, so a refresh that holds a run of an older
    version, or of a strategy no longer declared, can still be listed. ``envelope`` decodes and cross-checks the full
    record exactly as ``get`` does.
    """

    analysis_run_id: UUID
    ticker: str
    analysis_id: str
    method_id: str
    outcome: RunOutcome
    batch_position: int
    row: Mapping[str, Any] = field(repr=False, compare=False)

    def envelope(self) -> AnalysisRun:
        """Return the fully decoded run.

        Raises:
            UnsupportedRunVersionError: If the run was stored under another run schema version.
            ValueError: If the stored envelope is malformed or disagrees with its own indexed columns.
        """
        return SQLiteAnalysisRunRepository.decode_row(self.row)


@dataclass(frozen=True)
class StoredRun:
    """One stored run read by its ID: its indexed identity, outcome and completion, with its envelope decoded on demand.

    Like :class:`StoredRefreshRun`, the indexed fields are read without decoding the stored envelope, so a run of an
    older version, or of a strategy no longer declared, can still be shown by what its row records.
    """

    analysis_run_id: UUID
    ticker: str
    analysis_id: str
    method_id: str
    outcome: RunOutcome
    completed_at: datetime
    refresh_id: UUID | None
    row: Mapping[str, Any] = field(repr=False, compare=False)

    def envelope(self) -> AnalysisRun:
        """Return the fully decoded run.

        Raises:
            UnsupportedRunVersionError: If the run was stored under another run schema version.
            ValueError: If the stored envelope is malformed or disagrees with its own indexed columns.
        """
        return SQLiteAnalysisRunRepository.decode_row(self.row)


@dataclass(frozen=True)
class StoredRefresh:
    """One refresh as stored: its summary and the runs it saved, read together so the counts and the runs agree."""

    summary: RefreshSummary
    runs: tuple[StoredRefreshRun, ...]


def _refresh_summary_select() -> Select[Any]:
    """Return the grouped select that summarizes each refresh from its indexed columns, with no order or paging.

    The one source of a refresh's summary: the refreshes list adds its order, paging and watchlist filter, and the
    single-refresh read adds the refresh ID.
    """
    counts = [
        func.coalesce(func.sum(case((analysis_runs.c.outcome == outcome.value, 1), else_=0)), 0).label(outcome.value)
        for outcome in RunOutcome
    ]
    return (
        select(
            analysis_runs.c.refresh_id,
            func.max(analysis_runs.c.watchlist_id).label("watchlist_id"),
            func.max(analysis_runs.c.watchlist_name).label("watchlist_name"),
            func.min(analysis_runs.c.completed_at).label("first_completed_at"),
            func.max(analysis_runs.c.completed_at).label("last_completed_at"),
            func.count().label("run_count"),
            *counts,
        )
        .where(analysis_runs.c.refresh_id.is_not(None))
        .group_by(analysis_runs.c.refresh_id)
    )


_RECORD_COLUMNS: tuple[str, ...] = (
    "refresh_id",
    "watchlist_id",
    "watchlist_name",
    "origin",
    "state",
    "queued_at",
    "started_at",
    "ended_at",
    "entry_count",
    "unexpected_problem_count",
    "not_started_count",
)
"""The record columns a refresh summary reads; each is selected as ``rec_<name>``."""


def _joined_refresh_select() -> tuple[Select[Any], ColumnElement[Any], ColumnElement[Any]]:
    """Return the select that summarizes every refresh from its stored runs and its record, with no order or paging.

    A refresh is listed when it has a stored run or a record. Returns the select, its refresh ID column and the
    column that orders it: the end, else the latest run, else the start, else the time the refresh was queued.
    """
    runs = _refresh_summary_select().subquery("runs")
    ids = union(
        select(analysis_runs.c.refresh_id.label("refresh_id")).where(analysis_runs.c.refresh_id.is_not(None)),
        select(refresh_records.c.refresh_id.label("refresh_id")),
    ).subquery("ids")
    record = refresh_records
    statement = select(
        ids.c.refresh_id,
        func.coalesce(runs.c.watchlist_id, record.c.watchlist_id).label("watchlist_id"),
        func.coalesce(runs.c.watchlist_name, record.c.watchlist_name).label("watchlist_name"),
        runs.c.first_completed_at,
        runs.c.last_completed_at,
        func.coalesce(runs.c.run_count, 0).label("run_count"),
        *(func.coalesce(runs.c[outcome.value], 0).label(outcome.value) for outcome in RunOutcome),
        *(record.c[name].label(f"rec_{name}") for name in _RECORD_COLUMNS),
    ).select_from(
        ids.outerjoin(runs, runs.c.refresh_id == ids.c.refresh_id).outerjoin(
            record, record.c.refresh_id == ids.c.refresh_id
        )
    )
    activity = func.coalesce(record.c.ended_at, runs.c.last_completed_at, record.c.started_at, record.c.queued_at)
    return statement, ids.c.refresh_id, activity


def _refresh_summary(row: RowMapping) -> RefreshSummary:
    """Decode one row of the joined summary select."""
    return RefreshSummary(
        refresh_id=UUID(row["refresh_id"]),
        watchlist_id=None if row["watchlist_id"] is None else UUID(row["watchlist_id"]),
        watchlist_name=row["watchlist_name"],
        first_completed_at=None
        if row["first_completed_at"] is None
        else datetime.fromisoformat(row["first_completed_at"]),
        last_completed_at=None
        if row["last_completed_at"] is None
        else datetime.fromisoformat(row["last_completed_at"]),
        run_count=row["run_count"],
        outcome_counts={outcome: row[outcome.value] for outcome in RunOutcome},
        record=None if row["rec_refresh_id"] is None else record_of(row, "rec_"),
    )


class AnalysisRunConflictError(ValueError):
    """A run with the same ``analysis_run_id`` already exists; only a defect can cause it."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.EXECUTION_ERROR


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant without guessing a missing timezone."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


_REMOVED_IN_VERSION_5: dict[str, Any] = {
    "telemetry_run_id": None,
    "effective_boundary": None,
    "source_observation_dates": [],
    "source_retrieval_at": None,
}
"""The four fields a version 4 envelope holds and version 5 does not, each with the only value any run stored."""


def _canonical_text(run: AnalysisRun) -> str:
    """Encode the envelope as the canonical JSON text of its version."""
    return json.dumps(
        run.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _columns(run: AnalysisRun) -> dict[str, Any]:
    """Encode the indexed relational columns, which are the same for every run schema version."""
    return {
        "analysis_run_id": str(run.analysis_run_id),
        "refresh_id": None if run.refresh_id is None else str(run.refresh_id),
        "batch_position": run.batch_position,
        "ticker": run.ticker,
        "analysis_id": run.analysis_id,
        "method_id": run.method_id,
        "outcome": run.outcome.value,
        "completed_at": _utc(run.completed_at),
        "run_schema_version": run.run_schema_version,
        "config_schema_version": run.config_schema_version,
        "method_version": run.method_version,
        "result_schema_version": run.result_schema_version,
        "evidence_codec_version": run.evidence_codec_version,
        "projection_version": run.projection_version,
        "watchlist_id": None if run.watchlist_id is None else str(run.watchlist_id),
        "watchlist_name": run.watchlist_name,
    }


def _row(run: AnalysisRun) -> dict[str, Any]:
    """Encode the indexed relational columns plus the envelope, compressed as its version stores it."""
    return {**_columns(run), "envelope_json": compress_envelope(_canonical_text(run))}


def _version_4_text(text: str) -> str:
    """Return the JSON text of a version 4 envelope without the four fields version 5 dropped.

    Raises:
        ValueError: If the text is not a JSON object, or a dropped field holds a value no run ever stored.
    """
    document = json.loads(text)
    if not isinstance(document, dict):
        raise ValueError("Malformed or inconsistent Analysis Run encoding.")
    for name, empty in _REMOVED_IN_VERSION_5.items():
        if document.pop(name, empty) != empty:
            raise ValueError("Malformed or inconsistent Analysis Run encoding.")
    return json.dumps(document, ensure_ascii=False, allow_nan=False)


class SQLiteAnalysisRunRepository:
    """Persist Analysis Run envelopes in a borrowed migrated database."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned database without opening it or migrating."""
        self._database = database

    def insert(self, run: AnalysisRun) -> None:
        """Atomically append one terminal run.

        Raises:
            AnalysisRunConflictError: If ``run.analysis_run_id`` already exists.
        """
        row = _row(run)
        try:
            with self._database.transaction() as connection:
                connection.execute(analysis_runs.insert().values(**row))
                mark_personal_use_data(connection, provider_ids_in(json.loads(_canonical_text(run))))
        except IntegrityError as exc:
            raise AnalysisRunConflictError(f"Analysis run {run.analysis_run_id} already exists.") from exc

    def get(self, run_id: UUID) -> AnalysisRun | None:
        """Return one fully decoded run, or None for an exact-ID miss.

        Raises:
            UnsupportedRunVersionError: If the run was stored under another run schema version.
            ValueError: If the stored envelope is malformed or disagrees with
                its own indexed relational columns.
        """
        with self._database.read() as connection:
            row = (
                connection.execute(select(analysis_runs).where(analysis_runs.c.analysis_run_id == str(run_id)))
                .mappings()
                .one_or_none()
            )
            if row is None:
                return None
            return self._decode(dict(row))

    def get_stored(self, run_id: UUID) -> StoredRun | None:
        """Return one run by its indexed columns with its envelope undecoded, or None for an exact-ID miss."""
        with self._database.read() as connection:
            row = (
                connection.execute(select(analysis_runs).where(analysis_runs.c.analysis_run_id == str(run_id)))
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        values = dict(row)
        return StoredRun(
            analysis_run_id=UUID(values["analysis_run_id"]),
            ticker=values["ticker"],
            analysis_id=values["analysis_id"],
            method_id=values["method_id"],
            outcome=RunOutcome(values["outcome"]),
            completed_at=datetime.fromisoformat(values["completed_at"]),
            refresh_id=None if values["refresh_id"] is None else UUID(values["refresh_id"]),
            row=values,
        )

    def list(self, query: RunQuery) -> RunPage:
        """Return a bounded, filtered page of run summaries and whether more rows follow it.

        The one query reads ``query.limit + 1`` rows: the first ``query.limit`` are the page, and ``has_more`` is
        true when the extra row came back. This needs no second count query and does not change the bounds of
        ``query``.

        Filters combine with AND; results order by completion descending then
        run ID descending. Only indexed summary columns are read, so an
        unsupported or corrupt full envelope elsewhere remains listable.
        """
        conditions: list[Any] = [true()]
        if query.ticker is not None:
            conditions.append(analysis_runs.c.ticker == query.ticker)
        if query.method_id is not None:
            conditions.append(analysis_runs.c.method_id == query.method_id)
        if query.outcome is not None:
            conditions.append(analysis_runs.c.outcome == query.outcome.value)
        if query.refresh_id is not None:
            conditions.append(analysis_runs.c.refresh_id == str(query.refresh_id))
        statement = (
            select(
                analysis_runs.c.analysis_run_id,
                analysis_runs.c.ticker,
                analysis_runs.c.method_id,
                analysis_runs.c.outcome,
                analysis_runs.c.completed_at,
                analysis_runs.c.refresh_id,
            )
            .where(and_(*conditions))
            .order_by(analysis_runs.c.completed_at.desc(), analysis_runs.c.analysis_run_id.desc())
            .limit(query.limit + 1)
            .offset(query.offset)
        )
        with self._database.read() as connection:
            rows = connection.execute(statement).mappings().all()
        summaries = tuple(
            AnalysisRunSummary(
                analysis_run_id=UUID(row["analysis_run_id"]),
                ticker=row["ticker"],
                method_id=row["method_id"],
                outcome=RunOutcome(row["outcome"]),
                completed_at=datetime.fromisoformat(row["completed_at"]),
                refresh_id=None if row["refresh_id"] is None else UUID(row["refresh_id"]),
            )
            for row in rows[: query.limit]
        )
        return RunPage(summaries=summaries, has_more=len(rows) > query.limit)

    def list_refreshes(self, query: RefreshQuery) -> RefreshPage:
        """Return a bounded page of refresh summaries, newest first, and whether more follow it.

        A refresh is the stored runs that share a ``refresh_id``, or its record, or both; the rows are grouped in SQL
        and only indexed summary columns are read, so no envelope is decoded. Results order by the latest activity
        descending, then refresh ID descending: the end of the refresh, else its latest stored run, else its start,
        else the time it was queued. A watchlist filter keeps the refreshes whose recorded watchlist ID matches, in
        their runs or in their record, so a refresh of a list of entries appears only when there is no filter, and a
        filter that matches nothing returns an empty page. The filter selects refreshes by the watchlist index, then
        every stored run of a selected refresh is counted, including one whose own watchlist columns are empty. Counts
        are of stored runs only.
        """
        statement, refresh_id, activity = _joined_refresh_select()
        statement = statement.order_by(activity.desc(), refresh_id.desc()).limit(query.limit + 1).offset(query.offset)
        if query.watchlist_id is not None:
            matching = analysis_runs.alias("matching")
            wanted = str(query.watchlist_id)
            statement = statement.where(
                or_(
                    refresh_id.in_(select(matching.c.refresh_id).where(matching.c.watchlist_id == wanted)),
                    refresh_records.c.watchlist_id == wanted,
                )
            )
        with self._database.read() as connection:
            rows = connection.execute(statement).mappings().all()
        summaries = tuple(_refresh_summary(row) for row in rows[: query.limit])
        return RefreshPage(summaries=summaries, has_more=len(rows) > query.limit)

    def get_refresh(self, refresh_id: UUID) -> StoredRefresh | None:
        """Return one refresh's summary and all of its runs, from one read, or None when it has no run and no record.

        The summary is the one ``list_refreshes`` gives, and the runs are all that refresh's runs in batch order, with
        no row limit, so a refresh can hold more than the 100-row bound of ``list``. The counts and the runs always
        agree. A refresh with a record and no stored run returns its summary and no runs. An unknown ID, and a refresh
        from before records that ran with ``--no-save``, return None; storage cannot tell them apart.
        """
        statement, id_column, _ = _joined_refresh_select()
        with self._database.read() as connection:
            row = connection.execute(statement.where(id_column == str(refresh_id))).mappings().one_or_none()
            if row is None:
                return None
            runs = self._refresh_runs(connection, refresh_id)
        return StoredRefresh(summary=_refresh_summary(row), runs=runs)

    @staticmethod
    def _refresh_runs(connection: Connection, refresh_id: UUID) -> tuple[StoredRefreshRun, ...]:
        """Read one refresh's runs in batch order on an open connection."""
        statement = (
            select(analysis_runs)
            .where(analysis_runs.c.refresh_id == str(refresh_id))
            .order_by(analysis_runs.c.batch_position.asc(), analysis_runs.c.analysis_run_id.asc())
        )
        rows = [dict(row) for row in connection.execute(statement).mappings().all()]
        return tuple(
            StoredRefreshRun(
                analysis_run_id=UUID(row["analysis_run_id"]),
                ticker=row["ticker"],
                analysis_id=row["analysis_id"],
                method_id=row["method_id"],
                outcome=RunOutcome(row["outcome"]),
                batch_position=row["batch_position"],
                row=row,
            )
            for row in rows
        )

    @staticmethod
    def decode_row(row: Mapping[str, Any]) -> AnalysisRun:
        """Validate a stored row's envelope and confirm it matches its own indexed columns."""
        return SQLiteAnalysisRunRepository._decode(row)

    @staticmethod
    def _decode(row: Mapping[str, Any]) -> AnalysisRun:
        """Validate the stored envelope and confirm it matches its own row.

        The row's ``run_schema_version`` column is read first, so a run stored under a version this code does not
        read is refused by version and never validated as if it were malformed. A version 4 run is read as stored:
        its four dropped fields must be empty, as every stored run has them, and it keeps its own version. The
        indexed columns of every version must equal the envelope's, and a version 5 envelope must equal its own
        canonical encoding.

        Raises:
            UnsupportedRunVersionError: If the row's run schema version is not one this code reads.
            ValueError: If the envelope is malformed or disagrees with its own indexed columns.
        """
        version = row["run_schema_version"]
        if version not in SUPPORTED_RUN_SCHEMA_VERSIONS:
            raise UnsupportedRunVersionError(
                "Unsupported Analysis Run method or version.", version_facts(stored_versions(row), None)
            )
        text = envelope_text(row)
        run = _ENVELOPE_ADAPTER.validate_json(_version_4_text(text) if version == 4 else text)
        stored_columns = {name: value for name, value in dict(row).items() if name != "envelope_json"}
        if _columns(run) != stored_columns or run.run_schema_version != version:
            raise ValueError("Malformed or inconsistent Analysis Run encoding.")
        if version != 4 and _canonical_text(run) != text:
            raise ValueError("Malformed or inconsistent Analysis Run encoding.")
        return run


__all__ = [
    "AnalysisRunConflictError",
    "SQLiteAnalysisRunRepository",
    "StoredRefresh",
    "StoredRefreshRun",
    "StoredRun",
]
