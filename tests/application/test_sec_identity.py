"""The SEC identity operations: reading order, storing, clearing, validation and the workspaces; no network."""

from pathlib import Path

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import build_provider_clients, build_sec_edgar_adapter
from investment_analysis_engine.application.sec_identity import (
    MAX_IDENTITY_LENGTH,
    SecIdentitySource,
    build_sec_identity_document,
    clear_sec_identity,
    effective_sec_identity,
    sec_identity_status,
    set_sec_identity,
    validate_sec_identity,
)
from investment_analysis_engine.application.workspaces import use_own_workspace, use_sample
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError, InvalidParameterError
from investment_analysis_engine.data.provider_checks import SecTransport, SecUnavailable
from investment_analysis_engine.data.repositories.sec_identity import read_stored_identity
from tests._sample_bundle import write_test_bundle

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

IDENTITY = "Someone someone@example.com"
OTHER = "Another another@example.com"


def _context(settings: ProjectSettings, from_settings: str | None = None) -> ApplicationContext:
    return ApplicationContext(settings=settings.model_copy(update={"sec_user_agent": from_settings}))


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


def test_with_nothing_set_no_identity_is_configured(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)

    status = sec_identity_status(context)

    assert (status.source, status.stored, status.configured) == (SecIdentitySource.NONE, None, False)
    assert effective_sec_identity(context) is None


def test_a_value_from_the_settings_is_named_by_where_it_came_from(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _context(isolated_cli_settings, f"  {IDENTITY}  ")

    from_file = sec_identity_status(context)
    monkeypatch.setenv("sec_user_agent", IDENTITY)
    from_environment = sec_identity_status(context)

    assert (from_file.source, from_file.stored) == (SecIdentitySource.SETTINGS_FILE, None)
    assert (from_environment.source, from_environment.stored) == (SecIdentitySource.ENVIRONMENT, None)
    assert effective_sec_identity(context) == IDENTITY


def test_a_value_the_settings_folders_file_put_in_the_environment_is_a_settings_file_value(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _context(isolated_cli_settings, IDENTITY)
    monkeypatch.setenv("SEC_USER_AGENT", IDENTITY)  # what loading the file does to the process environment

    monkeypatch.setattr("investment_analysis_engine.application.sec_identity.DOTENV_SUPPLIED_NAMES", frozenset())
    assert sec_identity_status(context).source is SecIdentitySource.ENVIRONMENT
    monkeypatch.setattr(
        "investment_analysis_engine.application.sec_identity.DOTENV_SUPPLIED_NAMES", frozenset({"SEC_USER_AGENT"})
    )
    assert sec_identity_status(context).source is SecIdentitySource.SETTINGS_FILE


def test_a_blank_value_from_the_settings_is_not_an_identity(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings, "   ")

    assert sec_identity_status(context).source is SecIdentitySource.NONE
    assert effective_sec_identity(context) is None


def test_a_stored_identity_comes_first_survives_a_new_context_and_is_trimmed(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings, OTHER)

    status = set_sec_identity(context, f"  {IDENTITY}\t")

    assert (status.source, status.stored) == (SecIdentitySource.STORED, IDENTITY)
    fresh = _context(isolated_cli_settings, OTHER)
    assert sec_identity_status(fresh).stored == IDENTITY
    assert effective_sec_identity(fresh) == IDENTITY
    assert read_stored_identity(fresh.settings) == IDENTITY


def test_storing_again_replaces_the_identity(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    set_sec_identity(context, IDENTITY)

    set_sec_identity(context, OTHER)

    assert sec_identity_status(context).stored == OTHER


def test_clearing_makes_the_settings_apply_again_and_clearing_nothing_is_not_an_error(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings, OTHER)
    set_sec_identity(context, IDENTITY)

    cleared = clear_sec_identity(context)
    again = clear_sec_identity(context)

    assert (cleared.source, cleared.stored) == (SecIdentitySource.SETTINGS_FILE, None)
    assert again == cleared
    assert effective_sec_identity(context) == OTHER


def test_the_document_holds_the_stored_value_and_never_one_from_the_settings(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings, OTHER)

    outside = build_sec_identity_document(sec_identity_status(context)).model_dump()
    stored = build_sec_identity_document(set_sec_identity(context, IDENTITY)).model_dump()

    assert outside == {"schema_version": 1, "configured": True, "source": "settings_file", "identity": None}
    assert stored == {"schema_version": 1, "configured": True, "source": "stored", "identity": IDENTITY}


def test_reading_a_database_that_does_not_exist_yet_finds_nothing_and_creates_nothing(
    isolated_cli_settings: ProjectSettings,
) -> None:
    assert read_stored_identity(isolated_cli_settings) is None
    assert sec_identity_status(_context(isolated_cli_settings)).source is SecIdentitySource.NONE


@pytest.mark.parametrize(
    "identity", ["", "   ", "a" * (MAX_IDENTITY_LENGTH + 1), "Name\nname@example.com", "Name\x00x"]
)
def test_an_identity_that_cannot_be_sent_is_refused_without_showing_it(
    isolated_cli_settings: ProjectSettings, identity: str
) -> None:
    context = _context(isolated_cli_settings)

    with pytest.raises(InvalidParameterError) as caught:
        set_sec_identity(context, identity)

    assert caught.value.parameters == ("identity",)
    assert identity.strip() == "" or identity.strip() not in str(caught.value)
    assert sec_identity_status(context).stored is None


def test_the_longest_identity_is_accepted_and_the_parameter_is_named_as_the_caller_spells_it() -> None:
    assert validate_sec_identity("a" * MAX_IDENTITY_LENGTH, parameter="IDENTITY") == "a" * MAX_IDENTITY_LENGTH
    with pytest.raises(InvalidParameterError) as caught:
        validate_sec_identity("", parameter="IDENTITY")
    assert caught.value.parameters == ("IDENTITY",)


def test_the_provider_composition_uses_the_stored_identity_and_names_every_route_when_there_is_none(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings)
    with pytest.raises(AnalysisConfigurationError, match=r"ian sec-identity set.*SEC_USER_AGENT"):
        build_sec_edgar_adapter(context)
    assert isinstance(build_provider_clients(context).sec, SecUnavailable)

    set_sec_identity(context, IDENTITY)

    clients = build_provider_clients(context)
    assert isinstance(clients.sec, SecTransport)
    assert build_sec_edgar_adapter(context) is not None


def test_the_sample_workspace_neither_hides_nor_receives_the_identity(
    isolated_cli_settings: ProjectSettings, bundled_sample_directory: Path, tmp_path: Path
) -> None:
    write_test_bundle(bundled_sample_directory, tmp_path, "Shipped sample")
    context = _context(isolated_cli_settings)
    set_sec_identity(context, IDENTITY)
    use_sample(context)

    assert effective_sec_identity(context) == IDENTITY  # the shipped sample holds none, so the user's still applies
    set_sec_identity(context, OTHER)
    use_own_workspace(context)
    assert effective_sec_identity(context) == OTHER


def test_the_database_file_is_not_touched_by_reading(isolated_cli_settings: ProjectSettings) -> None:
    context = _context(isolated_cli_settings)
    set_sec_identity(context, IDENTITY)
    files = sorted(path.name for path in Path(isolated_cli_settings.data_dir).rglob("*") if path.is_file())

    sec_identity_status(context)
    effective_sec_identity(context)

    assert sorted(path.name for path in Path(isolated_cli_settings.data_dir).rglob("*") if path.is_file()) == files
