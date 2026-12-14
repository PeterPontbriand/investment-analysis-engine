"""The per-user folders, the environment overrides, and the .env file of the settings folder."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import platformdirs
import pytest
from pydantic import ValidationError

from investment_analysis_engine.config import (
    DATABASE_FILE_NAME,
    ProjectSettings,
    declared_environment_names,
    describe_validation_error,
    environment_warnings,
    load_user_dotenv,
    names_supplied_by_dotenv,
)
from investment_analysis_engine.config.user_folders import (
    APPLICATION_FOLDER_NAME,
    resolve_settings_folder,
    user_data_folder,
    user_log_folder,
    user_settings_folder,
)
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.core.settings_error import SettingsEnvironmentError
from scripts.repository_root import REPOSITORY_ROOT

_OVERRIDES = (
    "IAN_CONFIG_DIR",
    "IAN_DATA_DIR",
    "IAN_LOG_DIR",
    "IAN_DATABASE_URL",
)


@pytest.fixture
def no_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove every folder override, so the defaults show; the suite's session folders are restored afterwards."""
    for name in _OVERRIDES:
        monkeypatch.delenv(name, raising=False)


@dataclass
class PlatformFolders:
    """Stand-ins for the three ``platformdirs`` functions: folders under a test folder, and the calls received.

    Which folder each platform's convention gives is ``platformdirs``' own responsibility, so no test here reads the
    real environment or profile (``APPDATA``, ``LOCALAPPDATA``, ``~/Library``): that would make a result depend on the
    machine's state, such as a packaged application's redirected copy of the profile.
    """

    root: Path
    calls: dict[str, tuple[tuple[object, ...], dict[str, object]]] = field(default_factory=dict)

    def folder(self, kind: str) -> Path:
        """Return the folder the stand-in answers for ``kind``."""
        return self.root / kind

    def stand_in(self, kind: str) -> Callable[..., str]:
        """Return a function that records its arguments and answers the folder of ``kind``."""

        def answer(*args: object, **kwargs: object) -> str:
            self.calls[kind] = (args, kwargs)
            return str(self.folder(kind))

        return answer


