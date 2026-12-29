"""Focused tests for application settings used by user-facing runtime setup."""

import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from investment_analysis_engine.config import ProjectSettings
from scripts.repository_root import REPOSITORY_ROOT


@pytest.fixture(autouse=True)
def isolate_persistence_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "IAN_CONFIG_DIR",
        "IAN_DATA_DIR",
        "IAN_LOG_DIR",
        "IAN_DATABASE_URL",
        "IAN_DATABASE_BUSY_TIMEOUT_MS",
        "IAN_HISTORICAL_CACHE_TTL_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)


def test_project_settings_reads_sec_user_agent_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    declared_identity = "investment-analysis-engine-test test@example.invalid"
    monkeypatch.setenv("SEC_USER_AGENT", declared_identity)

    configured = ProjectSettings()

    assert configured.sec_user_agent == declared_identity


def test_database_defaults_follow_the_data_directory(tmp_path: Path) -> None:
    configured = ProjectSettings(data_dir=tmp_path / "data")

    assert configured.data_dir == (tmp_path / "data").resolve()
    assert (
        make_url(configured.database_url).database
        == ((tmp_path / "data").resolve() / "investment-analysis-engine.sqlite3").as_posix()
    )
    assert configured.database_busy_timeout_ms == 5_000
    assert configured.historical_cache_ttl_seconds == 3_600
    assert not (tmp_path / "data").exists()


