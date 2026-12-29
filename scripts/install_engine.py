"""Install, update, remove and check the engine on this computer, and add or remove the MCP adapter.

The script uses the standard library only. A program runs it with a ``uv``-managed Python 3.12, as
``uv run --python 3.12 --no-project install_engine.py <command>``. The release holds the same file, so a person with
no screen can run ``install.sh`` or ``install.ps1``, which start it. The runtime folder and its layout are described
in the installation guide.

Commands:

* ``install`` and ``update``: install the engine of a release into a new folder ``installs/<version>-<n>`` beside the
  others, then make it the live one. Both run the same procedure. ``update`` needs an engine that is already
  installed, and both refuse a version older than the installed one.
* ``remove``: run ``ian service uninstall`` of the live install, which keeps every database, backup, setting and log.
* ``check``: report the live version, the adapter and the service.
* ``adapter add`` and ``adapter remove``: add the MCP adapter to the live install, or take it away.

Every command takes ``--json``: it then prints one JSON object on each line for each step, and one for the result.
The exit code is 0 for success, 1 for a failure and 3 when a refresh runs or waits and ``update`` may not stop the
service (the reason in the error line is ``refresh_in_progress``).
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Protocol

RUNTIME_FOLDER_NAME: Final = "investment-analysis-engine-runtime"
RUNTIME_VARIABLE: Final = "IAN_RUNTIME_DIR"
PYTHON_VERSION: Final = "3.12"
"""The Python that every install is built with. ``uv`` downloads it into the runtime folder."""
MINIMUM_UV: Final = (0, 12, 4)
"""The oldest ``uv`` that makes a ``pythonw.exe`` with no console window. Older versions copy ``python.exe``."""
WINDOWS_GUI_SUBSYSTEM: Final = 2
"""The subsystem value in the header of a Windows program that opens no console window."""
RELEASES_URL: Final = "https://api.github.com/repos/PeterPontbriand/investment-analysis-engine/releases"
ENGINE_WHEEL: Final = "investment_analysis_engine"
ADAPTER_WHEEL: Final = "investment_analysis_mcp"
REQUIREMENTS: Final = "requirements.txt"
ADAPTER_REQUIREMENTS: Final = "requirements-mcp.txt"
CHECKSUMS: Final = "SHA256SUMS"
PROFILE_START: Final = "# >>> investment-analysis-engine >>>"
PROFILE_END: Final = "# <<< investment-analysis-engine <<<"
PROFILE_FILE_NAMES: Final = (".profile", ".bash_profile", ".bashrc", ".zprofile", ".zshrc")
BUSY_REASON: Final = "refresh_in_progress"
WAIT_SECONDS: Final = 5.0
COMMAND_TIMEOUT_SECONDS: Final = 900
EXIT_FAILURE: Final = 1
EXIT_BUSY: Final = 3
_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?$")
_PRE_RANK = {"a": 0, "b": 1, "rc": 2}
_WHEEL = re.compile(rf"^(?P<name>{ENGINE_WHEEL}|{ADAPTER_WHEEL})-(?P<version>[^-]+)-py3-none-any\.whl$")


class InstallError(Exception):
    """A step failed; the message is the one line shown to the user."""

    exit_code = EXIT_FAILURE
    reason = "failed"


class BusyError(InstallError):
    """A refresh runs or waits, so the service may not be stopped."""

    exit_code = EXIT_BUSY
    reason = BUSY_REASON


@dataclass(frozen=True)
class Outcome:
    """What a command that ran produced."""

    code: int
    stdout: str
    stderr: str


Runner = Callable[[Sequence[str | Path], Mapping[str, str]], Outcome]


def run_process(command: Sequence[str | Path], env: Mapping[str, str]) -> Outcome:
    """Run ``command`` without a shell and return its outcome; a program that cannot start has code 127."""
    try:
        done = subprocess.run(  # noqa: S603
            [str(part) for part in command],
            env=dict(env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return Outcome(127, "", str(error))
    return Outcome(done.returncode, done.stdout, done.stderr)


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
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
                    value, kind = winreg.QueryValueEx(key, "Path")
                found = (str(value), int(kind))
            except FileNotFoundError:
                found = None
        return found

    def set(self, value: str, kind: int) -> None:
        """Replace the value and tell the running programs that the environment changed."""
        if sys.platform == "win32":
            import ctypes  # noqa: PLC0415 - Windows only
            import winreg  # noqa: PLC0415 - Windows only

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "Path", 0, kind, value)
            broadcast = ctypes.c_ulong()
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, "Environment", 0x0002, 2000, ctypes.byref(broadcast)
            )


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "investment-analysis-engine-installer"})  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            return bytes(response.read())
    except OSError as error:
        raise InstallError(f"Could not download {url}: {error}") from error


@dataclass
class Context:
    """The computer the script works on. Tests replace the runner, the home folder and the registry."""

    runtime: Path
    home: Path
    windows: bool
    uv: str
    run: Runner = run_process
    emit_json: bool = False
    user_path: Callable[[], UserPath] = WindowsUserPath
    sleep: Callable[[float], None] = time.sleep
    shell: str = ""
    opener: Callable[[str], bytes] = _download

    def step(self, name: str, **fields: object) -> None:
        """Report one finished step."""
        if self.emit_json:
            sys.stdout.write(json.dumps({"event": "step", "step": name, **fields}, ensure_ascii=False) + "\n")
        else:
            detail = " ".join(f"{key}={value}" for key, value in fields.items())
            sys.stdout.write(f"{name}{': ' + detail if detail else ''}\n")
        sys.stdout.flush()

    @property
    def bin_dir(self) -> Path:
        """The folder of the command shims, which is the folder put on the ``PATH``."""
        return self.runtime / "bin"

    @property
    def installs_dir(self) -> Path:
        """The folder of the installed versions."""
        return self.runtime / "installs"

    @property
    def marker(self) -> Path:
        """The file that names the live install."""
        return self.runtime / "current.json"

    def uv_environment(self) -> dict[str, str]:
        """Return the environment ``uv`` runs in: every folder it keeps files in is inside the runtime folder."""
        env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
        env.update(
            {
                "UV_CACHE_DIR": str(self.runtime / "cache"),
                "UV_PYTHON_INSTALL_DIR": str(self.runtime / "python"),
                "UV_PYTHON_BIN_DIR": str(self.runtime / "python-bin"),
                "UV_TOOL_DIR": str(self.runtime / "tools"),
                "UV_PYTHON_INSTALL_BIN": "0",
                "UV_PYTHON_PREFERENCE": "only-managed",
            }
        )
        return env

    def engine_environment(self) -> dict[str, str]:
        """Return the environment the installed ``ian`` runs in: the caller's, without ``PYTHONPATH``."""
        return {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}


