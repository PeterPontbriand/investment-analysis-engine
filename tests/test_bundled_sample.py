"""The sample the engine ships: that the committed file is intact, current, small and readable by this engine.

These checks run offline on every pull request. A change to the sample definition, a migration or a stored run
document that stops the file opening or being read fails here, which is the prompt to prepare the sample again with
``python -m scripts.build_sample``. Its age is not checked here (``scripts.check_sample`` does that, for the release
workflow and a monthly schedule), so a pull request never fails for the date.
"""

import json
from pathlib import Path

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.runs import (
    _stored_run,
    get_run_overview,
    list_refreshes,
    list_runs,
    replay_run_text,
)
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DEFINITION_VERSION,
    SAMPLE_DIRECT_ANALYSIS,
    SAMPLE_ENTRIES,
    SAMPLE_WATCHLIST_NAME,
)
from investment_analysis_engine.application.watchlists import get_watchlist_by_id, list_watchlists
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.workspaces import (
    BUNDLE_DATABASE_NAME,
    BUNDLE_DESCRIPTION_NAME,
    BUNDLE_DIRECTORY,
    MAX_BUNDLE_BYTES,
    bundled_sample,
)
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategy_wiring import BY_ALIAS
from investment_analysis_engine.workspace.runs import RefreshQuery, RunQuery
from scripts.build_sample import yahoo_findings
from tests._sample_bundle import discard_sample_workspace, open_sample_workspace

TARGET_BYTES = 2_000_000
"""The size the file is expected to stay under; the hard limit is :data:`MAX_BUNDLE_BYTES`."""


def test_the_bundled_files_exist_and_the_description_matches_the_file() -> None:
    assert (BUNDLE_DIRECTORY / BUNDLE_DATABASE_NAME).is_file()
    assert (BUNDLE_DIRECTORY / "NOTICE").is_file()
    description = json.loads((BUNDLE_DIRECTORY / BUNDLE_DESCRIPTION_NAME).read_text(encoding="utf-8"))
    assert set(description) == {"definition_version", "built_on", "engine_version", "sha256"}
    assert bundled_sample().available is True


def test_the_bundled_sample_was_prepared_from_the_current_definition() -> None:
    assert bundled_sample().definition_version == SAMPLE_DEFINITION_VERSION


def test_the_bundled_sample_is_small() -> None:
    size = (BUNDLE_DIRECTORY / BUNDLE_DATABASE_NAME).stat().st_size
    assert size <= MAX_BUNDLE_BYTES
    assert size <= TARGET_BYTES, "the sample is over its 2 MB target; ask the project owner before shipping it"


def test_the_bundled_sample_opens_with_exactly_the_definitions_entries_and_every_run_reads(
    isolated_cli_settings: ProjectSettings,
) -> None:
    base = ApplicationContext(settings=isolated_cli_settings)
    context = open_sample_workspace(base)  # a copy, migrated to the current schema
    try:
        summaries = list_watchlists(context, limit=100, offset=0).summaries
        assert [item.display_name for item in summaries] == [SAMPLE_WATCHLIST_NAME]
        watchlist = get_watchlist_by_id(context, summaries[0].watchlist_id)
        assert [(entry.ticker, entry.selection.method_id) for entry in watchlist.entries] == [
            (entry.ticker, BY_ALIAS[entry.alias].method_id) for entry in SAMPLE_ENTRIES
        ]

        refreshes = list_refreshes(context, RefreshQuery()).summaries
        assert len(refreshes) == 1
        assert refreshes[0].run_count == len(SAMPLE_ENTRIES)
        assert {k: v for k, v in refreshes[0].outcome_counts.items() if v} == {"completed": len(SAMPLE_ENTRIES)}

        runs = list_runs(context, RunQuery(limit=100)).summaries
        assert len(runs) == len(SAMPLE_ENTRIES) + 1  # the refreshed entries and the saved analysis
        assert {run.outcome for run in runs} == {"completed"}  # no failed, unavailable or not applicable run
        direct = [run for run in runs if run.refresh_id is None]
        assert [(run.ticker, run.method_id) for run in direct] == [
            (SAMPLE_DIRECT_ANALYSIS.ticker, BY_ALIAS[SAMPLE_DIRECT_ANALYSIS.alias].method_id)
        ]
        for run in runs:
            assert _stored_run(context, run.analysis_run_id).analysis_run_id == run.analysis_run_id
            # Reading the record is not enough: the overview and the text decode the evidence, which fails for a run
            # stored under a result schema version that this engine no longer reads.
            assert get_run_overview(context, run.analysis_run_id).analysis_run_id == run.analysis_run_id
            assert replay_run_text(context, run.analysis_run_id, PresentationMode.CONCISE)
    finally:
        discard_sample_workspace(base)


def test_the_bundled_file_is_a_single_plain_database_file() -> None:
    names = sorted(path.name for path in Path(BUNDLE_DIRECTORY).iterdir() if path.name.startswith("sample.sqlite3"))
    assert names == [BUNDLE_DATABASE_NAME]  # no -wal, -shm or -journal file was committed


def test_the_bundled_file_holds_no_yahoo_finance_data() -> None:
    """The Yahoo terms allow personal use only, so the file every user receives holds none of its data."""
    assert yahoo_findings(BUNDLE_DIRECTORY / BUNDLE_DATABASE_NAME) == []
