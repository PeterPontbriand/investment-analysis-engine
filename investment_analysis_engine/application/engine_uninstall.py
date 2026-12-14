"""The parts of ``ian service uninstall`` that remove the engine program from a computer and keep the user's data.

The engine program lives in the runtime folder, ``investment-analysis-engine-runtime`` in the user's local application
data. It holds one folder for each installed version under ``installs/``, the marker ``current.json``, and the command
shims in ``bin/``. An install puts ``bin/`` on the user's ``PATH``: on Windows as an entry of the user's ``Path`` value,
on macOS and Linux as a block of lines in a shell profile file between two marker lines. Removing the program removes
that folder, that entry, and the registrations of the clients that used the engine service. It never touches a
database, a backup, a setting or a log.
"""

import ctypes
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Final, Protocol

from investment_analysis_engine.application.service import CREDENTIAL_FILE_NAME, ORIGINS_FILE_NAME
from investment_analysis_engine.application.service_store import ServiceStore, change_store, read_store
from investment_analysis_engine.core.operator_errors import InvalidParameterError

RUNTIME_MARKERS: Final = ("current.json", "installs")
"""What a runtime folder holds: the marker of the current version, or the folder of the installed versions."""

SHIMS_FOLDER_NAME: Final = "bin"
"""The folder of the command shims, in the runtime folder; it is the folder an install puts on the ``PATH``."""

PROFILE_START: Final = "# >>> investment-analysis-engine >>>"
"""The line that opens the block an install writes into a shell profile file."""

PROFILE_END: Final = "# <<< investment-analysis-engine <<<"
"""The line that closes the block an install writes into a shell profile file."""

PROFILE_FILE_NAMES: Final = (".profile", ".bash_profile", ".bashrc", ".zprofile", ".zshrc")
"""The files, in the user's home folder, where an install may write the block."""

RUNTIME_PARAMETER: Final = "IAN_RUNTIME_DIR"
"""The name a refused runtime folder is reported under."""

_ENVIRONMENT_KEY: Final = "Environment"
_PATH_VALUE: Final = "Path"
_BROADCAST_TIMEOUT_MILLISECONDS: Final = 2000


def check_runtime_folder(folder: Path) -> None:
    """Accept ``folder`` when it is absent or looks like a runtime folder; refuse any other folder.

    The guard keeps a wrong ``IAN_RUNTIME_DIR`` from deleting a folder that holds something else.

    Raises:
        InvalidParameterError: If ``folder`` exists and holds neither ``current.json`` nor ``installs``.
    """
    if not folder.exists():
        return
    if not folder.is_dir() or not any((folder / name).exists() for name in RUNTIME_MARKERS):
        raise InvalidParameterError(
            f"The folder {folder} is not an engine runtime folder: it holds neither current.json nor installs. "
            "Nothing was removed. Check the setting IAN_RUNTIME_DIR.",
            parameters=(RUNTIME_PARAMETER,),
        )


def remove_runtime_folder(folder: Path) -> bool:
    """Delete ``folder`` with everything in it, and return whether it is gone.

    A file that the system keeps because a program uses it, as Windows does for a running program, stays; the folder
    then remains and the answer is ``False``. The caller deletes the folder once that program has ended.
    """
    if folder.exists():
        shutil.rmtree(folder, onexc=lambda _function, _path, _error: None)
    return not folder.exists()


def remove_client_registrations(settings_folder: Path) -> int:
    """Remove every registered client, the allowed origins and the administrator credential; return the clients.

    The users, the database registry and the workspaces stay: they describe the user's data. A new install creates a
    new credential.
    """
    count = 0
    if read_store(settings_folder) is not None:

        def change(store: ServiceStore) -> tuple[ServiceStore, int]:
            return store.model_copy(update={"clients": ()}), len(store.clients)

        count = change_store(settings_folder, change)
    for name in (ORIGINS_FILE_NAME, CREDENTIAL_FILE_NAME):
        (settings_folder / name).unlink(missing_ok=True)
    return count


