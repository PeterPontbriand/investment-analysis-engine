"""Focused tests for Golden-Suite case aggregation and report serialization."""

import json
from datetime import UTC, datetime
from math import inf, nan

import pytest
from pydantic import ValidationError

from investment_analysis_engine.evaluation.models import (
    ComponentKind,
    ComponentOutcome,
    ComponentResult,
)
from investment_analysis_engine.evaluation.reporting import (
    CaseEvaluationResult,
    CaseOutcome,
    ComponentMetric,
    EvaluationReport,
    build_case_result,
    build_evaluation_report,
)

EXECUTED_AT = datetime(2026, 8, 31, 16, 0, tzinfo=UTC)
DETERMINISTIC_REQUIRED = (
    ComponentKind.FIXTURE_STATUS,
    ComponentKind.EXECUTION_STATUS,
    ComponentKind.NUMERICAL_CORRECTNESS,
)


def _component(
    kind: ComponentKind,
    outcome: ComponentOutcome,
    *,
    reason: str | None = None,
) -> ComponentResult:
    evidence = (
        f"{kind.value} is {outcome.value}."
        if outcome in (ComponentOutcome.NOT_APPLICABLE, ComponentOutcome.NOT_MEASURED)
        else None
    )
    return ComponentResult(
        kind=kind,
        outcome=outcome,
        failure_reason=reason,
        evidence=evidence,
    )


def _deterministic_components(
    numerical_outcome: ComponentOutcome = ComponentOutcome.PASS,
) -> tuple[ComponentResult, ...]:
    numerical_reason = "observed value exceeded tolerance" if numerical_outcome is ComponentOutcome.FAIL else None
    return (
        _component(ComponentKind.NUMERICAL_CORRECTNESS, numerical_outcome, reason=numerical_reason),
        _component(ComponentKind.FIXTURE_STATUS, ComponentOutcome.PASS),
        _component(ComponentKind.EXECUTION_STATUS, ComponentOutcome.PASS),
    )


def _case(
    case_id: str,
    numerical_outcome: ComponentOutcome = ComponentOutcome.PASS,
) -> CaseEvaluationResult:
    return build_case_result(
        case_id=case_id,
        components=_deterministic_components(numerical_outcome),
        required_component_kinds=DETERMINISTIC_REQUIRED,
        trajectory_id=f"trajectory-{case_id}",
    )


def _report(
    case_results: tuple[CaseEvaluationResult, ...],
) -> EvaluationReport:
    return build_evaluation_report(
        suite_id="step-2.5-golden",
        suite_version="1",
        fixture_set_version="step-2.5-b2-v1",
        executed_at=EXECUTED_AT,
        required_component_kinds=DETERMINISTIC_REQUIRED,
        case_results=case_results,
        run_id="run-001",
    )


def _metric(report: EvaluationReport, kind: ComponentKind) -> ComponentMetric:
    return next(metric for metric in report.component_metrics if metric.kind is kind)


def test_case_aggregation_fails_only_when_required_component_fails() -> None:
    passing = _case("passing")
    failing = _case("failing", ComponentOutcome.FAIL)

    assert passing.outcome is CaseOutcome.PASS
    assert passing.failure_reasons == ()
    assert failing.outcome is CaseOutcome.FAIL
    assert failing.failure_reasons == ("numerical_correctness: observed value exceeded tolerance",)


def test_nonrequired_component_failure_remains_distinct_from_overall_case() -> None:
    result = build_case_result(
        case_id="fixture-not-required",
        components=(
            _component(
                ComponentKind.FIXTURE_STATUS,
                ComponentOutcome.FAIL,
                reason="fixture fact missing",
            ),
            _component(ComponentKind.NUMERICAL_CORRECTNESS, ComponentOutcome.PASS),
        ),
        required_component_kinds=(ComponentKind.NUMERICAL_CORRECTNESS,),
    )

    assert result.outcome is CaseOutcome.PASS
    assert result.failure_reasons == ()
    assert (
        next(component for component in result.components if component.kind is ComponentKind.FIXTURE_STATUS).outcome
        is ComponentOutcome.FAIL
    )


def test_case_aggregation_rejects_missing_required_component() -> None:
    with pytest.raises(ValueError, match="lacks required components: numerical_correctness"):
        build_case_result(
            case_id="missing-numerical",
            components=(_component(ComponentKind.FIXTURE_STATUS, ComponentOutcome.PASS),),
            required_component_kinds=(ComponentKind.NUMERICAL_CORRECTNESS,),
        )


def test_mixed_report_uses_executed_case_denominator_and_preserves_skips() -> None:
    skipped = build_case_result(
        case_id="skipped",
        components=(),
        required_component_kinds=DETERMINISTIC_REQUIRED,
        skip_reason="fixture intentionally unavailable on this platform",
    )
    report = _report((_case("pass"), _case("fail", ComponentOutcome.FAIL), skipped))

    assert report.total_cases == 3
    assert report.executed_cases == 2
    assert report.passed_cases == 1
    assert report.failed_cases == 1
    assert report.skipped_cases == 1
    assert report.overall_pass_rate == 0.5


def test_component_denominators_exclude_not_measured_and_not_applicable() -> None:
    report = _report(
        (_case("pass"), _case("fail", ComponentOutcome.FAIL), _case("na", ComponentOutcome.NOT_APPLICABLE))
    )
    numerical = _metric(report, ComponentKind.NUMERICAL_CORRECTNESS)
    fixture = _metric(report, ComponentKind.FIXTURE_STATUS)

    assert (numerical.passed, numerical.failed, numerical.not_applicable) == (1, 1, 1)
    assert (numerical.measured_applicable, numerical.pass_rate) == (2, 0.5)
    assert (fixture.passed, fixture.failed, fixture.pass_rate) == (3, 0, 1.0)


