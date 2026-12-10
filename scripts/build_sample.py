"""Prepare the sample the engine ships, from live data, and replace the bundled files.

A maintainer runs this from the repository root when the sample must be refreshed::

    uv run python -m scripts.build_sample

It builds the sample in a temporary folder with the real data providers and the maintainer's SEC identity (taken from
``--sec-identity``, the ``SEC_USER_AGENT`` variable, ``.env``, or the name and email of the maintainer's own engine
user, in that order of precedence), runs every entry of the sample definition independently,
and prints one line per entry: ticker, strategy alias, as-of date, outcome, reason and message. It writes the bundle
only when every entry completed; otherwise it exits non-zero and writes nothing. The bundle is two files in
``investment_analysis_engine/sample_data/``: ``sample.sqlite3`` and ``sample.json`` (definition version, date prepared,
engine version and the file's SHA-256).

Before it writes, the script prints an audit of what the file stores: every table's row count and, for every saved run,
each retained input that names its data source, so the project owner can decide whether the file may be shipped. The
engine's own cache tables are emptied before the file is written, so the file holds the runs, the
watchlist and the retained evidence, and no cached price history. ``--check-only`` skips the build and prints the audit
of the committed file; it writes nothing.

The file holds no Yahoo Finance value. The build switches the Yahoo client off, so a run that would use a Yahoo value
records that the source gave no answer. After the build, and for ``--check-only``, :func:`yahoo_findings` fails the
script when the file holds anything from Yahoo Finance other than a note that it gave no answer. The Yahoo terms allow
personal use only, and a file that every user receives is redistribution.

The script needs a network connection, and runs outside the cloud; nothing in the engine calls it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sqlite3
import sys
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final
from unittest.mock import patch

from investment_analysis_engine.application.analysis import analyze
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.refresh import prepare_refresh, run_refresh
from investment_analysis_engine.application.sample_definition import (
    SAMPLE_DEFINITION_VERSION,
    SAMPLE_DIRECT_ANALYSIS,
    SAMPLE_ENTRIES,
    SAMPLE_WATCHLIST_NAME,
    SampleEntry,
)
from investment_analysis_engine.application.sec_identity import effective_sec_identity
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.application.watchlists import add_watchlist_entries, create_watchlist
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.config import settings as engine_settings
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.repositories import workspaces as bundle_files
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID, YFinanceClient
from investment_analysis_engine.strategy_wiring import BY_ALIAS
from investment_analysis_engine.workspace.refresh import DEFAULT_WORKERS
from investment_analysis_engine.workspace.repositories.run_envelope import envelope_text
from investment_analysis_engine.workspace.watchlists import WatchlistId
from scripts.release_assets import normalize_version, read_project_version
from scripts.repository_root import REPOSITORY_ROOT

logger = logging.getLogger(__name__)

CACHE_TABLES: Final = (
    "resolved_input_cache",
    "market_data_cache_entries",
    "market_price_observations",
)
"""The tables that only cache provider answers; they are emptied before the file is written."""

PERSONAL_USE_MARK_TABLE: Final = "personal_use_data"
"""The table of the personal-use mark, which the build's cached Yahoo Finance prices set.

The build empties the caches that held those prices, and the audit refuses a file that still holds Yahoo Finance data,
so the shipped file carries no such data and the mark is removed with the caches.
"""

NOT_COMPLETED_MESSAGE: Final = "no sample was written"

YAHOO_REQUEST_METHODS: Final = (
    "fetch_current_quote",
    "fetch_data",
    "fetch_data_with_context",
    "fetch_split_adjusted_history",
    "read_company_about",
    "_fetch_metadata_snapshot",
)
"""The Yahoo client's methods that ask Yahoo for data. The build replaces each one."""

YAHOO_OFF_MESSAGE: Final = "Yahoo Finance data is not part of the sample."
"""The reason a run records when it asks the switched-off Yahoo client for data."""

