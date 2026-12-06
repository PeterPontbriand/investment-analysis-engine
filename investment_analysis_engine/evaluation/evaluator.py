"""Pure component evaluators for Golden-Suite observations."""

from __future__ import annotations

from investment_analysis_engine.evaluation.models import (
    ComponentKind,
    ComponentOutcome,
    ComponentResult,
    DomainOutcomeExpectation,
    NumericalExpectation,
    Observation,
)


def _evaluate_status(kind: ComponentKind, failure_reason: str | None) -> ComponentResult:
    """Build one pass/fail upstream status component."""
    label = "Fixture/data" if kind is ComponentKind.FIXTURE_STATUS else "Execution"
    if failure_reason is None:
        return ComponentResult(
            kind=kind,
            outcome=ComponentOutcome.PASS,
            evidence=f"{label} evaluation completed without a reported failure.",
        )
    normalized = failure_reason.strip()
    if not normalized:
        raise ValueError("failure_reason must not be blank")
    return ComponentResult(
        kind=kind,
        outcome=ComponentOutcome.FAIL,
        failure_reason=normalized,
    )


def evaluate_fixture_status(failure_reason: str | None = None) -> ComponentResult:
    """Classify fixture and input-data readiness separately from execution."""
    return _evaluate_status(ComponentKind.FIXTURE_STATUS, failure_reason)


def evaluate_execution_status(failure_reason: str | None = None) -> ComponentResult:
    """Classify non-fixture execution readiness separately from numerical output."""
    return _evaluate_status(ComponentKind.EXECUTION_STATUS, failure_reason)


def evaluate_domain_outcomes(
    expectations: tuple[DomainOutcomeExpectation, ...],
    observation: Observation,
    *,
    execution_failure: str | None = None,
) -> ComponentResult:
    """Evaluate exact native-result outcomes without treating them as infrastructure failures."""
    if execution_failure is not None:
        return evaluate_execution_status(execution_failure)
    if not expectations:
        return ComponentResult(
            kind=ComponentKind.EXECUTION_STATUS,
            outcome=ComponentOutcome.PASS,
            evidence="Execution completed; this case defines no exact domain-outcome expectations.",
        )

    observed_by_path = {item.field_path: item.value for item in observation.domain_outcome_observations}
    failures: list[str] = []
    for expectation in expectations:
        if expectation.field_path not in observed_by_path:
            failures.append(f"missing {expectation.field_path}")
            continue
        observed = observed_by_path[expectation.field_path]
        if observed != expectation.expected_value:
            failures.append(f"{expectation.field_path}: observed {observed!r}, expected {expectation.expected_value!r}")
    if failures:
        return ComponentResult(
            kind=ComponentKind.EXECUTION_STATUS,
            outcome=ComponentOutcome.FAIL,
            failure_reason="Domain-outcome comparison failed: " + "; ".join(failures) + ".",
        )
    return ComponentResult(
        kind=ComponentKind.EXECUTION_STATUS,
        outcome=ComponentOutcome.PASS,
        evidence=f"All {len(expectations)} exact domain-outcome expectations matched.",
    )


def _require_upstream_status(result: ComponentResult, kind: ComponentKind) -> None:
    """Validate a status component supplied to numerical evaluation."""
    if result.kind is not kind:
        raise ValueError(f"expected a {kind.value} component result")
    if result.outcome not in (ComponentOutcome.PASS, ComponentOutcome.FAIL):
        raise ValueError(f"{kind.value} must have a pass or fail outcome")


def _allowed_difference(expectation: NumericalExpectation) -> float:
    """Return the larger configured absolute or expected-value-relative tolerance."""
    absolute = expectation.absolute_tolerance or 0.0
    relative = (expectation.relative_tolerance or 0.0) * abs(expectation.expected_value)
    return max(absolute, relative)


def evaluate_numerical_correctness(
    expectations: tuple[NumericalExpectation, ...],
    observation: Observation,
    *,
    fixture_status: ComponentResult,
    execution_status: ComponentResult,
) -> ComponentResult:
    """Compare field-addressed values without relabeling upstream failures."""
    _require_upstream_status(fixture_status, ComponentKind.FIXTURE_STATUS)
    _require_upstream_status(execution_status, ComponentKind.EXECUTION_STATUS)
    if not expectations:
        return ComponentResult(
            kind=ComponentKind.NUMERICAL_CORRECTNESS,
            outcome=ComponentOutcome.NOT_APPLICABLE,
            evidence="This case defines no numerical expectations.",
        )
    for status in (fixture_status, execution_status):
        if status.outcome is ComponentOutcome.FAIL:
            return ComponentResult(
                kind=ComponentKind.NUMERICAL_CORRECTNESS,
                outcome=ComponentOutcome.NOT_APPLICABLE,
                evidence=(
                    f"Numerical correctness was not evaluated because {status.kind.value} failed: "
                    f"{status.failure_reason}."
                ),
            )

    observed_by_path = {item.field_path: item.value for item in observation.numerical_observations}
    failures: list[str] = []
    for expectation in expectations:
        observed = observed_by_path.get(expectation.field_path)
        if observed is None:
            failures.append(f"missing {expectation.field_path}")
            continue
        difference = abs(observed - expectation.expected_value)
        allowed = _allowed_difference(expectation)
        if difference > allowed:
            failures.append(
                f"{expectation.field_path}: observed {observed!r}, expected {expectation.expected_value!r}, "
                f"difference {difference!r} exceeds tolerance {allowed!r}"
            )
    if failures:
        return ComponentResult(
            kind=ComponentKind.NUMERICAL_CORRECTNESS,
            outcome=ComponentOutcome.FAIL,
            failure_reason="Numerical comparison failed: " + "; ".join(failures) + ".",
        )
    return ComponentResult(
        kind=ComponentKind.NUMERICAL_CORRECTNESS,
        outcome=ComponentOutcome.PASS,
        evidence=f"All {len(expectations)} numerical expectations matched within tolerance.",
    )
