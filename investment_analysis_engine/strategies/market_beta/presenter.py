"""The Market beta strategy's presenter.

It renders every presentation mode from the evidence alone. The concise mode is the beta with its adjusted value and
benchmark, the window, the fit statistics and the sources; details add each month's pair of returns and the month-end
closes with their conversions; diagnostics add how the inputs were assembled; the JSON mode is the result as the
document model writes it.
"""

from collections.abc import Iterator

from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_failure_of
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus
from investment_analysis_engine.core.provider_check_element import ProviderCheckItem
from investment_analysis_engine.data.exchange_rate import BANK_OF_CANADA_PROVIDER_ID, USD_CAD_SERIES
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, profile_identity_resolution
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.security_identity import SecurityIdentityResolution, security_display_label
from investment_analysis_engine.reporting.documents.shared_parts import (
    DiagnosticPart,
    ExplainedMetricResultPart,
    ExplanationPart,
    identity_diagnostic_parts,
    instrument_kind_part_of,
    metric_result_part,
    profile_diagnostic_parts,
    security_identity_part,
)
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.explanations import (
    company_name,
    explained_metric_part,
    explanation_lines,
    explanation_part,
)
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.market_beta.analyzer import LegEvidence, MarketBetaResult
from investment_analysis_engine.strategies.market_beta.calculation import BLUME_PRIOR, BLUME_WEIGHT
from investment_analysis_engine.strategies.market_beta.envelope import (
    DOCUMENT_SCHEMA_VERSION,
    MarketBetaConversionPart,
    MarketBetaDocument,
    MarketBetaInputFailurePart,
    MarketBetaMissingMonthPart,
    MarketBetaMonthEndPart,
    MarketBetaPairPart,
    MarketBetaSeriesPart,
    MarketBetaStatisticsPart,
)
from investment_analysis_engine.strategies.market_beta.explanations import (
    EXPLANATIONS,
    FIT,
    STANDARD_ERROR,
    explanation_case,
)
from investment_analysis_engine.strategies.market_beta.vocabulary import ANALYSIS_ID, METHOD_ID

_LIMITATION = (
    "Beta describes how the investment's monthly returns moved with the benchmark's in past months. It measures only "
    "the part of the risk that moves with that market, it changes over time, and it is not a forecast or an investment "
    "recommendation."
)
_RATE_LABEL = "indicative daily average"
_DIGITS = 2
"""The decimals a beta and a statistic are shown with."""


def month_text(month: CalendarMonth) -> str:
    """Return a month as ``YYYY-MM``."""
    return f"{month.year:04d}-{month.month:02d}"


def _value(metric: MetricResult) -> str:
    return f"{metric.value:.{_DIGITS}f}" if metric.status is MetricStatus.OK else "unavailable"


def _title(result: MarketBetaResult, label: str) -> str:
    """Return the first line: the label, the beta with its adjusted value and benchmark, or why there is none."""
    statistics = result.statistics
    if result.execution_status is not CalculationStatus.OK or statistics is None:
        return f"{label} — Market beta: unavailable"
    return (
        f"{label} — Market beta: {_value(statistics.beta)} (adjusted {_value(statistics.adjusted_beta)}) "
        f"against {result.benchmark}"
    )


def _window_line(result: MarketBetaResult) -> str:
    currency = result.return_currency or "an undecided currency"
    benchmark = result.benchmark or "no benchmark"
    default = " (default)" if result.benchmark_is_default and result.benchmark is not None else ""
    return (
        f"Window: {month_text(result.first_month)} to {month_text(result.last_month)} · {result.periods} months, "
        f"{len(result.pairs)} with both returns (minimum {result.minimum_periods}) · returns in {currency} · "
        f"benchmark {benchmark}{default}"
    )


def _fit_line(result: MarketBetaResult) -> str | None:
    statistics = result.statistics
    if statistics is None:
        return None
    return (
        f"Correlation {_value(statistics.correlation)} · R-squared {_value(statistics.r_squared)} · "
        f"standard error of beta {_value(statistics.standard_error)}"
    )


def _legs(result: MarketBetaResult) -> list[LegEvidence]:
    return [leg for leg in (result.instrument, result.benchmark_series) if leg is not None]


def _source_line(result: MarketBetaResult) -> str:
    """Return the price providers and, when a series was converted, the source of the rates."""
    legs = _legs(result)
    providers = sorted(
        {provider_display_name(leg.market_data.provider_id) for leg in legs if leg.market_data.provider_id is not None}
    )
    text = f"Source: {', '.join(providers) if providers else 'unavailable'} (adjusted daily closes)"
    if any(leg.converted for leg in legs):
        text += f"; {provider_display_name(BANK_OF_CANADA_PROVIDER_ID)} ({_RATE_LABEL} exchange rates)"
    return text