def default_runtime_folder(environ: Mapping[str, str], home: Path, *, windows: bool, macos: bool) -> Path:
    """Return the runtime folder: ``IAN_RUNTIME_DIR`` when it is set, else the per-user default of the system."""
    chosen = environ.get(RUNTIME_VARIABLE, "")
    if chosen:
        path = Path(chosen)
        if not path.is_absolute():
            raise InstallError(f"{RUNTIME_VARIABLE} must be a full (absolute) path, not {chosen!r}.")
        return path
    if windows:
        local = environ.get("LOCALAPPDATA", "")
        base = Path(local) if local else home / "AppData" / "Local"
    elif macos:
        base = home / "Library" / "Application Support"
    else:
        base = home / ".local" / "share"
    return base / RUNTIME_FOLDER_NAME


def default_context(*, runtime: Path | None, emit_json: bool, uv: str | None) -> Context:
    """Return the context of this computer."""
    windows = sys.platform == "win32"
    home = Path.home()
    folder = runtime or default_runtime_folder(os.environ, home, windows=windows, macos=sys.platform == "darwin")
    uv_path = uv or os.environ.get("UV") or shutil.which("uv")
    if not uv_path:
        raise InstallError("uv was not found. Run this script through install.sh or install.ps1, or install uv first.")
    return Context(
        runtime=folder, home=home, windows=windows, uv=uv_path, emit_json=emit_json, shell=os.environ.get("SHELL", "")
    )


# --- versions and release files ------------------------------------------------------------------------------------


def version_key(version: str) -> tuple[int, int, int, int, int]:
    """Return a sort key for ``N.N.N`` with an optional ``a``, ``b`` or ``rc`` part; a final version sorts last."""
    match = _VERSION.fullmatch(version.strip())
    if match is None:
        raise InstallError(f"Unrecognised engine version {version!r}.")
    major, minor, patch, kind, number = match.groups()
    rank, count = (3, 0) if kind is None else (_PRE_RANK[kind], int(number))
    return int(major), int(minor), int(patch), rank, count


@dataclass(frozen=True)
class ReleaseFiles:
    """The checked files of one release."""

    folder: Path
    version: str
    engine_wheel: Path
    requirements: Path
    adapter_wheel: Path | None
    adapter_requirements: Path | None


