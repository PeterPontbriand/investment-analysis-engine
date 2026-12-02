"""Building the pristine sample workspace from the sample definition.

A build works in a temporary database beside the user's, with its own caches, and runs the engine's own analyses
against the data providers. Only a build that finishes completely becomes the pristine sample; a build that fails
leaves nothing behind, and the user's own database is never opened.
"""

import logging
from collections.abc import Callable
from typing import ClassVar

from investment_analysis_engine.application.analysis import analyze, exit_code_of
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.refresh import prepare_refresh, run_refresh
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_BUILD_STEPS,
    SAMPLE_DEFINITION_VERSION,
    SAMPLE_DIRECT_ANALYSIS,
    SAMPLE_ENTRIES,
    SAMPLE_WATCHLIST_NAME,
)
from investment_analysis_engine.application.sec_identity import effective_sec_identity
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.application.strategy_run import StrategyRun
from investment_analysis_engine.application.watchlists import add_watchlist_entries, create_watchlist
from investment_analysis_engine.core.failure_classification import classify_failure
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.data.repositories.workspaces import commit_build, discard_build, settings_for_build
from investment_analysis_engine.strategy_wiring import BY_ALIAS
from investment_analysis_engine.workspace.refresh import DEFAULT_WORKERS, RefreshJobFinished, RefreshProgress
from investment_analysis_engine.workspace.watchlists import WatchlistId

logger = logging.getLogger(__name__)

type StepObserver = Callable[[int, int], None]
"""Called with the steps done and the steps in all, after each step of a build."""


class SampleBuildFailedError(ValueError):
    """The sample could not be built; the message names the category of the cause and never a path."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SAMPLE_BUILD_FAILED


def _build(context: ApplicationContext, on_step: StepObserver | None) -> None:
    """Fill the build's database: the watchlist, its refresh and the saved direct analysis."""

    def report(done: int) -> None:
        if on_step is not None:
            on_step(done, SAMPLE_BUILD_STEPS)

    report(0)
    watchlist = create_watchlist(context, SAMPLE_WATCHLIST_NAME)
    selections = [
        (entry.ticker, build_selection(context, BY_ALIAS[entry.alias].method_id, entry.selection_fields()))
        for entry in SAMPLE_ENTRIES
    ]
    add_watchlist_entries(context, WatchlistId(watchlist.watchlist_id), selections)
    prepared = prepare_refresh(
        context, WatchlistId(watchlist.watchlist_id), workers=DEFAULT_WORKERS, save=True, provider_check=False
    )
    finished = 0

    def on_progress(progress: RefreshProgress[StrategyRun]) -> None:
        nonlocal finished
        if isinstance(progress, RefreshJobFinished):
            finished += 1
            report(finished)

    outcome = run_refresh(context, prepared, on_progress=on_progress)
    if outcome.failed:
        raise SampleBuildFailedError("Some of the sample analyses could not be completed.")
    direct = SAMPLE_DIRECT_ANALYSIS
    analysis = analyze(
        context,
        direct.ticker,
        build_selection(context, BY_ALIAS[direct.alias].method_id, direct.selection_fields()),
        save=True,
        provider_check=False,
    )
    if exit_code_of(analysis.outcome):
        raise SampleBuildFailedError("The sample's saved analysis could not be completed.")
    report(SAMPLE_BUILD_STEPS)


def build_sample(context: ApplicationContext, on_step: StepObserver | None = None) -> None:
    """Build the pristine sample, replacing any earlier one, and report each step to ``on_step``.

    Raises:
        SampleBuildFailedError: If the build did not finish, whatever the cause; the cause is chained and logged, and
            its category is in the message. Nothing of the build remains.
    """
    try:
        build_settings, path = settings_for_build(context.settings)
    except ValueError as exc:
        raise SampleBuildFailedError("The sample could not be built (no file-backed database).") from exc
    try:
        # The build's own file holds no identity row, so the identity in use is resolved from the user's database here.
        build_settings = build_settings.model_copy(update={"sec_user_agent": effective_sec_identity(context)})
        _build(ApplicationContext(settings=build_settings), on_step)
        commit_build(context.settings, path, SAMPLE_DEFINITION_VERSION)
    except SampleBuildFailedError:
        discard_build(path)
        raise
    except ActionParameterError as exc:
        discard_build(path)
        logger.error("The sample definition holds an entry its strategy rejects.", exc_info=exc)
        raise SampleBuildFailedError("The sample could not be built (its definition is invalid).") from exc
    except Exception as exc:
        discard_build(path)
        logger.error("The sample workspace could not be built.", exc_info=exc)
        category = classify_failure(exc).reason_code.value
        raise SampleBuildFailedError(f"The sample could not be built ({category}).") from exc


__all__ = ["SampleBuildFailedError", "StepObserver", "build_sample"]
