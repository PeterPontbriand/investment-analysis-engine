"""The portfolio analysis operations: prepare, execute and save, and read back what is saved."""

import threading
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import update

from investment_analysis_engine.analysis.base_portfolio_analyzer import PortfolioAnalysisStopped
from investment_analysis_engine.application import portfolio_analyses
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.portfolio_analyses import (
    execute_portfolio_analysis,
    get_portfolio_analysis,
    get_portfolio_analysis_record,
    list_portfolio_analyses,
    prepare_portfolio_analysis,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.schema import portfolio_analysis_runs
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from investment_analysis_engine.workspace.codecs import InvalidStoredRunError, UnsupportedRunVersionError
from investment_analysis_engine.workspace.portfolio_runs import PortfolioAnalysisNotFoundError
from investment_analysis_engine.workspace.repositories.portfolio_analysis_runs import SQLitePortfolioAnalysisRepository
from tests._migrated_database import migrated_database_url
from tests._portfolio_beta import line, portfolio_of
from tests._portfolio_runs import result_of_two_holdings, saved_run

_PORTFOLIO = portfolio_of(
    [line("a", "AAA", "6000"), line("b", "BBB", "3000"), line("c", None, "1000"), line("d", "CCC", "10", left_out=True)]
)


@pytest.fixture
def context(tmp_path: Path) -> ApplicationContext:
    return ApplicationContext(settings=ProjectSettings(database_url=migrated_database_url(tmp_path)))


def _prepared(context: ApplicationContext, *, save: bool, selection: dict[str, Any] | None = None) -> Any:
    fields = {"periods": 24, "minimum_periods": 12} if selection is None else selection
    return prepare_portfolio_analysis(context, PORTFOLIO_BETA.method_id, fields, _PORTFOLIO, save=save, origin="api")


def test_prepare_counts_the_holdings_the_request_asks_to_read_and_mints_one_id_each_time(
    context: ApplicationContext,
) -> None:
    first, second = _prepared(context, save=True), _prepared(context, save=True)

    assert first.holdings == 2  # a line with no ticker and a line left out are not read
    assert first.portfolio_analysis_id != second.portfolio_analysis_id
    assert first.selection.periods == 24
    assert first.descriptor is PORTFOLIO_BETA


def test_prepare_refuses_an_undeclared_method_and_a_bad_selection_under_the_models_field_names(
    context: ApplicationContext,
) -> None:
    with pytest.raises(ActionParameterError) as method:
        prepare_portfolio_analysis(context, "momentum_return", {}, _PORTFOLIO, save=False, origin="api")
    with pytest.raises(ActionParameterError) as field:
        _prepared(context, save=False, selection={"periods": 1000})

    assert method.value.action_parameters == ("method_id",)
    assert field.value.action_parameters == ("periods",)


def test_execute_saves_one_record_when_asked_and_none_otherwise(
    context: ApplicationContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: lambda *_a, **_k: result_of_two_holdings()}
    )
    kept, dropped = _prepared(context, save=True), _prepared(context, save=False)

    saved = execute_portfolio_analysis(context, kept, threading.Event(), lambda _progress: None)
    unsaved = execute_portfolio_analysis(context, dropped, threading.Event(), lambda _progress: None)
    listed = list_portfolio_analyses(context, 10, 0)
    stored = get_portfolio_analysis(context, kept.portfolio_analysis_id)

    assert (saved.saved, unsaved.saved) == (True, False)
    assert [item.portfolio_analysis_id for item in listed.summaries] == [kept.portfolio_analysis_id]
    assert stored.run.portfolio.lines == _PORTFOLIO.lines
    assert stored.run.requested_selection["periods"] == 24
    assert PORTFOLIO_BETA.behavior.encode_object(stored.result) == PORTFOLIO_BETA.behavior.encode_object(saved.result)


def test_a_stop_during_the_run_returns_no_result_and_saves_nothing(
    context: ApplicationContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stopped(*_args: object, **_kwargs: object) -> object:
        raise PortfolioAnalysisStopped("Stopped by the test.")

    monkeypatch.setattr(portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: stopped})

    outcome = execute_portfolio_analysis(context, _prepared(context, save=True), threading.Event(), lambda _p: None)

    assert (outcome.result, outcome.saved) == (None, False)
    assert list_portfolio_analyses(context, 10, 0).summaries == ()


def _store(context: ApplicationContext, **changes: int) -> UUID:
    """Save the test analysis with the given versions, and with the same versions in its row."""
    run = saved_run().model_copy(update={**changes, "run_schema_version": 1})
    database = SQLiteDatabase(context.settings)
    try:
        SQLitePortfolioAnalysisRepository(database).insert(run)
        if "run_schema_version" in changes:
            with database.transaction() as connection:
                connection.execute(
                    update(portfolio_analysis_runs).values(run_schema_version=changes["run_schema_version"])
                )
    finally:
        database.close()
    return run.portfolio_analysis_id


def test_an_unknown_id_is_not_found_by_the_read_and_the_record(context: ApplicationContext) -> None:
    unknown = UUID("00000000-0000-4000-8000-0000000000ff")

    with pytest.raises(PortfolioAnalysisNotFoundError):
        get_portfolio_analysis(context, unknown)
    with pytest.raises(PortfolioAnalysisNotFoundError):
        get_portfolio_analysis_record(context, unknown)


def test_an_analysis_of_a_version_this_engine_does_not_read_is_refused_but_its_record_is_shown(
    context: ApplicationContext,
) -> None:
    saved_id = _store(context, method_version=99)

    with pytest.raises(InvalidStoredRunError, match="stores versions"):
        get_portfolio_analysis(context, saved_id)
    record = get_portfolio_analysis_record(context, saved_id)

    assert record.readable is False
    assert record.versions["method_version"] == 99
    portfolio = record.envelope["portfolio"]
    assert isinstance(portfolio, dict)
    assert portfolio["return_currency"] == "USD"


def test_an_envelope_version_this_engine_does_not_read_is_refused_by_version(context: ApplicationContext) -> None:
    saved_id = _store(context, run_schema_version=7)

    with pytest.raises(UnsupportedRunVersionError):
        get_portfolio_analysis(context, saved_id)
    assert get_portfolio_analysis_record(context, saved_id).readable is False


def test_a_record_that_is_readable_says_so(context: ApplicationContext) -> None:
    saved_id = _store(context)

    record = get_portfolio_analysis_record(context, saved_id)

    assert record.readable is True
    assert record.database_id is not None
