"""The SEC identity: the owner's name and email, and the command line's SEC_USER_AGENT before them; no network."""

from dataclasses import replace
from pathlib import Path

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import build_provider_clients, build_sec_edgar_adapter
from investment_analysis_engine.application.sec_identity import (
    effective_sec_identity,
    sec_identity_configured,
    user_sec_identity,
)
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.users import set_name_and_email
from investment_analysis_engine.application.workspaces import use_own_workspace, use_sample
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError
from investment_analysis_engine.data.provider_checks import SecTransport, SecUnavailable
from tests._sample_bundle import write_test_bundle

pytestmark = pytest.mark.usefixtures("stub_yahoo_identity_metadata")

NAME = "Someone"
EMAIL = "someone@example.com"
IDENTITY = f"{NAME} {EMAIL}"
OTHER = "Another another@example.com"


def _context(settings: ProjectSettings, from_settings: str | None = None) -> ApplicationContext:
    return ApplicationContext(settings=settings.model_copy(update={"sec_user_agent": from_settings}))


def _set(settings: ProjectSettings, name: str = NAME, email: str = EMAIL) -> None:
    folder = settings.config_dir
    set_name_and_email(folder, load_store(folder).administrator().user_id, name, email)


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


def test_with_nothing_set_no_identity_is_configured_and_no_store_is_created(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings)

    assert effective_sec_identity(context) is None
    assert sec_identity_configured(context) is False
    assert not isolated_cli_settings.config_dir.exists() or not any(isolated_cli_settings.config_dir.iterdir())


def test_the_identity_is_the_owners_name_and_email(isolated_cli_settings: ProjectSettings) -> None:
    _set(isolated_cli_settings)

    context = _context(isolated_cli_settings)

    assert user_sec_identity(context) == IDENTITY
    assert effective_sec_identity(context) == IDENTITY
    assert sec_identity_configured(context) is True


def test_the_command_line_puts_sec_user_agent_first_and_a_server_never_reads_it(
    isolated_cli_settings: ProjectSettings,
) -> None:
    _set(isolated_cli_settings)
    command_line = _context(isolated_cli_settings, f"  {OTHER}  ")
    server = replace(command_line, environment_sec_identity=False)

    assert effective_sec_identity(command_line) == OTHER
    assert effective_sec_identity(server) == IDENTITY


def test_a_server_without_the_users_values_has_no_identity_even_with_sec_user_agent(
    isolated_cli_settings: ProjectSettings,
) -> None:
    server = replace(_context(isolated_cli_settings, OTHER), environment_sec_identity=False)

    assert effective_sec_identity(server) is None


def test_a_blank_value_from_the_settings_is_not_an_identity(isolated_cli_settings: ProjectSettings) -> None:
    assert effective_sec_identity(_context(isolated_cli_settings, "   ")) is None


def test_the_provider_composition_uses_the_users_identity_and_names_the_way_to_set_it(
    isolated_cli_settings: ProjectSettings,
) -> None:
    context = _context(isolated_cli_settings)
    with pytest.raises(AnalysisConfigurationError, match=r"ian user set.*SEC_USER_AGENT"):
        build_sec_edgar_adapter(context)
    assert isinstance(build_provider_clients(context).sec, SecUnavailable)

    _set(isolated_cli_settings)

    assert isinstance(build_provider_clients(context).sec, SecTransport)
    assert build_sec_edgar_adapter(context) is not None


def test_the_sample_workspace_does_not_change_the_identity(
    isolated_cli_settings: ProjectSettings, bundled_sample_directory: Path, tmp_path: Path
) -> None:
    write_test_bundle(bundled_sample_directory, tmp_path, "Shipped sample")
    context = _context(isolated_cli_settings)
    _set(isolated_cli_settings)
    use_sample(context)

    assert effective_sec_identity(context) == IDENTITY
    _set(isolated_cli_settings, "Another", "another@example.com")
    use_own_workspace(context)
    assert effective_sec_identity(context) == OTHER


def test_reading_the_identity_writes_nothing(isolated_cli_settings: ProjectSettings) -> None:
    _set(isolated_cli_settings)
    context = _context(isolated_cli_settings)
    before = {path: path.stat().st_mtime_ns for path in isolated_cli_settings.config_dir.rglob("*")}

    effective_sec_identity(context)

    assert {path: path.stat().st_mtime_ns for path in isolated_cli_settings.config_dir.rglob("*")} == before