def parse_checksums(text: str) -> dict[str, str]:
    """Return the file name and SHA-256 of each line of a ``sha256sum`` file."""
    sums: dict[str, str] = {}
    for line in text.splitlines():
        if not line.strip():
            continue
        digest, _, name = line.strip().partition(" ")
        name = name.strip().removeprefix("*")
        if len(digest) != 64 or not name:  # noqa: PLR2004 - a SHA-256 in hexadecimal
            raise InstallError(f"{CHECKSUMS} holds a line that is not a checksum: {line!r}.")
        sums[name] = digest.lower()
    return sums


def sha256_of(path: Path) -> str:
    """Return the SHA-256 of a file as lowercase hexadecimal."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check_release_folder(folder: Path) -> ReleaseFiles:
    """Check every file of a release folder against ``SHA256SUMS`` and return the files the install needs.

    A file the checksums do not list is not used. A file whose checksum differs stops the install.
    """
    sums_file = folder / CHECKSUMS
    if not sums_file.is_file():
        raise InstallError(f"{sums_file} does not exist.")
    sums = parse_checksums(sums_file.read_text(encoding="utf-8"))
    for name, expected in sums.items():
        path = folder / name
        if not path.is_file():
            raise InstallError(f"{name} is listed in {CHECKSUMS} but is not in {folder}.")
        if sha256_of(path) != expected:
            raise InstallError(f"{name} does not match its checksum in {CHECKSUMS}. Nothing was installed.")
    wheels: dict[str, Path] = {}
    for name in sums:
        match = _WHEEL.fullmatch(name)
        if match:
            wheels[match["name"]] = folder / name
    if ENGINE_WHEEL not in wheels or REQUIREMENTS not in sums:
        raise InstallError(f"The release folder {folder} lacks the engine's wheel or {REQUIREMENTS}.")
    versions = {_WHEEL.fullmatch(path.name)["version"] for path in wheels.values()}  # type: ignore[index]
    if len(versions) != 1:
        raise InstallError("The wheels of the release have different versions.")
    version = versions.pop()
    version_key(version)
    adapter = wheels.get(ADAPTER_WHEEL)
    adapter_requirements = folder / ADAPTER_REQUIREMENTS if ADAPTER_REQUIREMENTS in sums else None
    return ReleaseFiles(
        folder=folder,
        version=version,
        engine_wheel=wheels[ENGINE_WHEEL],
        requirements=folder / REQUIREMENTS,
        adapter_wheel=adapter,
        adapter_requirements=adapter_requirements,
    )


def download_release(ctx: Context, version: str | None, target: Path) -> None:
    """Download the files of ``version``, or of the newest release, into ``target``."""
    if version:
        listing = json.loads(ctx.opener(f"{RELEASES_URL}/tags/v{version}"))
    else:
        releases = json.loads(ctx.opener(f"{RELEASES_URL}?per_page=1"))
        if not releases:
            raise InstallError("The project has no release to install.")
        listing = releases[0]
    for asset in listing.get("assets", []):
        name = str(asset["name"])
        if "/" in name or "\\" in name or name.startswith("."):
            raise InstallError(f"The release holds a file with an unsafe name: {name!r}.")
        (target / name).write_bytes(ctx.opener(str(asset["browser_download_url"])))
    ctx.step("download", version=str(listing.get("tag_name", "")).removeprefix("v"))


# --- the live install --------------------------------------------------------------------------------------------


def read_marker(ctx: Context) -> dict[str, str] | None:
    """Return the fields of ``current.json``, or ``None`` when there is no valid marker."""
    try:
        fields = json.loads(ctx.marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(fields, dict):
        return None
    install = fields.get("install")
    if (
        not isinstance(install, str)
        or not install
        or any(part in install for part in ("/", "\\"))
        or install in {".", ".."}
    ):
        return None
    return {key: str(value) for key, value in fields.items()}


def venv_executable(venv: Path, name: str, *, windows: bool) -> Path:
    """Return the path of a command in a virtual environment."""
    return venv / "Scripts" / f"{name}.exe" if windows else venv / "bin" / name


def ian_of(ctx: Context, install: str) -> Path:
    """Return the ``ian`` command of an install."""
    return venv_executable(ctx.installs_dir / install / "venv", "ian", windows=ctx.windows)


def adapter_command_of(ctx: Context, install: str) -> Path:
    """Return the ``ian-mcp`` command of an install."""
    return venv_executable(ctx.installs_dir / install / "mcp", "ian-mcp", windows=ctx.windows)


def next_install_id(ctx: Context, version: str) -> str:
    """Return ``<version>-<n>`` with the smallest ``n`` whose folder does not exist."""
    count = 1
    while (ctx.installs_dir / f"{version}-{count}").exists():
        count += 1
    return f"{version}-{count}"


def uv_version(ctx: Context) -> tuple[int, int, int]:
    """Return the version of the ``uv`` program as three numbers."""
    outcome = ctx.run([ctx.uv, "--version"], ctx.uv_environment())
    match = re.search(r"(\d+)\.(\d+)\.(\d+)", outcome.stdout)
    if outcome.code != 0 or match is None:
        raise InstallError(f"{ctx.uv} did not report its version.")
    return int(match[1]), int(match[2]), int(match[3])


def require_minimum_uv(ctx: Context) -> None:
    """Refuse a ``uv`` older than :data:`MINIMUM_UV`, because it builds a service that opens a console window."""
    found = uv_version(ctx)
    if found < MINIMUM_UV:
        needed = ".".join(str(part) for part in MINIMUM_UV)
        raise InstallError(
            f"uv {'.'.join(str(part) for part in found)} is too old. If you use the Investment Analysis Suite "
            "Installer, update the installer first, then try again. Otherwise install uv "
            f"{needed} or newer, or run install.sh or install.ps1, which use a suitable uv. Nothing was changed."
        )


def pe_subsystem(path: Path) -> int:
    """Return the subsystem value of the Windows program ``path``: 2 opens no console window, 3 opens one."""
    data = path.read_bytes()[:4096]
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    if data[offset : offset + 4] != b"PE\0\0":
        raise InstallError(f"{path} is not a Windows program.")
    return int(struct.unpack_from("<H", data, offset + 4 + 20 + 68)[0])


def require_windowless_pythonw(ctx: Context, venv: Path) -> None:
    """On Windows, refuse an environment whose ``pythonw.exe`` would open a console window at each login."""
    if not ctx.windows:
        return
    pythonw = venv_executable(venv, "pythonw", windows=True)
    if not pythonw.is_file() or pe_subsystem(pythonw) != WINDOWS_GUI_SUBSYSTEM:
        raise InstallError(
            f"{pythonw} is missing or would open a console window at each login. Update uv and install again."
        )


def run_uv(ctx: Context, args: Sequence[str | Path], what: str) -> None:
    """Run ``uv`` and raise with its last lines when it fails."""
    outcome = ctx.run([ctx.uv, *args], ctx.uv_environment())
    if outcome.code != 0:
        tail = " | ".join((outcome.stderr or outcome.stdout).strip().splitlines()[-3:])
        raise InstallError(f"{what} failed: {tail}")


def build_venv(ctx: Context, folder: Path, requirements: Path, wheel: Path, what: str) -> None:
    """Make a virtual environment in ``folder`` with the hashed requirements and then the wheel alone."""
    run_uv(ctx, ["venv", "--python", PYTHON_VERSION, folder], f"Making the {what} environment")
    python = venv_executable(folder, "python", windows=ctx.windows)
    run_uv(
        ctx,
        ["pip", "install", "--python", python, "--require-hashes", "-r", requirements],
        f"Installing the {what} requirements",
    )
    run_uv(ctx, ["pip", "install", "--python", python, "--no-deps", wheel], f"Installing the {what} wheel")


def build_engine_venv(ctx: Context, venv: Path, files: ReleaseFiles) -> None:
    """Check ``uv``, build the engine environment of the release, and check that its service opens no console."""
    require_minimum_uv(ctx)
    build_venv(ctx, venv, files.requirements, files.engine_wheel, "engine")
    require_windowless_pythonw(ctx, venv)


def reported_version(ctx: Context, ian: Path) -> str:
    """Return the engine version that ``ian about --json`` reports."""
    outcome = ctx.run([ian, "about", "--json"], ctx.engine_environment())
    try:
        version = json.loads(outcome.stdout)["engine_version"]
    except (ValueError, KeyError, TypeError):
        version = None
    if outcome.code != 0 or not isinstance(version, str):
        raise InstallError(f"{ian} did not report its version.")
    return version


def service_status(ctx: Context, ian: Path) -> dict[str, Any]:
    """Return ``ian service status --json`` as a dictionary; an unreadable answer counts as not running."""
    outcome = ctx.run([ian, "service", "status", "--json"], ctx.engine_environment())
    try:
        status = json.loads(outcome.stdout)
    except ValueError:
        return {"running": False, "login_start": False}
    return status if isinstance(status, dict) else {"running": False, "login_start": False}


# --- shims, marker and PATH ------------------------------------------------------------------------------------


def _write_atomic(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text, encoding="utf-8", newline="\r\n" if path.suffix == ".cmd" else "\n")
    if executable:
        temporary.chmod(0o755)
    os.replace(temporary, path)


def shim_text(target: str, *, windows: bool) -> str:
    """Return the text of a shim that runs ``target``, a path below the runtime folder with ``/`` separators."""
    if windows:
        return f'@echo off\n"%~dp0..\\{target.replace("/", chr(92))}" %*\n'
    return f'#!/bin/sh\nexec "$(dirname "$0")/../{target}" "$@"\n'


def write_shim(ctx: Context, name: str, target: str) -> None:
    """Write the shim ``name`` in the shim folder, by writing a temporary file and renaming it."""
    if ctx.windows:
        _write_atomic(ctx.bin_dir / f"{name}.cmd", shim_text(target, windows=True))
    else:
        _write_atomic(ctx.bin_dir / name, shim_text(target, windows=False), executable=True)


def remove_shim(ctx: Context, name: str) -> None:
    """Delete the shim ``name`` when it exists."""
    (ctx.bin_dir / (f"{name}.cmd" if ctx.windows else name)).unlink(missing_ok=True)


def write_shims(ctx: Context, install: str, *, adapter: bool) -> None:
    """Point the shims at ``install``; the adapter's shim exists only when the install holds the adapter."""
    folder = f"installs/{install}"
    scripts = "Scripts" if ctx.windows else "bin"
    suffix = ".exe" if ctx.windows else ""
    write_shim(ctx, "ian", f"{folder}/venv/{scripts}/ian{suffix}")
    if adapter:
        write_shim(ctx, "ian-mcp", f"{folder}/mcp/{scripts}/ian-mcp{suffix}")
    else:
        remove_shim(ctx, "ian-mcp")