def _explanation(result: MarketBetaResult) -> ExplanationPart | None:
    """Return the explanation of a run that has no result, built from its stored structure."""
    return explanation_part(explanation_case(result), EXPLANATIONS)


def _explained(result: MarketBetaResult, metric: MetricResult, key: str) -> ExplainedMetricResultPart:
    """Return the document part of a statistic, with its explanation when it has no value beside a beta that has one.

    A run that has no result carries the explanation of the whole run, so its statistics carry none.
    """
    return explained_metric_part(
        metric,
        key,
        company_name(result.instrument_profile, result.ticker),
        EXPLANATIONS,
        explain_unavailable=result.execution_status is CalculationStatus.OK,
    )


def _statistic_explanation_lines(result: MarketBetaResult) -> list[str]:
    """Return the block that explains the statistics with no value beside a beta: each explanation once."""
    statistics = result.statistics
    if statistics is None:
        return []
    groups: dict[tuple[str, ...], list[str]] = {}
    for label, metric, key in (
        ("Correlation", statistics.correlation, FIT),
        ("R-squared", statistics.r_squared, FIT),
        ("Standard error of beta", statistics.standard_error, STANDARD_ERROR),
    ):
        shown = explanation_lines(_explained(result, metric, key).explanation)
        if shown:
            groups.setdefault(tuple(shown), []).append(label)
    block: list[str] = []
    for shown_lines, labels in groups.items():
        block += [", ".join(labels), *(f"  {line}" for line in shown_lines)]
    return ["", "Why some statistics have no result", *block, ""] if block else []


def _concise(result: MarketBetaResult, label: str) -> list[str]:
    lines = [_title(result, label), _window_line(result)]
    if result.execution_status is CalculationStatus.OK:
        fit = _fit_line(result)
        if fit is not None:
            lines.append(fit)
        lines.append(f"Adjusted beta = {BLUME_WEIGHT} × beta + {BLUME_PRIOR} (Blume adjustment toward 1)")
        lines += _statistic_explanation_lines(result)
    else:
        lines += [f"Reason: {result.reason}", *explanation_lines(_explanation(result))]
    lines += [f"Warning: {warning}" for warning in result.warnings]
    return [*lines, _source_line(result), f"Limitation: {_LIMITATION}"]


def _percent(value: float) -> str:
    return f"{value * 100:+.2f}%"


def _pair_lines(result: MarketBetaResult) -> Iterator[str]:
    yield f"Monthly returns ({result.ticker} / {result.benchmark})"
    if not result.pairs:
        yield "  No month has a return for both."
    for pair in result.pairs:
        yield f"  {month_text(pair.month)}  {_percent(pair.instrument):>9}  {_percent(pair.benchmark):>9}"


def _conversion_lines(leg: LegEvidence, currency: str | None) -> Iterator[str]:
    source = leg.market_data.currency or "an unknown currency"
    yield f"Month-end closes of {leg.ticker} in {source}, converted into {currency}"
    for point in leg.month_ends:
        if point.rate is not None and point.converted_close is not None:
            detail = f"{point.converted_close:,.4f} at {point.rate.value} (rate of {point.rate.rate_date.isoformat()})"
        else:
            detail = f"not converted: {point.failure.value if point.failure is not None else 'no rate'}"
        yield f"  {point.day.isoformat()}  {point.close:,.4f}  {detail}"


def _details(result: MarketBetaResult, label: str) -> list[str]:
    lines = [*_concise(result, label), "", "Details", "-------"]
    lines += list(_pair_lines(result))
    for leg in _legs(result):
        if leg.missing:
            months = ", ".join(f"{month_text(item.month)} ({item.reason.value})" for item in leg.missing)
            lines.append(f"Months without a return for {leg.ticker}: {months}")
        if leg.converted:
            lines += list(_conversion_lines(leg, result.return_currency))
    return lines


def _diagnostics(
    result: MarketBetaResult,
    label: str,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
) -> list[str]:
    lines = [*_details(result, label), "", "Diagnostics", f"Execution status: {result.execution_status.value}"]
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


