"""Canonical minimum-suite and Gate M mutation regressions."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime

import pytest

from investment_analysis_engine.evaluation import catalog
from investment_analysis_engine.evaluation.cases.altman import ALTMAN_ARGUMENTS, ALTMAN_CASES
from investment_analysis_engine.evaluation.cases.fcf_growth import FCF_GROWTH_ARGUMENTS, FCF_GROWTH_CASES
from investment_analysis_engine.evaluation.cases.graham_growth import GRAHAM_GROWTH_ARGUMENTS, GRAHAM_GROWTH_CASES
from investment_analysis_engine.evaluation.cases.graham_number import GRAHAM_NUMBER_ARGUMENTS, GRAHAM_NUMBER_CASES
from investment_analysis_engine.evaluation.cases.market_beta import MARKET_BETA_ARGUMENTS, MARKET_BETA_CASES
from investment_analysis_engine.evaluation.cases.momentum import MOMENTUM_ARGUMENTS, MOMENTUM_CASES
from investment_analysis_engine.evaluation.cases.piotroski import PIOTROSKI_ARGUMENTS, PIOTROSKI_CASES
from investment_analysis_engine.evaluation.catalog import (
    DETERMINISTIC_CASES,
    DETERMINISTIC_FIXTURE_SET_VERSION,
    DETERMINISTIC_SUITE_ID,
    DETERMINISTIC_SUITE_VERSION,
    build_deterministic_requests,
    run_minimum_deterministic_suite,
)
from investment_analysis_engine.evaluation.models import (
    Case,
    ComponentKind,
    ComponentOutcome,
    ComponentResult,
    DomainOutcomeExpectation,
)
from investment_analysis_engine.evaluation.reporting import CaseEvaluationResult, CaseOutcome
from investment_analysis_engine.evaluation.runner import DeterministicCaseRequest, run_deterministic_suite
from investment_analysis_engine.strategies.altman.tool import AltmanToolArguments
from investment_analysis_engine.strategies.fcf_growth.tool import FCFEarningsGrowthToolArguments
from investment_analysis_engine.strategies.graham_growth.tool import GrahamGrowthValueToolArguments
from investment_analysis_engine.strategies.graham_number.tool import GrahamNumberToolArguments
from investment_analysis_engine.strategies.market_beta.tool import MarketBetaToolArguments
from investment_analysis_engine.strategies.momentum.tool import MomentumToolArguments
from investment_analysis_engine.strategies.piotroski.tool import PiotroskiToolArguments
from investment_analysis_engine.tool_dispatch.analysis_tool_arguments import AnalysisToolArguments
from investment_analysis_engine.tool_dispatch.tool_names import ToolName

EXECUTED_AT = datetime(2026, 8, 31, 18, 30, tzinfo=UTC)


def _component(result: CaseEvaluationResult, kind: ComponentKind) -> ComponentResult:
    """Return one component from a case result."""
    return next(component for component in result.components if component.kind is kind)


def test_canonical_catalog_has_exactly_the_unique_reviewed_cases() -> None:
    """The Gate M denominator and request builder are explicit and stable."""
    expected_ids = (
        "MOM-01",
        "MOM-02",
        "MOM-ETF-01",
        "GRN-01",
        "GRA-ETF-01",
        "GRN-03",
        "GRG-01",
        "GRG-ETF-01",
        "GRN-04",
        "GRN-05",
        "FCF-01",
        "FCF-02",
        "FCF-03",
        "FCF-ETF-01",
        "FPI-01",
        "FPI-02",
        "FPI-03",
        "FPI-04",
        "PIO-01",
        "PIO-02",
        "ALT-01",
        "ALT-02",
        "ALT-03",
        "BETA-01",
        "BETA-02",
        "BETA-03",
        "BETA-04",
        "BETA-05",
    )
    assert tuple(case.case_id for case in DETERMINISTIC_CASES) == expected_ids
    requests = build_deterministic_requests()
    assert tuple(request.case.case_id for request in requests) == expected_ids
    assert len({request.case.case_id for request in requests}) == 28


@pytest.mark.asyncio
async def test_canonical_suite_produces_one_passing_versioned_report() -> None:
    """One operation executes the complete corrected deterministic Gate M denominator."""
    report = await run_minimum_deterministic_suite(executed_at=EXECUTED_AT)

    assert report.suite_id == DETERMINISTIC_SUITE_ID
    assert report.suite_version == DETERMINISTIC_SUITE_VERSION
    assert report.fixture_set_version == DETERMINISTIC_FIXTURE_SET_VERSION
    assert report.total_cases == 28
    assert report.executed_cases == 28
    assert report.passed_cases == 28
    assert report.failed_cases == 0
    assert report.overall_pass_rate == 1.0
    assert all(result.outcome is CaseOutcome.PASS for result in report.case_results)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case_id", "field_path", "wrong_value"),
    [
        ("FCF-03", "execution_status", "ok"),
        ("GRA-ETF-01", "result.reason", "wrong applicability reason"),
        ("FCF-02", "classification", "pass"),
        ("FCF-ETF-01", "execution_status", "ok"),
    ],
)
async def test_canonical_runner_detects_mutated_domain_outcomes(
    case_id: str,
    field_path: str,
    wrong_value: str,
) -> None:
    """Wrong statuses, reasons, classifications, and ETF outcomes fail the report."""
    original_request = next(request for request in build_deterministic_requests() if request.case.case_id == case_id)
    mutated_outcomes = tuple(
        DomainOutcomeExpectation(field_path=item.field_path, expected_value=wrong_value)
        if item.field_path == field_path
        else item
        for item in original_request.case.expectation.domain_outcome_expectations
    )
    assert mutated_outcomes != original_request.case.expectation.domain_outcome_expectations
    mutated_expectation = original_request.case.expectation.model_copy(
        update={"domain_outcome_expectations": mutated_outcomes}
    )
    mutated_case = original_request.case.model_copy(update={"expectation": mutated_expectation})
    report = await run_deterministic_suite(
        (DeterministicCaseRequest(case=mutated_case, arguments=original_request.arguments),),
        suite_id="step-2.5-domain-mutation",
        suite_version=DETERMINISTIC_SUITE_VERSION,
        fixture_set_version=DETERMINISTIC_FIXTURE_SET_VERSION,
        executed_at=EXECUTED_AT,
    )

    result = report.case_results[0]
    assert result.outcome is CaseOutcome.FAIL
    execution = _component(result, ComponentKind.EXECUTION_STATUS)
    assert execution.outcome is ComponentOutcome.FAIL
    assert execution.failure_reason is not None
    assert field_path in execution.failure_reason


@pytest.mark.parametrize(
    ("cases", "arguments", "model"),
    [
        (MOMENTUM_CASES, MOMENTUM_ARGUMENTS, MomentumToolArguments),
        (GRAHAM_NUMBER_CASES, GRAHAM_NUMBER_ARGUMENTS, GrahamNumberToolArguments),
        (GRAHAM_GROWTH_CASES, GRAHAM_GROWTH_ARGUMENTS, GrahamGrowthValueToolArguments),
        (FCF_GROWTH_CASES, FCF_GROWTH_ARGUMENTS, FCFEarningsGrowthToolArguments),
        (PIOTROSKI_CASES, PIOTROSKI_ARGUMENTS, PiotroskiToolArguments),
        (ALTMAN_CASES, ALTMAN_ARGUMENTS, AltmanToolArguments),
        (MARKET_BETA_CASES, MARKET_BETA_ARGUMENTS, MarketBetaToolArguments),
    ],
)
def test_each_case_module_declares_arguments_for_exactly_its_cases_with_its_own_model(
    cases: tuple[Case, ...],
    arguments: Mapping[str, AnalysisToolArguments],
    model: type[AnalysisToolArguments],
) -> None:
    """A module's tuple lists every case in it, and its arguments table covers those cases and no others."""
    assert tuple(case.case_id for case in cases) == tuple(arguments)
    assert all(type(item) is model for item in arguments.values())
    assert all(isinstance(case.tool, ToolName) for case in cases)


