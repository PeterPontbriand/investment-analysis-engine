"""The Market beta strategy's replay projector.

It renders a stored run using only the evidence the run captured.
"""

from datetime import UTC, datetime, time

from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus
from investment_analysis_engine.reporting.headline import CellKind, CellUnit, Headline, HeadlineCell
from investment_analysis_engine.reporting.replay_inputs import ReplayInputs, ReplayOptions
from investment_analysis_engine.strategies.market_beta.analyzer import MarketBetaResult
from investment_analysis_engine.strategies.market_beta.envelope import MarketBetaDocument
from investment_analysis_engine.strategies.market_beta.presenter import build_market_beta_document, render_market_beta
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.market_beta.vocabulary import HEADLINE_TERMS


def project_market_beta(
    inputs: ReplayInputs, evidence: MarketBetaResult, selection: MarketBetaSelection, options: ReplayOptions
) -> str:
    """Reconstruct the Market beta presentation from stored evidence only.

    The live command applies no presentation-time substitution, so the stored result is rendered as it is, with the
    run's own instrument profile.
    """
    del selection
    return render_market_beta(evidence, options.mode, instrument_profile=inputs.instrument_profile)


def project_market_beta_document(
    inputs: ReplayInputs, evidence: MarketBetaResult, selection: MarketBetaSelection
) -> MarketBetaDocument:
    """Return the Market beta document from stored evidence only, as the live JSON mode writes it."""
    del selection
    return build_market_beta_document(evidence, instrument_profile=inputs.instrument_profile)


def _number_cell(key: str, label: str, metric: MetricResult | None, result: MarketBetaResult) -> HeadlineCell:
    """Return a number cell of a statistic: its value when it has one, else the run's status and reason."""
    ok = metric is not None and metric.status is MetricStatus.OK
    if ok:
        assert metric is not None
        return HeadlineCell(
            key, label, HEADLINE_TERMS[key], CellKind.NUMBER, metric.value, CellUnit.POINTS, MetricStatus.OK
        )
    status = result.execution_status if metric is None else metric.status
    code = result.reason_code if metric is None or metric.reason_code is None else metric.reason_code
    return HeadlineCell(key, label, HEADLINE_TERMS[key], CellKind.NUMBER, None, CellUnit.POINTS, status, code)


def headline_market_beta(result: MarketBetaResult) -> Headline:
    """Return the Market beta cells of the side-by-side refresh table.

    The beta and the adjusted beta are number cells and the benchmark is a text cell. The period end is the last day of
    the window's last month.
    """
    statistics = result.statistics
    last = result.last_month.last_day
    return Headline(
        cells=(
            _number_cell("beta", "Beta", None if statistics is None else statistics.beta, result),
            _number_cell(
                "adjusted_beta", "Adjusted beta", None if statistics is None else statistics.adjusted_beta, result
            ),
            HeadlineCell(
                "benchmark", "Benchmark", HEADLINE_TERMS["benchmark"], CellKind.TEXT, result.benchmark, None, None
            ),
        ),
        period_end=datetime.combine(last, time.min, tzinfo=UTC),
        period_end_label="last month of the window",
    )
