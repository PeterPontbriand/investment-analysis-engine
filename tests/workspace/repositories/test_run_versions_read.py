"""A saved run of version 4 stays readable, unchanged, beside the compressed runs of version 5."""

import json
from uuid import UUID

import pytest
from sqlalchemy import select, update

from investment_analysis_engine.data.repositories.schema import analysis_runs
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.codecs import UnsupportedRunVersionError
from investment_analysis_engine.workspace.repositories.analysis_runs import SQLiteAnalysisRunRepository
from investment_analysis_engine.workspace.repositories.run_envelope import compress_envelope, envelope_text
from investment_analysis_engine.workspace.runs import RUN_SCHEMA_VERSION, AnalysisRun, RunQuery
from tests.workspace.test_momentum_codec import _run as _momentum_run

RUN_ID = UUID("00000000-0000-4000-8000-000000000011")

_DROPPED_IN_VERSION_5: dict[str, object] = {
    "telemetry_run_id": None,
    "effective_boundary": None,
    "source_observation_dates": [],
    "source_retrieval_at": None,
}


@pytest.fixture
def repository(migrated_database: SQLiteDatabase) -> SQLiteAnalysisRunRepository:
    return SQLiteAnalysisRunRepository(migrated_database)


def _stored_row(database: SQLiteDatabase) -> dict[str, object]:
    with database.read() as connection:
        return dict(connection.execute(select(analysis_runs)).mappings().one())


def _as_version_4(database: SQLiteDatabase, **dropped: object) -> None:
    """Rewrite the one stored run as the first pre-releases wrote it: version 4, plain text, with the four fields."""
    row = _stored_row(database)
    document = json.loads(envelope_text(row))
    document["run_schema_version"] = 4
    document.update({**_DROPPED_IN_VERSION_5, **dropped})
    text = json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    with database.transaction() as connection:
        connection.execute(update(analysis_runs).values(run_schema_version=4, envelope_json=text))


def _run() -> AnalysisRun:
    return _momentum_run().model_copy(update={"analysis_run_id": RUN_ID})


def test_a_new_run_is_version_5_and_its_envelope_is_stored_compressed(
    repository: SQLiteAnalysisRunRepository, migrated_database: SQLiteDatabase
) -> None:
    run = _run()
    repository.insert(run)

    row = _stored_row(migrated_database)
    assert (run.run_schema_version, row["run_schema_version"]) == (RUN_SCHEMA_VERSION, 5)
    assert "ticker" not in str(row["envelope_json"])
    assert json.loads(envelope_text(row))["run_schema_version"] == 5
    assert not set(_DROPPED_IN_VERSION_5) & set(json.loads(envelope_text(row)))
    assert repository.get(RUN_ID) == run


def test_a_version_4_run_is_read_as_stored_and_keeps_its_version(
    repository: SQLiteAnalysisRunRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.insert(_run())
    _as_version_4(migrated_database)
    before = _stored_row(migrated_database)

    read = repository.get(RUN_ID)

    assert read == _run().model_copy(update={"run_schema_version": 4})
    assert _stored_row(migrated_database) == before
    assert [item.analysis_run_id for item in repository.list(RunQuery()).summaries] == [RUN_ID]


@pytest.mark.parametrize(
    "dropped",
    [
        {"telemetry_run_id": "00000000-0000-4000-8000-0000000000aa"},
        {"effective_boundary": {"start": None, "end": "2026-01-02"}},
        {"source_observation_dates": ["2026-01-02"]},
        {"source_retrieval_at": "2026-01-02T00:00:00Z"},
    ],
)
def test_a_version_4_run_that_holds_a_value_in_a_dropped_field_is_malformed(
    repository: SQLiteAnalysisRunRepository, migrated_database: SQLiteDatabase, dropped: dict[str, object]
) -> None:
    repository.insert(_run())
    _as_version_4(migrated_database, **dropped)

    with pytest.raises(ValueError, match="Malformed"):
        repository.get(RUN_ID)


def test_a_run_of_a_version_this_engine_does_not_read_names_what_it_stores_and_what_it_reads(
    repository: SQLiteAnalysisRunRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.insert(_run())
    with migrated_database.transaction() as connection:
        connection.execute(update(analysis_runs).values(run_schema_version=3))

    with pytest.raises(UnsupportedRunVersionError) as caught:
        repository.get(RUN_ID)

    assert caught.value.run_versions is not None
    assert caught.value.run_versions.stored.run_schema_version == 3
    assert caught.value.run_versions.read.run_schema_version == (4, 5)
    assert "run schema 3 (read: 4, 5)" in str(caught.value)


def test_an_envelope_that_is_not_its_own_canonical_encoding_is_malformed(
    repository: SQLiteAnalysisRunRepository, migrated_database: SQLiteDatabase
) -> None:
    repository.insert(_run())
    document = json.loads(envelope_text(_stored_row(migrated_database)))
    spaced = json.dumps(document, sort_keys=True, ensure_ascii=False)
    with migrated_database.transaction() as connection:
        connection.execute(update(analysis_runs).values(envelope_json=compress_envelope(spaced)))

    with pytest.raises(ValueError, match="Malformed"):
        repository.get(RUN_ID)