NO_ANSWER_STATUSES: Final = frozenset({"unavailable", "provider_error", "unsupported"})
"""The ``status`` values of a profile note that says a source gave no value."""

NO_ANSWER_FIELDS: Final = frozenset(
    {
        "provider_id",
        "capability",
        "status",
        "message",
        "provider_failure",
        "kind",
        "input",
        "own_message",
        "ticker_unlisted",
    }
)
"""The only fields a Yahoo note may hold. Any other field, such as a value, a field name or a time, is Yahoo data."""


@dataclass(frozen=True)
class EntryReport:
    """What one sample entry produced.

    Attributes:
        ticker: The entry's ticker.
        alias: The strategy's command alias.
        as_of: The entry's pinned date, or ``None`` for now.
        outcome: The run's outcome, or ``missing`` when no run was stored for the entry.
        reason: The native reason or failure code of a run that did not complete, else an empty text.
        message: The run's failure message when it has one, else an empty text.
    """

    ticker: str
    alias: str
    as_of: str | None
    outcome: str
    reason: str
    message: str

    @property
    def completed(self) -> bool:
        """Return whether the entry's run completed."""
        return self.outcome == "completed"

    def line(self) -> str:
        """Return the entry's one-line report."""
        detail = f" {self.reason}" if self.reason else ""
        text = f": {self.message}" if self.message else ""
        status = "ok  " if self.completed else "FAIL"
        return (
            f"{status} {self.ticker:<6} {self.alias:<14} as-of {self.as_of or 'now':<10} {self.outcome}{detail}{text}"
        )


class SampleBuildError(Exception):
    """The sample could not be prepared; the message is the one line shown to the maintainer."""


def _yahoo_off(*_arguments: object, **_keywords: object) -> object:
    """Stand in for a Yahoo request: answer that Yahoo has no data, with no network call."""
    raise DataFetchError(YAHOO_OFF_MESSAGE, kind=ProviderFailureKind.NO_DATA, provider_id=YFINANCE_PROVIDER_ID)


@contextmanager
def yahoo_switched_off() -> Iterator[None]:
    """Replace every Yahoo request with an answer of "no data", so the build stores no Yahoo value."""
    with ExitStack() as stack:
        for name in YAHOO_REQUEST_METHODS:
            stack.enter_context(patch.object(YFinanceClient, name, _yahoo_off))
        yield


def _entries() -> tuple[tuple[SampleEntry, bool], ...]:
    """Return every entry the build covers, and whether it belongs to the refreshed watchlist."""
    return (*((entry, True) for entry in SAMPLE_ENTRIES), (SAMPLE_DIRECT_ANALYSIS, False))


def fill_database(context: ApplicationContext) -> None:
    """Fill the database of ``context``: the watchlist, its refresh and the saved direct analysis.

    Every entry is attempted. A failed entry does not stop the others; :func:`entry_reports` says which failed.
    """
    with yahoo_switched_off():
        _fill_database(context)


def _fill_database(context: ApplicationContext) -> None:
    watchlist = create_watchlist(context, SAMPLE_WATCHLIST_NAME)
    selections = [
        (entry.ticker, build_selection(context, BY_ALIAS[entry.alias].method_id, entry.selection_fields()))
        for entry in SAMPLE_ENTRIES
    ]
    add_watchlist_entries(context, WatchlistId(watchlist.watchlist_id), selections)
    prepared = prepare_refresh(
        context, WatchlistId(watchlist.watchlist_id), workers=DEFAULT_WORKERS, save=True, provider_check=False
    )
    run_refresh(context, prepared)
    direct = SAMPLE_DIRECT_ANALYSIS
    try:
        analyze(
            context,
            direct.ticker,
            build_selection(context, BY_ALIAS[direct.alias].method_id, direct.selection_fields()),
            save=True,
            provider_check=False,
        )
    except Exception:
        logger.exception("The saved analysis raised; the report shows it as missing.")


def _connect_read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)