def remove_profile_block(text: str) -> str | None:
    """Return ``text`` without the block between the marker lines, or ``None`` when it holds no block."""
    lines = text.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if line.strip() == PROFILE_START]
    if not starts:
        return None
    start = starts[0]
    ends = [index for index in range(start + 1, len(lines)) if lines[index].strip() == PROFILE_END]
    if not ends:
        return None
    end = ends[0]
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    return "".join(lines[:start] + lines[end + 1 :])


def remove_profile_entries(home: Path) -> bool:
    """Remove the block from each profile file of ``home`` that holds one; return whether any file changed."""
    changed = False
    for name in PROFILE_FILE_NAMES:
        path = home / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        without = remove_profile_block(text)
        if without is not None:
            path.write_text(without, encoding="utf-8")
            changed = True
    return changed


class UserPath(Protocol):
    """The user's own ``Path`` value on Windows."""

    def get(self) -> tuple[str, int] | None:
        """Return the value and its registry type, or ``None`` when the user has no ``Path`` value."""
        ...

    def set(self, value: str, kind: int) -> None:
        """Replace the value, keeping its registry type."""
        ...


class WindowsUserPath:
    """The ``Path`` value in the ``Environment`` key of the current user's registry hive."""

    def get(self) -> tuple[str, int] | None:
        """Return the value and its registry type, or ``None`` when there is none."""
        # One return after the platform check: MyPy on Windows treats a statement that follows an
        # early return inside the check as unreachable and fails on ``warn_unreachable``.
        found: tuple[str, int] | None = None
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - Windows only

            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _ENVIRONMENT_KEY) as key:
                    value, kind = winreg.QueryValueEx(key, _PATH_VALUE)
                found = (str(value), int(kind))
            except FileNotFoundError:
                found = None
        return found

    def set(self, value: str, kind: int) -> None:
        """Replace the value and tell the running programs that the environment changed."""
        if sys.platform == "win32":
            import winreg  # noqa: PLC0415 - Windows only

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _ENVIRONMENT_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, _PATH_VALUE, 0, kind, value)
            broadcast = ctypes.c_ulong()
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, "Environment", 0x0002, _BROADCAST_TIMEOUT_MILLISECONDS, ctypes.byref(broadcast)
            )


def _same_folder(entry: str, folder: Path) -> bool:
    expanded = os.path.expandvars(entry.strip().strip('"'))
    return bool(expanded) and os.path.normcase(os.path.normpath(expanded)) == os.path.normcase(os.path.normpath(folder))


def remove_path_value(value: str, shims_folder: Path) -> str | None:
    """Return the Windows ``Path`` value without the entry for ``shims_folder``, or ``None`` when it has none."""
    entries = value.split(";")
    kept = [entry for entry in entries if not _same_folder(entry, shims_folder)]
    return None if len(kept) == len(entries) else ";".join(kept)


def remove_path_entry(
    runtime_folder: Path, *, home: Path, windows: bool, user_path: Callable[[], UserPath] = WindowsUserPath
) -> bool:
    """Remove the entry that puts the shims on the user's ``PATH``; return whether there was one."""
    if not windows:
        return remove_profile_entries(home)
    store = user_path()
    current = store.get()
    if current is None:
        return False
    without = remove_path_value(current[0], runtime_folder / SHIMS_FOLDER_NAME)
    if without is None:
        return False
    store.set(without, current[1])
    return True


__all__ = [
    "PROFILE_END",
    "PROFILE_FILE_NAMES",
    "PROFILE_START",
    "RUNTIME_MARKERS",
    "SHIMS_FOLDER_NAME",
    "UserPath",
    "WindowsUserPath",
    "check_runtime_folder",
    "remove_client_registrations",
    "remove_path_entry",
    "remove_path_value",
    "remove_profile_block",
    "remove_profile_entries",
    "remove_runtime_folder",
]
