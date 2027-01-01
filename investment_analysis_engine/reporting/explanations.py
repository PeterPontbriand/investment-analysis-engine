"""The explanation of a run that has no result.

An explanation says what the analysis needs, what was found, why giving no result is the right outcome, and what the
investor can do. It is built from stored structure only (the status, the reason code, the failed input, the kind of
provider failure and the source), never from a reason or message string.

This module holds the explanation types, the reason-code-level texts that every strategy falls back on, and the lookup.
Each strategy owns a :class:`StrategyExplanations` catalogue of its own inputs and cases and the derivation of the
:class:`ExplanationCase` from its stored analysis.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.reporting.documents.shared_parts import (
    ExplainedMetricResultPart,
    ExplanationPart,
)
from investment_analysis_engine.reporting.provider_messages import YAHOO_CHANGED_ADVICE, YAHOO_CHANGED_FOUND

_NO_INPUT_PHRASE: Final = "the data it needs"
_NO_SOURCE_PHRASE: Final = "the data source"
_YAHOO_ID: Final = "yfinance"
_EARLIER_RESULT_STAYS: Final = "Any earlier saved result stays in the history, with its own date."
_SEC_EDGAR_ID: Final = "sec_edgar"
_SEC_EDGAR_US_ONLY: Final = (
    "SEC EDGAR lists companies under their US ticker symbols only, so a company listed outside the United States "
    "is found there only by its US ticker."
)
_CODES_TAKING_THE_INPUTS_YOU_CAN: Final = frozenset(
    {
        ReasonCode.MISSING_FACT,
        ReasonCode.PROVIDER_NO_DATA,
        ReasonCode.AMBIGUOUS_FACT,
        ReasonCode.UNSUPPORTED_MAPPING,
    }
)


@dataclass(frozen=True)
class ExplanationCase:
    """One no-result outcome, as stored structure.

    Attributes:
        status: The run's status.
        reason_code: The run's reason code, or ``None`` when it has none.
        input: A key of the strategy's catalogue, or ``None`` when no input is to blame.
        part: A component of the input, for book value per share: ``stockholders_equity``,
            ``common_shares_outstanding``, ``preferred_shares_outstanding``, ``preferred_equity`` or
            ``intangible_assets``.
        provider_kind: The kind of the stored data-source failure, when there is one.
        source_id: A data-source identifier; the input's own source is used when the case names none.
        company: The company's name from the stored profile, else the ticker.
    """

    status: CalculationStatus
    reason_code: ReasonCode | None
    input: str | None
    part: str | None
    provider_kind: ProviderFailureKind | None
    source_id: str | None
    company: str


@dataclass(frozen=True)
class InputTexts:
    """What a strategy says about one of its inputs.

    Attributes:
        label: The input in investor words, lower case so it reads inside a line of text.
        needs: What the analysis needs of this input.
        you_can: What the investor can do about it, or ``None``.
        source_id: The data source that supplies the input, or ``None`` when no data source does.
    """

    label: str
    needs: str
    you_can: str | None
    source_id: str | None


@dataclass(frozen=True)
class CaseTexts:
    """Texts for one case that replace the code-level ones; each non-null field replaces its text."""

    found: str | None
    why_no_number: str | None
    you_can: str | None


@dataclass(frozen=True)
class DeclaredCase:
    """A (status, reason code, input) combination a strategy can produce."""

    status: CalculationStatus
    reason_code: ReasonCode | None
    input: str | None


@dataclass(frozen=True)
class StrategyExplanations:
    """One strategy's catalogue.

    Attributes:
        inputs: The strategy's inputs by key.
        general_needs: What the analysis needs, used when the case has no input.
        cases: Texts that replace the code-level ones, keyed by (input, part, reason code).
        declared: Every case the strategy can produce, which a conformance test checks.
    """

    inputs: Mapping[str, InputTexts]
    general_needs: str
    cases: Mapping[tuple[str | None, str | None, ReasonCode | None], CaseTexts]
    declared: frozenset[DeclaredCase]


@dataclass(frozen=True)
class Explanation:
    """The four parts of an explanation; a part is ``None`` when there is nothing to say."""

    needs: str | None
    found: str | None
    why_no_number: str | None
    you_can: str | None


@dataclass(frozen=True)
class _CodeTexts:
    found: str | None
    why_no_number: str | None
    you_can: str | None


_GUESS: Final = (
    "A missing value is never replaced by zero or an estimate: a guessed figure would give a result that looks "
    "precise but is not."
)
_UNKNOWN_WITHOUT: Final = (
    "Without {input} the analysis cannot be calculated, and no older or estimated value is used in its place."
)
_OWN_FIGURES: Final = "Nothing to do: this describes the company's own figures, not missing data."
_NOTHING: Final = "Nothing for this run."
_HISTORY_WHY: Final = "A shorter history would measure something other than what the method is defined on."
_HIGHLIGHT_ZERO: Final = "{input} for {company} is zero or negative where the method needs a positive value."
_NO_GROWTH_WHY: Final = "A growth rate or ratio built on a zero or negative value has no meaning."
_NO_GROWTH_FIGURES: Final = "{company}'s figures did not grow over the period."
_AS_OF_WHY: Final = (
    "Information published after the analysis date is never used, because the result would then see the future."
)
_SOURCE_NO_INPUT: Final = "{source} gave no {input} for {company} that this analysis can use."


def _texts(found: str | None, why: str | None, you_can: str | None) -> _CodeTexts:
    return _CodeTexts(found=found, why_no_number=why, you_can=you_can)


_NO_SUBSTITUTE_WHY: Final = _UNKNOWN_WITHOUT
_UNCLASSIFIED: Final = _texts(
    "{source} failed while {input} was being read.", _NO_SUBSTITUTE_WHY, "Run the analysis again later."
)
_NO_DATA: Final = _texts(
    "{source} gave no {input} for {company} under this ticker.",
    _GUESS,
    "Check the ticker.",
)


def _incompatible(found: str, what: str) -> _CodeTexts:
    return _texts(found, f"Combining them would need {what} this analysis never makes.", _NOTHING)


_GROWTH_NOTHING: Final = _texts(
    _NO_GROWTH_FIGURES,
    "The method's growth test is not met.",
    "Nothing to do: this describes the company's own figures.",
)
_NONPOSITIVE: Final = _texts(_HIGHLIGHT_ZERO, _NO_GROWTH_WHY, _OWN_FIGURES)
_FORWARD: Final = _texts(
    "No source of analyst consensus estimates is connected.",
    "Forward growth is never assumed without evidence.",
    "Nothing for now.",
)

REASON_CODE_TEXTS: Final[Mapping[ReasonCode, _CodeTexts]] = MappingProxyType(
    {
        ReasonCode.MISSING_FACT: _texts(_SOURCE_NO_INPUT, _GUESS, "Check that the ticker names the company you mean."),
        ReasonCode.PROVIDER_NO_DATA: _NO_DATA,
        ReasonCode.NOT_AVAILABLE_AS_OF: _texts(
            "{source} gave no {input} for {company} that was public at the analysis date.",
            _AS_OF_WHY,
            "Choose a later analysis date, or leave the date empty to analyze as of today.",
        ),
        ReasonCode.INSUFFICIENT_HISTORY: _texts(
            "The {input} that {source} gave for {company} covers less time than the method needs.",
            _HISTORY_WHY,
            "Choose a later analysis date, or a setting that needs less history where the strategy has one.",
        ),
        ReasonCode.NON_CONTIGUOUS_HISTORY: _texts(
            "The years of {input} for {company} have a gap.",
            "A growth rate across a gap would compare years that are not consecutive.",
            "Nothing for this run; a result becomes possible once the missing year is available.",
        ),
        ReasonCode.INCOMPATIBLE_PERIOD: _incompatible(
            "The values of {input} for {company} cover different periods.", "an adjustment"
        ),
        ReasonCode.INCOMPATIBLE_UNITS: _incompatible(
            "The values of {input} for {company} are in different units.", "a conversion"
        ),
        ReasonCode.INCOMPATIBLE_CURRENCY: _texts(
            "The values of {input} for {company} are in different currencies.",
            "Combining them would need a currency conversion this analysis does not make.",
            _NOTHING,
        ),
        ReasonCode.INCOMPATIBLE_SCOPE: _texts(
            "The values of {input} for {company} come from different accounting scopes or reporting standards.",
            "Mixing them would compare figures that are not defined the same way.",
            _NOTHING,
        ),
        ReasonCode.AMBIGUOUS_FACT: _texts(
            "{source} gave conflicting values of {input} for {company}, or one that could not be identified reliably.",
            "Picking one of them would be a guess, so none is used.",
            "Check that the ticker names the company you mean.",
        ),
        ReasonCode.STALE_ANCHOR: _texts(
            "{company}'s latest annual report was overdue at the analysis date.",
            "The figures in the older report may no longer describe the company.",
            "Choose an earlier analysis date, or wait for the next annual report.",
        ),
        ReasonCode.EARLIER_BASIS: _texts(
            "Some years of {input} for {company} are on an earlier basis, such as before a stock split, and too few "
            "years remain on the latest basis.",
            "Converting between the two bases would need arithmetic on reported figures that this analysis never does.",
            "Nothing for this run; each new annual report adds a year on the latest basis.",
        ),
        ReasonCode.NONPOSITIVE_BEGINNING: _NONPOSITIVE,
        ReasonCode.NONPOSITIVE_ENDING: _NONPOSITIVE,
        ReasonCode.SIGN_CHANGE: _NONPOSITIVE,
        ReasonCode.NONPOSITIVE_DENOMINATOR: _NONPOSITIVE,
        ReasonCode.FCF_NOT_GROWING: _GROWTH_NOTHING,
        ReasonCode.EPS_NOT_GROWING: _GROWTH_NOTHING,
        ReasonCode.FCF_AND_EPS_NOT_GROWING: _GROWTH_NOTHING,
        ReasonCode.FORWARD_GROWTH_NOT_CONFIRMED: _FORWARD,
        ReasonCode.CONSENSUS_UNAVAILABLE: _FORWARD,
        ReasonCode.MARKET_CAP_UNAVAILABLE: _texts(
            "Market capitalization for {company} could not be determined at the analysis date.",
            "A yield or ratio on an unknown market value would be a guess.",
            "Run the analysis again later.",
        ),
        ReasonCode.QUOTE_TIMING_UNUSABLE: _texts(
            "The price from {source} could not be tied to the analysis date.",
            "A price from another time would compare the value with the wrong price.",
            "Run the analysis again, or enter the price as an override where the strategy accepts one.",
        ),
        ReasonCode.INVALID_REQUEST: _texts(
            "A value given to the analysis was not valid.",
            "An invalid value cannot be calculated with.",
            "Correct the value and run the analysis again.",
        ),
        ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE: _texts(
            "{company} is a fund or another security that is not an operating company.",
            "The method reads one company's financial statements, which a fund does not have.",
            "Use a strategy that reads prices only.",
        ),
        ReasonCode.INDUSTRY_CLASS_NOT_APPLICABLE: _texts(
            "{company} is in an industry the method excludes.",
            "The method's tests do not mean the same thing in that industry.",
            "Use another strategy for this company.",
        ),
        ReasonCode.INDUSTRY_CLASS_UNKNOWN: _texts(
            "{company}'s industry could not be determined.",
            "The method needs to know whether its tests apply to the industry.",
            "Run the analysis again later.",
        ),
        ReasonCode.UNSUPPORTED_MAPPING: _texts(
            "{company} prepares its filings under a standard, such as IFRS, from which this application does not yet "
            "read {input}.",
            "The figure is in the filing, but reading it without a reviewed mapping could pick the wrong line and "
            "give a wrong value.",
            "Enter the value yourself where the analysis accepts it as an override.",
        ),
        ReasonCode.DEBT_NOT_VISIBLE: _texts(
            "{company}'s filings mention debt but give no usable debt figure.",
            "Treating the debt as zero could overstate the result.",
            _NOTHING,
        ),
        ReasonCode.INSUFFICIENT_TESTS: _texts(
            "Too few of the tests could be decided for {company}.",
            "A score from too few tests would not be comparable with a full score.",
            "Nothing for this run; see which tests were unavailable and why.",
        ),
        ReasonCode.NONPOSITIVE_INPUT: _texts(
            "{input} for {company} is zero or negative.",
            "The method needs a positive value here.",
            _OWN_FIGURES,
        ),
        ReasonCode.OVERRIDE_ONLY: _texts(
            "Every input was entered as an override; none came from a data source.",
            "Without any data from a data source, nothing confirms which company the ticker names.",
            "Leave at least one input to come from the data source.",
        ),
        ReasonCode.PROVIDER_ERROR: _UNCLASSIFIED,
    }
)
"""The reason-code-level texts, one entry for every :class:`ReasonCode`."""

PROVIDER_KIND_TEXTS: Final[Mapping[ProviderFailureKind, _CodeTexts]] = MappingProxyType(
    {
        ProviderFailureKind.UNREACHABLE: _texts(
            "{source} could not be reached when the analysis ran.",
            _NO_SUBSTITUTE_WHY,
            "Run the analysis again later. If it keeps happening, check your internet connection.",
        ),
        ProviderFailureKind.RATE_LIMITED: _texts(
            "{source} was limiting how many requests it accepts.",
            _NO_SUBSTITUTE_WHY,
            "Wait a few minutes and run the analysis again.",
        ),
        ProviderFailureKind.UNEXPECTED_RESPONSE: _texts(
            "{source} answered in a form this application does not read, so its answer was not used.",
            "Using an answer that cannot be read reliably could give a wrong result.",
            "Run the analysis again later. If it keeps happening, the data source may have changed its format.",
        ),
        ProviderFailureKind.NO_DATA: _NO_DATA,
    }
)
"""The texts of a run whose data source failed, one entry for every :class:`ProviderFailureKind`."""

UNCLASSIFIED_PROVIDER_TEXTS: Final = _UNCLASSIFIED
"""The texts of a data-source failure that has no kind."""

NO_CODE_TEXTS: Final = _texts(
    "The data from {source} for {company} failed this application's data-quality checks.",
    "Data that fails those checks, such as missing days or impossible values, would give a misleading result.",
    "Run the analysis again later.",
)
"""The texts of an unavailable input that has no reason code."""

DEFAULT_TEXTS: Final = _texts(
    "The analysis could not use the data it was given.",
    "No result is given rather than one built on a guess.",
    None,
)
"""The texts of a run that matches no other entry."""


def _capitalized(text: str) -> str:
    """Return ``text`` with its first letter in capitals."""
    return text[:1].upper() + text[1:]


def _code_texts(case: ExplanationCase) -> _CodeTexts:
    """Return the code-level texts for ``case``."""
    if case.status is CalculationStatus.PROVIDER_ERROR:
        if case.provider_kind is None:
            return UNCLASSIFIED_PROVIDER_TEXTS
        return PROVIDER_KIND_TEXTS[case.provider_kind]
    if case.reason_code is None:
        if case.status is CalculationStatus.INPUT_UNAVAILABLE:
            return NO_CODE_TEXTS
        return DEFAULT_TEXTS
    return REASON_CODE_TEXTS.get(case.reason_code, DEFAULT_TEXTS)


def _yahoo_texts(kind: ProviderFailureKind | None, texts: _CodeTexts) -> _CodeTexts:
    """Return ``texts`` for a Yahoo Finance failure: what changed, and that earlier results stay (BR8, BR10)."""
    found, you_can = texts.found, texts.you_can
    if kind is ProviderFailureKind.UNEXPECTED_RESPONSE:
        found, you_can = YAHOO_CHANGED_FOUND, YAHOO_CHANGED_ADVICE
    why = f"{texts.why_no_number} {_EARLIER_RESULT_STAYS}" if texts.why_no_number else _EARLIER_RESULT_STAYS
    return _texts(found or "", why, you_can)


def _case_texts(case: ExplanationCase, catalogue: StrategyExplanations) -> CaseTexts | None:
    """Return the catalogue's texts for the case: its input and part first, then its input, then no input."""
    for key in (
        (case.input, case.part, case.reason_code),
        (case.input, None, case.reason_code),
        (None, None, case.reason_code),
    ):
        found = catalogue.cases.get(key)
        if found is not None:
            return found
    return None


