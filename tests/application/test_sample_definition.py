"""The sample definition's inputs are complete: every entry builds a selection with no network."""

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DEFINITION_VERSION,
    SAMPLE_DIRECT_ANALYSIS,
    SAMPLE_ENTRIES,
    SAMPLE_WATCHLIST_NAME,
    SampleEntry,
)
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.config import ProjectSettings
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


def test_the_definition_names_the_approved_entries_and_leaves_momentum_to_the_user() -> None:
    assert SAMPLE_DEFINITION_VERSION == 3
    assert [(entry.ticker, entry.alias, entry.as_of) for entry in SAMPLE_ENTRIES] == [
        ("MSFT", "fcf-growth", "2025-06-30"),
        ("KO", "graham-number", None),
        ("JNJ", "graham-growth", None),
        ("CVX", "piotroski", None),
    ]
    assert dict(SAMPLE_ENTRIES[2].inputs) == {"expected_growth": 5.3, "aaa_yield_override": 3.6}
    assert (SAMPLE_DIRECT_ANALYSIS.ticker, SAMPLE_DIRECT_ANALYSIS.alias) == ("MSFT", "piotroski")
    assert "momentum" not in {entry.alias for entry in (*SAMPLE_ENTRIES, SAMPLE_DIRECT_ANALYSIS)}
    assert SAMPLE_WATCHLIST_NAME.startswith("Sample")