def _series_part(leg: LegEvidence | None, currency: str | None) -> MarketBetaSeriesPart | None:
    if leg is None:
        return None
    conversion = (
        MarketBetaConversionPart(
            source=BANK_OF_CANADA_PROVIDER_ID, series=USD_CAD_SERIES, label=_RATE_LABEL, target_currency=currency
        )
        if leg.converted and currency is not None
        else None
    )
    return MarketBetaSeriesPart(
        ticker=leg.ticker,
        currency=leg.market_data.currency,
        provider_id=leg.market_data.provider_id,
        price_adjustment=leg.market_data.price_adjustment,
        observation_count=leg.market_data.observation_count,
        closes_through=leg.closes_through,
        conversion=conversion,
        month_ends=tuple(
            MarketBetaMonthEndPart(
                month=month_text(point.month),
                day=point.day,
                close=point.close,
                converted_close=point.converted_close,
                rate=None if point.rate is None else point.rate.value,
                rate_date=None if point.rate is None else point.rate.rate_date,
                failure=point.failure,
            )
            for point in leg.month_ends
        ),
        missing=tuple(
            MarketBetaMissingMonthPart(month=month_text(item.month), reason=item.reason) for item in leg.missing
        ),
    )


def _statistics_part(result: MarketBetaResult) -> MarketBetaStatisticsPart | None:
    statistics = result.statistics
    if statistics is None:
        return None
    return MarketBetaStatisticsPart(
        beta=metric_result_part(statistics.beta),
        adjusted_beta=metric_result_part(statistics.adjusted_beta),
        correlation=_explained(result, statistics.correlation, FIT),
        r_squared=_explained(result, statistics.r_squared, FIT),
        standard_error=_explained(result, statistics.standard_error, STANDARD_ERROR),
        pair_count=statistics.pair_count,
    )


def _document(
    result: MarketBetaResult,
    identity_resolution: SecurityIdentityResolution | None,
    profile: InstrumentProfile | None,
    provider_check: tuple[ProviderCheckItem, ...] | None,
) -> MarketBetaDocument:
    """Build the typed document; validation of the model is the output boundary."""
    failure = result.input_failure
    return MarketBetaDocument(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        analysis=ANALYSIS_ID,
        method=METHOD_ID,
        ticker=result.ticker,
        status=result.execution_status,
        provider_failure=provider_failure_of((result.provider_failure,)),
        provider_check=provider_check,
        requested_as_of=result.requested_as_of,
        effective_as_of=result.effective_as_of,
        anchor_filing=None,
        security_identity=security_identity_part(result.ticker, identity_resolution),
        instrument_kind=instrument_kind_part_of(profile),
        result_schema_version=result.schema_version,
        method_version=result.method_version,
        reason_code=result.reason_code,
        reason=result.reason,
        explanation=_explanation(result),
        periods=result.periods,
        minimum_periods=result.minimum_periods,
        first_month=month_text(result.first_month),
        last_month=month_text(result.last_month),
        return_currency=result.return_currency,
        benchmark=result.benchmark,
        benchmark_is_default=result.benchmark_is_default,
        statistics=_statistics_part(result),
        instrument=_series_part(result.instrument, result.return_currency),
        benchmark_series=_series_part(result.benchmark_series, result.return_currency),
        pairs=tuple(
            MarketBetaPairPart(month=month_text(pair.month), instrument=pair.instrument, benchmark=pair.benchmark)
            for pair in result.pairs
        ),
        input_failure=(
            None
            if failure is None
            else MarketBetaInputFailurePart(input_name=failure.input_name, reason=failure.reason)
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
    result: MarketBetaResult,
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


def build_market_beta_document(
    result: MarketBetaResult,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> MarketBetaDocument:
    """Build the typed document of one Market beta result, which the JSON mode writes and a replay returns.

    ``provider_check`` is what the provider check found; a replay passes none.
    """
    profile, resolved = _profile_and_identity(result, identity_resolution, instrument_profile)
    return _document(result, resolved, profile, provider_check)


def render_market_beta(
    result: MarketBetaResult,
    mode: PresentationMode = PresentationMode.CONCISE,
    identity_resolution: SecurityIdentityResolution | None = None,
    instrument_profile: InstrumentProfile | None = None,
    provider_check: tuple[ProviderCheckItem, ...] | None = None,
) -> str:
    """Render one Market beta result in ``mode`` without recalculation.

    ``provider_check`` is what the provider check found; only the JSON document carries it, and a replay passes none.
    """
    if mode is PresentationMode.JSON:
        return strategy_document_json(
            build_market_beta_document(result, identity_resolution, instrument_profile, provider_check)
        )
    profile, resolved = _profile_and_identity(result, identity_resolution, instrument_profile)
    label = security_display_label(result.ticker, resolved)
    if mode is PresentationMode.DETAILS:
        return "\n".join(_details(result, label))
    if mode is PresentationMode.DIAGNOSTICS:
        return "\n".join(_diagnostics(result, label, resolved, profile))
    return "\n".join(_concise(result, label))
