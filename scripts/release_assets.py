"""Check, describe and prove the files of an engine release: the engine's wheel and the MCP adapter's wheel.

The release workflow runs these commands with the standard library only, as ``python -m scripts.release_assets
<command>``. Each command prints its result and exits 0, or prints one plain line to standard error and exits 1.

* ``verify-tag --tag <tag> --version-file pyproject.toml``: the tag is ``v`` plus the project version, compared after
  normalising the version the way PEP 440 does for the forms this repository uses; prints the normalised version.
* ``project-version --version-file pyproject.toml``: prints the normalised project version.
* ``is-prerelease --version <version>``: prints ``true`` when the version has an ``a``, ``b`` or ``rc`` part, else
  ``false``.
* ``checksums --dir <dir> --out <file>``: writes the SHA-256 of the release files in ``<dir>`` (the two wheels, the two
  requirement lists, ``install_engine.py``, ``install.sh``, ``install.ps1`` and the documentation zip when there is
  one) in the ``sha256sum`` text format, with LF line endings.
* ``check-notes --version <version>``: ``docs/releases/<version>.md`` exists and holds the four required headings.
* ``provider-health-gate --version <version> --conclusion <conclusion>``: the conclusion of the latest completed
  Provider Health run on ``main`` must be ``success`` for a release that is not a pre-release; for a pre-release a
  conclusion other than ``success`` is printed as a warning and does not stop the release.
* ``install-check --dir <dir>``: runs the install script on the release files in a new runtime folder, starts the
  installed engine, connects the installed adapter to the engine's service once, and exercises the script's check,
  adapter, update and remove commands.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
import urllib.request
from collections.abc import Mapping, Sequence
from pathlib import Path

PACKAGE_FILE_NAME = "investment_analysis_engine"
ADAPTER_FILE_NAME = "investment_analysis_mcp"
"""The file-name form of the MCP adapter's distribution, whose wheel each release carries beside the engine's."""
REQUIREMENTS_NAME = "requirements.txt"
ADAPTER_REQUIREMENTS_NAME = "requirements-mcp.txt"
INSTALL_SCRIPT_NAMES = ("install_engine.py", "install.sh", "install.ps1")
"""The install script and its two launchers, which each release holds unchanged from the ``scripts`` folder."""
DOCS_SITE_PATTERN = "docs-site-*.zip"
"""The documentation website's pages in one zip, ``docs-site-<version>.zip``, which a release carries once built."""
REQUIRED_HEADINGS = (
    "## API versions",
    "## Stored document versions changed",
    "## Older saved runs",
    "## Not in this release",
)
"""The headings every release's notes carry, in this order."""
VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[.\-_]?(a|alpha|b|beta|rc|c|pre|preview)[.\-_]?(\d+))?$")
PRE_RELEASE_SPELLINGS = {
    "a": "a",
    "alpha": "a",
    "b": "b",
    "beta": "b",
    "rc": "rc",
    "c": "rc",
    "pre": "rc",
    "preview": "rc",
}
WHEEL_NAME_PATTERN = re.compile(
    rf"^(?P<name>{PACKAGE_FILE_NAME}|{ADAPTER_FILE_NAME})-(?P<version>[^-]+)-py3-none-any\.whl$"
)
PYTHON_VERSION = "3.12"
"""The Python the install check builds its environment with."""
COMMAND_TIMEOUT_SECONDS = 900
LAUNCH_LINE_TIMEOUT_SECONDS = 60
STOP_TIMEOUT_SECONDS = 20
REQUEST_TIMEOUT_SECONDS = 30


class ReleaseError(Exception):
    """A release check failed; the message is the one line shown to the user."""


def normalize_version(text: str) -> str:
    """Return ``text`` as the normalised PEP 440 version, or raise for a form this repository does not use."""
    match = VERSION_PATTERN.fullmatch(text.strip().lower())
    if match is None:
        raise ReleaseError(
            f"unrecognised version {text!r}: expected N.N.N, optionally followed by a, b or rc and a number"
        )
    major, minor, patch, kind, number = match.groups()
    base = f"{int(major)}.{int(minor)}.{int(patch)}"
    if kind is None:
        return base
    return f"{base}{PRE_RELEASE_SPELLINGS[kind]}{int(number)}"


def is_prerelease(version: str) -> bool:
    """Return whether the normalised ``version`` has an ``a``, ``b`` or ``rc`` part."""
    return re.search(r"(a|b|rc)\d+$", normalize_version(version)) is not None