def test_the_case_modules_together_hold_the_catalog_cases_exactly_once() -> None:
    """Every deterministic case is in exactly one case module, and no module holds another case."""
    module_ids = [
        case.case_id
        for cases in (
            MOMENTUM_CASES,
            GRAHAM_NUMBER_CASES,
            GRAHAM_GROWTH_CASES,
            FCF_GROWTH_CASES,
            PIOTROSKI_CASES,
            ALTMAN_CASES,
            MARKET_BETA_CASES,
        )
        for case in cases
    ]
    assert sorted(module_ids) == sorted(case.case_id for case in DETERMINISTIC_CASES)
    assert len(module_ids) == len(set(module_ids)) == 28


def test_a_case_with_no_reviewed_arguments_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A catalog case no case module has arguments for is rejected, never given default arguments."""
    stray = DETERMINISTIC_CASES[0].model_copy(update={"case_id": "STRAY-01"})
    monkeypatch.setattr(catalog, "DETERMINISTIC_CASES", (*DETERMINISTIC_CASES, stray))
    with pytest.raises(ValueError, match="Case 'STRAY-01' is not part of the canonical deterministic catalog"):
        build_deterministic_requests()


def test_two_case_modules_may_not_claim_one_case_id() -> None:
    """Merging the modules' arguments rejects a case id that two of them declare."""
    with pytest.raises(ValueError, match="Case 'MOM-01' has reviewed arguments in more than one case module"):
        catalog._merge_arguments(MOMENTUM_ARGUMENTS, MOMENTUM_ARGUMENTS)
