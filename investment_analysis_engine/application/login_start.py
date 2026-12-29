"""The start at login: the operating system starts the engine service at login, with no administrator rights.

Each system has its own per-user mechanism, and the engine uses that mechanism and nothing else:

- Windows: a value in the user's ``Run`` registry key, which Windows lists under "Startup apps" in Task Manager;
- macOS: a LaunchAgent property list in the user's ``Library/LaunchAgents`` folder;
- Linux and other systems: a systemd user unit, enabled with ``systemctl --user``. A computer that nobody logs into
  also needs systemd *lingering* for the user, which :class:`LingerControl` turns on when the user asks.

The command the system runs is :func:`login_command`: the Python interpreter of the engine that set up the start, so
the start names that exact runtime. On Windows it is ``pythonw.exe``, which opens no console window. Enabling replaces
a start that already exists, which also repairs one that names an older runtime. Enabling and disabling never start or
stop the service itself.
"""

import getpass
import os
import plistlib
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar, Final, Protocol

from investment_analysis_engine.core.failure_codes import FailureReasonCode

ENTRY_MODULE: Final = "investment_analysis_engine.cli_service_entry"
"""The module the start at login runs; it sets the carried folders before the engine reads its settings."""

CARRIED_VARIABLES: Final = ("IAN_CONFIG_DIR", "IAN_DATA_DIR", "IAN_LOG_DIR")
"""The folder variables the start at login carries when they are set for the command that enables it."""

SET_OPTION: Final = "--set"
"""The entry module's option that sets one carried variable, as ``NAME=VALUE``."""

RUN_KEY: Final = r"Software\Microsoft\Windows\CurrentVersion\Run"
"""The user's registry key whose values Windows runs at login."""

RUN_VALUE_NAME: Final = "Investment Analysis Engine"
"""The name of the engine's value in the ``Run`` key, which Task Manager shows."""

LAUNCH_AGENT_LABEL: Final = "io.github.peterpontbriand.investment-analysis-engine"
"""The label of the macOS LaunchAgent, in the reverse-domain form the desktop application's identifier uses."""

SYSTEMD_UNIT_NAME: Final = "investment-analysis-engine.service"
"""The file name of the systemd user unit."""

SYSTEMD_TARGET: Final = "default.target"
"""The systemd user target that starts the unit at login."""


_REGISTRY_ONLY_ON_WINDOWS: Final = "The Windows registry is available only on Windows."


class LoginStartUnavailableError(RuntimeError):
    """The operating system's start-at-login mechanism is missing, or it refused the change."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.LOGIN_START_UNAVAILABLE


@dataclass(frozen=True)
class LoginCommand:
    """The command the operating system runs at login, as separate arguments."""

    arguments: tuple[str, ...]


def windowless_interpreter(interpreter: Path, *, windows: bool) -> Path:
    """Return the interpreter that runs with no console window: ``pythonw.exe`` beside ``interpreter`` on Windows."""
    if windows:
        candidate = interpreter.with_name("pythonw.exe")
        if candidate.is_file():
            return candidate
    return interpreter


def login_command(interpreter: Path, *, environ: Mapping[str, str], windows: bool) -> LoginCommand:
    """Return the command that runs the service at login.

    Args:
        interpreter: The Python interpreter of the engine that sets up the start.
        environ: The environment of the command that sets up the start; the folder variables set in it are carried.
        windows: Whether the system is Windows.
    """
    carried = [
        part for name in CARRIED_VARIABLES if environ.get(name) for part in (SET_OPTION, f"{name}={environ[name]}")
    ]
    return LoginCommand(
        (
            str(windowless_interpreter(interpreter, windows=windows)),
            "-m",
            ENTRY_MODULE,
            *carried,
            "service",
            "run",
        )
    )


class LoginStart(Protocol):
    """One system's start at login."""

    def enable(self, command: LoginCommand) -> None:
        """Set the start at login to ``command``, replacing any earlier one."""
        ...

    def disable(self) -> None:
        """Remove the start at login; nothing to remove is not an error."""
        ...

    def enabled(self) -> bool:
        """Return whether the start at login is set."""
        ...


class RunKeyStore(Protocol):
    """The values of the user's ``Run`` registry key."""

    def get(self, name: str) -> str | None:
        """Return the value ``name``, or ``None`` when there is none."""
        ...

    def set(self, name: str, value: str) -> None:
        """Set the value ``name``."""
        ...

    def delete(self, name: str) -> None:
        """Delete the value ``name``; a missing value is not an error."""
        ...


