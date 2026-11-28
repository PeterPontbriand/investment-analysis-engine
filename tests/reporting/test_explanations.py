"""The shared explanation lookup, its code-level texts and its wording rule."""

from __future__ import annotations

import re

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.reporting.explanations import (
    DEFAULT_TEXTS,
    NO_CODE_TEXTS,
    PROVIDER_KIND_TEXTS,
    REASON_CODE_TEXTS,
    UNCLASSIFIED_PROVIDER_TEXTS,
    CaseTexts,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    explain,
)

_FORBIDDEN = re.compile(r"\b(provider|engine|resolved|field)\b", re.IGNORECASE)
_SEC_ONLY = "SEC EDGAR lists companies under their US ticker symbols only"

_CATALOGUE = StrategyExplanations(
    inputs={
        "eps": InputTexts(
            label="earnings per share",
            needs="The method needs earnings per share.",
            you_can="Enter earnings per share as an override.",
            source_id="sec_edgar",
        ),
        "yield": InputTexts(label="bond yield", needs="It needs the yield.", you_can=None, source_id=None),
    },
    general_needs="The method values a company.",
    cases={
        ("eps", None, ReasonCode.MISSING_FACT): CaseTexts(found=None, why_no_number="Input-level why.", you_can=None),
        ("eps", "part", ReasonCode.MISSING_FACT): CaseTexts(
            found="Part-level found.", why_no_number=None, you_can=None
        ),
        (None, None, ReasonCode.NONPOSITIVE_INPUT): CaseTexts(
            found=None, why_no_number="General why.", you_can="Do X."
        ),
    },
    declared=frozenset(),
)


def _case(  # noqa: PLR0913
    status: CalculationStatus = CalculationStatus.INPUT_UNAVAILABLE,
    code: ReasonCode | None = ReasonCode.MISSING_FACT,
    *,
    input_: str | None = "eps",
    part: str | None = None,
    kind: ProviderFailureKind | None = None,
    source: str | None = None,
    company: str = "Acme Corp",
) -> ExplanationCase:
    return ExplanationCase(
        status=status,
        reason_code=code,
        input=input_,
        part=part,
        provider_kind=kind,
        source_id=source,
        company=company,
    )


def _all_texts() -> list[str]:
    texts: list[str] = []
    for entry in (*REASON_CODE_TEXTS.values(), *PROVIDER_KIND_TEXTS.values(), NO_CODE_TEXTS, DEFAULT_TEXTS):
        texts.extend(t for t in (entry.found, entry.why_no_number, entry.you_can) if t is not None)
    return texts


def test_every_reason_code_and_failure_kind_has_texts() -> None:
    assert set(REASON_CODE_TEXTS) == set(ReasonCode)
    assert set(PROVIDER_KIND_TEXTS) == set(ProviderFailureKind)


def test_no_shared_text_uses_the_internal_words() -> None:
    texts = [*_all_texts(), *(t for t in (UNCLASSIFIED_PROVIDER_TEXTS.found,) if t)]
    assert [text for text in texts if _FORBIDDEN.search(text)] == []


def test_the_catalogue_texts_here_use_no_internal_words() -> None:
    for item in _CATALOGUE.inputs.values():
        assert not _FORBIDDEN.search(item.needs)


def test_placeholders_are_filled_and_the_first_letter_is_a_capital() -> None:
    result = explain(_case(source="yfinance"), _CATALOGUE)

    assert result.needs == "The method needs earnings per share."
    assert result.found == "Yahoo Finance gave no earnings per share for Acme Corp that this analysis can use."


def test_the_input_source_is_used_when_the_case_names_none() -> None:
    assert (explain(_case(), _CATALOGUE).found or "").startswith("SEC EDGAR gave no earnings per share")


def test_no_source_reads_as_the_data_source() -> None:
    result = explain(_case(input_="yield", code=ReasonCode.MISSING_FACT), _CATALOGUE)

    assert result.found == "The data source gave no bond yield for Acme Corp that this analysis can use."


def test_a_text_that_starts_with_a_placeholder_is_capitalized() -> None:
    result = explain(_case(code=ReasonCode.SIGN_CHANGE), _CATALOGUE)

    assert (
        result.found == "Earnings per share for Acme Corp is zero or negative where the method needs a positive value."
    )