def entry_reports(database: Path) -> list[EntryReport]:
    """Return one report per entry of the definition, from the runs stored in ``database``.

    A refreshed entry's run is the one stored at the entry's position in the refresh; the saved direct analysis is the
    one run that belongs to no refresh.
    """
    connection = _connect_read_only(database)
    try:
        rows = connection.execute(
            "SELECT batch_position, method_id, ticker, outcome, envelope_json, run_schema_version "
            "FROM analysis_runs ORDER BY completed_at"
        ).fetchall()
    finally:
        connection.close()
    refreshed = {int(row[0]): row for row in rows if row[0] is not None}
    direct = [row for row in rows if row[0] is None]
    reports: list[EntryReport] = []
    for position, (entry, in_refresh) in enumerate(_entries()):
        row = refreshed.get(position) if in_refresh else (direct[0] if direct else None)
        if row is None or row[2] != entry.ticker or row[1] != BY_ALIAS[entry.alias].method_id:
            reports.append(
                EntryReport(entry.ticker, entry.alias, entry.as_of, "missing", "", "no matching run was stored")
            )
            continue
        outcome = str(row[3])
        envelope = json.loads(envelope_text({"envelope_json": row[4], "run_schema_version": row[5]}))
        reason = (
            ""
            if outcome == "completed"
            else str(envelope.get("failure_reason_code") or envelope.get("native_reason") or "")
        )
        message = "" if outcome == "completed" else str(envelope.get("native_status") or "")
        reports.append(EntryReport(entry.ticker, entry.alias, entry.as_of, outcome, reason, message))
    return reports


def _walk(node: object, path: str, found: list[tuple[str, Mapping[str, object]]]) -> None:
    if isinstance(node, dict):
        if isinstance(node.get("provider_id"), str):
            found.append((path or "$", node))
        for key, child in node.items():
            _walk(child, f"{path}.{key}" if path else str(key), found)
    elif isinstance(node, list):
        for index, child in enumerate(node):
            _walk(child, f"{path}[{index}]", found)


def audit_lines(database: Path) -> list[str]:
    """Return the audit of what ``database`` stores: table sizes, and each retained input with its data source."""
    connection = _connect_read_only(database)
    try:
        tables = [
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
            if not str(row[0]).startswith("sqlite_")
        ]
        counts = {name: int(connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]) for name in tables}
        runs = connection.execute(
            "SELECT ticker, method_id, envelope_json, run_schema_version FROM analysis_runs ORDER BY completed_at"
        ).fetchall()
        profiles = int(connection.execute("SELECT COUNT(*) FROM instrument_profiles").fetchone()[0])
    finally:
        connection.close()
    lines = ["AUDIT: rows per table", *(f"  {name}: {counts[name]}" for name in tables)]
    lines.append(f"AUDIT: instrument profile rows (a data source's company description): {profiles}")
    by_provider: dict[str, int] = {}
    lines.append("AUDIT: every retained input that names its data source, per saved run")
    for ticker, method_id, envelope_json, run_schema_version in runs:
        found: list[tuple[str, Mapping[str, object]]] = []
        text = envelope_text({"envelope_json": envelope_json, "run_schema_version": run_schema_version})
        _walk(json.loads(text), "", found)
        lines.append(f"  {ticker} {method_id}: {len(found)} retained inputs")
        for path, node in found:
            provider = str(node["provider_id"])
            by_provider[provider] = by_provider.get(provider, 0) + 1
            name = node.get("field_name") or node.get("provider_field") or ""
            value = node.get("value")
            shown = "" if value is None else f" = {value}"
            lines.append(f"    [{provider}] {path} {name}{shown}")
    lines.append("AUDIT: retained inputs by data source")
    lines.extend(f"  {provider}: {count}" for provider, count in sorted(by_provider.items()))
    findings = yahoo_findings(database)
    lines.append(f"AUDIT: places that hold Yahoo Finance data: {len(findings)}")
    lines.extend(f"  {finding}" for finding in findings)
    return lines