def read_project_version(version_file: Path) -> str:
    """Return the ``project.version`` of a ``pyproject.toml``."""
    try:
        with version_file.open("rb") as handle:
            version = tomllib.load(handle)["project"]["version"]
    except (OSError, KeyError, tomllib.TOMLDecodeError) as error:
        raise ReleaseError(f"cannot read the project version from {version_file}: {error}") from error
    if not isinstance(version, str):
        raise ReleaseError(f"the project version in {version_file} is not text")
    return version


def verify_tag(tag: str, version_file: Path) -> str:
    """Return the normalised project version after checking that ``tag`` is ``v`` plus that version."""
    if not tag.startswith("v"):
        raise ReleaseError(f"tag {tag!r} does not start with 'v'")
    tag_version = normalize_version(tag[1:])
    project_version = normalize_version(read_project_version(version_file))
    if tag_version != project_version:
        raise ReleaseError(
            f"tag {tag!r} does not match the project version {project_version}: expected v{project_version}"
        )
    return project_version


PROVIDER_HEALTH_SUCCESS = "success"
"""The conclusion GitHub gives a workflow run whose jobs all passed."""


def provider_health_gate(version: str, conclusion: str) -> str:
    """Return the line to print about the latest Provider Health run; raise when it stops a release.

    Args:
        version: The version being released.
        conclusion: The conclusion of the latest completed Provider Health run on ``main``, such as ``success`` or
            ``failure``, or ``none`` when there is no completed run.

    Raises:
        ReleaseError: If the version is not a pre-release and the conclusion is not ``success``.
    """
    if conclusion == PROVIDER_HEALTH_SUCCESS:
        return "the latest Provider Health run passed"
    problem = (
        f"the latest Provider Health run on main has the conclusion {conclusion!r}, not {PROVIDER_HEALTH_SUCCESS!r}"
    )
    if is_prerelease(version):
        return f"::warning::{problem}; a pre-release goes on, but {normalize_version(version)} could not be a release"
    raise ReleaseError(f"{problem}; a release that is not a pre-release needs a passing run")


