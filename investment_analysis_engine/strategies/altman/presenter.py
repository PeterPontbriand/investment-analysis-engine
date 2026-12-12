"""The Altman Z-Score strategy's presenter.

It renders every presentation mode from the evidence alone. The concise mode is the score with its zone and model, the
filing it rests on, the industry class, the variables and the source; details add each variable's operands with their
year-end and value; diagnostics add where each operand came from and how the inputs were assembled; the JSON mode is
the result as the document model writes it.
"""

from collections.abc import Iterator

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_failure_of
from investment_analysis_engine.core.metric_result import MetricStatus
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, profile_identity_resolution
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.security_identity import SecurityIdentityResolution, security_display_label
from investment_analysis_engine.reporting.documents.shared_parts import (
    DiagnosticPart,
    ExplanationPart,
    anchor_filing_part,
    identity_diagnostic_parts,
    instrument_kind_part_of,
    metric_result_part,
    price_conversion_part,
    profile_diagnostic_parts,
    resolved_input_part,
    security_identity_part,
)
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.explanations import explanation_lines, explanation_part
from investment_analysis_engine.reporting.input_provenance import investor_value
from investment_analysis_engine.reporting.presentation import PresentationMode, format_date
from investment_analysis_engine.reporting.valuation_presentation import price_conversion_lines
from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.calculation import (
    CLASSIC_DISTRESS_BELOW,
    CLASSIC_SAFE_ABOVE,
    DOUBLE_PRIME_DISTRESS_BELOW,
    DOUBLE_PRIME_SAFE_ABOVE,
    AltmanVariable,
)
from investment_analysis_engine.strategies.altman.envelope import (
    DOCUMENT_SCHEMA_VERSION,
    AltmanDocument,
    AltmanInputFailurePart,
    AltmanMarketCapPart,
    AltmanOperandPart,
    AltmanUnavailablePart,
    AltmanVariablePart,
)
from investment_analysis_engine.strategies.altman.explanations import EXPLANATIONS, explanation_case
from investment_analysis_engine.strategies.altman.vocabulary import ANALYSIS_ID, METHOD_ID, AltmanModel

_LIMITATION = (
    "A screen for financial distress that was fitted on past data. It is not a forecast of failure and not an "
    "investment recommendation."
)
_MODEL_NAMES = {AltmanModel.Z: "classic Z", AltmanModel.Z_DOUBLE_PRIME: "Z″"}
_FORMULAS = {
    AltmanModel.Z: "Z = 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 0.999 X5",
    AltmanModel.Z_DOUBLE_PRIME: "Z″ = 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4",
}
_NAME_GAP = 3
"""The spaces after the longest variable label."""
_DIGITS = 4
"""The decimals a ratio is shown with."""


def model_text(result: AltmanResult) -> str | None:
    """Return the model in words, or ``None`` when no model was selected."""
    return None if result.model is None else _MODEL_NAMES[result.model]


def zone_text(result: AltmanResult) -> str | None:
    """Return the zone as a word, or ``None`` when there is no score."""
    altman = result.altman
    return None if altman is None or altman.zone is None else altman.zone.value


def _zone_rule(result: AltmanResult) -> str:
    """Return the cut-offs of the model's zones in words."""
    if result.model is AltmanModel.Z:
        return (
            f"safe above {float(CLASSIC_SAFE_ABOVE)}, grey from {float(CLASSIC_DISTRESS_BELOW)} to "
            f"{float(CLASSIC_SAFE_ABOVE)}, distress below {float(CLASSIC_DISTRESS_BELOW)}"
        )
    return (
        f"safe above {float(DOUBLE_PRIME_SAFE_ABOVE)}, grey from {float(DOUBLE_PRIME_DISTRESS_BELOW)} to "
        f"{float(DOUBLE_PRIME_SAFE_ABOVE)}, distress below {float(DOUBLE_PRIME_DISTRESS_BELOW)}"
    )


def _title(result: AltmanResult, label: str) -> str:
    """Return the first line: the label, the score with its zone and model, or why there is none."""
    altman = result.altman
    if altman is None or altman.zone is None or altman.score.value is None:
        word = "not applicable" if result.execution_status is CalculationStatus.NOT_APPLICABLE else "unavailable"
        return f"{label} — Altman Z-Score: {word}"
    return f"{label} — Altman Z-Score: {altman.score.value:.2f} ({altman.zone.value} zone, {model_text(result)})"


def _filing_line(result: AltmanResult) -> str:
    """Return the fiscal year-end and the filing it comes from."""
    anchor = result.anchor
    if anchor is None:
        return "Fiscal year-end: unavailable"
    return f"Fiscal year-end: {anchor.year_end.isoformat()} · {anchor.form} {anchor.accession}"