def write_marker(ctx: Context, install: str, version: str, wheel: Path, requirements: Path) -> None:
    """Write ``current.json`` last, by writing a temporary file and renaming it over the marker."""
    document = {
        "install": install,
        "engine_version": version,
        "wheel_sha256": sha256_of(wheel),
        "requirements_sha256": sha256_of(requirements),
    }
    _write_atomic(ctx.marker, json.dumps(document, indent=2, ensure_ascii=False) + "\n")


def profile_block(runtime: Path) -> str:
    """Return the lines an install writes into a shell profile file."""
    return f'{PROFILE_START}\nexport PATH="{runtime / "bin"}:$PATH"\n{PROFILE_END}\n'


def _split_block(text: str) -> tuple[int, int] | None:
    lines = text.splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if line.strip() == PROFILE_START]
    if not starts:
        return None
    ends = [i for i in range(starts[0] + 1, len(lines)) if lines[i].strip() == PROFILE_END]
    if not ends:
        return None
    return starts[0], ends[0]


def without_block(text: str) -> str | None:
    """Return ``text`` without the marked block (and the blank line before it), or ``None`` when it has none."""
    found = _split_block(text)
    if found is None:
        return None
    lines = text.splitlines(keepends=True)
    start, end = found
    if start > 0 and not lines[start - 1].strip():
        start -= 1
    return "".join(lines[:start] + lines[end + 1 :])


