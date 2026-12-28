"""Every unavailable test of a scored run, in every evaluation case, is a declared case with an explanation."""

from __future__ import annotations

from datetime import UTC, datetime

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.evaluation.catalog import build_deterministic_requests
from investment_analysis_engine.evaluation.composition import dispatch_fixture_case
from investment_analysis_engine.reporting.explanations import DeclaredCase, metric_case
from investment_analysis_engine.strategies.fcf_growth.explanations import (
    EPS_CAGR,
    FCF_CAGR,
    FCF_PER_SHARE_CAGR,
    FCF_YIELD,
)
from investment_analysis_engine.strategies.fcf_growth.explanations import EXPLANATIONS as FCF_EXPLANATIONS
from investment_analysis_engine.strategies.fcf_growth.models import FCFEarningsGrowthResult
from investment_analysis_engine.strategies.piotroski.analyzer import PiotroskiResult
from investment_analysis_engine.strategies.piotroski.explanations import EXPLANATIONS, case_of_test
from investment_analysis_engine.strategies.piotroski.vocabulary import CheckOutcome

EXECUTED_AT = datetime(2026, 8, 31, 18, 30, tzinfo=UTC)


async def test_every_unavailable_piotroski_test_of_an_evaluation_case_is_declared_and_explained() -> None:
    undeclared: list[str] = []
    reached = 0
    for request in build_deterministic_requests():
        result = (await dispatch_fixture_case(request.case, request.arguments, clock_at=EXECUTED_AT)).result
        if not isinstance(result, PiotroskiResult) or result.f_score is None:
            continue
        for test in result.f_score.tests:
            if test.outcome is not CheckOutcome.UNAVAILABLE:
                continue
            case = case_of_test(result, test)
            assert case is not None
            reached += 1
            if DeclaredCase(case.status, case.reason_code, case.input) not in EXPLANATIONS.declared:
                undeclared.append(f"{request.case.case_id}: test {test.number} {test.reason_code}")
    assert undeclared == []
    assert reached > 0


async def test_every_unavailable_fcf_growth_figure_of_an_evaluation_case_is_declared() -> None:
    undeclared: list[str] = []
    reached = 0
    for request in build_deterministic_requests():
        result = (await dispatch_fixture_case(request.case, request.arguments, clock_at=EXECUTED_AT)).result
        if not isinstance(result, FCFEarningsGrowthResult) or result.execution_status is not CalculationStatus.OK:
            continue
        figures = (
            (FCF_CAGR, result.fcf_cagr),
            (FCF_PER_SHARE_CAGR, result.fcf_per_share_cagr),
            (EPS_CAGR, result.eps_cagr),
            (FCF_YIELD, result.fcf_yield),
        )
        for key, metric in figures:
            case = metric_case(metric, key, "Acme Corp")
            if case is None:
                continue
            reached += 1
            if DeclaredCase(case.status, case.reason_code, case.input) not in FCF_EXPLANATIONS.declared:
                undeclared.append(f"{request.case.case_id}: {key} {case.reason_code}")
    assert undeclared == []
    assert reached > 0