def sha256_of(path: Path) -> str:
    """Return the SHA-256 of a file as lowercase hexadecimal."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def release_wheels(directory: Path) -> dict[str, Path]:
    """Return the engine's wheel and the adapter's wheel in ``directory`` by name; both have the same version."""
    wheels = sorted(directory.glob("*.whl"))
    if len(wheels) != 2:  # noqa: PLR2004 - the engine's wheel and the adapter's wheel
        raise ReleaseError(
            f"expected exactly two wheels in {directory}, the engine's and the adapter's, found {len(wheels)}"
        )
    by_name = {wheel_name(wheel): wheel for wheel in wheels}
    if set(by_name) != {PACKAGE_FILE_NAME, ADAPTER_FILE_NAME}:
        raise ReleaseError(f"expected one {PACKAGE_FILE_NAME} wheel and one {ADAPTER_FILE_NAME} wheel in {directory}")
    versions = {normalize_version(wheel_version(wheel)) for wheel in wheels}
    if len(versions) != 1:
        raise ReleaseError(f"the two wheels have different versions: {', '.join(sorted(versions))}")
    return by_name


def release_files(directory: Path) -> list[Path]:
    """Return the release files in ``directory``, ordered by file name.

    They are the two wheels, the two hashed requirement lists, the install script with its two launchers and, when the
    folder holds one, the documentation website's zip. A folder with more than one such zip is an error.
    """
    wheels = release_wheels(directory)
    others = [directory / name for name in (REQUIREMENTS_NAME, ADAPTER_REQUIREMENTS_NAME, *INSTALL_SCRIPT_NAMES)]
    for path in others:
        if not path.is_file():
            raise ReleaseError(f"{path} does not exist")
    sites = sorted(directory.glob(DOCS_SITE_PATTERN))
    if len(sites) > 1:
        raise ReleaseError(f"expected at most one documentation zip in {directory}, found {len(sites)}")
    return sorted([*wheels.values(), *others, *sites], key=lambda path: path.name)


def checksum_text(directory: Path) -> str:
    """Return the ``sha256sum`` text of the release files in ``directory``, one LF-ended line each."""
    return "".join(f"{sha256_of(path)}  {path.name}\n" for path in release_files(directory))


def write_checksums(directory: Path, out: Path) -> None:
    """Write the checksum file with LF line endings."""
    out.write_bytes(checksum_text(directory).encode("utf-8"))


def check_notes(version: str, repository: Path | None = None) -> Path:
    """Return the notes of ``version`` after checking the file exists and has the required headings.

    ``repository`` defaults to the current folder, so the command runs from the repository root.
    """
    repository = Path.cwd() if repository is None else repository
    notes = repository / "docs" / "releases" / f"{version}.md"
    if not notes.is_file():
        raise ReleaseError(f"release notes {notes.relative_to(repository).as_posix()} do not exist")
    lines = {line.strip() for line in notes.read_text(encoding="utf-8").splitlines()}
    missing = [heading for heading in REQUIRED_HEADINGS if heading not in lines]
    if missing:
        raise ReleaseError(f"release notes {notes.name} lack the heading {missing[0]!r}")
    return notes


def clean_environment(extra: Mapping[str, str]) -> dict[str, str]:
    """Return the current environment without ``PYTHONPATH`` and every ``IAN_*`` variable, plus ``extra``."""
    env = {
        key: value for key, value in os.environ.items() if key != "PYTHONPATH" and not key.upper().startswith("IAN_")
    }
    env.update(extra)
    return env


def run_command(command: Sequence[str | Path], *, cwd: Path, env: Mapping[str, str], what: str) -> str:
    """Run ``command`` without a shell and return its standard output; a failure raises with the last output lines."""
    try:
        completed = subprocess.run(  # noqa: S603
            [str(part) for part in command],
            cwd=cwd,
            env=dict(env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ReleaseError(f"{what} could not run: {type(error).__name__}: {error}") from error
    if completed.returncode != 0:
        text = (completed.stderr or completed.stdout).strip()
        detail = " | ".join(text.splitlines()[-4:]) or f"exit code {completed.returncode}"
        raise ReleaseError(f"{what} failed: {detail}")
    return completed.stdout


def venv_executable(venv: Path, name: str) -> Path:
    """Return the path of an executable in a virtual environment, for Windows and for POSIX layouts."""
    if os.name == "nt":
        return venv / "Scripts" / f"{name}.exe"
    return venv / "bin" / name


def _wheel_match(wheel: Path) -> re.Match[str]:
    match = WHEEL_NAME_PATTERN.fullmatch(wheel.name)
    if match is None:
        raise ReleaseError(
            f"wheel name {wheel.name!r} is not {PACKAGE_FILE_NAME}-<version>-py3-none-any.whl or "
            f"{ADAPTER_FILE_NAME}-<version>-py3-none-any.whl"
        )
    return match


def wheel_name(wheel: Path) -> str:
    """Return the distribution name, in file-name form, of a wheel."""
    return _wheel_match(wheel).group("name")


def wheel_version(wheel: Path) -> str:
    """Return the version in a wheel's file name."""
    return _wheel_match(wheel).group("version")


def read_launch_line(process: subprocess.Popen[str]) -> str:
    """Return the first line ``process`` prints, waiting at most ``LAUNCH_LINE_TIMEOUT_SECONDS``."""
    assert process.stdout is not None
    lines: queue.Queue[str] = queue.Queue()
    threading.Thread(target=lambda: lines.put(process.stdout.readline()), daemon=True).start()  # type: ignore[union-attr]
    try:
        line = lines.get(timeout=LAUNCH_LINE_TIMEOUT_SECONDS)
    except queue.Empty as error:
        raise ReleaseError(f"ian serve printed no launch line within {LAUNCH_LINE_TIMEOUT_SECONDS} seconds") from error
    if not line.strip():
        raise ReleaseError(f"ian serve ended without a launch line (exit code {process.poll()})")
    return line