def _class_line(result: AltmanResult) -> str:
    if result.industry_class is None:
        return "Industry class: unknown"
    return f"Industry class: {result.industry_class.value} (SIC code as filed)"


def _operands(result: AltmanResult) -> list[ResolvedInput]:
    altman = result.altman
    return [] if altman is None else [item.input for variable in altman.variables for item in variable.operands]


def _source_line(result: AltmanResult) -> str:
    """Return the providers and the latest availability date of the operands."""
    inputs = _operands(result)
    providers = sorted({provider_display_name(item.provider_id) for item in inputs if item.provider_id is not None})
    latest = max((item.available_at for item in inputs if item.available_at is not None), default=None)
    names = ", ".join(providers) if providers else "unavailable"
    return f"Source: {names}; latest evidence available {format_date(latest)}"


def _variable_lines(result: AltmanResult) -> Iterator[str]:
    """Yield each variable with its ratio, or its reason when it is unavailable."""
    assert result.altman is not None
    variables = result.altman.variables
    width = max(len(item.label) for item in variables) + _NAME_GAP
    for item in variables:
        detail = (
            f"{item.ratio.value:.{_DIGITS}f}"
            if item.ratio.status is MetricStatus.OK
            else f"unavailable: {item.ratio.reason}"
        )
        yield f"  {item.name.upper()} {item.label:<{width}}{detail}"


def _explanation(result: AltmanResult) -> ExplanationPart | None:
    """Return the explanation of a run that has no result, built from its stored structure."""
    return explanation_part(explanation_case(result), EXPLANATIONS)


def _concise(result: AltmanResult, label: str) -> list[str]:
    lines = [_title(result, label)]
    altman = result.altman
    if altman is None:
        lines += [f"Reason: {result.reason}", *explanation_lines(_explanation(result))]
        if result.anchor is not None:
            lines.insert(1, _filing_line(result))
        return [*lines, f"Limitation: {_LIMITATION}"]
    lines += [_filing_line(result), _class_line(result), f"Model: {model_text(result)} — {_FORMULAS[altman.model]}"]
    lines += [f"Warning: {warning}" for warning in result.warnings]
    lines += ["", *_variable_lines(result), ""]
    if altman.zone is not None:
        lines.append(f"Zone: {altman.zone.value} ({_zone_rule(result)})")
    else:
        lines.append(f"Reason: {result.reason}")
        lines.extend(explanation_lines(_explanation(result)))
    return [*lines, _source_line(result), f"Limitation: {_LIMITATION}"]


def _operand_value(item: ResolvedInput) -> str:
    """Return an operand's value and its year-end."""
    return f"{investor_value(item)} at {format_date(item.observation_period_end)}"


def _details(result: AltmanResult, label: str) -> list[str]:
    lines = [*_concise(result, label), "", "Details — operands of each variable", "-----------------------------------"]
    for variable in result.altman.variables if result.altman else ():
        lines.append(f"{variable.name.upper()} {variable.label}")
        lines += [f"  {item.name}: {_operand_value(item.input)}" for item in variable.operands]
        lines += [f"  Note: {note}" for note in variable.diagnostics]
    market = result.market_capitalization
    if market is not None and market.price is not None:
        lines.append(
            f"Market capitalization used the price {market.price:,.2f} {market.quote_currency or ''} "
            f"of {market.price_date.isoformat() if market.price_date else 'an unknown date'}."
        )
        lines += price_conversion_lines(market.conversion, market.price, market.quote_currency)
    return lines


def _provenance(item: ResolvedInput) -> str:
    """Return where an operand came from: the provider field and the accession."""
    accession = item.provider_fact_id.split(":", 1)[0] if item.provider_fact_id else None
    return f"provider field {item.provider_field or 'not supplied by provider'}; accession {accession or 'unavailable'}"


def _diagnostics(
    result: AltmanResult,
    label: str,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
) -> list[str]:
    lines = [*_details(result, label), "", "Provenance"]
    for variable in result.altman.variables if result.altman else ():
        lines += [f"- {variable.name.upper()} {item.name}: {_provenance(item.input)}" for item in variable.operands]
    lines += ["", "Diagnostics", f"Execution status: {result.execution_status.value}"]
    lines += [f"- {note}" for note in result.diagnostics] or ["No assembly notes were retained."]
    if profile is not None:
        lines += [
            f"- {item.capability.value}: {item.provider_id}/{item.status.value} — {item.message}"
            for item in profile.diagnostics
        ]
    elif identity_resolution is not None:
        lines.append(
            f"- security_identity: provider/{identity_resolution.status.value} — {identity_resolution.message}"
        )
    return lines


