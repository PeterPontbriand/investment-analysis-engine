"""The sample workspace operations: build, open, leave and remove, with fake providers and no network."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.runs import list_runs
from investment_analysis_engine.application.sample import SampleBuildFailedError, build_sample
from investment_analysis_engine.application.sample_builds import SampleBuilds
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DEFINITION_VERSION,
    SAMPLE_ENTRIES,
    SAMPLE_WATCHLIST_NAME,
    SampleEntry,
)
from investment_analysis_engine.application.watchlists import create_watchlist, list_watchlists
from investment_analysis_engine.application.workspaces import (
    SampleActiveError,
    SampleState,
    remove_sample,
    sample_status,
    use_own_workspace,
    use_sample,
    workspace_status,
)
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories.workspaces import (
    SampleNotBuiltError,
    WorkspaceKind,
    active_workspace,
    commit_build,
    sample_files,
    settings_for_build,
)
from investment_analysis_engine.workspace.runs import RunQuery
from tests.application._refresh_fakes import FakeRuns, Probe, fakes

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

_ENTRIES = (SampleEntry("AAPL", "momentum"), SampleEntry("MSFT", "momentum", as_of="2025-06-30"))


@contextmanager
def _fake_providers(runs: FakeRuns | None = None) -> Iterator[FakeRuns]:
    """Replace every provider the build reaches: the refresh's and the saved analysis' run functions and probes."""
    with fakes(Probe(), runs) as chosen:

        def runner(_selection: object) -> FakeRuns:
            return chosen

        with (
            patch("investment_analysis_engine.application.analysis.analysis_runner_for", runner),
            patch("investment_analysis_engine.application.analysis.build_provider_probe", return_value=Probe()),
        ):
            yield chosen


@pytest.fixture(autouse=True)
def small_definition(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shrink the sample to two Momentum entries, the one strategy the fakes can run."""
    monkeypatch.setattr("investment_analysis_engine.application.sample.SAMPLE_ENTRIES", _ENTRIES)
    monkeypatch.setattr("investment_analysis_engine.application.sample.SAMPLE_BUILD_STEPS", len(_ENTRIES) + 1)
    monkeypatch.setattr("investment_analysis_engine.application.sample_builds.SAMPLE_BUILD_STEPS", len(_ENTRIES) + 1)
    monkeypatch.setattr(
        "investment_analysis_engine.application.sample.SAMPLE_DIRECT_ANALYSIS", SampleEntry("AAPL", "momentum")
    )


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    return ApplicationContext(settings=isolated_cli_settings)


def _tables(path: Path) -> dict[str, list[tuple[object, ...]]]:
    """Every table of a database but the workspace record, as sorted rows."""
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        names = [
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
            if row[0] != "workspace_state"
        ]
        return {name: sorted(connection.execute(f"SELECT * FROM {name}").fetchall(), key=repr) for name in names}
    finally:
        connection.close()


def _own_database(context: ApplicationContext) -> Path:
    files = sample_files(context.settings)
    assert files is not None
    return files.directory / f"{files.stem}.sqlite3"


def test_the_default_definition_names_known_strategies_and_pins_one_entry_to_the_past() -> None:
    assert len(SAMPLE_ENTRIES) == 6
    assert SAMPLE_ENTRIES[1].as_of == "2025-06-30"
    assert {entry.alias for entry in SAMPLE_ENTRIES} == {
        "momentum",
        "fcf-growth",
        "graham-number",
        "graham-growth",
        "piotroski",
    }
    assert SAMPLE_WATCHLIST_NAME.startswith("Sample")


def test_a_new_users_workspace_is_their_own_and_the_sample_is_absent(context: ApplicationContext) -> None:
    status = workspace_status(context)
    assert status.active is WorkspaceKind.USER
    assert (status.sample.state, status.sample.definition_version) == (SampleState.ABSENT, None)
    assert status.sample.current_definition_version == SAMPLE_DEFINITION_VERSION


def test_a_build_makes_the_pristine_sample_with_its_watchlist_refresh_and_saved_analysis(
    context: ApplicationContext,
) -> None:
    steps: list[tuple[int, int]] = []
    with _fake_providers():
        build_sample(context, lambda done, total: steps.append((done, total)))

    assert steps[0] == (0, 3)
    assert steps[-1] == (3, 3)
    assert sample_status(context).state is SampleState.READY
    use_sample(context)
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST_NAME]
    runs = list_runs(context, RunQuery()).summaries
    assert len(runs) == 3  # two refreshed entries and the saved analysis
    assert len({run.refresh_id for run in runs} - {None}) == 1  # the refresh's runs share one refresh


def test_a_build_never_opens_the_users_database(context: ApplicationContext) -> None:
    create_watchlist(context, "Mine")
    before = _tables(_own_database(context))
    with _fake_providers():
        build_sample(context)
    assert _tables(_own_database(context)) == before


def test_a_failed_build_leaves_no_pristine_sample_and_no_file_and_names_no_path(
    context: ApplicationContext, tmp_path: Path
) -> None:
    with _fake_providers(FakeRuns(raising=frozenset({"MSFT"}))), pytest.raises(SampleBuildFailedError) as caught:
        build_sample(context)

    assert str(tmp_path) not in str(caught.value)
    assert sample_status(context).state is SampleState.ABSENT
    assert sorted(item.name for item in tmp_path.iterdir() if "sample" in item.name) == []


