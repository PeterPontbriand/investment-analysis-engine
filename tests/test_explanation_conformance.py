"""Every strategy explains every no-number outcome it declares, and every outcome its evaluation cases reach.

A strategy declares the (status, reason code, input) cases it can produce in its ``explanations.py``. The first check
requires each declared case to have texts that are not the shared defaults. The second runs every evaluation case of
every strategy and requires the case of each run that has no number to be declared.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from datetime import UTC, datetime
from types import ModuleType
from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.evaluation.catalog import build_deterministic_requests
from investment_analysis_engine.evaluation.composition import dispatch_fixture_case
from investment_analysis_engine.reporting.explanations import (
    DEFAULT_TEXTS,
    DeclaredCase,
    ExplanationCase,
    StrategyExplanations,
    explain,
)
from investment_analysis_engine.strategy_wiring import (
    BY_RESULT_TYPE,
    STRATEGIES,
    StrategyDescriptor,
    tool_for_arguments,
)

EXECUTED_AT = datetime(2026, 8, 31, 18, 30, tzinfo=UTC)
_EXPLAINED_STATUSES = frozenset(
    {CalculationStatus.INPUT_UNAVAILABLE, CalculationStatus.NOT_APPLICABLE, CalculationStatus.PROVIDER_ERROR}
)


def _module_of(item: StrategyDescriptor) -> ModuleType:
    """Return the strategy's ``explanations`` module, found from the module that defines its result type."""
    package = ".".join(item.behavior.result_type.__module__.split(".")[:3])
    return importlib.import_module(f"{package}.explanations")


def _case_of(module_name: str, native: Any) -> ExplanationCase | None:
    """Return the case of a native result, through the strategy's own function."""
    module = importlib.import_module(f"investment_analysis_engine.strategies.{module_name}.explanations")
    case_of: Callable[..., ExplanationCase | None] = module.explanation_case
    if module_name == "momentum":
        return case_of(
            ticker=native.ticker,
            status=native.execution_status,
            reason_code=native.reason_code,
            provider_failure=native.provider_failure,
            profile=native.instrument_profile,
        )
    if module_name in {"graham_number", "graham_growth"}:
        return case_of(
            ticker=native.ticker,
            status=native.native_status,
            reason_code=native.reason_code,
            assembly=native.assembly,
            profile=native.instrument_profile,
        )
    if module_name == "fcf_growth":
        return case_of(native, native.instrument_profile)
    return case_of(native)


def _declared_of(case: ExplanationCase) -> DeclaredCase:
    return DeclaredCase(case.status, case.reason_code, case.input)


@pytest.mark.parametrize("item", STRATEGIES, ids=lambda item: item.alias)
def test_every_declared_case_has_texts_that_are_not_the_defaults(item: StrategyDescriptor) -> None:
    catalogue: StrategyExplanations = _module_of(item).EXPLANATIONS

    assert catalogue.declared
    for declared in sorted(catalogue.declared, key=repr):
        if declared.input is not None:
            assert declared.input in catalogue.inputs, declared
        kind = ProviderFailureKind.UNREACHABLE if declared.status is CalculationStatus.PROVIDER_ERROR else None
        explanation = explain(
            ExplanationCase(
                status=declared.status,
                reason_code=declared.reason_code,
                input=declared.input,
                part=None,
                provider_kind=kind,
                source_id=None,
                company="Acme Corp",
            ),
            catalogue,
        )
        assert explanation.found not in (None, DEFAULT_TEXTS.found), declared
        assert explanation.why_no_number not in (None, DEFAULT_TEXTS.why_no_number), declared
        assert "{" not in (explanation.found or "") + (explanation.why_no_number or ""), declared


async def test_every_evaluation_case_that_has_no_number_is_a_declared_case() -> None:
    undeclared: list[str] = []
    reached = 0
    for request in build_deterministic_requests():
        item = next(item for item in STRATEGIES if item.tool is tool_for_arguments(request.arguments))
        result = await dispatch_fixture_case(request.case, request.arguments, clock_at=EXECUTED_AT)
        native = result.result
        assert type(native) in BY_RESULT_TYPE
        module_name = item.behavior.result_type.__module__.split(".")[2]
        case = _case_of(module_name, native)
        if case is None or case.status not in _EXPLAINED_STATUSES:
            continue
        reached += 1
        if _declared_of(case) not in _module_of(item).EXPLANATIONS.declared:
            undeclared.append(f"{request.case.case_id}: {_declared_of(case)}")

    assert undeclared == []
    assert reached > 0
