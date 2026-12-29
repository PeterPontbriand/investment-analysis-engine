"""The start at login: the command it runs, and each system's own mechanism, with no change to this computer."""

import plistlib
import subprocess
from collections.abc import Sequence
from pathlib import Path

import pytest

from investment_analysis_engine.application.login_start import (
    ENTRY_MODULE,
    LAUNCH_AGENT_LABEL,
    RUN_VALUE_NAME,
    SYSTEMD_UNIT_NAME,
    LingerControl,
    LinuxLoginStart,
    LoginCommand,
    LoginStartUnavailableError,
    MacLoginStart,
    WindowsLoginStart,
    login_command,
    systemd_quote,
    windowless_interpreter,
)
from investment_analysis_engine.core.failure_codes import FailureReasonCode

_COMMAND = LoginCommand(("/opt/engine/bin/python", "-m", ENTRY_MODULE, "service", "run"))


def test_the_command_runs_the_entry_module_and_carries_only_the_folder_variables_that_are_set(tmp_path: Path) -> None:
    interpreter = tmp_path / "python"
    command = login_command(
        interpreter,
        environ={"IAN_DATA_DIR": "/data/ian", "IAN_CONFIG_DIR": "", "SEC_USER_AGENT": "not carried", "HOME": "/h"},
        windows=False,
    )
    assert command.arguments == (
        str(interpreter),
        "-m",
        ENTRY_MODULE,
        "--set",
        "IAN_DATA_DIR=/data/ian",
        "service",
        "run",
    )


def test_on_windows_the_command_uses_the_windowless_interpreter_beside_the_engines_own(tmp_path: Path) -> None:
    interpreter = tmp_path / "python.exe"
    interpreter.write_bytes(b"")
    assert windowless_interpreter(interpreter, windows=True) == interpreter
    (tmp_path / "pythonw.exe").write_bytes(b"")
    assert windowless_interpreter(interpreter, windows=True) == tmp_path / "pythonw.exe"
    assert windowless_interpreter(interpreter, windows=False) == interpreter
    assert login_command(interpreter, environ={}, windows=True).arguments[0] == str(tmp_path / "pythonw.exe")


class _FakeRunKey:
    def __init__(self, *, refuse: bool = False) -> None:
        self.values: dict[str, str] = {}
        self.refuse = refuse

    def get(self, name: str) -> str | None:
        return self.values.get(name)

    def set(self, name: str, value: str) -> None:
        if self.refuse:
            raise PermissionError(13, "Access is denied")
        self.values[name] = value

    def delete(self, name: str) -> None:
        self.values.pop(name, None)


def test_windows_writes_one_run_value_with_the_quoted_command_line_and_removes_it() -> None:
    store = _FakeRunKey()
    start = WindowsLoginStart(store)
    assert not start.enabled()
    command = LoginCommand((r"C:\Users\A B\engine\pythonw.exe", "-m", ENTRY_MODULE, "service", "run"))
    start.enable(command)
    assert start.enabled()
    assert store.values == {RUN_VALUE_NAME: subprocess.list2cmdline(command.arguments)}
    assert store.values[RUN_VALUE_NAME].startswith('"C:\\Users\\A B\\engine\\pythonw.exe" -m ')
    start.disable()
    start.disable()
    assert not start.enabled()


def test_windows_reports_a_refused_change_as_login_start_unavailable() -> None:
    with pytest.raises(LoginStartUnavailableError) as caught:
        WindowsLoginStart(_FakeRunKey(refuse=True)).enable(_COMMAND)
    assert caught.value.reason_code is FailureReasonCode.LOGIN_START_UNAVAILABLE


def test_macos_writes_a_launch_agent_that_runs_once_at_login(tmp_path: Path) -> None:
    agents = tmp_path / "Library" / "LaunchAgents"
    start = MacLoginStart(agents)
    assert not start.enabled()
    start.enable(_COMMAND)
    path = agents / f"{LAUNCH_AGENT_LABEL}.plist"
    assert plistlib.loads(path.read_bytes()) == {
        "Label": LAUNCH_AGENT_LABEL,
        "ProgramArguments": list(_COMMAND.arguments),
        "RunAtLoad": True,
        "KeepAlive": False,
        "ProcessType": "Background",
    }
    assert start.enabled()
    start.disable()
    assert not path.exists()
    start.disable()


