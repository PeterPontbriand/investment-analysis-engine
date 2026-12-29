"""The Portfolio beta strategy's presentation: the typed document and the text, both made from the stored result.

Nothing here recalculates: a replay and a live run present the same result the same way.
"""

from collections.abc import Iterator
from decimal import Decimal
from typing import Final

from investment_analysis_engine.analysis.shared.beta_regression import BLUME_PRIOR, BLUME_WEIGHT
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus
from investment_analysis_engine.data.exchange_rate import BANK_OF_CANADA_PROVIDER_ID
from investment_analysis_engine.reporting.documents.shared_parts import metric_result_part
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaResult
from investment_analysis_engine.strategies.portfolio_beta.envelope import (
    DOCUMENT_SCHEMA_VERSION,
    PortfolioBetaCashPart,
    PortfolioBetaConversionPart,
    PortfolioBetaDocument,
    PortfolioBetaHoldingPair,
    PortfolioBetaHoldingPart,
    PortfolioBetaLeftOutPart,
    PortfolioBetaLimitingPart,
    PortfolioBetaPairPart,
    PortfolioBetaStatisticsPart,
    PortfolioBetaWholePart,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import ANALYSIS_ID, METHOD_ID

_LIMITATIONS: Final = (
    "The beta uses today's holdings as fixed weights over the whole window, as if the portfolio had held them in every "
    "month. It is not the beta the portfolio actually had.",
    "Only the months in which every included holding and the benchmark have a return are used, so a recent holding "
    "shortens the window for all of them.",
    "Beta is an estimate from past monthly returns and the future can differ. A holding left out of the beta is not "
    "counted as zero: the beta describes the included holdings only.",
)


def month_text(month: CalendarMonth) -> str:
    """Return a month as ``YYYY-MM``."""
    return f"{month.year:04d}-{month.month:02d}"


def _share(value: Decimal | None, invested: Decimal) -> float | None:
    """Return ``value`` as a share of ``invested``, or ``None`` when either is unknown or nothing is invested."""
    if value is None or invested <= 0:
        return None
    return float(value / invested)


def build_portfolio_beta_document(
    result: PortfolioBetaResult, portfolio_analysis_id: str | None = None
) -> PortfolioBetaDocument:
    """Build the typed document of one Portfolio beta result, which the JSON mode writes and a saved run returns.

    Args:
        result: The stored result.
        portfolio_analysis_id: The identifier of the job and saved run that made the result, or ``None``.
    """
    statistics = result.invested
    rate = result.conversion
    return PortfolioBetaDocument(
        schema_version=DOCUMENT_SCHEMA_VERSION,
        analysis=ANALYSIS_ID,
        method=METHOD_ID,
        result_schema_version=result.schema_version,
        method_version=result.method_version,
        portfolio_analysis_id=portfolio_analysis_id,
        status=result.execution_status,
        reason_code=result.reason_code,
        reason=result.reason,
        requested_as_of=result.requested_as_of,
        effective_as_of=result.effective_as_of,
        return_currency=result.return_currency,
        benchmark=result.benchmark,
        benchmark_is_default=result.benchmark_is_default,
        periods=result.periods,
        minimum_periods=result.minimum_periods,
        first_month=month_text(result.first_month),
        last_month=month_text(result.last_month),
        common_pair_count=result.common_months,
        invested_value=result.invested_value,
        left_out_value=result.left_out_value,
        cash_value=result.cash_value,
        coverage=result.coverage,
        conversion=(
            None
            if rate is None
            else PortfolioBetaConversionPart(
                source=BANK_OF_CANADA_PROVIDER_ID,
                series=rate.series,
                rate=rate.value,
                rate_date=rate.rate_date,
                usable_from=rate.usable_from,
                fetched_at=rate.fetched_at,
            )
        ),
        invested=(
            None
            if statistics is None
            else PortfolioBetaStatisticsPart(
                beta=metric_result_part(statistics.beta),
                adjusted_beta=metric_result_part(statistics.adjusted_beta),
                correlation=metric_result_part(statistics.correlation),
                r_squared=metric_result_part(statistics.r_squared),
                standard_error=metric_result_part(statistics.standard_error),
                pair_count=statistics.pair_count,
            )
        ),
        whole=(
            None
            if result.whole is None
            else PortfolioBetaWholePart(
                cash_share=result.whole.cash_share,
                beta=metric_result_part(result.whole.beta),
                adjusted_beta=metric_result_part(result.whole.adjusted_beta),
                standard_error=metric_result_part(result.whole.standard_error),
            )
        ),
        holdings=tuple(
            PortfolioBetaHoldingPart(
                reference=holding.reference,
                label=holding.label,
                ticker=holding.ticker,
                currency=holding.currency,
                value=holding.value,
                converted_value=holding.converted_value,
                weight=holding.weight,
                weight_with_cash=holding.weight_with_cash,
                own_pair_count=holding.own_pair_count,
                beta=holding.common_beta,
                contribution=holding.contribution,
                provider_id=None if holding.market_data is None else holding.market_data.provider_id,
                price_currency=None if holding.market_data is None else holding.market_data.currency,
                price_adjustment=None if holding.market_data is None else holding.market_data.price_adjustment,
                converted=holding.converted,
                pairs=tuple(
                    PortfolioBetaHoldingPair(
                        month=month_text(pair.month), holding=pair.instrument, benchmark=pair.benchmark
                    )
                    for pair in holding.pairs
                ),
            )
            for holding in result.holdings
        ),
        left_out=tuple(
            PortfolioBetaLeftOutPart(
                reference=item.reference,
                label=item.label,
                ticker=item.ticker,
                currency=item.currency,
                value=item.value,
                converted_value=item.converted_value,
                share_of_invested=_share(item.converted_value, result.invested_value),
                reason_code=item.reason,
                reason=item.message,
            )
            for item in result.left_out
        ),
        cash=tuple(
            PortfolioBetaCashPart(currency=entry.currency, amount=entry.amount, converted_amount=entry.converted_amount)
            for entry in result.cash
        ),
        limiting_holdings=tuple(
            PortfolioBetaLimitingPart(
                reference=item.reference,
                ticker=next((h.ticker for h in result.holdings if h.reference == item.reference), ""),
                own_pair_count=item.own_pair_count,
                first_month=month_text(item.first_month),
                last_month=month_text(item.last_month),
                blocking_months=item.blocking_months,
                common_pair_count_without=item.common_pair_count_without,
            )
            for item in result.limiting
        ),
        pairs=tuple(
            PortfolioBetaPairPart(month=month_text(pair.month), portfolio=pair.instrument, benchmark=pair.benchmark)
            for pair in result.pairs
        ),
        warnings=result.warnings,
        limitations=_LIMITATIONS,
    )


def _number(metric: MetricResult, places: int = 2) -> str:
    """Return a metric's value to ``places`` decimals, or ``n/a`` when it has none."""
    return "n/a" if metric.status is not MetricStatus.OK or metric.value is None else f"{metric.value:.{places}f}"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _amount(value: Decimal, currency: str) -> str:
    return f"{value:,.2f} {currency}"


def _title(result: PortfolioBetaResult) -> str:
    return f"Portfolio beta against {result.benchmark} ({'default' if result.benchmark_is_default else 'chosen'})"


def _window_line(result: PortfolioBetaResult) -> str:
    return (
        f"Window: {month_text(result.first_month)} to {month_text(result.last_month)} · {result.periods} months, "
        f"{result.common_months} common · returns in {result.return_currency}"
    )


def _headline(result: PortfolioBetaResult) -> Iterator[str]:
    statistics, whole = result.invested, result.whole
    if result.execution_status is not CalculationStatus.OK or statistics is None or whole is None:
        yield f"No beta: {result.reason}"
        return
    if whole.cash_share > 0:
        yield (
            f"Beta of the whole portfolio, cash included: {_number(whole.beta)} "
            f"(adjusted {_number(whole.adjusted_beta)})"
        )
        yield f"Beta of the invested part: {_number(statistics.beta)} (adjusted {_number(statistics.adjusted_beta)})"
        yield f"Cash is {_percent(whole.cash_share)} of the portfolio and has a beta of 0."
    else:
        yield f"Beta: {_number(statistics.beta)} (adjusted {_number(statistics.adjusted_beta)})"
    yield f"Correlation {_number(statistics.correlation)} · R-squared {_number(statistics.r_squared)}"


def _coverage(result: PortfolioBetaResult) -> Iterator[str]:
    if result.coverage is not None:
        yield (
            f"Coverage: {_percent(result.coverage)} of the holdings' value is in the beta "
            f"({_amount(result.invested_value, result.return_currency)} of "
            f"{_amount(result.invested_value + result.left_out_value, result.return_currency)})"
        )
    for item in result.left_out:
        name = item.ticker or item.label or item.reference
        yield f"  Left out: {name} ({item.reason.value}): {item.message}"
    for limit in result.limiting:
        yield (
            f"  Shortens the window: {limit.reference} has {limit.own_pair_count} months; leaving it out gives "
            f"{limit.common_pair_count_without}."
        )


def _holdings_table(result: PortfolioBetaResult) -> Iterator[str]:
    if not result.holdings:
        return
    yield "Holdings in the beta"
    yield f"  {'Holding':<14} {'Weight':>8} {'Beta':>7} {'Contribution':>13}"
    for holding in result.holdings:
        beta = "n/a" if holding.common_beta is None else f"{holding.common_beta:.2f}"
        contribution = "n/a" if holding.contribution is None else f"{holding.contribution:.3f}"
        yield f"  {holding.ticker:<14} {_percent(holding.weight):>8} {beta:>7} {contribution:>13}"


def _concise(result: PortfolioBetaResult) -> list[str]:
    lines = [_title(result), _window_line(result), *_headline(result), *_coverage(result)]
    for warning in result.warnings:
        lines.append(f"Warning: {warning}")
    return lines


def _details(result: PortfolioBetaResult) -> list[str]:
    lines = _concise(result)
    statistics = result.invested
    if statistics is not None:
        lines += [
            "",
            "Statistics of the invested part",
            f"  Beta {_number(statistics.beta, 4)} · adjusted {_number(statistics.adjusted_beta, 4)} · "
            f"standard error {_number(statistics.standard_error, 4)}",
            f"  Adjusted beta = {BLUME_WEIGHT} × beta + {BLUME_PRIOR} (Blume adjustment toward 1)",
        ]
    lines += ["", *_holdings_table(result)]
    if result.cash:
        lines += ["", "Cash"]
        lines += [
            f"  {_amount(entry.amount, entry.currency)} = {_amount(entry.converted_amount, result.return_currency)}"
            for entry in result.cash
        ]
    if result.conversion is not None:
        rate = result.conversion
        lines += ["", f"Exchange rate: {rate.value} {rate.series} on {rate.rate_date.isoformat()} (Bank of Canada)"]
    lines += ["", *_LIMITATIONS]
    return lines


def _diagnostics(result: PortfolioBetaResult) -> list[str]:
    lines = _details(result)
    if result.pairs:
        lines += ["", "Common months", f"  {'Month':<9} {'Portfolio':>10} {'Benchmark':>10}"]
        lines += [
            f"  {month_text(pair.month):<9} {_percent(pair.instrument):>10} {_percent(pair.benchmark):>10}"
            for pair in result.pairs
        ]
    return lines


def render_portfolio_beta(
    result: PortfolioBetaResult,
    mode: PresentationMode = PresentationMode.CONCISE,
    portfolio_analysis_id: str | None = None,
) -> str:
    """Render one Portfolio beta result in ``mode`` without recalculation."""
    if mode is PresentationMode.JSON:
        return strategy_document_json(build_portfolio_beta_document(result, portfolio_analysis_id))
    if mode is PresentationMode.DETAILS:
        return "\n".join(_details(result))
    if mode is PresentationMode.DIAGNOSTICS:
        return "\n".join(_diagnostics(result))
    return "\n".join(_concise(result))