def _is_yahoo_data(node: Mapping[str, object]) -> bool:
    """Return whether a node that names Yahoo holds more than a note that Yahoo gave no answer."""
    if not set(node) <= NO_ANSWER_FIELDS:
        return True
    status = node.get("status")
    if status is not None:
        return status not in NO_ANSWER_STATUSES
    return node.get("kind") not in {kind.value for kind in ProviderFailureKind}


def _yahoo_in_value(node: object, path: str, found: list[str]) -> None:
    if isinstance(node, dict):
        if node.get("provider_id") == YFINANCE_PROVIDER_ID and _is_yahoo_data(node):
            found.append(path or "$")
        for key, child in node.items():
            if key != "provider_id":  # the node check above judged the name
                _yahoo_in_value(child, f"{path}.{key}" if path else str(key), found)
    elif isinstance(node, list):
        for index, child in enumerate(node):
            _yahoo_in_value(child, f"{path}[{index}]", found)
    elif isinstance(node, str) and node == YFINANCE_PROVIDER_ID:
        found.append(path or "$")


def yahoo_findings(database: Path) -> list[str]:
    """Return one line for each place where ``database`` holds Yahoo Finance data; empty when it holds none.

    The check reads every text cell of every table; a saved run's compressed envelope is read as the text it holds.
    A cell that is JSON is read node by node: a node that names Yahoo passes only when it is a note that Yahoo gave
    no answer, with no other field. A cell that is not JSON fails when it holds the Yahoo provider identifier as text.
    """
    connection = _connect_read_only(database)
    found: list[str] = []
    try:
        tables = [
            str(row[0])
            for row in connection.execute("SELECT name FROM sqlite_schema WHERE type = 'table' ORDER BY name")
            if not str(row[0]).startswith("sqlite_")
        ]
        for table in tables:
            cursor = connection.execute(f'SELECT rowid, * FROM "{table}"')
            names = [description[0] for description in cursor.description]
            for row in cursor.fetchall():
                values = dict(zip(names, row, strict=True))
                if table == "analysis_runs":
                    # A saved run's envelope is stored compressed; the check reads the text it holds.
                    values["envelope_json"] = envelope_text(values)
                for column, cell in enumerate(values[name] for name in names[1:]):
                    if not isinstance(cell, str) or YFINANCE_PROVIDER_ID not in cell:
                        continue
                    try:
                        document = json.loads(cell)
                    except ValueError:
                        found.append(f"{table} row {row[0]} column {column}: text names {YFINANCE_PROVIDER_ID}")
                        continue
                    places: list[str] = []
                    _yahoo_in_value(document, "", places)
                    found.extend(f"{table} row {row[0]} column {column}: {place}" for place in places)
    finally:
        connection.close()
    return found


def finish_database(database: Path, definition_version: int) -> None:
    """Empty the cache tables, stamp the definition version and make the file a single, plain file."""
    connection = sqlite3.connect(database)
    try:
        for name in (*CACHE_TABLES, PERSONAL_USE_MARK_TABLE):
            connection.execute(f'DELETE FROM "{name}"')
        connection.execute(f"PRAGMA user_version = {int(definition_version)}")
        connection.commit()
        connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        connection.execute("PRAGMA journal_mode = DELETE")
        connection.execute("VACUUM")
    finally:
        connection.close()
    for suffix in ("-wal", "-shm", "-journal"):
        database.with_name(database.name + suffix).unlink(missing_ok=True)


