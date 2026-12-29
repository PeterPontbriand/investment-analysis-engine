"""Verify the saved portfolio analysis repository: insert, get, list, conflict, ordering and refusal by version."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import update

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.market_data import MarketDataContext
from investment_analysis_engine.data.repositories.personal_use_mark import personal_use_data_stored
from investment_analysis_engine.data.repositories.schema import portfolio_analysis_runs
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from investment_analysis_engine.workspace.codecs import UnsupportedRunVersionError
from investment_analysis_engine.workspace.repositories.portfolio_analysis_runs import (
    PortfolioAnalysisConflictError,
    SQLitePortfolioAnalysisRepository,
)
from tests._migrated_database import migrated_database_url
from tests._portfolio_beta import line, outcome, portfolio_of, run_portfolio
from tests._portfolio_runs import FIRST_ID, SECOND_ID, saved_run


def _open(tmp_path: Path) -> SQLiteDatabase:
    return SQLiteDatabase(ProjectSettings(database_url=migrated_database_url(tmp_path)))


def test_a_saved_analysis_reads_back_equal_after_reopening(tmp_path: Path) -> None:
    url = migrated_database_url(tmp_path)
    run = saved_run()
    first = SQLiteDatabase(ProjectSettings(database_url=url))
    try:
        SQLitePortfolioAnalysisRepository(first).insert(run)
    finally:
        first.close()

    second = SQLiteDatabase(ProjectSettings(database_url=url))
    try:
        stored = SQLitePortfolioAnalysisRepository(second).get(FIRST_ID)
    finally:
        second.close()

    assert stored == run
    assert PORTFOLIO_BETA.behavior.decode(run.result_evidence) is not None


def test_an_unknown_id_is_a_miss_and_a_duplicate_id_is_a_conflict(tmp_path: Path) -> None:
    database = _open(tmp_path)
    try:
        repository = SQLitePortfolioAnalysisRepository(database)
        repository.insert(saved_run())

        assert repository.get(SECOND_ID) is None
        assert repository.get_row(SECOND_ID) is None
        with pytest.raises(PortfolioAnalysisConflictError):
            repository.insert(saved_run())
    finally:
        database.close()


def test_the_list_is_newest_first_and_pages_with_has_more(tmp_path: Path) -> None:
    older = saved_run(FIRST_ID)
    newer = saved_run(SECOND_ID).model_copy(update={"completed_at": older.completed_at + timedelta(hours=1)})
    database = _open(tmp_path)
    try:
        repository = SQLitePortfolioAnalysisRepository(database)
        repository.insert(older)
        repository.insert(newer)

        first_page = repository.list(1, 0)
        second_page = repository.list(1, 1)
        both = repository.list(10, 0)
    finally:
        database.close()

    assert [item.portfolio_analysis_id for item in first_page.summaries] == [SECOND_ID]
    assert first_page.has_more is True
    assert [item.portfolio_analysis_id for item in second_page.summaries] == [FIRST_ID]
    assert second_page.has_more is False
    assert [item.portfolio_analysis_id for item in both.summaries] == [SECOND_ID, FIRST_ID]
    assert both.summaries[0].return_currency == "USD"


def test_a_version_this_engine_does_not_read_is_refused_by_version(tmp_path: Path) -> None:
    database = _open(tmp_path)
    try:
        repository = SQLitePortfolioAnalysisRepository(database)
        repository.insert(saved_run())
        with database.transaction() as connection:
            connection.execute(update(portfolio_analysis_runs).values(run_schema_version=2))

        with pytest.raises(UnsupportedRunVersionError, match="version 2"):
            repository.get(FIRST_ID)
        assert repository.get_row(FIRST_ID) is not None
    finally:
        database.close()


def test_an_envelope_that_disagrees_with_its_columns_is_refused(tmp_path: Path) -> None:
    database = _open(tmp_path)
    try:
        repository = SQLitePortfolioAnalysisRepository(database)
        repository.insert(saved_run())
        with database.transaction() as connection:
            connection.execute(update(portfolio_analysis_runs).values(return_currency="CAD"))

        with pytest.raises(ValueError, match="inconsistent"):
            repository.get(FIRST_ID)
    finally:
        database.close()


def test_the_table_has_no_ticker_column_and_refuses_an_unknown_outcome(tmp_path: Path) -> None:
    database = _open(tmp_path)
    try:
        repository = SQLitePortfolioAnalysisRepository(database)
        repository.insert(saved_run())
        assert "ticker" not in portfolio_analysis_runs.c
        with (
            pytest.raises(Exception, match="ck_portfolio_analysis_runs_outcome_enum"),
            database.transaction() as connection,
        ):
            connection.execute(update(portfolio_analysis_runs).values(outcome="cancelled"))
    finally:
        database.close()


def test_saving_data_whose_terms_allow_personal_use_only_marks_the_database(tmp_path: Path) -> None:
    url = migrated_database_url(tmp_path)
    settings = ProjectSettings(database_url=url)
    holding = outcome("AAA", 1.0)
    yahoo = replace(
        holding, market_data=MarketDataContext(provider_id="yfinance", currency="USD", price_adjustment="adjusted")
    )
    result = run_portfolio(portfolio_of([line("a", "AAA", "1000")]), {"AAA": yahoo})
    database = SQLiteDatabase(settings)
    try:
        assert personal_use_data_stored(settings) is False
        SQLitePortfolioAnalysisRepository(database).insert(saved_run(result=result))
    finally:
        database.close()

    assert personal_use_data_stored(settings) is True