def test_database_environment_override_ignores_cwd(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database = tmp_path / "database files" / "custom.sqlite3"
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite+pysqlite:///{database.as_posix()}")
    monkeypatch.setenv("IAN_DATABASE_BUSY_TIMEOUT_MS", "1200")
    monkeypatch.setenv("IAN_HISTORICAL_CACHE_TTL_SECONDS", "90.5")

    configured = ProjectSettings()

    url = make_url(configured.database_url)
    assert url.drivername == "sqlite+pysqlite"
    assert url.database == database.resolve().as_posix()
    assert configured.database_busy_timeout_ms == 1_200
    assert configured.historical_cache_ttl_seconds == 90.5


def test_absolute_database_override_is_preserved(tmp_path: Path) -> None:
    database_path = tmp_path / "override.sqlite3"
    configured = ProjectSettings(database_url=f"sqlite:///{database_path.as_posix()}")

    assert make_url(configured.database_url).database == database_path.as_posix()
    assert not database_path.exists()


@pytest.mark.parametrize("database_url", ["sqlite://", "sqlite:///:memory:"])
def test_explicit_memory_database_urls_are_preserved(database_url: str) -> None:
    assert ProjectSettings(database_url=database_url).database_url == database_url


@pytest.mark.parametrize(
    "database_url",
    [
        "",
        "not-a-url",
        "postgresql:///data",
        "sqlite+aiosqlite:///data",
        "sqlite://host/data",
        "sqlite:///data?timeout=0",
        "sqlite:///file:data",
    ],
)
def test_invalid_or_unsupported_database_urls_are_rejected(database_url: str) -> None:
    with pytest.raises(ValidationError):
        ProjectSettings(database_url=database_url)


@pytest.mark.parametrize("timeout", ["0", "-1", "1.5", "2147483648", "nan", "inf"])
def test_invalid_busy_timeout_is_rejected(timeout: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IAN_DATABASE_BUSY_TIMEOUT_MS", timeout)
    with pytest.raises(ValidationError):
        ProjectSettings()


@pytest.mark.parametrize("ttl", [-1.0, float("nan"), float("inf")])
def test_invalid_historical_ttl_is_rejected(ttl: float) -> None:
    with pytest.raises(ValidationError):
        ProjectSettings(historical_cache_ttl_seconds=ttl)


@pytest.mark.parametrize("ttl", [None, 0.0])
def test_disabled_and_zero_historical_ttl_are_supported(ttl: float | None) -> None:
    assert ProjectSettings(historical_cache_ttl_seconds=ttl).historical_cache_ttl_seconds == ttl


def test_import_does_not_create_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    database_path = tmp_path / "database/not-created.sqlite3"
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite:///{database_path.as_posix()}")
    monkeypatch.setenv("IAN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("IAN_LOG_DIR", str(tmp_path / "logs"))
    result = subprocess.run(
        [sys.executable, "-c", "import investment_analysis_engine.config"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert not database_path.parent.exists()
    assert not any((tmp_path / name).exists() for name in ("data", "logs"))


# --- Windows path anchoring guard -------------------------------------------------------------

_PARTLY_ANCHORED = [
    ("config_dir", Path("/e/Source/x"), "config_dir path '/e/Source/x' has a root but no drive letter"),
    ("data_dir", Path("/e/Source/x"), "data_dir path '/e/Source/x' has a root but no drive letter"),
    ("log_dir", Path("/e/Source/x"), "log_dir path '/e/Source/x' has a root but no drive letter"),
    ("data_dir", Path("E:data"), "data_dir path 'E:data' has a drive letter but no root"),
    (
        "database_url",
        "sqlite:////e/Source/x.sqlite3",
        "database_url path '/e/Source/x.sqlite3' has a root but no drive letter",
    ),
    ("database_url", "sqlite:///E:data/x.sqlite3", "database_url path 'E:data/x.sqlite3' has a drive letter"),
    (
        "database_url",
        "sqlite+pysqlite:////e/Source/x.sqlite3",
        "database_url path '/e/Source/x.sqlite3' has a root but no drive letter",
    ),
]


@pytest.fixture
def windows_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    """Apply the Windows path rule on any operating system."""
    monkeypatch.setattr("investment_analysis_engine.config.paths.is_windows", lambda: True)
    for name in ("IAN_CONFIG_DIR", "IAN_DATA_DIR", "IAN_LOG_DIR", "IAN_DATABASE_URL"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.usefixtures("windows_rules")
@pytest.mark.parametrize(("field", "value", "message"), _PARTLY_ANCHORED)
def test_partly_anchored_paths_are_rejected_on_windows(field: str, value: object, message: str) -> None:
    # Only the value under test is set: under the Windows rule a real POSIX absolute path such as
    # tmp_path is itself partly anchored, so it must not be fed through a checked setting.
    with pytest.raises(ValidationError, match=re.escape(message)):
        ProjectSettings.model_validate({field: value})


@pytest.mark.usefixtures("windows_rules")
@pytest.mark.parametrize(("field", "value", "message"), _PARTLY_ANCHORED)
def test_partly_anchored_paths_are_rejected_from_the_environment(
    field: str, value: object, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(f"IAN_{field.upper()}", str(value))
    with pytest.raises(ValidationError, match=re.escape(message)):
        ProjectSettings()


@pytest.mark.parametrize(("field", "value", "message"), _PARTLY_ANCHORED)
def test_partly_anchored_paths_are_not_reported_as_partly_anchored_off_windows(
    field: str, value: object, message: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Off Windows a rooted path is absolute; a drive-letter path with no root is a relative path and is rejected."""
    del message
    monkeypatch.setattr("investment_analysis_engine.config.paths.is_windows", lambda: False)
    if "E:data" in str(value):
        with pytest.raises(ValidationError, match="must be an absolute path"):
            ProjectSettings.model_validate({field: value})
    else:
        ProjectSettings.model_validate({field: value})


@pytest.mark.usefixtures("windows_rules")
def test_a_rejected_path_creates_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValidationError):
        ProjectSettings(database_url="sqlite:////e/Source/x/y.sqlite3")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.usefixtures("windows_rules")
@pytest.mark.parametrize(
    "database_url",
    [
        "sqlite:///E:/Source/x.sqlite3",
        "sqlite:///E:\\Source\\x.sqlite3",
        "sqlite://",
        "sqlite:///:memory:",
    ],
)
def test_qualified_and_memory_database_urls_are_accepted_on_windows(database_url: str) -> None:
    assert ProjectSettings(database_url=database_url).database_url


@pytest.mark.usefixtures("windows_rules")
def test_defaults_are_accepted_on_windows() -> None:
    """The derived default paths are not user-set, so the guard does not check them on any OS."""
    assert ProjectSettings().database_url


@pytest.mark.parametrize("field", ["config_dir", "data_dir", "log_dir"])
def test_relative_directories_are_rejected(field: str) -> None:
    with pytest.raises(ValidationError, match=f"{field} path 'my logs' must be an absolute path"):
        ProjectSettings.model_validate({field: Path("my logs")})


@pytest.mark.parametrize("field", ["config_dir", "data_dir", "log_dir"])
def test_absolute_directories_are_preserved(field: str, tmp_path: Path) -> None:
    target = tmp_path / "abs folder"

    configured = ProjectSettings.model_validate({field: target})

    assert getattr(configured, field) == target.resolve()


@pytest.mark.skipif(sys.platform != "win32", reason="exercises the real Windows path rules")
@pytest.mark.parametrize("database_url", ["sqlite:////e/Source/x.sqlite3", "sqlite:///E:data/x.sqlite3"])
def test_partly_anchored_database_url_is_rejected_by_real_windows_rules(
    database_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValidationError, match="Windows would"):
        ProjectSettings(database_url=database_url)
    assert list(tmp_path.iterdir()) == []


def test_provider_check_settings_default_to_on_and_ten_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IAN_PROVIDER_CHECK", raising=False)
    monkeypatch.delenv("IAN_PROVIDER_CHECK_TIMEOUT_SECONDS", raising=False)

    configured = ProjectSettings()

    assert configured.provider_check is True
    assert configured.provider_check_timeout_seconds == 10.0


def test_provider_check_settings_are_read_from_ian_prefixed_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IAN_PROVIDER_CHECK", "false")
    monkeypatch.setenv("IAN_PROVIDER_CHECK_TIMEOUT_SECONDS", "4.5")

    configured = ProjectSettings()

    assert configured.provider_check is False
    assert configured.provider_check_timeout_seconds == 4.5


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "61", "ten"])
def test_provider_check_timeout_rejects_a_value_that_is_not_a_positive_bounded_number(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("IAN_PROVIDER_CHECK_TIMEOUT_SECONDS", value)

    with pytest.raises(ValidationError):
        ProjectSettings()


def test_the_suite_turns_the_provider_check_off_in_one_place() -> None:
    """tests/conftest.py sets the variable before any import, so the settings every command reads have it off."""
    # The process-wide settings the commands read.
    from investment_analysis_engine.config import settings  # noqa: PLC0415

    assert settings.provider_check is False


def test_the_test_only_refresh_delay_is_off_by_default_and_needs_an_explicit_data_folder(tmp_path: Path) -> None:
    assert ProjectSettings().test_only_refresh_entry_delay_seconds == 0
    with pytest.raises(ValidationError, match="data_dir or database_url"):
        ProjectSettings(test_only_refresh_entry_delay_seconds=1)
    assert (
        ProjectSettings(
            test_only_refresh_entry_delay_seconds=1, data_dir=tmp_path
        ).test_only_refresh_entry_delay_seconds
        == 1
    )
    with pytest.raises(ValidationError):
        ProjectSettings(test_only_refresh_entry_delay_seconds=61, data_dir=tmp_path)


def test_the_test_only_refresh_delay_is_read_from_its_environment_variable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("IAN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("IAN_TEST_ONLY_REFRESH_ENTRY_DELAY_SECONDS", "2")
    assert ProjectSettings().test_only_refresh_entry_delay_seconds == 2


def test_backup_check_settings_default_to_on_weekly_and_three_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("IAN_BACKUP_CHECK_ENABLED", "IAN_BACKUP_CHECK_INTERVAL_DAYS", "IAN_BACKUP_CHECKS_PER_RUN"):
        monkeypatch.delenv(name, raising=False)

    configured = ProjectSettings()

    assert configured.backup_check_enabled is True
    assert configured.backup_check_interval_days == 7
    assert configured.backup_checks_per_run == 3


def test_backup_check_settings_are_read_from_ian_prefixed_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IAN_BACKUP_CHECK_ENABLED", "false")
    monkeypatch.setenv("IAN_BACKUP_CHECK_INTERVAL_DAYS", "1")
    monkeypatch.setenv("IAN_BACKUP_CHECKS_PER_RUN", "10")

    configured = ProjectSettings()

    assert configured.backup_check_enabled is False
    assert configured.backup_check_interval_days == 1
    assert configured.backup_checks_per_run == 10


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("IAN_BACKUP_CHECK_INTERVAL_DAYS", "0"),
        ("IAN_BACKUP_CHECK_INTERVAL_DAYS", "weekly"),
        ("IAN_BACKUP_CHECKS_PER_RUN", "0"),
        ("IAN_BACKUP_CHECKS_PER_RUN", "-2"),
    ],
)
def test_backup_check_settings_reject_a_value_that_is_not_a_positive_whole_number(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        ProjectSettings()