def with_block(text: str, block: str) -> str:
    """Return ``text`` with ``block`` in place of the marked block, or at the end when there is none."""
    found = _split_block(text)
    if found is not None:
        lines = text.splitlines(keepends=True)
        start, end = found
        return "".join(lines[:start]) + block + "".join(lines[end + 1 :])
    separator = "" if not text or text.endswith("\n\n") else ("\n" if text.endswith("\n") else "\n\n")
    return text + separator + block


def profile_targets(ctx: Context) -> list[Path]:
    """Return the profile files that get the block: each that exists, else ``.profile`` (and ``.zprofile`` for zsh)."""
    existing = [ctx.home / name for name in PROFILE_FILE_NAMES if (ctx.home / name).is_file()]
    if existing:
        return existing
    created = [ctx.home / ".profile"]
    if ctx.shell.endswith("zsh"):
        created.append(ctx.home / ".zprofile")
    return created


def _same_folder(entry: str, folder: Path) -> bool:
    expanded = os.path.expandvars(entry.strip().strip('"'))
    return bool(expanded) and os.path.normcase(os.path.normpath(expanded)) == os.path.normcase(os.path.normpath(folder))


def add_path_entry(ctx: Context) -> list[str]:
    """Put the shim folder on the user's ``PATH``; return what was changed, one name for each file or the registry."""
    if ctx.windows:
        store = ctx.user_path()
        current = store.get()
        value, kind = current if current is not None else ("", 2)  # 2 is REG_EXPAND_SZ
        entries = [entry for entry in value.split(";") if entry]
        if any(_same_folder(entry, ctx.bin_dir) for entry in entries):
            return []
        store.set(";".join([*entries, str(ctx.bin_dir)]), kind)
        return ["HKEY_CURRENT_USER\\Environment\\Path"]
    changed = []
    block = profile_block(ctx.runtime)
    for path in profile_targets(ctx):
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        updated = with_block(text, block)
        if updated != text:
            path.write_text(updated, encoding="utf-8", newline="\n")
            changed.append(str(path))
    return changed


