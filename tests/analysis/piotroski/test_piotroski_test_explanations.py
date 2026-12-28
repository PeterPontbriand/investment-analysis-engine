"""An unavailable test of a scored run is explained from stored structure, and a decided test is not."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.reporting.explanations import DEFAULT_TEXTS, ExplanationCase, explain
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.piotroski.explanations import (
    EXPLANATIONS,
    case_of_test,
    explanation_of_test,
    input_of_test,
)
from investment_analysis_engine.strategies.piotroski.presenter import render_piotroski
from investment_analysis_engine.strategies.piotroski.vocabulary import CheckOutcome
from tests.analysis.piotroski._statements_rig import run

MNST_AS_OF = datetime(2026, 3, 31, tzinfo=UTC)
AAPL_AS_OF = datetime(2025, 1, 15, tzinfo=UTC)


def test_a_decided_test_has_no_explanation() -> None:
    result = run("aapl", as_of=AAPL_AS_OF)
    assert result.f_score is not None
    for test in result.f_score.tests:
        assert case_of_test(result, test) is None
        assert explanation_of_test(result, test) is None


def test_an_unavailable_test_is_explained_in_four_parts_that_name_the_test_and_the_company() -> None:
    result = run("mnst", as_of=MNST_AS_OF)
    assert result.f_score is not None
    unavailable = [test for test in result.f_score.tests if test.outcome is CheckOutcome.UNAVAILABLE]
    assert [test.number for test in unavailable] == [1, 3, 4]
    for test in unavailable:
        part = explanation_of_test(result, test)
        assert part is not None
        assert part.term == "unavailable-by-design"
        assert part.needs is not None
        assert part.needs.startswith(f"Test {test.number},")
        assert part.found is not None
        assert "{" not in part.found
        assert part.why_no_number not in (None, DEFAULT_TEXTS.why_no_number)
        assert part.you_can is not None


def test_the_case_of_a_test_is_built_from_its_number_and_reason_code_only() -> None:
    result = run("mnst", as_of=MNST_AS_OF)
    assert result.f_score is not None
    case = case_of_test(result, result.f_score.tests[0])
    assert case is not None
    assert (case.status, case.reason_code, case.input) == (
        CalculationStatus.INPUT_UNAVAILABLE,
        result.f_score.tests[0].reason_code,
        input_of_test(1),
    )


def test_every_test_and_every_code_a_test_carries_has_a_catalogue_input_and_texts() -> None:
    codes = {declared.reason_code for declared in EXPLANATIONS.declared if declared.input == input_of_test(1)}
    assert ReasonCode.MISSING_FACT in codes
    for number in range(1, 10):
        assert input_of_test(number) in EXPLANATIONS.inputs
        for code in codes:
            declared = [d for d in EXPLANATIONS.declared if d.input == input_of_test(number) and d.reason_code is code]
            assert len(declared) == 1
            case = ExplanationCase(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason_code=code,
                input=input_of_test(number),
                part=None,
                provider_kind=None,
                source_id=None,
                company="Acme Corp",
            )
            explanation = explain(case, EXPLANATIONS)
            assert explanation.found is not None
            assert "{" not in explanation.found


def test_the_concise_text_explains_each_unavailable_test_once_after_the_note() -> None:
    lines = render_piotroski(run("mnst", as_of=MNST_AS_OF), PresentationMode.CONCISE).split("\n")
    start = lines.index("Why some tests have no result")
    block = lines[start:]
    assert [line for line in block if line.startswith(("Test ", "Tests "))] == ["Test 1", "Test 3", "Test 4"]
    assert sum(line.strip().startswith("What was found: ") for line in block) == 3
    assert lines.index("Why some tests have no result") < lines.index(next(x for x in lines if x.startswith("Source:")))


def test_a_complete_score_prints_no_explanation_block() -> None:
    assert "Why some tests have no result" not in render_piotroski(run("aapl", as_of=AAPL_AS_OF))


def test_the_document_carries_the_explanation_of_each_unavailable_test_and_null_for_the_others() -> None:
    document = json.loads(render_piotroski(run("mnst", as_of=MNST_AS_OF), PresentationMode.JSON))
    by_number = {test["number"]: test for test in document["tests"]}
    for number, test in by_number.items():
        if number in (1, 3, 4):
            assert test["explanation"]["term"] == "unavailable-by-design"
        else:
            assert test["explanation"] is None
    assert document["schema_version"] == 9