def sha256_of(path: Path) -> str:
    """Return the SHA-256 of a file as lower-case hex."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65_536), b""):
            digest.update(block)
    return digest.hexdigest()


def write_bundle(
    database: Path, directory: Path, *, definition_version: int, built_on: date, engine_version: str
) -> None:
    """Put ``database`` in ``directory`` as the bundled sample and write its description, each file whole."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / bundle_files.BUNDLE_DATABASE_NAME
    staged = directory / (target.name + ".new")
    staged.write_bytes(database.read_bytes())
    description = {
        "definition_version": definition_version,
        "built_on": built_on.isoformat(),
        "engine_version": engine_version,
        "sha256": sha256_of(staged),
    }
    os.replace(staged, target)
    described = directory / bundle_files.BUNDLE_DESCRIPTION_NAME
    staged_description = directory / (described.name + ".new")
    staged_description.write_text(
        json.dumps(description, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    os.replace(staged_description, described)


def prepare(
    settings: ProjectSettings,
    directory: Path,
    *,
    built_on: date,
    fill: Callable[[ApplicationContext], None] = fill_database,
    print_line: Callable[[str], None] = print,
) -> list[EntryReport]:
    """Build the sample in a temporary folder and, when every entry completed, replace the bundle in ``directory``.

    Returns:
        The report of every entry, in the order of the definition. Nothing is written unless all of them completed.
    """
    engine_version = normalize_version(read_project_version(REPOSITORY_ROOT / "pyproject.toml"))
    with tempfile.TemporaryDirectory(prefix="ian-sample-build-") as folder:
        built = Path(folder) / "sample-build.sqlite3"
        build_settings = settings.model_copy(update={"database_url": f"sqlite:///{built.as_posix()}"})
        fill(ApplicationContext(settings=build_settings))
        reports = entry_reports(built)
        for report in reports:
            print_line(report.line())
        if not all(report.completed for report in reports):
            return reports
        finish_database(built, SAMPLE_DEFINITION_VERSION)
        for line in audit_lines(built):
            print_line(line)
        if yahoo_findings(built):
            raise SampleBuildError("the built file holds Yahoo Finance data; its terms allow personal use only")
        write_bundle(
            built,
            directory,
            definition_version=SAMPLE_DEFINITION_VERSION,
            built_on=built_on,
            engine_version=engine_version,
        )
    return reports


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(prog="python -m scripts.build_sample", description=__doc__.splitlines()[0])
    parser.add_argument("--sec-identity", help="the SEC identity to send; default: the engine's own resolution")
    parser.add_argument(
        "--output-dir", type=Path, default=bundle_files.BUNDLE_DIRECTORY, help="where the bundle is written"
    )
    parser.add_argument("--check-only", action="store_true", help="print the audit of the committed file and exit")
    return parser


def _check_committed_file(path: Path) -> int:
    """Print the audit of the file at ``path``; return 1 when it is missing or holds Yahoo Finance data."""
    if not path.is_file():
        print(f"build_sample: {path} does not exist", file=sys.stderr)
        return 1
    print("\n".join(audit_lines(path)))
    if yahoo_findings(path):
        print("build_sample: the file holds Yahoo Finance data; rebuild it.", file=sys.stderr)
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the script; return the exit code: 0 when the bundle was written, 1 otherwise."""
    arguments = build_parser().parse_args(argv)
    if arguments.check_only:
        return _check_committed_file(arguments.output_dir / bundle_files.BUNDLE_DATABASE_NAME)
    identity = arguments.sec_identity or effective_sec_identity(ApplicationContext(settings=engine_settings))
    if identity is None or not identity.strip():
        print(
            "build_sample: no SEC identity. Pass --sec-identity, set SEC_USER_AGENT, "
            "or set your name and email with `ian user set --name NAME --email EMAIL`.",
            file=sys.stderr,
        )
        return 1
    settings = engine_settings.model_copy(update={"sec_user_agent": identity.strip()})
    try:
        reports = prepare(settings, arguments.output_dir, built_on=date.today())
    except SampleBuildError as error:
        print(f"build_sample: {error}; {NOT_COMPLETED_MESSAGE}.", file=sys.stderr)
        return 1
    if not all(report.completed for report in reports):
        print(
            f"build_sample: {sum(not r.completed for r in reports)} entries did not complete; {NOT_COMPLETED_MESSAGE}."
        )
        return 1
    print(f"build_sample: wrote {arguments.output_dir / bundle_files.BUNDLE_DATABASE_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
