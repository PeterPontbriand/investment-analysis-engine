"""The sample definition's inputs are complete: every entry builds a selection with no network."""

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample import SampleBuildFailedError, build_sample
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DIRECT_ANALYSIS,
    SAMPLE_ENTRIES,
    SampleEntry,
)
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.strategy_wiring import BY_ALIAS


@pytest.mark.parametrize(
    "entry",
    tuple(dict.fromkeys((*SAMPLE_ENTRIES, SAMPLE_DIRECT_ANALYSIS))),
    ids=lambda entry: f"{entry.ticker}-{entry.alias}",
)
def test_every_sample_entry_supplies_the_inputs_its_strategy_requires(
    isolated_cli_settings: ProjectSettings, entry: SampleEntry
) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)

    build_selection(context, BY_ALIAS[entry.alias].method_id, entry.selection_fields())


def test_a_definition_that_misses_a_required_input_fails_the_build_with_the_sample_code(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "investment_analysis_engine.application.sample.SAMPLE_ENTRIES", (SampleEntry("JNJ", "graham-growth"),)
    )
    context = ApplicationContext(settings=isolated_cli_settings)

    with pytest.raises(SampleBuildFailedError) as caught:
        build_sample(context)

    assert caught.value.reason_code is FailureReasonCode.SAMPLE_BUILD_FAILED
    assert "invalid_parameter" not in str(caught.value)
    assert "definition is invalid" in str(caught.value)