@pytest.fixture
def platform_folders(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> PlatformFolders:
    """Replace the three ``platformdirs`` functions that ``user_folders`` calls with folders under ``tmp_path``."""
    folders = PlatformFolders(tmp_path / "platform")
    monkeypatch.setattr(platformdirs, "user_config_dir", folders.stand_in("config"))
    monkeypatch.setattr(platformdirs, "user_data_dir", folders.stand_in("data"))
    monkeypatch.setattr(platformdirs, "user_log_dir", folders.stand_in("log"))
    return folders


def _same(left: Path, right: Path) -> bool:
    """Compare two folders by where they really are.

    The settings resolve their paths, and a folder that exists in the real profile may be a link or a redirected
    location (a packaged application's local cache), which a string comparison of the unresolved path calls different.
    """
    return os.path.normcase(str(left.resolve())) == os.path.normcase(str(right.resolve()))


def test_the_test_anchors_are_the_repository_and_package_roots() -> None:
    assert (REPOSITORY_ROOT / "pyproject.toml").is_file()
    assert (PACKAGE_ROOT / "config" / "__init__.py").is_file()


def test_the_user_folders_are_the_ones_platformdirs_gives_for_the_application(
    no_overrides: None, platform_folders: PlatformFolders
) -> None:
    del no_overrides

    assert _same(user_settings_folder(), platform_folders.folder("config"))
    assert _same(user_data_folder(), platform_folders.folder("data"))
    assert _same(user_log_folder(), platform_folders.folder("log"))
    name = APPLICATION_FOLDER_NAME
    assert platform_folders.calls["config"] == ((name,), {"appauthor": False, "roaming": True})
    assert platform_folders.calls["data"] == ((name,), {"appauthor": False})
    assert platform_folders.calls["log"] == ((name,), {"appauthor": False})


def test_default_settings_use_the_user_folders_and_create_nothing(
    no_overrides: None, platform_folders: PlatformFolders
) -> None:
    del no_overrides
    folders = (platform_folders.folder("config"), platform_folders.folder("data"), platform_folders.folder("log"))

    configured = ProjectSettings()

    assert _same(configured.config_dir, platform_folders.folder("config"))
    assert _same(configured.data_dir, platform_folders.folder("data"))
    assert _same(configured.log_dir, platform_folders.folder("log"))
    assert configured.database_url == f"sqlite:///{(configured.data_dir / DATABASE_FILE_NAME).as_posix()}"
    assert not any(path.exists() for path in folders)
    assert not platform_folders.root.exists()


def test_each_folder_variable_overrides_its_default(
    no_overrides: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    del no_overrides
    for name, folder in (("IAN_CONFIG_DIR", "c"), ("IAN_DATA_DIR", "d"), ("IAN_LOG_DIR", "l")):
        monkeypatch.setenv(name, str(tmp_path / folder))

    configured = ProjectSettings()

    assert configured.config_dir == (tmp_path / "c").resolve()
    assert configured.data_dir == (tmp_path / "d").resolve()
    assert configured.log_dir == (tmp_path / "l").resolve()
    assert configured.database_url == f"sqlite:///{((tmp_path / 'd').resolve() / DATABASE_FILE_NAME).as_posix()}"
    assert not (tmp_path / "d").exists()


def test_the_database_url_overrides_the_default_database(
    no_overrides: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    del no_overrides
    monkeypatch.setenv("IAN_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("IAN_DATABASE_URL", f"sqlite:///{(tmp_path / 'elsewhere.sqlite3').as_posix()}")

    assert ProjectSettings().database_url == f"sqlite:///{(tmp_path / 'elsewhere.sqlite3').resolve().as_posix()}"


@pytest.mark.parametrize("name", ["IAN_DATA_DIR", "IAN_LOG_DIR", "IAN_CONFIG_DIR"])
def test_a_relative_folder_variable_is_rejected_and_named(
    name: str, no_overrides: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del no_overrides
    monkeypatch.setenv(name, "relative/folder")

    with pytest.raises(ValidationError) as error:
        ProjectSettings()

    message = describe_validation_error(error.value, os.environ)
    assert message == f"The engine settings are invalid: {name} path 'relative/folder' must be an absolute path."


def test_a_relative_database_file_path_is_rejected_and_names_the_variable(
    no_overrides: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del no_overrides
    monkeypatch.setenv("IAN_DATABASE_URL", "sqlite:///data/x.sqlite3")

    with pytest.raises(ValidationError) as error:
        ProjectSettings()

    assert describe_validation_error(error.value, os.environ) == (
        "The engine settings are invalid: IAN_DATABASE_URL path 'data/x.sqlite3' must be an absolute path."
    )


def test_the_memory_database_stays_accepted(no_overrides: None, monkeypatch: pytest.MonkeyPatch) -> None:
    del no_overrides
    monkeypatch.setenv("IAN_DATABASE_URL", "sqlite:///:memory:")

    assert ProjectSettings().database_url == "sqlite:///:memory:"


def test_the_removed_base_directory_setting_is_not_accepted(
    no_overrides: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del no_overrides
    monkeypatch.setenv("IAN_BASE_DIR", "/x")

    ProjectSettings()
    (warning,) = environment_warnings(os.environ, declared_environment_names(ProjectSettings))
    assert "IAN_BASE_DIR matches no engine setting" in warning
    assert "base_dir" not in ProjectSettings.model_fields


@pytest.mark.parametrize(
    "name",
    [
        "IAN_TELEMETRY_SINK",
        "IAN_TELEMETRY_LOG_DIR",
        "IAN_TELEMETRY_LEVEL",
        "IAN_TELEMETRY_MAX_LOG_FILES",
        "ian_telemetry_max_total_size",
    ],
)
def test_a_removed_telemetry_setting_is_named_as_removed(
    name: str, no_overrides: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    del no_overrides
    monkeypatch.setenv(name, "OFF")

    ProjectSettings()
    warnings = environment_warnings(os.environ, declared_environment_names(ProjectSettings))

    reported = name.upper() if sys.platform == "win32" else name  # Windows reports every variable name in upper case
    assert warnings == (
        f"Environment variable {reported} set the run telemetry setting, which the engine no longer has; the engine "
        "ignores it. Remove the variable from the environment or from .env in the settings folder.",
    )
    assert not any(field.startswith("telemetry") for field in ProjectSettings.model_fields)


def test_the_settings_folder_comes_from_the_process_environment_then_the_user_folder(
    tmp_path: Path, platform_folders: PlatformFolders
) -> None:
    assert resolve_settings_folder({"IAN_CONFIG_DIR": str(tmp_path)}) == tmp_path.resolve()
    assert resolve_settings_folder({"ian_config_dir": str(tmp_path)}) == tmp_path.resolve()
    assert _same(resolve_settings_folder({"IAN_CONFIG_DIR": ""}), platform_folders.folder("config"))
    assert _same(resolve_settings_folder({}), platform_folders.folder("config"))
    with pytest.raises(SettingsEnvironmentError, match="IAN_CONFIG_DIR path 'rel' must be an absolute path"):
        resolve_settings_folder({"IAN_CONFIG_DIR": "rel"})


def _probe_variable(monkeypatch: pytest.MonkeyPatch) -> str:
    """Return a setting name whose process-environment state is restored when the test ends."""
    name = "IAN_LOG_LEVEL"
    monkeypatch.setenv(name, "placeholder")
    monkeypatch.delenv(name)
    return name


def test_the_env_file_of_the_settings_folder_is_loaded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = _probe_variable(monkeypatch)
    (tmp_path / ".env").write_text(f"{name}=DEBUG\n", encoding="utf-8")

    folder = load_user_dotenv({"IAN_CONFIG_DIR": str(tmp_path)})

    assert folder == tmp_path.resolve()
    assert os.environ[name] == "DEBUG"


def test_a_process_variable_beats_the_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name = _probe_variable(monkeypatch)
    monkeypatch.setenv(name, "WARNING")
    (tmp_path / ".env").write_text(f"{name}=DEBUG\n", encoding="utf-8")

    load_user_dotenv({"IAN_CONFIG_DIR": str(tmp_path)})

    assert os.environ[name] == "WARNING"


def test_the_names_the_env_file_supplies_exclude_those_already_in_the_environment(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("Sec_User_Agent=file\nOTHER=1\nIAN_LOG_LEVEL=DEBUG\n", encoding="utf-8")
    environ = {"IAN_CONFIG_DIR": str(tmp_path), "ian_log_level": "INFO"}

    assert names_supplied_by_dotenv(environ) == {"SEC_USER_AGENT", "OTHER"}
    assert names_supplied_by_dotenv({"IAN_CONFIG_DIR": str(tmp_path), "sec_user_agent": "process"}) == {
        "OTHER",
        "IAN_LOG_LEVEL",
    }
    assert names_supplied_by_dotenv({"IAN_CONFIG_DIR": str(tmp_path / "absent")}) == frozenset()


def test_a_missing_env_file_is_normal(tmp_path: Path) -> None:
    assert load_user_dotenv({"IAN_CONFIG_DIR": str(tmp_path / "absent")}) == (tmp_path / "absent").resolve()
    assert not (tmp_path / "absent").exists()


def test_the_env_file_cannot_set_the_variable_that_locates_it(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"IAN_CONFIG_DIR={tmp_path}\n", encoding="utf-8")

    with pytest.raises(SettingsEnvironmentError) as error:
        load_user_dotenv({"IAN_CONFIG_DIR": str(tmp_path)})

    assert str(error.value) == (
        f"IAN_CONFIG_DIR is set in {tmp_path.resolve() / '.env'}, but it names the folder that holds this file, "
        "so it cannot be set there; set it in the process environment or remove it from the file."
    )


def test_an_env_file_in_the_current_folder_or_above_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    name = _probe_variable(monkeypatch)
    work = tmp_path / "work" / "deeper"
    work.mkdir(parents=True)
    (tmp_path / "work" / ".env").write_text(f"{name}=DEBUG\n", encoding="utf-8")
    (work / ".env").write_text(f"{name}=DEBUG\n", encoding="utf-8")
    monkeypatch.chdir(work)

    load_user_dotenv({"IAN_CONFIG_DIR": str(tmp_path / "settings")})

    assert name not in os.environ
