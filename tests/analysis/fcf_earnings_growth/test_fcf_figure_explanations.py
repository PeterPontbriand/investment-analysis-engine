"""An unavailable figure of a scored FCF Growth run is explained from stored structure, and an available one is not."""

from __future__ import annotations

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.reporting.explanations import explained_metric_part, metric_case
from investment_analysis_engine.strategies.fcf_growth.explanations import (
    EXPLANATIONS,
    FCF_CAGR,
    FCF_YIELD,
)


def _unavailable(code: ReasonCode) -> MetricResult:
    return MetricResult.failure(MetricStatus.UNAVAILABLE, code, "The figure cannot be calculated.")


def test_an_available_figure_has_no_explanation() -> None:
    metric = MetricResult.ok(12.5)
    assert metric_case(metric, FCF_CAGR, "Acme Corp") is None
    assert explained_metric_part(metric, FCF_CAGR, "Acme Corp", EXPLANATIONS).explanation is None


def test_an_unavailable_figure_gets_four_parts_that_name_the_figure_and_the_company() -> None:
    part = explained_metric_part(_unavailable(ReasonCode.SIGN_CHANGE), FCF_CAGR, "Acme Corp", EXPLANATIONS)
    assert part.reason_code is ReasonCode.SIGN_CHANGE
    assert part.explanation is not None
    assert part.explanation.found == (
        "Free cash flow for Acme Corp is zero or negative where the method needs a positive value."
    )
    assert part.explanation.needs is not None
    assert part.explanation.needs.startswith("The growth rate of free cash flow")
    assert part.explanation.term == "unavailable-by-design"


def test_the_case_of_a_figure_is_built_from_its_key_and_reason_code_only() -> None:
    case = metric_case(_unavailable(ReasonCode.STALE_ANCHOR), FCF_YIELD, "Acme Corp")
    assert case is not None
    assert (case.status, case.reason_code, case.input) == (
        CalculationStatus.INPUT_UNAVAILABLE,
        ReasonCode.STALE_ANCHOR,
        FCF_YIELD,
    )