def test_a_build_with_a_failed_input_does_not_become_the_sample(context: ApplicationContext) -> None:
    with _fake_providers(FakeRuns(failing=frozenset({"MSFT"}))), pytest.raises(SampleBuildFailedError):
        build_sample(context)
    assert sample_status(context).state is SampleState.ABSENT


def test_opening_the_sample_works_on_a_copy_and_leaving_leaves_the_users_workspace_unchanged(
    context: ApplicationContext,
) -> None:
    create_watchlist(context, "Mine")
    with _fake_providers():
        build_sample(context)
    before = _tables(_own_database(context))

    use_sample(context)
    assert active_workspace(context.settings) is WorkspaceKind.SAMPLE
    create_watchlist(context, "Added in the sample")
    assert sorted(item.display_name for item in list_watchlists(context)) == sorted(
        [SAMPLE_WATCHLIST_NAME, "Added in the sample"]
    )

    use_own_workspace(context)
    assert active_workspace(context.settings) is WorkspaceKind.USER
    assert [item.display_name for item in list_watchlists(context)] == ["Mine"]
    assert _tables(_own_database(context)) == before


def test_opening_twice_in_a_row_starts_from_the_same_pristine_sample_each_time(context: ApplicationContext) -> None:
    with _fake_providers():
        build_sample(context)
    use_sample(context)
    create_watchlist(context, "Added in the sample")
    use_sample(context)  # already active: a reset
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST_NAME]
    use_own_workspace(context)
    use_sample(context)
    assert [item.display_name for item in list_watchlists(context)] == [SAMPLE_WATCHLIST_NAME]


def test_the_pristine_sample_is_never_changed_by_working_in_the_sample(context: ApplicationContext) -> None:
    with _fake_providers():
        build_sample(context)
    files = sample_files(context.settings)
    assert files is not None
    before = files.pristine.read_bytes()
    use_sample(context)
    create_watchlist(context, "Added in the sample")
    use_own_workspace(context)
    assert files.pristine.read_bytes() == before


def test_opening_the_sample_before_it_is_built_is_refused_and_changes_nothing(context: ApplicationContext) -> None:
    with pytest.raises(SampleNotBuiltError):
        use_sample(context)
    assert active_workspace(context.settings) is WorkspaceKind.USER


def test_the_sample_cannot_be_removed_while_active_and_removal_leaves_the_working_copy_alone(
    context: ApplicationContext,
) -> None:
    with _fake_providers():
        build_sample(context)
    use_sample(context)
    with pytest.raises(SampleActiveError):
        remove_sample(context)
    assert sample_status(context).state is SampleState.READY
    use_own_workspace(context)
    remove_sample(context)
    assert sample_status(context).state is SampleState.ABSENT
    remove_sample(context)  # removing an absent sample is not an error


def test_a_sample_built_from_an_older_definition_is_outdated_but_can_still_be_opened(
    context: ApplicationContext,
) -> None:
    build_settings, path = settings_for_build(context.settings)
    database_context = ApplicationContext(settings=build_settings)
    create_watchlist(database_context, "Old sample")
    commit_build(context.settings, path, SAMPLE_DEFINITION_VERSION + 1)

    status = sample_status(context)
    assert (status.state, status.definition_version) == (SampleState.OUTDATED, SAMPLE_DEFINITION_VERSION + 1)
    use_sample(context)
    assert [item.display_name for item in list_watchlists(context)] == ["Old sample"]


def test_an_older_schema_in_the_pristine_sample_is_upgraded_in_the_working_copy(context: ApplicationContext) -> None:
    build_settings, path = settings_for_build(context.settings)
    database_context = ApplicationContext(settings=build_settings)
    create_watchlist(database_context, "Old sample")
    connection = sqlite3.connect(path)
    try:
        connection.execute("DROP TABLE workspace_state")
        connection.execute("DROP TABLE sec_identity")
        connection.execute("UPDATE alembic_version SET version_num = '0007_company_about'")
        connection.commit()
    finally:
        connection.close()
    commit_build(context.settings, path, SAMPLE_DEFINITION_VERSION)

    use_sample(context)  # the copy is upgraded to the current schema, so every operation works on it
    assert [item.display_name for item in list_watchlists(context)] == ["Old sample"]


def test_a_failed_rebuild_leaves_the_earlier_sample_ready_and_openable(context: ApplicationContext) -> None:
    with _fake_providers():
        build_sample(context)
    with _fake_providers(FakeRuns(raising=frozenset({"AAPL"}))), pytest.raises(SampleBuildFailedError):
        build_sample(context)
    assert sample_status(context, failed=True).state is SampleState.READY
    use_sample(context)


def test_a_failed_build_is_the_state_only_when_no_sample_is_stored(context: ApplicationContext) -> None:
    assert sample_status(context, failed=True).state is SampleState.FAILED


def test_a_build_with_no_file_backed_database_is_a_failed_build_with_its_own_code() -> None:
    memory = ApplicationContext(settings=ProjectSettings(database_url="sqlite:///:memory:"))
    with pytest.raises(SampleBuildFailedError, match="no file-backed database"):
        build_sample(memory)


def test_a_build_thread_that_cannot_start_leaves_no_running_build(context: ApplicationContext) -> None:
    builds = SampleBuilds()
    with (
        patch("threading.Thread.start", side_effect=RuntimeError("can't start new thread")),
        pytest.raises(RuntimeError),
    ):
        builds.start(context)
    assert not builds.is_running()
    assert builds.view() is None