def _operand_part(name: str, item: ResolvedInput) -> AltmanOperandPart:
    part = resolved_input_part(item)
    assert part is not None  # an operand is a resolved input
    return AltmanOperandPart(name=name, input=part)


def _variable_part(variable: AltmanVariable) -> AltmanVariablePart:
    return AltmanVariablePart(
        name=variable.name,
        label=variable.label,
        ratio=metric_result_part(variable.ratio),
        operands=tuple(_operand_part(item.name, item.input) for item in variable.operands),
        diagnostics=variable.diagnostics,
    )


def _market_part(result: AltmanResult) -> AltmanMarketCapPart | None:
    market = result.market_capitalization
    if market is None:
        return None
    return AltmanMarketCapPart(
        result=metric_result_part(market.result),
        price=market.price,
        price_date=market.price_date,
        filing_currency=market.filing_currency,
        quote_currency=market.quote_currency,
        conversion=price_conversion_part(market.conversion),
    )


def _document(
    result: AltmanResult,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
    provider_check: tuple[ProviderCheckItem, ...] | None,
) -> AltmanDocument:
    """Build the typed document; validation of the model is the output boundary."""
    altman = result.altman
    unknown = result.industry_class_unknown
    failure = result.input_failure
    return AltmanDocument(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        analysis=ANALYSIS_ID,
        method=METHOD_ID,
        ticker=result.ticker,
        status=result.execution_status,
        provider_failure=provider_failure_of((result.provider_failure,)),
        provider_check=provider_check,
        requested_as_of=result.requested_as_of,
        effective_as_of=result.effective_as_of,
        anchor_filing=anchor_filing_part(result.anchor),
        security_identity=security_identity_part(result.ticker, identity_resolution),
        instrument_kind=instrument_kind_part_of(profile),
        result_schema_version=result.schema_version,
        method_version=result.method_version,
        reason_code=result.reason_code,
        reason=result.reason,
        explanation=_explanation(result),
        industry_class=result.industry_class,
        industry_class_unknown=(
            None if unknown is None else AltmanUnavailablePart(reason_code=unknown.reason_code, reason=unknown.reason)
        ),
        model=result.model,
        score=None if altman is None else metric_result_part(altman.score),
        zone=None if altman is None else altman.zone,
        variables=() if altman is None else tuple(_variable_part(item) for item in altman.variables),
        market_capitalization=_market_part(result),
        input_failure=(
            None if failure is None else AltmanInputFailurePart(input_name=failure.input_name, reason=failure.reason)
        ),
        warnings=result.warnings,
        limitations=(_LIMITATION,),
        diagnostics=(
            *(
                DiagnosticPart(field_name="assembly", stage="inputs", outcome="note", message=note)
                for note in result.diagnostics
            ),
            *profile_diagnostic_parts(profile),
            *identity_diagnostic_parts(profile, identity_resolution),
        ),
    )


def _profile_and_identity(
    result: AltmanResult,
    identity_resolution: SecurityIdentityResolution | None,
    instrument_profile: InstrumentProfile | None,
) -> tuple[InstrumentProfile | None, SecurityIdentityResolution | None]:
    """Return the profile shown and the identity resolution shown, each given or derived as the presenter does."""
    profile = instrument_profile or result.instrument_profile
    resolved = (
        identity_resolution
        if identity_resolution is not None or profile is None
        else profile_identity_resolution(profile)
    )
    return profile, resolved


def build_altman_document(
    result: AltmanResult,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> AltmanDocument:
    """Build the typed Altman Z-Score document, which the JSON mode writes and a replay returns.

    ``provider_check`` is what the provider check found; a replay passes none.
    """
    profile, resolved = _profile_and_identity(result, identity_resolution, instrument_profile)
    return _document(result, resolved, profile, provider_check)


def render_altman(
    result: AltmanResult,
    mode: PresentationMode = PresentationMode.CONCISE,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> str:
    """Render one Altman Z-Score result in ``mode`` without recalculation.

    ``provider_check`` is what the provider check found; only the JSON document carries it, and a replay passes none.
    """
    if mode is PresentationMode.JSON:
        return strategy_document_json(
            build_altman_document(result, identity_resolution, instrument_profile, provider_check)
        )
    profile, resolved = _profile_and_identity(result, identity_resolution, instrument_profile)
    label = security_display_label(result.ticker, resolved)
    if mode is PresentationMode.DETAILS:
        return "\n".join(_details(result, label))
    if mode is PresentationMode.DIAGNOSTICS:
        return "\n".join(_diagnostics(result, label, resolved, profile))
    return "\n".join(_concise(result, label))