def explain(case: ExplanationCase, catalogue: StrategyExplanations) -> Explanation:
    """Explain a run that has no result, from its stored structure.

    Args:
        case: The run's outcome as stored structure.
        catalogue: The strategy's catalogue.

    Returns:
        The four parts. A part is ``None`` only where no text exists for it.
    """
    input_texts = catalogue.inputs.get(case.input) if case.input is not None else None
    needs = input_texts.needs if input_texts is not None else catalogue.general_needs
    code = _code_texts(case)
    own = _case_texts(case, catalogue)

    source_id = case.source_id if case.source_id is not None else (input_texts.source_id if input_texts else None)
    if case.status is CalculationStatus.PROVIDER_ERROR and source_id == _YAHOO_ID:
        code = _yahoo_texts(case.provider_kind, code)

    found = own.found if own is not None and own.found is not None else code.found
    why = own.why_no_number if own is not None and own.why_no_number is not None else code.why_no_number
    you_can: str | None
    if own is not None and own.you_can is not None:
        you_can = own.you_can
    elif (
        input_texts is not None
        and input_texts.you_can is not None
        and case.reason_code in _CODES_TAKING_THE_INPUTS_YOU_CAN
    ):
        you_can = input_texts.you_can
    else:
        you_can = code.you_can

    if case.reason_code is ReasonCode.PROVIDER_NO_DATA and source_id == _SEC_EDGAR_ID:
        you_can = _SEC_EDGAR_US_ONLY if you_can is None else f"{you_can} {_SEC_EDGAR_US_ONLY}"

    values = {
        "{company}": case.company,
        "{input}": input_texts.label if input_texts is not None else _NO_INPUT_PHRASE,
        "{source}": provider_display_name(source_id) if source_id is not None else _NO_SOURCE_PHRASE,
    }

    def fill(text: str | None) -> str | None:
        if text is None:
            return None
        if case.company.endswith("."):
            text = text.replace("{company}.", case.company)
        for placeholder, value in values.items():
            text = text.replace(placeholder, value)
        return _capitalized(text)

    return Explanation(needs=fill(needs), found=fill(found), why_no_number=fill(why), you_can=fill(you_can))


