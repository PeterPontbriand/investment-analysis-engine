"""Check that a database written by the last published release upgrades, and that its saved runs still open.

The release workflow runs this check on Windows, macOS and Linux, as
``python -m scripts.release_upgrade_check --dir <release files> --previous-dir <previous release files>``. It is the
release check "a database written by the last pre-release upgrades, and its saved runs open in detail". Standard
library only.

The check works offline in a new runtime folder, with new settings, data, log and home folders:

1. It verifies the previous release's files against that release's ``SHA256SUMS``.
2. It installs the previous release with that release's own install script.
3. It copies the sample that the previous release ships over the user's database, and lets the previous
   engine bring it to its own revision with ``ian db upgrade``. The user's database then holds saved runs and a
   watchlist, written by the previous release, with no provider request.
4. It records the saved runs and the watchlists, and which runs the previous engine opens with ``ian runs show``.
5. It updates to the new release with the new release's install script, and upgrades the database with
   ``ian db upgrade``, which makes a backup first.
6. It checks that every saved run and every watchlist is still there with the same ID, that the upgrade made a backup
   when the revision changed, and that every run the previous engine opened still opens.
7. It checks the same in a sample workspace that the previous release created, whose copy the new engine brings up to
   date when it opens the workspace. A run that the previous
   engine already refused may stay refused: before ``1.0.0`` an older run shape is refused by version.

It prints one summary line and exits 0, or prints one plain line to standard error and exits 1.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from scripts.release_assets import (
    COMMAND_TIMEOUT_SECONDS,
    PACKAGE_FILE_NAME,
    ReleaseError,
    clean_environment,
    normalize_version,
    release_files,
    release_wheels,
    run_command,
    sha256_of,
    venv_executable,
    wheel_version,
)

CHECKSUMS_NAME = "SHA256SUMS"
SAMPLE_FILE_NAME = "sample.sqlite3"
"""The file name of the sample each engine wheel ships in ``investment_analysis_engine/sample_data``."""
DATABASE_SIDECARS = ("-wal", "-shm", "-journal")
"""The journal files SQLite may keep beside a database."""
SAMPLE_WORKSPACE_NAME = "upgrade-check"
"""The sample workspace the previous release creates, whose copy the new release must bring up to date."""
UPGRADED_STATES = ("upgraded", "ready")
"""The states ``ian db upgrade --json`` reports after a successful upgrade, or when no upgrade was needed."""


@dataclass(frozen=True)
class DatabaseSnapshot:
    """What the check compares before and after the update: run IDs, watchlist IDs and the runs that open."""

    run_ids: frozenset[str]
    watchlist_ids: frozenset[str]
    opened_run_ids: frozenset[str]


def verify_checksums(directory: Path) -> None:
    """Check every file that ``directory``'s ``SHA256SUMS`` names against its SHA-256; raise on any difference.

    Raises:
        ReleaseError: If the list is missing, empty or malformed, names a file that is missing, or a file differs.
    """
    sums = directory / CHECKSUMS_NAME
    try:
        lines = [line for line in sums.read_text(encoding="utf-8").splitlines() if line.strip()]
    except OSError as error:
        raise ReleaseError(f"cannot read {sums}: {error}") from error
    if not lines:
        raise ReleaseError(f"{sums} names no files")
    for line in lines:
        digest, separator, name = line.partition("  ")
        if not separator or len(digest) != 64 or not name or "/" in name or "\\" in name:
            raise ReleaseError(f"{sums} holds a line that is not '<sha256>  <file name>': {line!r}")
        path = directory / name
        if not path.is_file():
            raise ReleaseError(f"{name}, which {CHECKSUMS_NAME} names, does not exist in {directory}")
        if sha256_of(path) != digest.lower():
            raise ReleaseError(f"{name} does not match its SHA-256 in {sums}")


def compare_snapshots(before: DatabaseSnapshot, after: DatabaseSnapshot) -> list[str]:
    """Return one sentence for each way ``after`` lost what ``before`` held; an empty list means nothing was lost."""
    problems: list[str] = []
    if lost := sorted(before.run_ids - after.run_ids):
        problems.append(f"saved runs missing after the upgrade: {', '.join(lost)}")
    if lost := sorted(before.watchlist_ids - after.watchlist_ids):
        problems.append(f"watchlists missing after the upgrade: {', '.join(lost)}")
    if refused := sorted(before.opened_run_ids - after.opened_run_ids):
        problems.append(f"saved runs that the previous release opened and this release refuses: {', '.join(refused)}")
    return problems


def new_install_folder(before: set[str], after: set[str]) -> str:
    """Return the one install folder name in ``after`` that is not in ``before``; raise unless there is exactly one."""
    added = sorted(after - before)
    if len(added) != 1:
        raise ReleaseError(f"expected one new install folder after the update, found {added or 'none'}")
    return added[0]


def opens(ian: Path, run_id: str, *, cwd: Path, env: Mapping[str, str], workspace: Sequence[str] = ()) -> bool:
    """Return whether ``ian runs show <run_id> --json`` exits 0, which it does only for a run it can open.

    ``workspace`` is empty for the user's own workspace, or ``("--workspace", <name>)``.
    """
    try:
        completed = subprocess.run(  # noqa: S603
            [str(ian), *workspace, "runs", "show", run_id, "--json"],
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
        raise ReleaseError(f"ian runs show {run_id} could not run: {type(error).__name__}: {error}") from error
    return completed.returncode == 0


def json_of(ian: Path, *arguments: str, cwd: Path, env: Mapping[str, str]) -> dict[str, object]:
    """Run ``ian <arguments>`` and return the JSON document it prints."""
    what = f"ian {' '.join(arguments)}"
    output = run_command([ian, *arguments], cwd=cwd, env=env, what=what)
    try:
        document = json.loads(output)
    except ValueError as error:
        raise ReleaseError(f"{what} printed no JSON document: {error}") from error
    if not isinstance(document, dict):
        raise ReleaseError(f"{what} printed JSON that is not an object")
    return document


def item_ids(document: Mapping[str, object], key: str, what: str) -> frozenset[str]:
    """Return the ``key`` of every item in a list document; raise when the list has more pages."""
    if document.get("has_more"):
        raise ReleaseError(f"{what} has more than one page, which the upgrade check does not read")
    items = document.get("items")
    if not isinstance(items, list):
        raise ReleaseError(f"{what} printed no item list")
    return frozenset(str(item[key]) for item in items if isinstance(item, dict) and key in item)


def snapshot(ian: Path, *, cwd: Path, env: Mapping[str, str], workspace: str | None = None) -> DatabaseSnapshot:
    """Record the saved runs and the watchlists of a workspace, and which runs ``ian`` opens.

    ``workspace`` names a sample workspace, or is ``None`` for the user's own database.
    """
    chosen = () if workspace is None else ("--workspace", workspace)
    runs = item_ids(
        json_of(ian, *chosen, "runs", "list", "--json", cwd=cwd, env=env), "analysis_run_id", "ian runs list"
    )
    watchlists = item_ids(
        json_of(ian, *chosen, "watchlist", "list", "--json", cwd=cwd, env=env), "watchlist_id", "ian watchlist list"
    )
    opened = frozenset(run_id for run_id in runs if opens(ian, run_id, cwd=cwd, env=env, workspace=chosen))
    return DatabaseSnapshot(run_ids=runs, watchlist_ids=watchlists, opened_run_ids=opened)


def upgrade(ian: Path, *, cwd: Path, env: Mapping[str, str], backup_first: bool) -> str:
    """Run ``ian db upgrade --json`` and return the revision it reports; raise unless the database is ready."""
    arguments = ["db", "upgrade", "--json"] if backup_first else ["db", "upgrade", "--json", "--no-backup"]
    report = json_of(ian, *arguments, cwd=cwd, env=env)
    if report.get("state") not in UPGRADED_STATES or report.get("current_revision") != report.get("expected_revision"):
        raise ReleaseError(f"ian db upgrade did not leave the database ready: {report}")
    return str(report.get("current_revision"))


def installed_ian(runtime: Path, folder: str) -> Path:
    """Return the ``ian`` command of the install folder ``folder`` in ``runtime``."""
    return venv_executable(runtime / "installs" / folder / "venv", "ian")


def install_folders(runtime: Path) -> set[str]:
    """Return the names of the install folders in ``runtime``."""
    installs = runtime / "installs"
    return {path.name for path in installs.iterdir() if path.is_dir()} if installs.is_dir() else set()


def bundled_sample(ian: Path) -> Path:
    """Return the sample file that the engine of ``ian``'s virtual environment ships."""
    venv = ian.parent.parent
    found = sorted(venv.rglob(f"{PACKAGE_FILE_NAME}/sample_data/{SAMPLE_FILE_NAME}"))
    if len(found) != 1:
        raise ReleaseError(f"expected one shipped sample in {venv}, found {len(found)}")
    return found[0]