def remove_path_entry(ctx: Context) -> list[str]:
    """Take the shim folder off the user's ``PATH``; return what was changed."""
    if ctx.windows:
        store = ctx.user_path()
        current = store.get()
        if current is None:
            return []
        entries = current[0].split(";")
        kept = [entry for entry in entries if not _same_folder(entry, ctx.bin_dir)]
        if len(kept) == len(entries):
            return []
        store.set(";".join(kept), current[1])
        return ["HKEY_CURRENT_USER\\Environment\\Path"]
    changed = []
    for name in PROFILE_FILE_NAMES:
        path = ctx.home / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        without = without_block(text)
        if without is not None:
            path.write_text(without, encoding="utf-8", newline="\n")
            changed.append(str(path))
    return changed


# --- commands ----------------------------------------------------------------------------------------------------


def _stop_old_service(ctx: Context, ian: Path, *, wait: bool) -> bool:
    """Stop the service of the live install when no refresh runs or waits; return whether it ran."""
    status = service_status(ctx, ian)
    if not status.get("running"):
        return False
    while True:
        outcome = ctx.run([ian, "service", "stop", "--when-idle", "--json"], ctx.engine_environment())
        if outcome.code == 0:
            ctx.step("stop-service")
            return True
        if "operation_in_progress" not in outcome.stdout + outcome.stderr:
            raise InstallError(f"ian service stop failed: {(outcome.stderr or outcome.stdout).strip()[-200:]}")
        if not wait:
            raise BusyError("A refresh runs or waits, so the engine service was not stopped. Try again, or use --wait.")
        ctx.step("waiting", reason=BUSY_REASON)
        ctx.sleep(WAIT_SECONDS)


def _enable_login_start(ctx: Context, ian: Path, *, without_login: bool) -> None:
    """Run ``ian service enable``, with ``--start-without-login`` when asked, and raise if it fails."""
    command: list[str | Path] = [ian, "service", "enable", "--json"]
    if without_login:
        command.append("--start-without-login")
    outcome = ctx.run(command, ctx.engine_environment())
    if outcome.code != 0:
        raise InstallError(f"ian service enable failed: {(outcome.stderr or outcome.stdout).strip()[-200:]}")


def install(  # noqa: PLR0913
    ctx: Context,
    files: ReleaseFiles,
    *,
    adapter: bool,
    login_start: bool,
    wait: bool,
    update: bool,
    start_without_login: bool = False,
) -> dict[str, Any]:
    """Install the release beside the live version, switch to it and start its service.

    Nothing that exists changes until the new install is built and has reported its version: a failure up to then
    deletes the new folder and leaves the old install live.
    """
    marker = read_marker(ctx)
    old = marker["install"] if marker else None
    if update and old is None:
        raise InstallError("No engine is installed. Use the install command.")
    if marker and version_key(files.version) < version_key(marker.get("engine_version", "0.0.0")):
        raise InstallError(
            f"The release {files.version} is older than the installed engine {marker.get('engine_version')}. "
            "Nothing was changed."
        )
    keep_adapter = adapter or (old is not None and adapter_command_of(ctx, old).parent.parent.is_dir())
    adapter_wheel, adapter_requirements = files.adapter_wheel, files.adapter_requirements
    if keep_adapter and (adapter_wheel is None or adapter_requirements is None):
        raise InstallError(
            "The release has no adapter wheel or no requirements-mcp.txt, so the adapter cannot be added."
        )
    new = next_install_id(ctx, files.version)
    folder = ctx.installs_dir / new
    try:
        ctx.runtime.mkdir(parents=True, exist_ok=True)
        build_engine_venv(ctx, folder / "venv", files)
        ian = ian_of(ctx, new)
        if reported_version(ctx, ian) != files.version:
            raise InstallError(f"The new engine did not report version {files.version}.")
        ctx.step("engine-built", install=new)
        if adapter_requirements is not None and adapter_wheel is not None and keep_adapter:
            build_venv(ctx, folder / "mcp", adapter_requirements, adapter_wheel, "adapter")
            ctx.step("adapter-built", install=new)
        old_ian = ian_of(ctx, old) if old and ian_of(ctx, old).is_file() else None
        login_was_on = False
        if old_ian is not None:
            login_was_on = bool(service_status(ctx, old_ian).get("login_start"))
            _stop_old_service(ctx, old_ian, wait=wait)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    write_shims(ctx, new, adapter=keep_adapter)
    write_marker(ctx, new, files.version, files.engine_wheel, files.requirements)
    path_changed = add_path_entry(ctx)
    ctx.step("switched", install=new, path_changed=len(path_changed))
    start = ctx.run([ian, "service", "start", "--json"], ctx.engine_environment())
    if start.code != 0:
        raise InstallError(f"ian service start failed: {(start.stderr or start.stdout).strip()[-200:]}")
    enable = login_was_on if old_ian is not None else login_start
    if enable:
        _enable_login_start(ctx, ian, without_login=start_without_login)
    status = service_status(ctx, ian)
    running_version = (status.get("service") or {}).get("engine_version") if status.get("running") else None
    if running_version != files.version:
        raise InstallError(f"The service reports engine version {running_version!r}, not {files.version}.")
    ctx.step("service-running", login_start=bool(status.get("login_start")))
    removed = _delete_other_installs(ctx, keep=new)
    return {
        "install": new,
        "engine_version": files.version,
        "adapter": keep_adapter,
        "login_start": bool(status.get("login_start")),
        "old_installs_removed": removed,
        "bin_folder": str(ctx.bin_dir),
        "runtime_folder": str(ctx.runtime),
    }


