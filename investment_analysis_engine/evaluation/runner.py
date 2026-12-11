"""Deterministic/no-LLM Golden-Suite execution through production dispatch."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Final
from uuid import uuid4

from investment_analysis_engine.core.strategy_errors import UndeclaredStrategyError, undeclared
from investment_analysis_engine.evaluation.composition import dispatch_fixture_case
from investment_analysis_engine.evaluation.evaluator import (
    evaluate_domain_outcomes,
    evaluate_fixture_status,
    evaluate_numerical_correctness,
)
from investment_analysis_engine.evaluation.fixture_context import FixtureCompositionError
from investment_analysis_engine.evaluation.models import (
    Case,
    ComponentKind,
    ComponentResult,
    DomainOutcomeObservation,
    NumericalObservation,
    Observation,
)
from investment_analysis_engine.evaluation.reporting import (
    CaseEvaluationResult,
    EvaluationReport,
    build_case_result,
    build_evaluation_report,
)
from investment_analysis_engine.tool_dispatch.analysis_tool_arguments import AnalysisToolArguments
from investment_analysis_engine.tool_dispatch.types import ToolCallResult
from investment_analysis_engine.strategy_wiring import BY_RESULT_TYPE
from investment_analysis_engine.workspace.strategy_types import NativeEvidence

DETERMINISTIC_REQUIRED_COMPONENT_KINDS: Final = (
    ComponentKind.FIXTURE_STATUS,
    ComponentKind.EXECUTION_STATUS,
    ComponentKind.NUMERICAL_CORRECTNESS,
)


@dataclass(frozen=True, slots=True)
class DeterministicCaseRequest:
    """One supplied typed case and the production arguments used to execute it."""

    case: Case
    arguments: AnalysisToolArguments


@dataclass(frozen=True, slots=True)
class _ExecutionEvidence:
    """Internal execution evidence before component evaluation."""

    numerical_observations: tuple[NumericalObservation, ...]
    domain_outcome_observations: tuple[DomainOutcomeObservation, ...]
    fixture_failure: str | None = None
    execution_failure: str | None = None


async def run_deterministic_suite(
    requests: tuple[DeterministicCaseRequest, ...],
    *,
    suite_id: str,
    suite_version: str,
    fixture_set_version: str,
    executed_at: datetime,
) -> EvaluationReport:
    """Execute supplied cases and return an in-memory report.

    Args:
        requests: Explicit case/production-argument pairs; no catalog is loaded.
        suite_id: Stable suite identifier supplied by the caller.
        suite_version: Explicit suite contract version.
        fixture_set_version: Explicit fixture evidence version.
        executed_at: Timezone-aware ``datetime`` used for fixtures and reporting.

    Returns:
        Aggregated deterministic evaluation report.

    Raises:
        ValueError: If case identifiers are duplicated or report metadata is invalid.
    """
    _reject_duplicate_cases(requests)
    case_results = [await _run_case(request, executed_at=executed_at) for request in requests]
    return build_evaluation_report(
        suite_id=suite_id,
        suite_version=suite_version,
        fixture_set_version=fixture_set_version,
        executed_at=executed_at,
        required_component_kinds=DETERMINISTIC_REQUIRED_COMPONENT_KINDS,
        case_results=tuple(case_results),
        run_id=str(uuid4()),
    )


async def _run_case(request: DeterministicCaseRequest, *, executed_at: datetime) -> CaseEvaluationResult:
    """Execute and evaluate one supplied deterministic case."""
    evidence = await _execute(request, executed_at=executed_at)
    observation = Observation(
        observed_at=executed_at,
        numerical_observations=evidence.numerical_observations,
        domain_outcome_observations=evidence.domain_outcome_observations,
    )
    fixture_status = evaluate_fixture_status(evidence.fixture_failure)
    execution_status = evaluate_domain_outcomes(
        request.case.expectation.domain_outcome_expectations,
        observation,
        execution_failure=evidence.execution_failure,
    )
    components: tuple[ComponentResult, ...] = (
        evaluate_numerical_correctness(
            request.case.expectation.numerical_expectations,
            observation,
            fixture_status=fixture_status,
            execution_status=execution_status,
        ),
        fixture_status,
        execution_status,
    )
    return build_case_result(
        case_id=request.case.case_id,
        components=components,
        required_component_kinds=DETERMINISTIC_REQUIRED_COMPONENT_KINDS,
    )


async def _execute(request: DeterministicCaseRequest, *, executed_at: datetime) -> _ExecutionEvidence:
    """Dispatch one case and classify its native result."""
    try:
        dispatch_result = await dispatch_fixture_case(
            request.case,
            request.arguments,
            clock_at=executed_at,
        )
    except FixtureCompositionError as exc:
        return _ExecutionEvidence(
            numerical_observations=(),
            domain_outcome_observations=(),
            fixture_failure=str(exc),
        )
    except Exception as exc:
        return _ExecutionEvidence(
            numerical_observations=(),
            domain_outcome_observations=(),
            execution_failure=f"Production dispatch raised {type(exc).__name__}: {exc}",
        )

    if not dispatch_result.success:
        return _ExecutionEvidence(
            numerical_observations=(),
            domain_outcome_observations=(),
            execution_failure=dispatch_result.error_message or "Production dispatch failed without an error message.",
        )
    try:
        native_result = _native_result(dispatch_result)
    except UndeclaredStrategyError as exc:
        return _ExecutionEvidence(
            numerical_observations=(),
            domain_outcome_observations=(),
            execution_failure=str(exc),
        )
    try:
        numerical = _numerical_observations(request.case, native_result)
        domain_outcomes = _domain_outcome_observations(request.case, native_result)
    except (TypeError, ValueError) as exc:
        return _ExecutionEvidence(
            numerical_observations=(),
            domain_outcome_observations=(),
            execution_failure=f"Structured result extraction failed: {exc}",
        )
    return _ExecutionEvidence(
        numerical_observations=numerical,
        domain_outcome_observations=domain_outcomes,
    )


def _native_result(dispatch_result: ToolCallResult) -> NativeEvidence:
    """Require exactly one of the declared native production result types."""
    result = dispatch_result.result
    if isinstance(result, NativeEvidence) and type(result) in BY_RESULT_TYPE:
        return result
    raise undeclared("production result type", type(result), BY_RESULT_TYPE)


def _numerical_observations(case: Case, result: NativeEvidence) -> tuple[NumericalObservation, ...]:
    """Extract only explicitly expected finite numerical result fields."""
    observations: list[NumericalObservation] = []
    for expectation in case.expectation.numerical_expectations:
        value = _field_value(result, expectation.field_path)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{expectation.field_path!r} is not a numerical result field")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError(f"{expectation.field_path!r} is not finite")
        observations.append(NumericalObservation(field_path=expectation.field_path, value=number))
    return tuple(observations)


def _domain_outcome_observations(
    case: Case,
    result: NativeEvidence,
) -> tuple[DomainOutcomeObservation, ...]:
    """Extract only explicitly expected scalar native-result outcome fields."""
    observations: list[DomainOutcomeObservation] = []
    for expectation in case.expectation.domain_outcome_expectations:
        found, value = _resolved_field_value(result, expectation.field_path)
        if not found:
            continue
        if isinstance(value, Enum):
            value = value.value
        if value is not None and not isinstance(value, (str, bool, int)):
            raise TypeError(f"{expectation.field_path!r} is not a supported domain-outcome field")
        observations.append(DomainOutcomeObservation(field_path=expectation.field_path, value=value))
    return tuple(observations)


def _field_value(result: NativeEvidence, field_path: str) -> object | None:
    """Resolve one reviewed dotted field path from a native typed result."""
    found, value = _resolved_field_value(result, field_path)
    return value if found else None


def _resolved_field_value(result: NativeEvidence, field_path: str) -> tuple[bool, object | None]:
    """Resolve one dotted field path while distinguishing missing fields from explicit nulls."""
    current: object = result
    segments = field_path.split(".")
    for index, segment in enumerate(segments):
        if not hasattr(current, segment):
            return False, None
        current = getattr(current, segment)
        if current is None:
            return index == len(segments) - 1, None
    return True, current


def _reject_duplicate_cases(requests: tuple[DeterministicCaseRequest, ...]) -> None:
    """Reject duplicate supplied identifiers before any case is executed."""
    case_ids = tuple(request.case.case_id for request in requests)
    if len(case_ids) != len(set(case_ids)):
        raise ValueError("deterministic case identifiers must be unique")
