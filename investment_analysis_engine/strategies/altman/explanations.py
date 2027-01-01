"""What Altman Z-Score says when a run has no result: its inputs, its cases and the case a stored run is."""

from __future__ import annotations

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.analysis.shared.market_cap import ANCHOR_FILING_FORMS
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.data.financial.facts import FINANCIAL_FIELD_LABELS, FinancialField
from investment_analysis_engine.reporting.explanations import (
    CaseTexts,
    DeclaredCase,
    ExplanationCase,
    InputTexts,
    StrategyExplanations,
    company_name,
)
from investment_analysis_engine.reporting.provider_messages import input_label
from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.calculation import AltmanScore
from investment_analysis_engine.strategies.altman.vocabulary import AltmanModel

ANCHOR_FILING: Final = "anchor_filing"
INDUSTRY_CLASS: Final = "industry_class"
SCORE: Final = "score"

_ANCHOR_FAILURE_INPUT: Final = "anchor_year_end"
_MARKET_INPUTS: Final = ("common_shares_outstanding", "price", "listing_check")
_MARKET_CAP: Final = "market_capitalization"
_FOREIGN_FORM: Final = "foreign_form"
_READ_INPUTS: Final = (
    *(
        field.value
        for field in (
            FinancialField.TOTAL_ASSETS,
            FinancialField.TOTAL_LIABILITIES,
            FinancialField.CURRENT_ASSETS,
            FinancialField.CURRENT_LIABILITIES,
            FinancialField.RETAINED_EARNINGS,
            FinancialField.TOTAL_EQUITY,
            FinancialField.OPERATING_INCOME,
            FinancialField.SALES,
            FinancialField.PREFERRED_EQUITY,
        )
    ),
    *_MARKET_INPUTS,
)
"""The inputs the analyzer reads, by the name an input failure stores."""

_FIGURES_OF_VARIABLE: Final = MappingProxyType(
    {
        "x1": ("current_assets", "current_liabilities", "total_assets"),
        "x2": ("retained_earnings", "total_assets"),
        "x3": ("operating_income", "total_assets"),
        "x4": ("total_liabilities",),
        "x5": ("sales", "total_assets"),
    }
)
"""The figures each variable reads; ``x4`` also reads the market capitalization (classic Z) or total equity (Z'')."""
_EBIT_OPERANDS: Final = "ebit"

_FIGURES: Final = (
    "total_assets",
    "total_liabilities",
    "current_assets",
    "current_liabilities",
    "retained_earnings",
    "total_equity",
    "operating_income",
    "sales",
    _MARKET_CAP,
)
"""The figures of the two models, one of which a score without a result can be traced to."""

_NOT_MISSING_CODES: Final = (
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.NONPOSITIVE_DENOMINATOR,
    ReasonCode.INVALID_REQUEST,
)
"""The reasons of a variable whose figures were all found."""

_NO_FIGURE: Final = CaseTexts(found=None, why_no_number=None, you_can="Nothing for this run.")
_CASES: Final = MappingProxyType(
    {
        (SCORE, None, ReasonCode.MISSING_FACT): CaseTexts(
            found="{source} did not give every figure the score needs for {company}.",
            why_no_number=None,
            you_can="Nothing for this run.",
        ),
        **{(name, None, ReasonCode.MISSING_FACT): _NO_FIGURE for name in _FIGURES},
        (_MARKET_CAP, _FOREIGN_FORM, ReasonCode.INCOMPATIBLE_SCOPE): CaseTexts(
            found=(
                "{company} files its annual report as a foreign company (form 20-F or 40-F), so this application "
                "calculates no market capitalization for it."
            ),
            why_no_number=(
                "Its US listing can stand for a different number of shares than the report counts, and the data "
                "does not show the ratio."
            ),
            you_can="Nothing for this run.",
        ),
    }
)

_SCORE_CODES: Final = (
    ReasonCode.MISSING_FACT,
    ReasonCode.AMBIGUOUS_FACT,
    ReasonCode.UNSUPPORTED_MAPPING,
    ReasonCode.NOT_AVAILABLE_AS_OF,
    ReasonCode.INCOMPATIBLE_PERIOD,
    ReasonCode.INCOMPATIBLE_UNITS,
    ReasonCode.INCOMPATIBLE_SCOPE,
    ReasonCode.INCOMPATIBLE_CURRENCY,
    ReasonCode.NONPOSITIVE_DENOMINATOR,
    ReasonCode.MARKET_CAP_UNAVAILABLE,
    ReasonCode.STALE_ANCHOR,
    ReasonCode.INVALID_REQUEST,
)
"""The reasons a variable, and so the score, can be unavailable: those of the operands and the market capitalization."""


def _label(name: str) -> str:
    """Return the investor label of an input: its financial-field label, or the shared label of the name."""
    try:
        return FINANCIAL_FIELD_LABELS[FinancialField(name)]
    except (KeyError, ValueError):
        return input_label(name)


def _read_input(name: str) -> InputTexts:
    return InputTexts(
        label=_label(name),
        needs="The Altman Z-Score reads {input} from the company's latest annual report.",
        you_can=None,
        source_id="sec_edgar",
    )


EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType(
        {
            ANCHOR_FILING: InputTexts(
                label="latest annual report",
                needs=(
                    "The Altman Z-Score is calculated from the company's latest annual report filed by the analysis "
                    "date, so it first needs that report."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            INDUSTRY_CLASS: InputTexts(
                label="industry class",
                needs=(
                    "The Altman Z-Score uses one model for manufacturers and another for other non-financial "
                    "companies, and it does not apply to financial companies, so it needs the industry class that the "
                    "annual report states."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            SCORE: InputTexts(
                label="score",
                needs=(
                    "The Altman Z-Score adds up weighted ratios of the company's balance sheet and income, so it needs "
                    "every figure of the model to be available."
                ),
                you_can=None,
                source_id="sec_edgar",
            ),
            _MARKET_CAP: _read_input(_MARKET_CAP),
            **{name: _read_input(name) for name in _READ_INPUTS},
        }
    ),
    general_needs=(
        "The Altman Z-Score combines ratios from a company's latest annual report into one score that places the "
        "company in a safe, grey or distress zone."
    ),
    cases=_CASES,
    declared=frozenset(
        {
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE, None),
            DeclaredCase(CalculationStatus.NOT_APPLICABLE, ReasonCode.INDUSTRY_CLASS_NOT_APPLICABLE, None),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INDUSTRY_CLASS_UNKNOWN, INDUSTRY_CLASS),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.MISSING_FACT, ANCHOR_FILING),
            DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.NOT_AVAILABLE_AS_OF, ANCHOR_FILING),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, name)
                for code in _SCORE_CODES
                for name in (SCORE, *_FIGURES)
            ),
            *(
                DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.PROVIDER_NO_DATA, name)
                for name in (ANCHOR_FILING, INDUSTRY_CLASS, *_READ_INPUTS)
            ),
            *(
                DeclaredCase(CalculationStatus.PROVIDER_ERROR, ReasonCode.PROVIDER_ERROR, name)
                for name in (ANCHOR_FILING, INDUSTRY_CLASS, *_READ_INPUTS)
            ),
        }
    ),
)


def explanation_case(result: AltmanResult) -> ExplanationCase | None:
    """Return the case of a run that has no result, or ``None`` for ``ok`` and ``invalid_input``.

    It reads stored structure only: the status, the reason code, the stored input failure and whether an anchor
    filing was found.
    """
    status = result.execution_status
    if status in (CalculationStatus.OK, CalculationStatus.INVALID_INPUT):
        return None
    failure = result.provider_failure
    return ExplanationCase(
        status=status,
        reason_code=result.reason_code,
        input=_input_of(result),
        part=_part_of(result),
        provider_kind=failure.kind if failure is not None else None,
        source_id=failure.provider_id if failure is not None else None,
        company=company_name(result.instrument_profile, result.ticker),
    )


def _input_of(result: AltmanResult) -> str | None:
    """Return the catalogue key of the input to blame, or ``None`` when no input is."""
    if result.execution_status is CalculationStatus.NOT_APPLICABLE:
        return None
    if result.input_failure is not None:
        name = result.input_failure.input_name
        return ANCHOR_FILING if name == _ANCHOR_FAILURE_INPUT else name
    if result.reason_code is ReasonCode.INDUSTRY_CLASS_UNKNOWN:
        return INDUSTRY_CLASS
    if result.altman is not None:
        return _missing_figure(result, result.altman) or SCORE
    return ANCHOR_FILING


def _missing_figure(result: AltmanResult, score: AltmanScore) -> str | None:
    """Return the one figure the first unavailable variable lacks, or ``None`` when the run does not show one.

    A figure is found when any variable holds an operand of it. A run saved before an unavailable variable kept the
    operands it did find can leave two figures open; it then names neither.
    """
    if score.score.reason_code in _NOT_MISSING_CODES:
        return None
    gone = next((item for item in score.variables if item.ratio.status is not MetricStatus.OK), None)
    if gone is None:
        return None
    found = {operand.name.split(":")[0] for item in score.variables for operand in item.operands}
    if _EBIT_OPERANDS in found:
        found.add("operating_income")
    found.discard(_MARKET_CAP)  # its share count is an operand whether or not the value could be calculated
    market = result.market_capitalization
    if market is not None and market.result.status is MetricStatus.OK:
        found.add(_MARKET_CAP)
    needed = _FIGURES_OF_VARIABLE[gone.name]
    if gone.name == "x4":
        needed = (*needed, _MARKET_CAP if score.model is AltmanModel.Z else "total_equity")
    missing = [name for name in needed if name not in found]
    return missing[0] if len(missing) == 1 else None


def _part_of(result: AltmanResult) -> str | None:
    """Return ``foreign_form`` when the market capitalization is refused for the form of the annual report."""
    if (
        result.anchor is None
        or result.reason_code is not ReasonCode.INCOMPATIBLE_SCOPE
        or result.anchor.form.strip().upper() in ANCHOR_FILING_FORMS
        or _input_of(result) != _MARKET_CAP
    ):
        return None
    return _FOREIGN_FORM