class WindowsRegistryRunKey:
    """The ``Run`` key of the current user's registry hive."""

    def get(self, name: str) -> str | None:
        """Return the value ``name``, or ``None`` when there is none."""
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - Windows only

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                    value, _kind = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                return None
            return str(value)
        else:  # noqa: RET505 - the else keeps the branch a platform check, which type checking expects
            raise LoginStartUnavailableError(_REGISTRY_ONLY_ON_WINDOWS)

    def set(self, name: str, value: str) -> None:
        """Set the value ``name`` as a string."""
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - Windows only

            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        else:
            raise LoginStartUnavailableError(_REGISTRY_ONLY_ON_WINDOWS)

    def delete(self, name: str) -> None:
        """Delete the value ``name``; a missing value is not an error."""
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - Windows only

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                return
        else:
            raise LoginStartUnavailableError(_REGISTRY_ONLY_ON_WINDOWS)


class WindowsLoginStart:
    """The start at login on Windows: one value in the user's ``Run`` key."""

    def __init__(self, store: RunKeyStore) -> None:
        """Keep the key the value is written to."""
        self._store = store

    def enable(self, command: LoginCommand) -> None:
        """Write the command line as the engine's value."""
        try:
            self._store.set(RUN_VALUE_NAME, subprocess.list2cmdline(command.arguments))
        except OSError as error:
            raise LoginStartUnavailableError(f"Windows refused the start at login: {error.strerror}.") from error

    def disable(self) -> None:
        """Delete the engine's value."""
        try:
            self._store.delete(RUN_VALUE_NAME)
        except OSError as error:
            raise LoginStartUnavailableError(
                f"Windows refused to remove the start at login: {error.strerror}."
            ) from error

    def enabled(self) -> bool:
        """Return whether the engine's value exists."""
        try:
            return self._store.get(RUN_VALUE_NAME) is not None
        except OSError:
            return False


