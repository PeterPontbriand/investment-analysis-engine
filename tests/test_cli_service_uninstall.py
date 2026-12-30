"""``ian service uninstall``: it removes the engine program and keeps the data, and a second run changes nothing."""

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from investment_analysis_engine import cli_service
from investment_analysis_engine.application.clients import administrator_caller, register_client
from investment_analysis_engine.application.engine_uninstall import (
    PROFILE_END,
    PROFILE_START,
    remove_path_entry,
    remove_path_value,
    remove_profile_block,
    remove_runtime_folder,
)
from investment_analysis_engine.application.login_start import LoginCommand, MacLoginStart
from investment_analysis_engine.application.service import (
    CREDENTIAL_FILE_NAME,
    ORIGINS_FILE_NAME,
    StopAnswer,
    administrator_credential,
)
from investment_analysis_engine.application.service_store import load_store, read_store
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.scopes import Scope

runner = CliRunner()

_BLOCK = f'{PROFILE_START}\nexport PATH="$HOME/runtime/bin:$PATH"\n{PROFILE_END}\n'


class _Setup:
    def __init__(self, root: Path) -> None:
        self.config = root / "config"
        self.data = root / "data"
        self.logs = root / "logs"
        self.runtime = root / "runtime"
        self.home = root / "home"
        self.agents = root / "LaunchAgents"


@pytest.fixture
def setup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Setup:
    """Point the in-process commands at folders under ``tmp_path``, a fake start at login and a fake home folder."""
    place = _Setup(tmp_path)
    place.home.mkdir()
    monkeypatch.setattr(
        "investment_analysis_engine.cli_support.settings",
        ProjectSettings(config_dir=place.config, data_dir=place.data, log_dir=place.logs, runtime_dir=place.runtime),
    )
    monkeypatch.setattr(
        "investment_analysis_engine.cli_service.login_start_for_this_computer", lambda: MacLoginStart(place.agents)
    )
    monkeypatch.setattr(Path, "home", lambda: place.home)

    # These tests set up a shell profile, so the command takes the profile path on every platform
    # and never touches the Windows registry of the computer that runs them.
    def remove_through_the_profile(runtime_folder: Path, *, home: Path, windows: bool) -> bool:
        assert windows in (True, False)
        return remove_path_entry(runtime_folder, home=home, windows=False)

    monkeypatch.setattr("investment_analysis_engine.cli_service.remove_path_entry", remove_through_the_profile)
    return place


def _install(place: _Setup) -> None:
    (place.runtime / "installs" / "0.2.0a14-1").mkdir(parents=True)
    (place.runtime / "installs" / "0.2.0a14-1" / "program.txt").write_text("program", encoding="utf-8")
    (place.runtime / "bin").mkdir()
    (place.runtime / "current.json").write_text("{}", encoding="utf-8")
    place.data.mkdir()
    (place.data / "investment-analysis-engine.sqlite3").write_text("data", encoding="utf-8")
    (place.data / "backups").mkdir()
    (place.data / "backups" / "bk-1").write_text("backup", encoding="utf-8")
    place.logs.mkdir()
    (place.logs / "app.log").write_text("log", encoding="utf-8")
    place.config.mkdir(parents=True, exist_ok=True)
    (place.config / ".env").write_text("SETTING=1\n", encoding="utf-8")
    administrator_credential(place.config)
    caller = administrator_caller(load_store(place.config), "test")
    register_client(
        place.config, caller, name="Test client", scopes=(Scope.ENGINE_ADMIN,), origin="http://localhost:5173"
    )
    MacLoginStart(place.agents).enable(LoginCommand(arguments=("python", "-m", "x")))
    (place.home / ".profile").write_text(f"export A=1\n\n{_BLOCK}export B=2\n", encoding="utf-8")


def test_uninstall_removes_the_program_and_the_registrations_and_keeps_every_piece_of_data(setup: _Setup) -> None:
    _install(setup)

    result = runner.invoke(app, ["service", "uninstall", "--json"])

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document == {
        "schema_version": 1,
        "service_stopped": False,
        "login_start_removed": True,
        "clients_removed": 1,
        "path_entry_removed": True,
        "runtime_folder": str(setup.runtime.resolve()),
        "runtime_folder_removed": True,
        "kept": {
            "settings_folder": str(setup.config),
            "data_folder": str(setup.data.resolve()),
            "log_folder": str(setup.logs.resolve()),
        },
    }
    assert not setup.runtime.exists()
    assert not (setup.config / CREDENTIAL_FILE_NAME).exists()
    assert not (setup.config / ORIGINS_FILE_NAME).exists()
    store = read_store(setup.config)
    assert store is not None
    assert store.clients == ()
    assert store.users
    assert (setup.home / ".profile").read_text(encoding="utf-8") == "export A=1\nexport B=2\n"
    assert (setup.data / "investment-analysis-engine.sqlite3").read_text(encoding="utf-8") == "data"
    assert (setup.data / "backups" / "bk-1").is_file()
    assert (setup.logs / "app.log").is_file()
    assert (setup.config / ".env").is_file()
    assert not MacLoginStart(setup.agents).enabled()


def test_a_second_uninstall_changes_nothing_and_succeeds(setup: _Setup) -> None:
    _install(setup)
    assert runner.invoke(app, ["service", "uninstall", "--json"]).exit_code == 0

    again = runner.invoke(app, ["service", "uninstall", "--json"])

    assert again.exit_code == 0, again.output
    document = json.loads(again.stdout)
    assert (document["service_stopped"], document["login_start_removed"], document["clients_removed"]) == (
        False,
        False,
        0,
    )
    assert (document["path_entry_removed"], document["runtime_folder_removed"]) == (False, True)