class _FakeSystemctl:
    def __init__(self, units: Path, *, missing: bool = False, failing: bool = False) -> None:
        self.calls: list[list[str]] = []
        self.units = units
        self.missing = missing
        self.failing = failing

    def __call__(self, arguments: Sequence[str]) -> int:
        if self.missing:
            raise FileNotFoundError(2, "No such file or directory")
        self.calls.append(list(arguments))
        wants = self.units / "default.target.wants" / SYSTEMD_UNIT_NAME
        if arguments[2:] == ["enable", SYSTEMD_UNIT_NAME]:
            wants.parent.mkdir(parents=True, exist_ok=True)
            wants.write_text("link", encoding="utf-8")
        if arguments[2:] == ["disable", SYSTEMD_UNIT_NAME]:
            wants.unlink(missing_ok=True)
        return 1 if self.failing else 0


def test_linux_writes_and_enables_a_user_unit_and_disables_and_removes_it(tmp_path: Path) -> None:
    units = tmp_path / "systemd" / "user"
    systemctl = _FakeSystemctl(units)
    start = LinuxLoginStart(units, run=systemctl)
    assert not start.enabled()
    start.enable(LoginCommand(("/opt/my engine/python", "-m", ENTRY_MODULE, "--set", "IAN_DATA_DIR=/d/100%")))
    text = (units / SYSTEMD_UNIT_NAME).read_text(encoding="utf-8")
    assert 'ExecStart="/opt/my engine/python" "-m" ' in text
    assert '"IAN_DATA_DIR=/d/100%%"' in text
    assert "WantedBy=default.target" in text
    assert start.enabled()
    start.disable()
    assert not start.enabled()
    assert not (units / SYSTEMD_UNIT_NAME).exists()
    assert systemctl.calls == [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", SYSTEMD_UNIT_NAME],
        ["systemctl", "--user", "disable", SYSTEMD_UNIT_NAME],
        ["systemctl", "--user", "daemon-reload"],
    ]
    start.disable()


@pytest.mark.parametrize(("missing", "failing"), [(True, False), (False, True)])
def test_linux_without_a_working_systemctl_is_login_start_unavailable(
    tmp_path: Path, *, missing: bool, failing: bool
) -> None:
    start = LinuxLoginStart(tmp_path, run=_FakeSystemctl(tmp_path, missing=missing, failing=failing))
    with pytest.raises(LoginStartUnavailableError):
        start.enable(_COMMAND)


def test_systemd_quoting_escapes_quotes_backslashes_and_percent_signs() -> None:
    assert systemd_quote('a "b" \\c 5%') == '"a \\"b\\" \\\\c 5%%"'


class _FakeLoginctl:
    """Plays ``loginctl``: records each command and, when it succeeds, records the user as lingering."""

    def __init__(self, folder: Path, *, code: int = 0, missing: bool = False) -> None:
        self.folder = folder
        self.code = code
        self.missing = missing
        self.calls: list[list[str]] = []

    def __call__(self, arguments: Sequence[str]) -> int:
        self.calls.append(list(arguments))
        if self.missing:
            raise FileNotFoundError("loginctl")
        if self.code == 0:
            self.folder.mkdir(parents=True, exist_ok=True)
            (self.folder / arguments[-1]).write_text("", encoding="utf-8")
        return self.code


def test_lingering_is_off_until_the_user_turns_it_on_and_then_it_is_not_asked_for_twice(tmp_path: Path) -> None:
    loginctl = _FakeLoginctl(tmp_path)
    control = LingerControl("sam", loginctl, tmp_path)
    assert control.enabled() is False

    control.enable()
    control.enable()

    assert control.enabled() is True
    assert loginctl.calls == [["loginctl", "enable-linger", "sam"]]


@pytest.mark.parametrize("failure", [{"code": 1}, {"missing": True}])
def test_lingering_that_cannot_be_turned_on_names_the_command_to_run_with_administrator_rights(
    tmp_path: Path, failure: dict[str, object]
) -> None:
    control = LingerControl("sam", _FakeLoginctl(tmp_path, **failure), tmp_path)  # type: ignore[arg-type]

    with pytest.raises(LoginStartUnavailableError, match="sudo loginctl enable-linger sam") as caught:
        control.enable()

    assert caught.value.reason_code is FailureReasonCode.LOGIN_START_UNAVAILABLE
    assert control.enabled() is False
    assert control.user == "sam"