def test_fixture_and_execution_failures_remain_separate_categories() -> None:
    case = build_case_result(
        case_id="upstream-failures",
        components=(
            _component(ComponentKind.NUMERICAL_CORRECTNESS, ComponentOutcome.NOT_APPLICABLE),
            _component(
                ComponentKind.FIXTURE_STATUS,
                ComponentOutcome.FAIL,
                reason="required fixture fact missing",
            ),
            _component(
                ComponentKind.EXECUTION_STATUS,
                ComponentOutcome.FAIL,
                reason="strategy execution aborted",
            ),
        ),
        required_component_kinds=DETERMINISTIC_REQUIRED,
    )
    report = _report((case,))

    assert case.outcome is CaseOutcome.FAIL
    assert case.failure_reasons == (
        "execution_status: strategy execution aborted",
        "fixture_status: required fixture fact missing",
    )
    assert (
        _metric(report, ComponentKind.FIXTURE_STATUS).failed,
        _metric(report, ComponentKind.EXECUTION_STATUS).failed,
    ) == (
        1,
        1,
    )
    assert _metric(report, ComponentKind.NUMERICAL_CORRECTNESS).not_applicable == 1


def test_zero_executed_case_and_component_denominators_serialize_as_null() -> None:
    skipped = build_case_result(
        case_id="skipped",
        components=(),
        required_component_kinds=DETERMINISTIC_REQUIRED,
        skip_reason="not executed",
    )
    report = _report((skipped,))

    assert report.executed_cases == 0
    assert report.overall_pass_rate is None
    assert all(metric.measured_applicable == 0 and metric.pass_rate is None for metric in report.component_metrics)
    payload = json.loads(report.model_dump_json())
    assert payload["overall_pass_rate"] is None


def test_report_canonicalizes_case_component_metric_and_required_order() -> None:
    report = build_evaluation_report(
        suite_id="suite",
        suite_version="1",
        fixture_set_version="fixtures-1",
        executed_at=EXECUTED_AT,
        required_component_kinds=tuple(reversed(DETERMINISTIC_REQUIRED)),
        case_results=(_case("z-case"), _case("a-case")),
    )

    assert tuple(case.case_id for case in report.case_results) == ("a-case", "z-case")
    assert tuple(metric.kind.value for metric in report.component_metrics) == tuple(
        sorted(kind.value for kind in ComponentKind)
    )
    assert report.required_component_kinds == tuple(sorted(DETERMINISTIC_REQUIRED, key=lambda kind: kind.value))
    assert tuple(component.kind.value for component in report.case_results[0].components) == tuple(
        sorted(kind.value for kind in ComponentKind)
    )


def test_semantically_reordered_inputs_serialize_identically() -> None:
    first = _report((_case("z-case"), _case("a-case")))
    second = _report((_case("a-case"), _case("z-case")))

    assert first.model_dump_json() == second.model_dump_json()


@pytest.mark.parametrize("value", [inf, -inf, nan])
def test_report_rejects_nonfinite_aggregate_rate(value: float) -> None:
    payload = _report((_case("pass"),)).model_dump(mode="python")
    payload["overall_pass_rate"] = value

    with pytest.raises(ValidationError):
        EvaluationReport.model_validate(payload)


def test_report_rejects_naive_execution_timestamp() -> None:
    with pytest.raises(ValidationError, match="executed_at must be timezone-aware"):
        build_evaluation_report(
            suite_id="suite",
            suite_version="1",
            fixture_set_version="fixtures-1",
            executed_at=datetime(2026, 8, 31, 16, 0),
            required_component_kinds=DETERMINISTIC_REQUIRED,
            case_results=(_case("pass"),),
        )


def test_report_rejects_tampered_case_counts_and_component_metrics() -> None:
    report = _report((_case("pass"),))
    count_payload = report.model_dump(mode="python")
    count_payload["passed_cases"] = 0
    metric_payload = report.model_dump(mode="python")
    metric_payload["component_metrics"][0]["passed"] = 0
    metric_payload["component_metrics"][0]["failed"] = 1
    metric_payload["component_metrics"][0]["pass_rate"] = 0.0

    with pytest.raises(ValidationError, match="case outcome counts"):
        EvaluationReport.model_validate(count_payload)
    with pytest.raises(ValidationError, match="component metrics do not match"):
        EvaluationReport.model_validate(metric_payload)


def test_case_result_rejects_duplicate_component_kinds() -> None:
    with pytest.raises(ValidationError, match="component kinds must be unique"):
        CaseEvaluationResult(
            case_id="duplicate",
            outcome=CaseOutcome.PASS,
            components=(
                _component(ComponentKind.FIXTURE_STATUS, ComponentOutcome.PASS),
                _component(ComponentKind.FIXTURE_STATUS, ComponentOutcome.PASS),
            ),
        )


def test_skipped_case_requires_reason_and_forbids_components() -> None:
    with pytest.raises(ValidationError, match="require a skip_reason"):
        CaseEvaluationResult(case_id="skipped", outcome=CaseOutcome.SKIPPED, components=())
    with pytest.raises(ValidationError, match="must not contain component results"):
        build_case_result(
            case_id="skipped",
            components=(_component(ComponentKind.FIXTURE_STATUS, ComponentOutcome.PASS),),
            required_component_kinds=DETERMINISTIC_REQUIRED,
            skip_reason="not executed",
        )
