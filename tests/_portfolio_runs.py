"""A saved portfolio analysis built from the synthetic Portfolio beta fixtures, for the storage and API tests."""

import json
from uuid import UUID

from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaResult
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from investment_analysis_engine.workspace.portfolio_runs import PortfolioAnalysisRun
from tests._portfolio_beta import AS_OF, CONFIG, line, outcome, portfolio_of, run_portfolio

FIRST_ID = UUID("00000000-0000-4000-8000-0000000000a1")
SECOND_ID = UUID("00000000-0000-4000-8000-0000000000a2")
SELECTION = PortfolioBetaSelection(periods=CONFIG.periods, minimum_periods=CONFIG.minimum_periods, as_of=AS_OF)


def result_of_two_holdings() -> PortfolioBetaResult:
    """Return the result of a portfolio of two holdings, a bond with no ticker and some cash."""
    portfolio = portfolio_of(
        [line("a", "AAA", "6000"), line("b", "BBB", "3000"), line("c", None, "1000", label="A bond")],
        cash=[{"currency": "USD", "amount": "500"}],
    )
    return run_portfolio(portfolio, {"AAA": outcome("AAA", 1.2), "BBB": outcome("BBB", 0.6)})


def saved_run(
    portfolio_analysis_id: UUID = FIRST_ID, result: PortfolioBetaResult | None = None
) -> PortfolioAnalysisRun:
    """Return the record of a saved analysis of ``result``, the two-holding result when none is given."""
    chosen = result_of_two_holdings() if result is None else result
    portfolio = portfolio_of(
        [line("a", "AAA", "6000"), line("b", "BBB", "3000"), line("c", None, "1000", label="A bond")],
        cash=[{"currency": "USD", "amount": "500"}],
    )
    status = PORTFOLIO_BETA.behavior.native_status_of(chosen)
    return PortfolioAnalysisRun(
        portfolio_analysis_id=portfolio_analysis_id,
        analysis_id=PORTFOLIO_BETA.analysis_id,
        method_id=PORTFOLIO_BETA.method_id,
        return_currency="USD",
        portfolio=portfolio,
        requested_selection=json.loads(SELECTION.model_dump_json()),
        started_at=AS_OF,
        completed_at=AS_OF,
        requested_as_of=AS_OF,
        config_schema_version=PORTFOLIO_BETA.config_schema_version,
        method_version=PORTFOLIO_BETA.method_version,
        result_schema_version=PORTFOLIO_BETA.result_schema_version,
        evidence_codec_version=PORTFOLIO_BETA.evidence_codec_version,
        outcome=RunOutcome.from_status(status),
        native_status=status,
        result_evidence=PORTFOLIO_BETA.behavior.encode_object(chosen),
    )
