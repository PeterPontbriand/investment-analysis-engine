"""Run the command-line workflow on a clean clone with real provider requests: release check 4.

The workflow "Clean clone check" (``.github/workflows/clean-clone-check.yaml``) clones the repository, follows the
developer setup guide's commands (``uv sync`` and ``uv run python -m scripts.install_command``), and then runs this
script from the clone with system Python, as ``python -m scripts.clean_clone_check --work-dir <folder>``. Standard
library only.

The script uses the ``ian`` command on the path, with new settings, data and log folders below ``--work-dir``. The SEC
identity comes from ``SEC_USER_AGENT``. It runs, in order:

1. ``ian --help`` and ``ian about --json``.
2. One direct analysis that saves its run: ``ian graham-number KO --save-run --json``.
3. A watchlist with two tickers and two strategies, Graham Number and Piotroski, and ``ian refresh --json``.
4. ``ian runs list --json``, and for every saved run ``ian runs show`` in the concise view and with ``--details``.

Every command must exit 0. Every refresh result must have an outcome other than ``failed`` and no error, and at least
one run must be ``completed``. The script makes about 30 provider requests. It prints one line for each step and a
summary, and exits 0; on a failure it prints one plain line to standard error and exits 1.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Final

DIRECT_TICKER: Final = "KO"
WATCHLIST_NAME: Final = "clean-clone-check"
WATCHLIST_TICKERS: Final = ("KO", "MSFT")
WATCHLIST_STRATEGIES: Final = ("graham-number", "piotroski")
FAILED_OUTCOME: Final = "failed"
COMPLETED_OUTCOME: Final = "completed"
COMMAND_TIMEOUT_SECONDS: Final = 600

Runner = Callable[[Sequence[str]], str]
"""Runs ``ian`` with the given arguments and returns its standard output; raises :class:`CheckError` on a failure."""


class CheckError(Exception):
    """A step failed; the message is the one line shown."""


def ian_runner(ian: str, env: Mapping[str, str], cwd: Path) -> Runner:
    """Return a runner that calls ``ian`` without a shell, in ``cwd``, with ``env``."""

    def run(arguments: Sequence[str]) -> str:
        what = f"ian {' '.join(arguments)}"
        try:
            completed = subprocess.run(  # noqa: S603
                [ian, *arguments],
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
            raise CheckError(f"{what} could not run: {type(error).__name__}: {error}") from error
        if completed.returncode != 0:
            text = (completed.stderr or completed.stdout).strip()
            detail = " | ".join(text.splitlines()[-4:]) or f"exit code {completed.returncode}"
            raise CheckError(f"{what} failed: {detail}")
        return completed.stdout

    return run


def json_document(run: Runner, *arguments: str) -> dict[str, object]:
    """Run ``ian <arguments>`` and return the JSON object it prints."""
    output = run(arguments)
    try:
        document = json.loads(output)
    except ValueError as error:
        raise CheckError(f"ian {' '.join(arguments)} printed no JSON document: {error}") from error
    if not isinstance(document, dict):
        raise CheckError(f"ian {' '.join(arguments)} printed JSON that is not an object")
    return document


def refresh_problems(summary: Mapping[str, object]) -> list[str]:
    """Return one sentence for each refresh result that failed, and when no result completed."""
    results = summary.get("results")
    if not isinstance(results, list) or not results:
        return ["the refresh summary lists no results"]
    problems: list[str] = []
    completed = 0
    for result in results:
        if not isinstance(result, dict):
            problems.append("the refresh summary holds a result that is not an object")
            continue
        outcome = result.get("outcome")
        if outcome == COMPLETED_OUTCOME:
            completed += 1
        if outcome == FAILED_OUTCOME or outcome is None or result.get("error") is not None:
            problems.append(
                f"{result.get('ticker')} {result.get('method_id')}: outcome {outcome!r}, "
                f"reason {result.get('reason_code')!r}, error {result.get('error')!r}"
            )
    if completed == 0:
        problems.append("no refresh result completed")
    return problems


def run_ids(document: Mapping[str, object]) -> list[str]:
    """Return the run IDs of a ``runs list`` document; raise when it has more pages."""
    if document.get("has_more"):
        raise CheckError("ian runs list has more than one page, which the check does not read")
    items = document.get("items")
    if not isinstance(items, list):
        raise CheckError("ian runs list printed no item list")
    return [str(item["analysis_run_id"]) for item in items if isinstance(item, dict) and "analysis_run_id" in item]


def check_workflow(run: Runner, report: Callable[[str], None]) -> str:
    """Run the command-line workflow and return the summary line; raise :class:`CheckError` on a failure."""
    run(["--help"])
    about = json_document(run, "about", "--json")
    report(f"ian about: engine {about.get('engine_version')}, commit {about.get('commit')}")

    direct = json_document(run, "graham-number", DIRECT_TICKER, "--save-run", "--json")
    report(f"direct analysis: graham-number {DIRECT_TICKER}, status {direct.get('status')}")

    json_document(run, "watchlist", "create", WATCHLIST_NAME, "--json")
    for strategy in WATCHLIST_STRATEGIES:
        json_document(run, "watchlist", "add-selection", strategy, WATCHLIST_NAME, *WATCHLIST_TICKERS, "--json")
    summary = json_document(run, "refresh", WATCHLIST_NAME, "--json")
    problems = refresh_problems(summary)
    if problems:
        raise CheckError("refresh: " + "; ".join(problems))
    results = summary.get("results")
    report(f"refresh: {len(results) if isinstance(results, list) else 0} results, none failed")

    ids = run_ids(json_document(run, "runs", "list", "--json"))
    expected = 1 + len(WATCHLIST_TICKERS) * len(WATCHLIST_STRATEGIES)
    if len(ids) < expected:
        raise CheckError(f"ian runs list shows {len(ids)} saved runs, expected at least {expected}")
    for run_id in ids:
        run(["runs", "show", run_id])
        run(["runs", "show", run_id, "--details"])
    report(f"runs: {len(ids)} saved runs open in the concise and the detailed view")
    return f"clean clone check passed: engine {about.get('engine_version')}, {len(ids)} saved runs"


def isolated_environment(work_dir: Path) -> dict[str, str]:
    """Return the environment with new settings, data and log folders below ``work_dir``."""
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("IAN_")}
    for name, folder in (("IAN_CONFIG_DIR", "config"), ("IAN_DATA_DIR", "data"), ("IAN_LOG_DIR", "logs")):
        path = work_dir / folder
        path.mkdir(parents=True, exist_ok=True)
        env[name] = str(path)
    return env


def main(argv: Sequence[str] | None = None) -> int:
    """Run the check; return 0 when it passes and 1 after printing one line when it does not."""
    parser = argparse.ArgumentParser(prog="python -m scripts.clean_clone_check", description=__doc__.splitlines()[0])
    parser.add_argument("--work-dir", required=True, type=Path, help="an empty folder for the settings, data and logs")
    args = parser.parse_args(argv)
    try:
        if not os.environ.get("SEC_USER_AGENT", "").strip():
            raise CheckError("SEC_USER_AGENT is not set; the SEC requests need it")
        ian = shutil.which("ian")
        if ian is None:
            raise CheckError("the ian command is not on the path; run uv run python -m scripts.install_command first")
        work_dir = args.work_dir.resolve()
        runner = ian_runner(ian, isolated_environment(work_dir), work_dir)
        print(check_workflow(runner, print))
    except CheckError as error:
        print(f"clean_clone_check: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