def replace_database(database: Path, source: Path) -> None:
    """Put a copy of ``source`` in the place of ``database``, removing its journal files first.

    The install starts the engine's service, which creates an empty user's database; the check replaces it while the
    service is stopped.
    """
    for suffix in DATABASE_SIDECARS:
        database.with_name(database.name + suffix).unlink(missing_ok=True)
    database.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, database)


def upgrade_check(directory: Path, previous: Path) -> str:
    """Run the check described in the module docstring and return its summary line."""
    directory, previous = directory.resolve(), previous.resolve()
    verify_checksums(previous)
    release_files(previous)
    release_files(directory)
    old_version = normalize_version(wheel_version(release_wheels(previous)[PACKAGE_FILE_NAME]))
    new_version = normalize_version(wheel_version(release_wheels(directory)[PACKAGE_FILE_NAME]))
    uv = shutil.which("uv")
    if uv is None:
        raise ReleaseError("uv is not on the path")
    with tempfile.TemporaryDirectory(prefix="ian-upgrade-check-", ignore_cleanup_errors=True) as folder_name:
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
                "HOME": str(home),
                "USERPROFILE": str(home),
            }
        )

        def script(release: Path, *arguments: str | Path) -> None:
            command: list[str | Path] = [sys.executable, release / "install_engine.py", "--json", "--uv", uv]
            run_command([*command, *arguments], cwd=folder, env=env, what=f"{release.name} install_engine.py")

        script(previous, "install", "--release-dir", previous, "--no-login-start")
        old_folders = install_folders(runtime)
        if len(old_folders) != 1:
            raise ReleaseError(f"expected one install folder after installing {old_version}, found {old_folders}")
        old_ian = installed_ian(runtime, next(iter(old_folders)))
        run_command([old_ian, "service", "stop"], cwd=folder, env=env, what="ian service stop")
        database = Path(str(json_of(old_ian, "db", "status", "--json", cwd=folder, env=env).get("database_path")))
        replace_database(database, bundled_sample(old_ian))
        old_revision = upgrade(old_ian, cwd=folder, env=env, backup_first=False)
        before = snapshot(old_ian, cwd=folder, env=env)
        if not before.opened_run_ids:
            raise ReleaseError(f"{old_version} opens none of the saved runs in its own sample, so nothing is checked")
        json_of(old_ian, "workspace", "create", SAMPLE_WORKSPACE_NAME, "--json", cwd=folder, env=env)
        sample_before = snapshot(old_ian, cwd=folder, env=env, workspace=SAMPLE_WORKSPACE_NAME)

        script(directory, "update", "--release-dir", directory)
        new_ian = installed_ian(runtime, new_install_folder(old_folders, install_folders(runtime)))
        run_command([new_ian, "service", "stop"], cwd=folder, env=env, what="ian service stop")
        new_revision = upgrade(new_ian, cwd=folder, env=env, backup_first=True)
        if new_revision != old_revision:
            backups = json_of(new_ian, "db", "backups", "--json", cwd=folder, env=env).get("backups")
            if not isinstance(backups, list) or not any(
                isinstance(item, dict) and item.get("kind") == "before_upgrade" for item in backups
            ):
                raise ReleaseError(f"the upgrade from {old_revision} to {new_revision} made no backup first")
        after = snapshot(new_ian, cwd=folder, env=env)
        problems = compare_snapshots(before, after)
        sample_after = snapshot(new_ian, cwd=folder, env=env, workspace=SAMPLE_WORKSPACE_NAME)
        problems += [
            f"in the sample workspace, {problem}" for problem in compare_snapshots(sample_before, sample_after)
        ]
        if problems:
            raise ReleaseError("; ".join(problems))
        script(directory, "remove")
    return (
        f"upgrade check passed: {old_version} ({old_revision}) to {new_version} ({new_revision}), "
        f"{len(before.run_ids)} saved runs, {len(before.opened_run_ids)} open in both, "
        f"{len(before.watchlist_ids)} watchlists; sample workspace: {len(sample_before.run_ids)} saved runs, "
        f"{len(sample_before.opened_run_ids)} open in both"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check; return 0 when it passes and 1 after printing one line when it does not."""
    parser = argparse.ArgumentParser(
        prog="python -m scripts.release_upgrade_check", description=__doc__.splitlines()[0]
    )
    parser.add_argument("--dir", required=True, type=Path, dest="directory", help="the new release's files")
    parser.add_argument("--previous-dir", required=True, type=Path, help="the last published release's files")
    args = parser.parse_args(argv)
    try:
        print(upgrade_check(args.directory, args.previous_dir))
    except ReleaseError as error:
        print(f"release_upgrade_check: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
