"""Environment mapping of the engine settings: prefix, letter case, and fail-closed validation."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from investment_analysis_engine.config import (
    ProjectSettings,
    declared_environment_names,
    describe_validation_error,
    environment_warnings,
)
from investment_analysis_engine.core.settings_error import SettingsEnvironmentError

_CASE_VARIANTS = ["IAN_DATA_DIR", "ian_data_dir", "Ian_Data_Dir"]


@pytest.fixture(autouse=True)
def clean_engine_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every engine and provider variable so each test sets exactly the names it exercises."""
    for name in list(os.environ):
        if name.lower().startswith("ian_") or name.lower() in {"data_dir", "sec_user_agent"}:
            monkeypatch.delenv(name)


def _replace_environment(monkeypatch: pytest.MonkeyPatch, variables: dict[str, str]) -> None:
    """Install a plain mapping as the environment, which can hold names differing only by case on any OS."""
    monkeypatch.setattr(os, "environ", variables)


def test_documented_spelling_is_honoured(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IAN_DATA_DIR", str(tmp_path / "documented"))

    assert ProjectSettings().data_dir == (tmp_path / "documented").resolve()


@pytest.mark.parametrize("spelling", _CASE_VARIANTS)
def test_any_letter_case_of_the_documented_name_is_honoured(
    spelling: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _replace_environment(monkeypatch, {spelling: str(tmp_path / "cased")})

    assert ProjectSettings().data_dir == (tmp_path / "cased").resolve()


def test_prefixed_names_are_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("Ian_Log_Level", "DEBUG")

    assert ProjectSettings().log_level == "DEBUG"


@pytest.mark.parametrize("unprefixed", ["DATA_DIR", "data_dir", "LOG_LEVEL", "VERSION"])
def test_unprefixed_names_are_not_read(unprefixed: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    defaults = ProjectSettings()
    monkeypatch.setenv(unprefixed, str(tmp_path / "ignored"))

    configured = ProjectSettings()

    assert configured.data_dir == defaults.data_dir
    assert configured.data_dir != (tmp_path / "ignored").resolve()


@pytest.mark.parametrize(
    "unknown",
    [
        "IAN_NO_SUCH_SETTING",
        "ian_datadir",
        "IAN_RELIABILITY_LIMITS__NO_SUCH_FIELD",
        "IAN_VERSION",
        "IAN_SEC_USER_AGENT",
        "IAN_LOG_FILE_NAME",
        "IAN_LOG_MAX_BYTES",
        "IAN_LOG_ROTATION_WHEN",
        "IAN_LOG_ROTATION_INTERVAL",
        "IAN_LOG_BACKUP_COUNT",
        "IAN_LOG_ENCODING",
    ],
)
def test_unknown_engine_variable_is_ignored_and_named_in_a_warning(
    unknown: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(unknown, "value")

    ProjectSettings()

    (warning,) = environment_warnings(os.environ, declared_environment_names(ProjectSettings))
    assert re.search(f"(?i){re.escape(unknown)}", warning)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("IAN_DATA_DIR", "ian_data_dir"),
        ("IAN_LOG_LEVEL", "ian_log_level"),
        ("SEC_USER_AGENT", "sec_user_agent"),
    ],
)
def test_variables_differing_only_by_case_fail_closed_naming_both(
    first: str, second: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _replace_environment(monkeypatch, {first: "1", second: "2"})

    with pytest.raises(SettingsEnvironmentError) as raised:
        ProjectSettings()

    assert first in str(raised.value)
    assert second in str(raised.value)


@pytest.mark.parametrize("spelling", ["SEC_USER_AGENT", "sec_user_agent", "Sec_User_Agent"])
def test_sec_user_agent_keeps_its_name_in_any_case(spelling: str, monkeypatch: pytest.MonkeyPatch) -> None:
    # A leftover MASSIVE_API_KEY from the removed integration is ignored, not rejected.
    _replace_environment(monkeypatch, {spelling: "Test Identity test@example.invalid", "MASSIVE_API_KEY": "retired"})

    assert ProjectSettings().sec_user_agent == "Test Identity test@example.invalid"


def test_invalid_value_is_described_by_variable_without_the_value(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ian_database_busy_timeout_ms", "not-a-number")
    with pytest.raises(ValidationError) as raised:
        ProjectSettings()

    message = describe_validation_error(raised.value, os.environ)

    assert message.startswith("Environment variable ")
    assert "DATABASE_BUSY_TIMEOUT_MS" in message.upper()
    assert "not-a-number" not in message