class MacLoginStart:
    """The start at login on macOS: a LaunchAgent property list that runs the command once at login."""

    def __init__(self, agents_folder: Path) -> None:
        """Keep the user's LaunchAgents folder."""
        self._path = agents_folder / f"{LAUNCH_AGENT_LABEL}.plist"

    def enable(self, command: LoginCommand) -> None:
        """Write the property list."""
        content = {
            "Label": LAUNCH_AGENT_LABEL,
            "ProgramArguments": list(command.arguments),
            "RunAtLoad": True,
            "KeepAlive": False,
            "ProcessType": "Background",
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_bytes(plistlib.dumps(content))
        except OSError as error:
            raise LoginStartUnavailableError(f"The LaunchAgent could not be written: {error.strerror}.") from error

    def disable(self) -> None:
        """Delete the property list."""
        try:
            self._path.unlink(missing_ok=True)
        except OSError as error:
            raise LoginStartUnavailableError(f"The LaunchAgent could not be removed: {error.strerror}.") from error

    def enabled(self) -> bool:
        """Return whether the property list exists."""
        return self._path.is_file()


def systemd_quote(argument: str) -> str:
    """Return ``argument`` quoted for a systemd ``ExecStart`` line: in double quotes, with ``%`` doubled."""
    escaped = argument.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


type CommandRunner = Callable[[Sequence[str]], int]
"""Runs a command and returns its exit code; raises ``OSError`` when the program is missing."""


def run_quietly(arguments: Sequence[str]) -> int:
    """Run ``arguments`` with no input and no output shown, and return the exit code."""
    completed = subprocess.run(  # noqa: S603 - fixed systemctl arguments
        list(arguments), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
    )
    return completed.returncode


class LinuxLoginStart:
    """The start at login on Linux: a systemd user unit, enabled for the user's default target."""

    def __init__(self, units_folder: Path, run: CommandRunner = run_quietly) -> None:
        """Keep the user's systemd unit folder and how to run ``systemctl``."""
        self._folder = units_folder
        self._run = run

    @property
    def unit_path(self) -> Path:
        """Return the path of the unit file."""
        return self._folder / SYSTEMD_UNIT_NAME

    def _systemctl(self, *arguments: str) -> None:
        try:
            code = self._run(["systemctl", "--user", *arguments])
        except OSError as error:
            raise LoginStartUnavailableError("systemctl, which sets the start at login, is not available.") from error
        if code != 0:
            raise LoginStartUnavailableError(f"systemctl --user {' '.join(arguments)} failed with exit code {code}.")

    def enable(self, command: LoginCommand) -> None:
        """Write the unit and enable it."""
        text = (
            "[Unit]\n"
            "Description=Investment Analysis Engine\n"
            "\n"
            "[Service]\n"
            "Type=simple\n"
            f"ExecStart={' '.join(systemd_quote(argument) for argument in command.arguments)}\n"
            "\n"
            "[Install]\n"
            f"WantedBy={SYSTEMD_TARGET}\n"
        )
        try:
            self._folder.mkdir(parents=True, exist_ok=True)
            self.unit_path.write_text(text, encoding="utf-8")
        except OSError as error:
            raise LoginStartUnavailableError(f"The systemd unit could not be written: {error.strerror}.") from error
        self._systemctl("daemon-reload")
        self._systemctl("enable", SYSTEMD_UNIT_NAME)

    def disable(self) -> None:
        """Disable the unit and delete it."""
        if not self.unit_path.is_file():
            return
        self._systemctl("disable", SYSTEMD_UNIT_NAME)
        try:
            self.unit_path.unlink(missing_ok=True)
        except OSError as error:
            raise LoginStartUnavailableError(f"The systemd unit could not be removed: {error.strerror}.") from error
        self._systemctl("daemon-reload")

    def enabled(self) -> bool:
        """Return whether the unit is enabled for the default target."""
        return (self._folder / f"{SYSTEMD_TARGET}.wants" / SYSTEMD_UNIT_NAME).exists()


LINGER_FOLDER: Final = Path("/var/lib/systemd/linger")
"""The folder in which systemd keeps one empty file for each user whose services start without a login."""


class LingerControl:
    """Whether a Linux user's services start at boot with no login, and the way to turn that on.

    Lingering is a setting of the whole computer for one user. The engine turns it on only when the user asks, and never
    turns it off: other programs of the user may rely on it.
    """

    def __init__(self, user: str | None = None, run: CommandRunner = run_quietly, folder: Path = LINGER_FOLDER) -> None:
        """Keep the user, how to run ``loginctl`` and where systemd records lingering.

        Args:
            user: The user's login name; the name of the user who runs this process when omitted.
            run: Runs a command and returns its exit code.
            folder: The folder in which systemd records the users whose services linger.
        """
        self._user = getpass.getuser() if user is None else user
        self._run = run
        self._folder = folder

    @property
    def user(self) -> str:
        """Return the login name that lingering is set for."""
        return self._user

    @property
    def enable_command(self) -> str:
        """Return the command that turns lingering on, as the user types it."""
        return f"sudo loginctl enable-linger {self._user}"

    def enabled(self) -> bool:
        """Return whether the user's services start with no login."""
        return (self._folder / self._user).exists()

    def enable(self) -> None:
        """Turn lingering on for the user.

        Raises:
            LoginStartUnavailableError: If ``loginctl`` is missing or refused; the message gives the command to run
                with administrator rights.
        """
        if self.enabled():
            return
        problem = (
            "The engine cannot start without a login yet. Run this command, then enable the start again: "
            f"{self.enable_command}"
        )
        try:
            code = self._run(["loginctl", "enable-linger", self._user])
        except OSError as error:
            raise LoginStartUnavailableError(problem) from error
        if code != 0:
            raise LoginStartUnavailableError(problem)


def login_start_for_this_computer(environ: Mapping[str, str] = os.environ) -> LoginStart:
    """Return the start at login of the system this process runs on, for the current user."""
    home = Path.home()
    if sys.platform == "win32":
        start: LoginStart = WindowsLoginStart(WindowsRegistryRunKey())
    elif sys.platform == "darwin":
        start = MacLoginStart(home / "Library" / "LaunchAgents")
    else:
        configuration = environ.get("XDG_CONFIG_HOME") or str(home / ".config")
        start = LinuxLoginStart(Path(configuration) / "systemd" / "user")
    return start


__all__ = [
    "CARRIED_VARIABLES",
    "LINGER_FOLDER",
    "ENTRY_MODULE",
    "LAUNCH_AGENT_LABEL",
    "RUN_KEY",
    "RUN_VALUE_NAME",
    "SET_OPTION",
    "SYSTEMD_TARGET",
    "SYSTEMD_UNIT_NAME",
    "CommandRunner",
    "LingerControl",
    "LinuxLoginStart",
    "LoginCommand",
    "LoginStart",
    "LoginStartUnavailableError",
    "MacLoginStart",
    "RunKeyStore",
    "WindowsLoginStart",
    "WindowsRegistryRunKey",
    "login_command",
    "login_start_for_this_computer",
    "run_quietly",
    "systemd_quote",
    "windowless_interpreter",
]