def company_name(profile: InstrumentProfile | None, ticker: str) -> str:
    """Return the stored instrument profile's name when present and not blank, else the ticker."""
    identity = profile.identity if profile is not None else None
    name = identity.instrument_name if identity is not None else None
    if name is not None and name.strip():
        return name.strip()
    return ticker


def explanation_part(case: ExplanationCase | None, catalogue: StrategyExplanations) -> ExplanationPart | None:
    """Return the document part that explains ``case``, or ``None`` when the run has a result or is invalid input."""
    if case is None:
        return None
    explanation = explain(case, catalogue)
    return ExplanationPart(
        needs=explanation.needs,
        found=explanation.found,
        why_no_number=explanation.why_no_number,
        you_can=explanation.you_can,
        term="unavailable-by-design",
    )


def metric_case(metric: MetricResult, input_key: str, company: str) -> ExplanationCase | None:
    """Return the case of a metric that has no value inside a run that has a result, or ``None`` when it has one.

    It reads stored structure only: the metric's status and reason code, and the catalogue key of its input.
    """
    if metric.status is MetricStatus.OK:
        return None
    status = (
        CalculationStatus.NOT_APPLICABLE
        if metric.status is MetricStatus.NOT_APPLICABLE
        else CalculationStatus.INPUT_UNAVAILABLE
    )
    return ExplanationCase(
        status=status,
        reason_code=metric.reason_code,
        input=input_key,
        part=None,
        provider_kind=None,
        source_id=None,
        company=company,
    )


def explained_metric_part(
    metric: MetricResult,
    input_key: str,
    company: str,
    catalogue: StrategyExplanations,
    *,
    explain_unavailable: bool = True,
) -> ExplainedMetricResultPart:
    """Return the document part of a metric, with its explanation when it has no value.

    Args:
        metric: The metric.
        input_key: The catalogue key of the metric's input.
        company: The company's name from the stored profile, else the ticker.
        catalogue: The strategy's catalogue.
        explain_unavailable: ``False`` when the run that holds the metric has no result, because the run's own
            explanation then covers it.
    """
    case = metric_case(metric, input_key, company) if explain_unavailable else None
    return ExplainedMetricResultPart(
        status=metric.status,
        value=metric.value,
        reason_code=metric.reason_code,
        reason=metric.reason,
        explanation=explanation_part(case, catalogue),
    )


def explanation_lines(part: ExplanationPart | None) -> list[str]:
    """Return the labeled command-line lines of an explanation, leaving out a null part."""
    if part is None:
        return []
    labeled = (
        ("What the analysis needs", part.needs),
        ("What was found", part.found),
        ("Why there is no result", part.why_no_number),
        ("What you can do", part.you_can),
    )
    return [f"{label}: {text}" for label, text in labeled if text is not None]