def test_no_input_reads_as_the_data_it_needs_and_uses_the_general_needs() -> None:
    result = explain(_case(code=ReasonCode.MISSING_FACT, input_=None), _CATALOGUE)

    assert result.needs == "The method values a company."
    assert "the data it needs" in (result.found or "")


def test_lookup_order_is_input_and_part_then_input_then_none() -> None:
    part = explain(_case(part="part"), _CATALOGUE)
    plain = explain(_case(), _CATALOGUE)
    general = explain(_case(code=ReasonCode.NONPOSITIVE_INPUT, input_="yield"), _CATALOGUE)

    assert part.found == "Part-level found."
    assert (part.why_no_number or "").startswith("A missing value is never replaced")
    assert plain.why_no_number == "Input-level why."
    assert general.why_no_number == "General why."
    assert general.you_can == "Do X."


def test_a_case_text_replaces_only_its_non_null_fields() -> None:
    plain = explain(_case(), _CATALOGUE)

    assert (plain.found or "").startswith("SEC EDGAR gave no earnings per share")
    assert plain.why_no_number == "Input-level why."


def test_the_inputs_you_can_is_used_for_four_codes_only() -> None:
    for code in (
        ReasonCode.MISSING_FACT,
        ReasonCode.PROVIDER_NO_DATA,
        ReasonCode.AMBIGUOUS_FACT,
        ReasonCode.UNSUPPORTED_MAPPING,
    ):
        assert (explain(_case(code=code), _CATALOGUE).you_can or "").startswith("Enter earnings per share")
    other = explain(_case(code=ReasonCode.NOT_AVAILABLE_AS_OF), _CATALOGUE)
    assert (other.you_can or "").startswith("Choose a later analysis date")


def test_no_data_from_sec_edgar_names_us_ticker_symbols() -> None:
    result = explain(_case(code=ReasonCode.PROVIDER_NO_DATA), _CATALOGUE)

    assert _SEC_ONLY in (result.you_can or "")
    assert (result.you_can or "").startswith("Enter earnings per share")


def test_no_data_from_another_source_does_not_name_them() -> None:
    result = explain(_case(code=ReasonCode.PROVIDER_NO_DATA, source="yfinance"), _CATALOGUE)

    assert _SEC_ONLY not in (result.you_can or "")


@pytest.mark.parametrize("kind", list(ProviderFailureKind))
def test_a_provider_error_uses_the_kind_texts(kind: ProviderFailureKind) -> None:
    result = explain(
        _case(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, kind=kind, source="sec_edgar"), _CATALOGUE
    )

    assert "SEC EDGAR" in (result.found or "")


def test_an_unclassified_provider_error_names_the_input() -> None:
    result = explain(_case(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR), _CATALOGUE)

    assert result.found == "SEC EDGAR failed while earnings per share was being read."


def test_an_unavailable_input_with_no_code_is_the_data_quality_case() -> None:
    result = explain(_case(code=None, source="yfinance"), _CATALOGUE)

    assert (result.found or "").startswith("The data from Yahoo Finance for Acme Corp failed")


def test_a_case_with_no_entry_takes_the_default_texts() -> None:
    result = explain(_case(CalculationStatus.NOT_APPLICABLE, None, input_=None), _CATALOGUE)

    assert result.found == "The analysis could not use the data it was given."
    assert result.why_no_number == "No result is given rather than one built on a guess."
    assert result.you_can is None


def test_a_company_name_that_ends_in_a_period_does_not_double_it() -> None:
    result = explain(_case(code=ReasonCode.PROVIDER_NO_DATA, company="Nutrien Ltd."), _CATALOGUE)

    assert result.found == "SEC EDGAR gave no earnings per share for Nutrien Ltd. under this ticker."
    plain = explain(_case(code=ReasonCode.PROVIDER_NO_DATA, company="Acme Corp"), _CATALOGUE)
    assert plain.found == "SEC EDGAR gave no earnings per share for Acme Corp under this ticker."
    stale = explain(_case(code=ReasonCode.STALE_ANCHOR, company="Nutrien Ltd."), _CATALOGUE)
    assert (stale.found or "").startswith("Nutrien Ltd.'s latest annual report")