def _delete_other_installs(ctx: Context, *, keep: str) -> int:
    """Delete every install folder except ``keep``; a folder that the system keeps stays for the next install."""
    removed = 0
    if ctx.installs_dir.is_dir():
        for path in ctx.installs_dir.iterdir():
            if path.name != keep and path.is_dir():
                shutil.rmtree(path, ignore_errors=True)
                removed += 0 if path.exists() else 1
    return removed


def remove(ctx: Context, *, force: bool) -> dict[str, Any]:
    """Remove the engine program, keeping every database, backup, setting and log."""
    marker = read_marker(ctx)
    ian = ian_of(ctx, marker["install"]) if marker else None
    if ian is not None and ian.is_file():
        command: list[str | Path] = [ian, "service", "uninstall", "--json", *(["--force"] if force else [])]
        outcome = ctx.run(command, ctx.engine_environment())
        if outcome.code != 0:
            if "operation_in_progress" in outcome.stdout + outcome.stderr:
                raise BusyError("A refresh runs or waits. Use --force to stop the service at once.")
            raise InstallError(f"ian service uninstall failed: {(outcome.stderr or outcome.stdout).strip()[-200:]}")
        try:
            document = json.loads(outcome.stdout)
        except ValueError:
            document = {}
        ctx.step("uninstalled", runtime_folder_removed=document.get("runtime_folder_removed"))
        return {"uninstalled": True, **document}
    removed_path = remove_path_entry(ctx)
    folder_removed = False
    if any((ctx.runtime / name).exists() for name in ("current.json", "installs")):
        shutil.rmtree(ctx.runtime, ignore_errors=True)
        folder_removed = not ctx.runtime.exists()
    ctx.step("uninstalled", engine_found=False)
    return {"uninstalled": False, "path_entry_removed": bool(removed_path), "runtime_folder_removed": folder_removed}


def check(ctx: Context) -> dict[str, Any]:
    """Report the live version, the adapter and the service; raise when the live install is missing or broken."""
    marker = read_marker(ctx)
    if marker is None:
        raise InstallError(f"No engine is installed in {ctx.runtime}.")
    install_id = marker["install"]
    ian = ian_of(ctx, install_id)
    if not ian.is_file():
        raise InstallError(f"current.json names the install {install_id}, which is not there.")
    version = reported_version(ctx, ian)
    status = service_status(ctx, ian)
    return {
        "install": install_id,
        "engine_version": version,
        "adapter": adapter_command_of(ctx, install_id).is_file(),
        "service_running": bool(status.get("running")),
        "login_start": bool(status.get("login_start")),
        "runtime_folder": str(ctx.runtime),
    }


def adapter_add(ctx: Context, files: ReleaseFiles) -> dict[str, Any]:
    """Add the adapter to the live install."""
    marker = read_marker(ctx)
    if marker is None:
        raise InstallError("No engine is installed. Install the engine first.")
    if files.adapter_wheel is None or files.adapter_requirements is None:
        raise InstallError("The release has no adapter wheel or no requirements-mcp.txt.")
    if files.version != marker.get("engine_version"):
        raise InstallError(
            f"The adapter {files.version} does not match the installed engine {marker.get('engine_version')}."
        )
    install_id = marker["install"]
    folder = ctx.installs_dir / install_id / "mcp"
    shutil.rmtree(folder, ignore_errors=True)
    try:
        build_venv(ctx, folder, files.adapter_requirements, files.adapter_wheel, "adapter")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    write_shims(ctx, install_id, adapter=True)
    ctx.step("adapter-added", install=install_id)
    return {"install": install_id, "adapter": True, "next": "ian-mcp setup"}


