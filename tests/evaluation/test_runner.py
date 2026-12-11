"""Integration checks for deterministic Golden-Suite execution."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest

from investment_analysis_engine.core.strategy_errors import UndeclaredStrategyError
from investment_analysis_engine.evaluation import runner
from investment_analysis_engine.evaluation.fixtures.instrument_profiles import KNOWN_ETF_PROFILE_FIXTURE_ID
from investment_analysis_engine.evaluation.fixtures.market_data import (
    MOMENTUM_BOUNDARY_FIXTURE_ID,
    MOMENTUM_LONG_WINDOW,
    MOMENTUM_RSI_PERIOD,
    MOMENTUM_SHORT_WINDOW,
    MOMENTUM_SUCCESS_FIXTURE_ID,
)
from investment_analysis_engine.evaluation.models import (
    Case,
    ComponentKind,
    ComponentOutcome,
    ComponentResult,
    DomainOutcomeExpectation,
    Expectation,
    NumericalExpectation,
)
from investment_analysis_engine.evaluation.reporting import CaseOutcome, EvaluationReport
from investment_analysis_engine.evaluation.runner import DeterministicCaseRequest, run_deterministic_suite
from investment_analysis_engine.tool_dispatch.tool_names import ToolName
from investment_analysis_engine.tool_dispatch.types import ToolCallResult
from investment_analysis_engine.strategies.momentum.analyzer import MomentumRun
from investment_analysis_engine.strategies.momentum.tool import MomentumToolArguments

EXECUTED_AT = datetime(2026, 8, 31, 18, 30, tzinfo=UTC)


def _momentum_case(*fixture_ids: str) -> Case:
    """Build the one small synthetic case authorized for E2."""
    return Case(
        case_id="synthetic-momentum-success",
        description="Exercise deterministic Momentum through production dispatch.",
        task="Analyze the supplied rising price fixture with Momentum.",
        tool=ToolName.ANALYZE_MOMENTUM,
        fixture_ids=fixture_ids,
        expectation=Expectation(
            numerical_expectations=(
                NumericalExpectation(
                    field_path="metrics.current_price",
                    expected_value=104.0,
                    absolute_tolerance=0.0,
                ),
                NumericalExpectation(
                    field_path="metrics.long_sma_val",
                    expected_value=103.0,
                    absolute_tolerance=0.0,
                ),
                NumericalExpectation(
                    field_path="metrics.rsi_result.value",
                    expected_value=100.0,
                    absolute_tolerance=0.0,
                ),
                NumericalExpectation(
                    field_path="metrics.short_sma_val",
                    expected_value=103.5,
                    absolute_tolerance=0.0,
                ),
            ),
        ),
    )


def _request(*fixture_ids: str) -> DeterministicCaseRequest:
    """Pair the synthetic case with strict production Momentum arguments."""
    return DeterministicCaseRequest(
        case=_momentum_case(*fixture_ids),
        arguments=MomentumToolArguments(
            ticker="mom",
            short_window=MOMENTUM_SHORT_WINDOW,
            long_window=MOMENTUM_LONG_WINDOW,
            rsi_period=MOMENTUM_RSI_PERIOD,
        ),
    )


async def _run(request: DeterministicCaseRequest) -> EvaluationReport:
    """Execute one explicitly supplied request with stable report metadata."""
    return await run_deterministic_suite(
        (request,),
        suite_id="step-2.5-synthetic",
        suite_version="e2-v1",
        fixture_set_version="step-2.5-b2-v1",
        executed_at=EXECUTED_AT,
    )


def _component(report: EvaluationReport, kind: ComponentKind) -> ComponentResult:
    """Return one component from the single synthetic case."""
    return next(component for component in report.case_results[0].components if component.kind is kind)


@pytest.mark.asyncio
async def test_deterministic_runner_connects_dispatch_evaluation_and_reporting() -> None:
    """One supplied typed case traverses the complete E2 deterministic pipeline."""
    report = await _run(_request(MOMENTUM_SUCCESS_FIXTURE_ID))

    assert report.executed_at == EXECUTED_AT
    assert report.run_id is not None
    assert UUID(report.run_id).version == 4
    assert report.total_cases == 1
    assert report.passed_cases == 1
    assert report.failed_cases == 0
    assert report.overall_pass_rate == 1.0
    assert report.case_results[0].outcome is CaseOutcome.PASS
    assert _component(report, ComponentKind.NUMERICAL_CORRECTNESS).outcome is ComponentOutcome.PASS
    assert _component(report, ComponentKind.FIXTURE_STATUS).outcome is ComponentOutcome.PASS
    assert _component(report, ComponentKind.EXECUTION_STATUS).outcome is ComponentOutcome.PASS
    serialized = report.model_dump_json()
    assert EvaluationReport.model_validate_json(serialized) == report
    assert report.model_dump_json() == serialized


@pytest.mark.asyncio
async def test_fixture_composition_failure_is_reported_separately() -> None:
    """Missing price evidence fails the fixture component, not numerical correctness."""
    report = await _run(_request(KNOWN_ETF_PROFILE_FIXTURE_ID))

    assert report.failed_cases == 1
    assert report.case_results[0].outcome is CaseOutcome.FAIL
    assert _component(report, ComponentKind.FIXTURE_STATUS).outcome is ComponentOutcome.FAIL
    assert _component(report, ComponentKind.EXECUTION_STATUS).outcome is ComponentOutcome.PASS
    assert _component(report, ComponentKind.NUMERICAL_CORRECTNESS).outcome is ComponentOutcome.NOT_APPLICABLE
    assert _component(report, ComponentKind.FIXTURE_STATUS).failure_reason is not None


@pytest.mark.asyncio
async def test_domain_outcome_path_through_null_intermediate_is_missing() -> None:
    """A null parent does not manufacture a present nested-null outcome."""
    base_case = _momentum_case(MOMENTUM_BOUNDARY_FIXTURE_ID)
    expectation = base_case.expectation.model_copy(
        update={
            "domain_outcome_expectations": (
                DomainOutcomeExpectation(field_path="metrics.long_sma_val.impossible", expected_value=None),
            )
        }
    )
    request = DeterministicCaseRequest(
        case=base_case.model_copy(update={"expectation": expectation}),
        arguments=MomentumToolArguments(
            ticker="mom",
            short_window=MOMENTUM_SHORT_WINDOW,
            long_window=MOMENTUM_LONG_WINDOW,
            rsi_period=MOMENTUM_RSI_PERIOD,
        ),
    )

    report = await _run(request)

    execution = _component(report, ComponentKind.EXECUTION_STATUS)
    assert execution.outcome is ComponentOutcome.FAIL
    assert execution.failure_reason is not None
    assert "missing metrics.long_sma_val.impossible" in execution.failure_reason


class _SubclassedMomentumRun(MomentumRun):
    """A subclass of a declared native result, which must not be treated as its parent."""


def _tool_result(result: object) -> ToolCallResult:
    """Wrap a value as a successful dispatch result."""
    return ToolCallResult(call_id="synthetic", tool_name=ToolName.ANALYZE_MOMENTUM.value, success=True, result=result)


@pytest.mark.parametrize("undeclared", [object(), "not a result", None])
def test_native_result_rejects_a_result_no_strategy_declares(undeclared: object) -> None:
    """An undeclared result type fails closed with the typed error, not a default strategy."""
    with pytest.raises(UndeclaredStrategyError, match="production result type"):
        runner._native_result(_tool_result(undeclared))


def test_native_result_rejects_a_subclass_of_a_declared_result() -> None:
    """Result lookup is by exact type, so a subclass cannot be routed as its parent."""
    subclassed = object.__new__(_SubclassedMomentumRun)
    with pytest.raises(UndeclaredStrategyError, match="_SubclassedMomentumRun"):
        runner._native_result(_tool_result(subclassed))


@pytest.mark.asyncio
async def test_an_undeclared_result_is_reported_as_a_result_contract_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The runner records the typed failure at the result-contract stage instead of raising."""

    async def dispatch_undeclared(*args: object, **kwargs: object) -> ToolCallResult:
        del args, kwargs
        return _tool_result(object())

    monkeypatch.setattr(runner, "dispatch_fixture_case", dispatch_undeclared)

    report = await _run(_request(MOMENTUM_SUCCESS_FIXTURE_ID))

    execution = _component(report, ComponentKind.EXECUTION_STATUS)
    assert execution.outcome is ComponentOutcome.FAIL
    assert execution.failure_reason is not None
    assert "production result type" in execution.failure_reason
