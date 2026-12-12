"""The Altman Z-Score strategy's replay projector.

It renders a stored run using only the evidence the run captured.
"""

from datetime import UTC, datetime, time

from investment_analysis_engine.core.metric_result import MetricStatus
from investment_analysis_engine.reporting.headline import CellKind, CellUnit, Headline, HeadlineCell
from investment_analysis_engine.reporting.replay_inputs import ReplayInputs, ReplayOptions
from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.envelope import AltmanDocument
from investment_analysis_engine.strategies.altman.presenter import (
    build_altman_document,
    model_text,
    render_altman,
    zone_text,
)
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.altman.vocabulary import HEADLINE_TERMS


def project_altman(
    inputs: ReplayInputs, evidence: AltmanResult, selection: AltmanSelection, options: ReplayOptions
) -> str:
    """Reconstruct the Altman Z-Score presentation from stored evidence only.

    The live command applies no presentation-time substitution, so the stored result is rendered as it is, with the
    run's own instrument profile.
    """
    del selection
    return render_altman(evidence, options.mode, instrument_profile=inputs.instrument_profile)


def project_altman_document(inputs: ReplayInputs, evidence: AltmanResult, selection: AltmanSelection) -> AltmanDocument:
    """Return the Altman Z-Score document from stored evidence only, as the live JSON mode writes it."""
    del selection
    return build_altman_document(evidence, instrument_profile=inputs.instrument_profile)


def headline_altman(result: AltmanResult) -> Headline:
    """Return the Altman Z-Score cells of the side-by-side refresh table.

    The score is a number cell, the zone and the model are text cells; a run with no score has no value in any of them.
    The period end is the anchor fiscal year-end.
    """
    anchor = result.anchor
    altman = result.altman
    value = None if altman is None else altman.score.value
    ok = value is not None
    return Headline(
        cells=(
            HeadlineCell(
                "score",
                "Score",
                HEADLINE_TERMS["score"],
                CellKind.NUMBER,
                value,
                CellUnit.POINTS,
                MetricStatus.OK if ok else result.execution_status,
                None if ok else result.reason_code,
            ),
            HeadlineCell("zone", "Zone", HEADLINE_TERMS["zone"], CellKind.TEXT, zone_text(result), None, None),
            HeadlineCell("model", "Model", HEADLINE_TERMS["model"], CellKind.TEXT, model_text(result), None, None),
        ),
        period_end=None if anchor is None else datetime.combine(anchor.year_end, time.min, tzinfo=UTC),
        period_end_label="fiscal year-end",
    )