def stop_server(process: subprocess.Popen[str]) -> None:
    """Stop ``ian serve`` by closing its standard input; kill it and raise when it does not exit 0 in time."""
    assert process.stdin is not None
    try:
        process.stdin.close()
        code = process.wait(timeout=STOP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as error:
        process.kill()
        process.wait()
        raise ReleaseError(
            f"ian serve did not exit within {STOP_TIMEOUT_SECONDS} seconds of closing its input"
        ) from error
    if code != 0:
        raise ReleaseError(f"ian serve exited with code {code} after its input closed")


def install_check(directory: Path) -> None:
    """Run the install script on the release files, check the installed engine and adapter, and remove them again.

    The script installs into a new runtime folder with the adapter, then the check runs ``ian about``, the sample
    check, ``ian serve`` and the adapter check on the installed commands. Then the script checks, removes and adds the
    adapter, updates to the same files, and removes the engine. Nothing is left in the user's folders: the settings,
    data and log folders, the runtime folder and the home folder are new, and the script takes its own ``PATH`` entry
    away again.
    """
    directory = directory.resolve()
    release_files(directory)
    wheels = release_wheels(directory)
    version = normalize_version(wheel_version(wheels[PACKAGE_FILE_NAME]))
    uv = shutil.which("uv")
    if uv is None:
        raise ReleaseError("uv is not on the path")
    with tempfile.TemporaryDirectory(prefix="ian-release-check-", ignore_cleanup_errors=True) as folder_name:
        folder = Path(folder_name)
        runtime = folder / "runtime"
        home = folder / "home"
        home.mkdir()
        env = clean_environment(
            {
                "IAN_CONFIG_DIR": str(folder / "config"),
                "IAN_DATA_DIR": str(folder / "data"),
                "IAN_LOG_DIR": str(folder / "logs"),
                "IAN_RUNTIME_DIR": str(runtime),
                "IAN_MCP_CONFIG_DIR": str(folder / "adapter"),
                "HOME": str(home),
                "USERPROFILE": str(home),
            }
        )
        script: list[str | Path] = [sys.executable, directory / "install_engine.py", "--json", "--uv", uv]

        def engine(*arguments: str | Path) -> dict[str, object]:
            output = run_command([*script, *arguments], cwd=folder, env=env, what=f"install_engine.py {arguments[0]}")
            return dict(json.loads(output.strip().splitlines()[-1]))

        engine("install", "--release-dir", directory, "--adapter", "--no-login-start")
        venv = runtime / "installs" / f"{version}-1" / "venv"
        ian = venv_executable(venv, "ian")
        about = json.loads(run_command([ian, "about", "--json"], cwd=folder, env=env, what="ian about --json"))
        if normalize_version(str(about.get("engine_version"))) != version:
            raise ReleaseError(f"ian about reports engine version {about.get('engine_version')!r}, expected {version}")
        for key in ("installation_folder", "commit", "uncommitted_changes"):
            if about.get(key) is not None:
                raise ReleaseError(f"ian about reports {key} {about.get(key)!r}, expected null")
        run_command([ian, "service", "stop"], cwd=folder, env=env, what="ian service stop")
        sample_check(ian, folder, env)
        serve_check(ian, folder, env, version)
        ian_mcp = venv_executable(runtime / "installs" / f"{version}-1" / "mcp", "ian-mcp")
        adapter_check(ian, ian_mcp, folder, env, version)
        report = engine("check")
        if report.get("engine_version") != version or report.get("adapter") is not True:
            raise ReleaseError(f"install_engine.py check reported {report}")
        engine("adapter", "remove")
        engine("adapter", "add", "--release-dir", directory)
        engine("update", "--release-dir", directory)
        if not (runtime / "installs" / f"{version}-2").is_dir() or (runtime / "installs" / f"{version}-1").exists():
            raise ReleaseError("the update did not leave exactly the new install folder")
        run_command([ian_of_runtime(runtime, version), "service", "stop"], cwd=folder, env=env, what="ian service stop")
        engine("remove")


def ian_of_runtime(runtime: Path, version: str) -> Path:
    """Return the ``ian`` command of the second install of ``version`` in ``runtime``."""
    return venv_executable(runtime / "installs" / f"{version}-2" / "venv", "ian")


def adapter_check(ian: Path, ian_mcp: Path, folder: Path, env: Mapping[str, str], version: str) -> None:
    """Check the adapter's version, start the engine's service, set the adapter up, and connect it once."""
    reported = run_command([ian_mcp, "--version"], cwd=folder, env=env, what="ian-mcp --version").split()[-1]
    if normalize_version(reported) != version:
        raise ReleaseError(f"ian-mcp reports version {reported!r}, expected {version}")
    run_command([ian, "service", "start"], cwd=folder, env=env, what="ian service start")
    try:
        run_command([ian_mcp, "setup"], cwd=folder, env=env, what="ian-mcp setup")
        status = run_command([ian_mcp, "status"], cwd=folder, env=env, what="ian-mcp status")
        if not status.startswith("Connected to the engine service."):
            raise ReleaseError(f"ian-mcp status did not connect: {status.strip()}")
    finally:
        run_command([ian, "service", "stop"], cwd=folder, env=env, what="ian service stop")


SAMPLE_CHECK_NAME = "release-check"


def sample_check(ian: Path, folder: Path, env: Mapping[str, str]) -> None:
    """Create a sample workspace from the shipped sample, check it is listed, and delete it."""
    listed = json.loads(
        run_command([ian, "workspace", "list", "--json"], cwd=folder, env=env, what="listing workspaces")
    )
    if not listed.get("sample", {}).get("available"):
        raise ReleaseError(f"the release files do not ship an available sample: {listed}")
    created = json.loads(
        run_command(
            [ian, "workspace", "create", SAMPLE_CHECK_NAME, "--json"],
            cwd=folder,
            env=env,
            what="creating a sample workspace",
        )
    )
    if created.get("name") != SAMPLE_CHECK_NAME or created.get("kind") != "sample":
        raise ReleaseError(f"creating a sample workspace returned an unexpected document: {created}")
    after = json.loads(
        run_command([ian, "workspace", "list", "--json"], cwd=folder, env=env, what="listing workspaces")
    )
    if (SAMPLE_CHECK_NAME, "sample") not in {(item.get("name"), item.get("kind")) for item in after.get("items", [])}:
        raise ReleaseError(f"the new sample workspace is not listed: {after}")
    run_command(
        [ian, "workspace", "delete", SAMPLE_CHECK_NAME, "--yes", "--json"],
        cwd=folder,
        env=env,
        what="deleting the sample workspace",
    )


def serve_check(ian: Path, folder: Path, env: Mapping[str, str], version: str) -> None:
    """Start ``ian serve``, ask ``/v1/info`` for the engine version and stop the server."""
    try:
        process = subprocess.Popen(  # noqa: S603
            [str(ian), "serve"],
            cwd=folder,
            env=dict(env),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
    except OSError as error:
        raise ReleaseError(f"ian serve could not start: {error}") from error
    try:
        try:
            launch = json.loads(read_launch_line(process))
            port, token = int(launch["port"]), str(launch["token"])
        except (ValueError, KeyError, TypeError) as error:
            raise ReleaseError(f"ian serve printed a launch line that is not a port and a token: {error}") from error
        request = urllib.request.Request(  # noqa: S310
            f"http://127.0.0.1:{port}/v1/info", headers={"Authorization": f"Bearer {token}"}
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:  # noqa: S310
                info = json.loads(response.read().decode("utf-8"))
        except (OSError, ValueError) as error:
            raise ReleaseError(f"GET /v1/info failed: {error}") from error
        if normalize_version(str(info.get("engine_version"))) != version:
            raise ReleaseError(f"/v1/info reports engine version {info.get('engine_version')!r}, expected {version}")
    except BaseException:
        process.kill()
        process.wait()
        raise
    stop_server(process)


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(prog="python -m scripts.release_assets", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-tag", help="check the tag against the project version")
    verify.add_argument("--tag", required=True)
    verify.add_argument("--version-file", required=True, type=Path)
    current = commands.add_parser("project-version", help="print the normalised project version")
    current.add_argument("--version-file", required=True, type=Path)
    pre = commands.add_parser("is-prerelease", help="print true when the version is a pre-release")
    pre.add_argument("--version", required=True)
    sums = commands.add_parser("checksums", help="write SHA256SUMS")
    sums.add_argument("--dir", required=True, type=Path, dest="directory")
    sums.add_argument("--out", required=True, type=Path)
    notes = commands.add_parser("check-notes", help="check the release notes file")
    notes.add_argument("--version", required=True)
    health = commands.add_parser(
        "provider-health-gate", help="check the latest Provider Health run before a release that is not a pre-release"
    )
    health.add_argument("--version", required=True)
    health.add_argument("--conclusion", required=True)
    install = commands.add_parser(
        "install-check", help="install the release files, start the engine, connect the adapter"
    )
    install.add_argument("--dir", required=True, type=Path, dest="directory")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one command; return 0 on success and 1 after printing one line on failure."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "verify-tag":
            print(verify_tag(args.tag, args.version_file))
        elif args.command == "project-version":
            print(normalize_version(read_project_version(args.version_file)))
        elif args.command == "is-prerelease":
            print("true" if is_prerelease(args.version) else "false")
        elif args.command == "checksums":
            write_checksums(args.directory, args.out)
        elif args.command == "check-notes":
            check_notes(args.version)
        elif args.command == "provider-health-gate":
            print(provider_health_gate(args.version, args.conclusion))
        else:
            install_check(args.directory)
            print("install check passed")
    except ReleaseError as error:
        print(f"release_assets: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