def test_uninstall_says_where_the_data_stays_in_plain_text(setup: _Setup) -> None:
    _install(setup)

    result = runner.invoke(app, ["service", "uninstall"])

    assert result.exit_code == 0, result.output
    assert "Your data stays" in result.stdout
    assert str(setup.data.resolve()) in result.stdout


def test_a_folder_that_is_not_a_runtime_folder_is_refused_and_nothing_is_removed(
    setup: _Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(setup)
    other = setup.runtime.parent / "documents"
    other.mkdir()
    (other / "notes.txt").write_text("notes", encoding="utf-8")
    monkeypatch.setattr(
        "investment_analysis_engine.cli_support.settings",
        ProjectSettings(config_dir=setup.config, data_dir=setup.data, log_dir=setup.logs, runtime_dir=other),
    )

    result = runner.invoke(app, ["service", "uninstall", "--json"])

    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "invalid_parameter"
    assert (other / "notes.txt").is_file()
    assert (setup.config / CREDENTIAL_FILE_NAME).is_file()
    assert MacLoginStart(setup.agents).enabled()


@pytest.mark.parametrize(("force", "when_idle"), [(False, True), (True, False)])
def test_uninstall_stops_the_service_only_when_idle_unless_forced(
    setup: _Setup, monkeypatch: pytest.MonkeyPatch, force: bool, when_idle: bool
) -> None:
    _install(setup)
    asked: list[bool] = []

    def busy(_folder: Path, _service: object, *, when_idle: bool = False) -> StopAnswer:
        asked.append(when_idle)
        return StopAnswer.BUSY

    monkeypatch.setattr(cli_service, "running_service", lambda _folder: object())
    monkeypatch.setattr(cli_service, "ask_service_to_stop", busy)

    result = runner.invoke(app, ["service", "uninstall", "--json", *(["--force"] if force else [])])

    assert asked == [when_idle]
    assert result.exit_code == 1
    assert (setup.runtime / "current.json").is_file()
    assert (setup.config / CREDENTIAL_FILE_NAME).is_file()
    assert MacLoginStart(setup.agents).enabled()
    if when_idle:
        assert json.loads(result.stdout)["reason_code"] == "operation_in_progress"


def test_a_runtime_folder_that_the_system_keeps_is_reported_and_not_an_error(
    setup: _Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(setup)
    monkeypatch.setattr(shutil, "rmtree", lambda *_arguments, **_options: None)

    result = runner.invoke(app, ["service", "uninstall", "--json"])

    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["runtime_folder_removed"] is False
    assert (setup.config / CREDENTIAL_FILE_NAME).exists() is False


def test_the_runtime_folder_that_is_gone_counts_as_removed(tmp_path: Path) -> None:
    assert remove_runtime_folder(tmp_path / "missing") is True


def test_the_profile_block_is_removed_with_one_blank_line_and_other_lines_stay() -> None:
    text = f"export A=1\n\n{_BLOCK}export B=2\n"

    assert remove_profile_block(text) == "export A=1\nexport B=2\n"
    assert remove_profile_block("export A=1\n") is None
    assert remove_profile_block(f"{PROFILE_START}\nexport A=1\n") is None


def test_the_windows_path_entry_is_removed_in_any_spelling_and_other_entries_stay() -> None:
    shims = Path("C:/Users/me/AppData/Local/investment-analysis-engine-runtime/bin")

    assert remove_path_value(f"C:/tools;{shims};D:/x", shims) == "C:/tools;D:/x"
    assert remove_path_value("C:/tools;D:/x", shims) is None


class _FakeUserPath:
    def __init__(self, value: str | None) -> None:
        self.value = value
        self.writes: list[tuple[str, int]] = []

    def get(self) -> tuple[str, int] | None:
        return None if self.value is None else (self.value, 2)

    def set(self, value: str, kind: int) -> None:
        self.writes.append((value, kind))


def test_the_windows_path_value_is_rewritten_only_when_it_holds_the_entry(tmp_path: Path) -> None:
    runtime = tmp_path / "runtime"
    holding = _FakeUserPath(f"C:/tools;{runtime / 'bin'}")
    other = _FakeUserPath("C:/tools")
    missing = _FakeUserPath(None)

    assert remove_path_entry(runtime, home=tmp_path, windows=True, user_path=lambda: holding) is True
    assert holding.writes == [("C:/tools", 2)]
    assert remove_path_entry(runtime, home=tmp_path, windows=True, user_path=lambda: other) is False
    assert remove_path_entry(runtime, home=tmp_path, windows=True, user_path=lambda: missing) is False
    assert other.writes == []
    assert missing.writes == []


def test_the_uninstall_text_says_that_lingering_stays_on_and_how_to_turn_it_off(
    setup: _Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Lingering:
        user = "sam"

        def enabled(self) -> bool:
            return True

    _install(setup)
    monkeypatch.setattr("investment_analysis_engine.cli_service.LingerControl", Lingering)
    # Only the command module is told it runs on Linux. Setting sys.platform itself would also move the file locks to
    # fcntl, which Windows does not have.
    linux = SimpleNamespace(platform="linux", executable=sys.executable)
    monkeypatch.setattr("investment_analysis_engine.cli_service.sys", linux)

    result = runner.invoke(cli_service.service_app, ["uninstall"])

    assert result.exit_code == 0, result.output
    assert "Systemd lingering for your user stays on" in result.stdout
    assert "sudo loginctl disable-linger sam" in result.stdout