def adapter_remove(ctx: Context) -> dict[str, Any]:
    """Take the adapter away from the live install."""
    marker = read_marker(ctx)
    if marker is None:
        raise InstallError("No engine is installed.")
    install_id = marker["install"]
    shutil.rmtree(ctx.installs_dir / install_id / "mcp", ignore_errors=True)
    remove_shim(ctx, "ian-mcp")
    ctx.step("adapter-removed", install=install_id)
    return {"install": install_id, "adapter": False}


# --- command line ------------------------------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(prog="install_engine.py", description=__doc__.splitlines()[0])
    parser.add_argument("--json", action="store_true", dest="emit_json", help="print one JSON object on each line")
    parser.add_argument(
        "--runtime-dir", type=Path, help=f"the runtime folder; default: {RUNTIME_VARIABLE} or the system's"
    )
    parser.add_argument("--uv", help="the uv program; default: the one that runs this script")
    commands = parser.add_subparsers(dest="command", required=True)

    def source(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--release-dir", type=Path, help="a folder that holds the release files")
        sub.add_argument("--version", help="the release to download; default: the newest, pre-releases included")

    for name in ("install", "update"):
        sub = commands.add_parser(name, help=f"{name} the engine from a release")
        source(sub)
        sub.add_argument("--adapter", action="store_true", help="also install the MCP adapter")
        sub.add_argument(
            "--no-login-start", action="store_true", help="do not start the service at login (first install)"
        )
        sub.add_argument(
            "--start-without-login",
            action="store_true",
            help="Linux only: also start the service when the computer starts, with no one logged in",
        )
        sub.add_argument("--wait", action="store_true", help="wait for a running refresh instead of exiting with 3")
    removal = commands.add_parser("remove", help="remove the engine program and keep the data")
    removal.add_argument("--force", action="store_true", help="stop the service at once, even while a refresh runs")
    commands.add_parser("check", help="report the live version, the adapter and the service")
    adapter = commands.add_parser("adapter", help="add or remove the MCP adapter")
    adapter_commands = adapter.add_subparsers(dest="adapter_command", required=True)
    add = adapter_commands.add_parser("add", help="add the adapter to the live install")
    source(add)
    adapter_commands.add_parser("remove", help="remove the adapter from the live install")
    return parser


def _release_files(ctx: Context, args: argparse.Namespace, scratch: Path) -> ReleaseFiles:
    if args.release_dir is not None:
        return check_release_folder(args.release_dir.resolve())
    download_release(ctx, args.version, scratch)
    return check_release_folder(scratch)


def execute(ctx: Context, args: argparse.Namespace) -> dict[str, Any]:
    """Run the command in ``args`` and return its result."""
    if args.command in {"install", "update"} or (args.command == "adapter" and args.adapter_command == "add"):
        with tempfile.TemporaryDirectory(prefix="ian-release-") as scratch:
            files = _release_files(ctx, args, Path(scratch))
            if args.command == "adapter":
                return adapter_add(ctx, files)
            return install(
                ctx,
                files,
                adapter=args.adapter,
                login_start=not args.no_login_start,
                wait=args.wait,
                update=args.command == "update",
                start_without_login=args.start_without_login,
            )
    if args.command == "remove":
        return remove(ctx, force=args.force)
    if args.command == "check":
        return check(ctx)
    return adapter_remove(ctx)


def main(argv: Sequence[str] | None = None, *, context: Context | None = None) -> int:
    """Run one command and return the exit code: 0, 1 or 3."""
    args = build_parser().parse_args(argv)
    emit_json = bool(args.emit_json)
    try:
        ctx = context or default_context(runtime=args.runtime_dir, emit_json=emit_json, uv=args.uv)
        ctx.emit_json = emit_json
        result = execute(ctx, args)
    except InstallError as error:
        if emit_json:
            sys.stdout.write(
                json.dumps({"event": "error", "reason": error.reason, "message": str(error)}, ensure_ascii=False) + "\n"
            )
        else:
            sys.stderr.write(f"install_engine: {error}\n")
        return error.exit_code
    if emit_json:
        sys.stdout.write(json.dumps({"event": "result", "ok": True, **result}, ensure_ascii=False) + "\n")
    else:
        sys.stdout.write(f"done: {json.dumps(result, ensure_ascii=False)}\n")
    return 0


if __name__ == "__main__":
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.exit(main())
