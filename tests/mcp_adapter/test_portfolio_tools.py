"""The portfolio analysis tools: their scopes, their confirmation rules and what the data-use mode withholds."""

import json
from dataclasses import replace
from uuid import UUID

from investment_analysis_mcp.data_use import withhold_personal_use
from investment_analysis_mcp.records import RecordsAccess
from investment_analysis_mcp.tool_selection import TOOL_RULES, Change, Scope
from investment_analysis_mcp.tools import offered_tool_names

from investment_analysis_engine.api.documents import AnalysisTextDocument
from investment_analysis_engine.api.portfolio_documents import build_portfolio_analysis_document
from investment_analysis_engine.data.market_data import MarketDataContext
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from tests._portfolio_beta import line, outcome, portfolio_of, run_portfolio

_READ_TOOLS = {
    "list_portfolio_strategies",
    "get_portfolio_selection_form",
    "list_portfolio_analyses",
    "get_portfolio_analysis",
    "get_portfolio_analysis_job",
}
_ANALYSIS_ID = UUID("00000000-0000-4000-8000-0000000000b1")


def test_the_reads_need_the_read_scope_and_start_and_stop_need_analyze() -> None:
    assert {name for name in _READ_TOOLS if TOOL_RULES[name].scope is Scope.READ} == _READ_TOOLS
    assert all(TOOL_RULES[name].change is Change.NOTHING for name in _READ_TOOLS)
    assert TOOL_RULES["start_portfolio_analysis"].scope is Scope.ANALYZE
    assert TOOL_RULES["start_portfolio_analysis"].change is Change.RECORDS_WHEN_SAVED
    assert TOOL_RULES["stop_portfolio_analysis_job"].scope is Scope.ANALYZE
    assert TOOL_RULES["stop_portfolio_analysis_job"].change is Change.RECORDS


def test_the_stored_record_is_not_a_tool() -> None:
    assert "get_portfolio_analysis_record" not in TOOL_RULES


def test_the_scopes_offer_the_tools_they_allow() -> None:
    share = RecordsAccess.SHARE
    read = offered_tool_names(frozenset({Scope.READ}), can_confirm=False, records=share)
    analyze = offered_tool_names(frozenset({Scope.ANALYZE}), can_confirm=False, records=share)
    with_forms = offered_tool_names(frozenset({Scope.ANALYZE}), can_confirm=True, records=share)

    assert set(read) >= _READ_TOOLS
    assert not {"start_portfolio_analysis", "stop_portfolio_analysis_job"} & set(read)
    assert "start_portfolio_analysis" in analyze  # a call with save true is refused without a form
    assert "stop_portfolio_analysis_job" not in analyze  # it always changes the job, so it needs a form
    assert {"start_portfolio_analysis", "stop_portfolio_analysis_job"} <= set(with_forms)


def test_a_portfolio_document_with_personal_use_data_is_withheld_as_a_whole() -> None:
    holding = outcome("AAA", 1.0)
    yahoo = replace(
        holding, market_data=MarketDataContext(provider_id="yfinance", currency="USD", price_adjustment="adjusted")
    )
    result = run_portfolio(portfolio_of([line("a", "AAA", "1000")]), {"AAA": yahoo})
    analysis = build_portfolio_analysis_document(PORTFOLIO_BETA, result, _ANALYSIS_ID)
    job = {"state": "completed", "analysis": json.loads(analysis.model_dump_json())}

    withheld = withhold_personal_use(job)

    assert isinstance(analysis.text, AnalysisTextDocument)
    assert withheld.document is not None
    assert withheld.document["state"] == "completed"
    assert withheld.document["analysis"]["document"] is None
    assert withheld.document["analysis"]["text"] is None
    assert "$.analysis.document" in withheld.withheld
    assert "AAA" not in json.dumps(withheld.document, ensure_ascii=False)
