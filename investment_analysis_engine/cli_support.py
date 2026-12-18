"""Shared CLI parsing, resource ownership, and execution-error translation."""

import json
import logging
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from types import MappingProxyType
from typing import Annotated, Any, Final, NoReturn
from uuid import UUID

import typer
from pydantic import BaseModel

from investment_analysis_engine.analysis.selection_base import FrozenSelection
from investment_analysis_engine.application.analysis import AnalysisOutcome, analyze, exit_code_of
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.entry_check import add_watchlist_entries_checked
from investment_analysis_engine.application.failures import SavingFailureError, describe_failure
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.selections import build_selection, parse_as_of_text
from investment_analysis_engine.application.watchlists import alias_for_method_id
from investment_analysis_engine.application.workspaces import command_line_user_id, resolve_workspace
from investment_analysis_engine.config import settings
from investment_analysis_engine.core.entry_warnings import EntryWarning
from investment_analysis_engine.core.failure_classification import classify_failure
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.reporting.documents.failure import FailureEnvelope
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.failure_envelope import failure_envelope
from investment_analysis_engine.reporting.presentation import PresentationMode, failure_document_json
from investment_analysis_engine.workspace.runs import WatchlistEntry, WatchlistEntryPage, WatchlistSummary
from investment_analysis_engine.workspace.strategy_types import AnalysisSelection, SelectionMember
from investment_analysis_engine.workspace.watchlists import StoredSelectionError, WatchlistName
from investment_analysis_engine.workspace_documents.watchlist import build_entries_added_document

logger = logging.getLogger(__name__)
# Without a configured handler (``--no-logging``) Python's last-resort handler would write the logged failure and its
# traceback to standard error; the null handler keeps standard error to the failure message alone.
logger.addHandler(logging.NullHandler())


def presentation_mode(*, details: bool, diagnostics: bool, json_output: bool) -> PresentationMode:
    """Resolve the mutually exclusive progressive-disclosure flags."""
    selected = tuple(
        name
        for name, given in (("--details", details), ("--diagnostics", diagnostics), ("--json", json_output))
        if given
    )
    if len(selected) > 1:
        raise InvalidParameterError("Choose only one of --details, --diagnostics, or --json.", parameters=selected)
    if json_output:
        return PresentationMode.JSON
    if diagnostics:
        return PresentationMode.DIAGNOSTICS
    if details:
        return PresentationMode.DETAILS
    return PresentationMode.CONCISE


def _comparable(value: str) -> str:
    """Return ``value`` as the ticker it names for comparison, or the empty text when it is blank."""
    try:
        return normalize_ticker(value)
    except ValueError:
        return ""


def resolve_ticker(positional: str | None, option: str | None, *, command: str) -> str:
    """Resolve positional ticker with a transitional --ticker compatibility alias."""
    if positional is not None and option is not None and _comparable(positional) != _comparable(option):
        raise InvalidParameterError(
            "Positional TICKER and --ticker refer to different symbols.", parameters=("TICKER", "--ticker")
        )
    selected = positional if positional is not None else option
    if selected is None:
        raise InvalidParameterError(f"TICKER is required. Use 'ian {command} TICKER'.", parameters=("TICKER",))
    try:
        return normalize_ticker(selected)
    except ValueError:
        name = "TICKER" if positional is not None else "--ticker"
        raise InvalidParameterError(f"{name} must be a non-empty symbol.", parameters=(name,)) from None


def production_database() -> SQLiteDatabase:
    """Return the application database, which the caller opens, checks for readiness and closes."""
    return SQLiteDatabase(settings)


_selected_workspace: tuple[str, UUID | None] | None = None
"""The workspace the command line works in: its name and, for a sample workspace, its ID; ``None`` for ``default``."""


def select_workspace(name: str | None) -> None:
    """Choose the workspace the commands of this run work in; ``None`` chooses ``default``.

    Raises:
        WorkspaceNotFoundError: If the administrator, whom the command line acts for, has no workspace of that name.
    """
    global _selected_workspace  # noqa: PLW0603 - one command line run has one chosen workspace
    if name is None:
        _selected_workspace = None
        return
    base = ApplicationContext(settings=settings)
    chosen, entry = resolve_workspace(base, command_line_user_id(base), name)
    _selected_workspace = (entry.name, chosen.sample_workspace)


def selected_workspace() -> tuple[str, UUID | None] | None:
    """Return the name and the sample ID of the workspace chosen with ``--workspace``, or ``None`` for ``default``."""
    return _selected_workspace


def application_context() -> ApplicationContext:
    """Return the application context for a command: this module's settings, in the workspace the run chose."""
    chosen = _selected_workspace
    return ApplicationContext(settings=settings, sample_workspace=None if chosen is None else chosen[1])


def cache_enabled(no_cache: bool) -> bool:
    """Translate ``--no-cache`` into the selection's ``use_cache`` field."""
    return not no_cache


def parse_as_of_option(value: str | None) -> date | datetime | None:
    """Parse the text of ``--as-of`` with the application's parser, naming the option in a rejection.

    Raises:
        InvalidParameterError: If ``value`` is empty or is neither a date nor an ISO-8601 timestamp.
    """
    try:
        return parse_as_of_text(value)
    except ActionParameterError as error:
        raise error.named({"as_of": "--as-of"}) from None


def _selection_identity(selection_type: type[FrozenSelection] | None) -> tuple[str | None, str | None]:
    """Return the fixed analysis and method identifiers a selection class declares, or ``None`` for both."""
    if selection_type is None:
        return None, None
    fields = selection_type.model_fields
    return str(fields["analysis_id"].default), str(fields["method_id"].default)


@dataclass
class FailureScope:
    """What a failure document needs that a command only learns while it runs.

    A command sets ``ticker`` and ``mode`` as soon as it has resolved them, so a failure raised by an earlier check
    is reported with whatever is known by then. ``mode`` starts as ``JSON`` when ``--json`` was given, so a check that
    fails before the presentation mode is resolved (the exclusive output flags among them) still writes the envelope.
    """

    ticker: str | None
    mode: PresentationMode | None


def report_failure(envelope: FailureEnvelope, *, json_output: bool) -> NoReturn:
    """Write one failure envelope to standard output, or its message to standard error, and exit 1."""
    if json_output:
        typer.echo(failure_document_json(envelope))
    else:
        typer.echo(envelope.reason, err=True)
    raise typer.Exit(code=1)


@contextmanager
def parameter_failures(*, json_output: bool) -> Iterator[None]:
    """Report an ``InvalidParameterError`` raised inside the block as an ``invalid_parameter`` failure.

    This is the path for every command that has no analysis to name: the message on standard error, or with
    ``json_output`` the failure envelope on standard output, and exit 1. A command with no ``--json`` passes
    ``False``. ``typer.Exit`` and every other exception pass through.
    """
    try:
        yield
    except InvalidParameterError as exc:
        envelope = failure_envelope(classify_failure(exc).reason_code, str(exc), cause=exc)
        report_failure(envelope, json_output=json_output)


@contextmanager
def execution_errors(
    *,
    json_output: bool = False,
    mode: PresentationMode | None = None,
    selection_type: type[FrozenSelection] | None = None,
    ticker: str | None = None,
) -> Iterator[FailureScope]:
    """Translate execution failures while preserving deliberate CLI exits.

    The code and message of a failure come from :func:`describe_failure`, shared with refresh. A
    :class:`SavingFailureError` is described as a failure while saving, from its original exception. ``selection_type``
    is the command's own selection class, whose fixed ``analysis_id`` and ``method_id`` name the analysis in the
    failure document. A provider failure leaves the direct-analysis operation as a stored run, never as an exception, so
    the provider check is the operation's and this block runs none.

    A command enters the block before it checks its own arguments and sets ``scope.ticker`` and ``scope.mode`` on
    the yielded :class:`FailureScope` as it resolves them, so a rejected argument is reported through the same
    path as any other failure. ``json_output`` is the raw ``--json`` flag and fixes the scope's initial mode.
    """
    initial_mode = mode if mode is not None else (PresentationMode.JSON if json_output else None)
    scope = FailureScope(ticker=ticker, mode=initial_mode)
    try:
        yield scope
    except typer.Exit:
        raise
    except Exception as exc:
        analysis, method = _selection_identity(selection_type)
        cause = exc.cause if isinstance(exc, SavingFailureError) else exc
        description = describe_failure(cause, scope.ticker, saving=isinstance(exc, SavingFailureError))
        message = operator_message(cause) if isinstance(cause, DatabaseError) else description.message
        envelope = failure_envelope(
            description.code, message, cause=cause, analysis=analysis, method=method, ticker=scope.ticker
        )
        if scope.mode is PresentationMode.JSON:
            typer.echo(failure_document_json(envelope))
        else:
            typer.echo(message, err=True)
            if scope.mode is PresentationMode.DIAGNOSTICS:
                for diagnostic in envelope.diagnostics:
                    typer.echo(f"{diagnostic.rule}: {diagnostic.reason}", err=True)
        raise typer.Exit(code=1) from cause


def resolve_command_target(  # noqa: PLR0913
    scope: FailureScope,
    positional: str | None,
    option: str | None,
    *,
    command: str,
    details: bool,
    diagnostics: bool,
    json_output: bool,
) -> tuple[str, PresentationMode]:
    """Resolve a direct command's ticker and presentation mode, recording each on ``scope`` as soon as it is known.

    The ticker is resolved and recorded first, so a rejected output flag is still reported with the ticker.

    Args:
        scope: The failure scope the command entered before checking its arguments.
        positional: The positional ticker, or ``None``.
        option: The legacy ``--ticker`` value, or ``None`` for a command that has no such option.
        command: The command's name, as its "ticker is required" message spells it.
        details: Whether ``--details`` was given.
        diagnostics: Whether ``--diagnostics`` was given.
        json_output: Whether ``--json`` was given.

    Returns:
        The normalized ticker and the presentation mode.
    """
    target_ticker = resolve_ticker(positional, option, command=command)
    scope.ticker = target_ticker
    mode = presentation_mode(details=details, diagnostics=diagnostics, json_output=json_output)
    scope.mode = mode
    return target_ticker, mode


def analysis_output(outcome: AnalysisOutcome, mode: PresentationMode) -> tuple[str, int]:
    """Return the text a direct command writes for a finished analysis and its exit code.

    ``--json`` writes the outcome's document, which carries the provider-check element; every text mode writes what the
    outcome renders, which after a failure starts with the provider-check lines. The exit code is the one
    :func:`exit_code_of` gives for the run's outcome.
    """
    output = strategy_document_json(outcome.document) if mode is PresentationMode.JSON else outcome.render_text(mode)
    return output, exit_code_of(outcome.outcome)


def analyze_for_command(  # noqa: PLR0913
    ticker: str,
    selection: SelectionMember,
    *,
    save_run: bool,
    provider_check: bool,
) -> AnalysisOutcome:
    """Run the analysis operation for a direct command and report the saved run's ID on standard error.

    The ID is written before the result, as it always has been, and only when the run was saved.
    """
    outcome = analyze(application_context(), ticker, selection, save=save_run, provider_check=provider_check)
    if outcome.analysis_run_id is not None:
        typer.echo(f"Saved Analysis Run: {outcome.analysis_run_id}", err=True)
    return outcome


def emit_output(output: str, exit_code: int, mode: PresentationMode) -> None:
    """Write a direct command's output and exit with ``exit_code`` when it is not zero.

    A failure is written to standard error in the concise and details modes only, so ``--json`` and ``--diagnostics``
    keep their document on standard output.
    """
    typer.echo(output, err=exit_code != 0 and mode in (PresentationMode.CONCISE, PresentationMode.DETAILS))
    if exit_code:
        raise typer.Exit(code=exit_code)


AS_OF_HELP = "Point-in-time boundary as YYYY-MM-DD or timezone-aware ISO-8601 timestamp"
"""The help text of every ``--as-of`` option, which every selection carries."""

AS_OF_OPTION = Annotated[str | None, typer.Option("--as-of", help=AS_OF_HELP)]
"""The ``--as-of`` option every direct command declares with this text; the default is ``None``."""

SAVE_RUN_OPTION = Annotated[bool, typer.Option("--save-run", help="Persist this attempt as a durable Analysis Run")]
"""The ``--save-run`` option every direct command declares with this text; the default is ``False``."""

NO_PROVIDER_CHECK_OPTION = Annotated[
    bool, typer.Option("--no-provider-check", help="Do not send a test request to a provider after it fails")
]
"""The ``--no-provider-check`` option every direct command declares with this text; the default is ``False``."""


@dataclass(frozen=True)
class SelectionOption:
    """One selection field and the command-line option that sets it.

    A strategy's table of these rows is the only place the command line and the selection model meet: the direct
    command and the ``add-selection`` command both build their selection through it, and the validation messages,
    which name model fields, are spelled with its options.

    Attributes:
        parameter: The name of the command parameter that holds the option's value.
        field: The selection field the option sets, written ``outer.inner`` for a field of a nested model.
        option: The option's primary long spelling, which names the field in a message.
        convert: Translates the option's value into the field's value when they differ in more than their name,
            such as ``--no-cache`` into ``use_cache``. It may reject a value that has no spelling as a field value
            and keeps the message the command line has always given for it. ``None`` means the value is the field's.
    """

    parameter: str
    field: str
    option: str
    convert: Callable[[Any], object] | None = None


def selection_from_options(
    method_id: str, table: Sequence[SelectionOption], values: Mapping[str, object]
) -> SelectionMember:
    """Build a strategy's selection from the command's option values through the strategy's option table.

    An option whose value is ``None`` was not given and leaves its field to the configured default or the model's.

    Args:
        method_id: The strategy's canonical method identifier.
        table: The strategy's option table.
        values: Each command parameter's value, by parameter name.

    Raises:
        InvalidParameterError: If a converter rejects a value or the selection breaks a rule; the message names the
            options.
    """
    fields: dict[str, object] = {}
    for row in table:
        value = values[row.parameter]
        if value is None:
            continue
        target = fields
        *parents, leaf = row.field.split(".")
        for parent in parents:
            nested = target.setdefault(parent, {})
            assert isinstance(nested, dict)  # a parent field holds a mapping, set only here
            target = nested
        target[leaf] = row.convert(value) if row.convert is not None else value
    try:
        return build_selection(application_context(), method_id, fields)
    except ActionParameterError as error:
        raise error.named({row.field: row.option for row in table}) from None


@contextmanager
def workspace_failures(command: str, *, json_output: bool = False) -> Iterator[None]:
    """Report a failure raised inside the block as a sanitized message and exit 1.

    ``command`` is the command as the user types it after ``ian``. A readiness error, or an exception raised inside
    the block that declares its own ``reason_code`` (a rejected parameter, an unreadable stored selection, a missing
    watchlist), keeps its own message; any other exception is an ``execution_error`` with one fixed message naming
    the command, and its detail goes to the log with its traceback, so no library text reaches the user.
    ``json_output`` selects the failure envelope on standard output instead of text on standard error.
    """
    try:
        yield
    except (typer.Exit, typer.Abort):
        raise
    except Exception as exc:
        if isinstance(getattr(exc, "reason_code", None), FailureReasonCode):
            fail_with(exc, json_output=json_output)
        logger.exception("Unexpected failure in 'ian %s'.", command)
        fail(FailureReasonCode.EXECUTION_ERROR, f"{command} failed unexpectedly.", json_output=json_output)


def fail(reason_code: FailureReasonCode, message: str, *, json_output: bool = False) -> NoReturn:
    """Report a sanitized lookup or storage failure under ``reason_code`` and exit 1.

    With ``json_output`` the failure envelope is written to standard output and nothing to standard
    error, as the direct commands do; otherwise the message goes to standard error.
    """
    report_failure(failure_envelope(reason_code, message), json_output=json_output)


_DATABASE_CLI_DETAILS: Final[Mapping[DatabaseReason, str]] = MappingProxyType(
    {
        DatabaseReason.MIGRATION_FAILED: (
            "schema migration did not complete. Preserve this database and inspect application diagnostics; "
            "the migration transaction was rolled back."
        ),
        DatabaseReason.UPGRADE_REQUIRED: (
            "schema upgrade required to revision {expected_revision}. This is a one-time upgrade of your "
            "existing local database, not new setup \u2014 your data is not lost. A backup is made "
            "first. Run:\n\n    ian db upgrade\n\nAdd --database-url to target a database "
            "other than your configured default. Let any other ian command using this same "
            "file finish first."
        ),
        DatabaseReason.INCOMPATIBLE_SCHEMA: (
            "schema is incompatible or incomplete. Preserve this database and inspect it with the matching "
            "application version; automatic initialization was not performed."
        ),
        DatabaseReason.BUSY: (
            "the database is in use by another operation and did not become free within the configured wait. "
            "Close other database operations and retry."
        ),
        DatabaseReason.PERMISSION_DENIED: (
            "access was denied. Check permissions for this file and its parent directory."
        ),
        DatabaseReason.INVALID_FILE: (
            "the file is not a readable SQLite database or is corrupt. "
            "Preserve it and inspect or restore it before retrying."
        ),
        DatabaseReason.IO_ERROR: (
            "storage could not be accessed. Check the path, available storage and filesystem health."
        ),
        DatabaseReason.RESOURCES_UNAVAILABLE: (
            "migration resources are unavailable or inconsistent. Use a complete matching source installation; "
            "the database was not initialized."
        ),
        DatabaseReason.INITIALIZATION_FAILED: (
            "fresh initialization did not complete. "
            "Preserve this file and inspect application diagnostics before retrying; "
            "no partial schema was accepted."
        ),
    }
)
"""What the command line says of each database failure after the target: the state, with the remedy and the options."""


def database_message(error: DatabaseError) -> str:
    """Return a database failure as the command line writes it: the target, the state and the remedy.

    The error itself states only the database's state; the target is the configured database path and the remedy is
    an ``ian`` command, both of which the command line puts back.
    """
    path = error.database_path
    target = "in-memory database" if path is None else json.dumps(str(path), ensure_ascii=False)
    detail = _DATABASE_CLI_DETAILS[error.reason]
    if error.reason is DatabaseReason.UPGRADE_REQUIRED:
        detail = detail.format(expected_revision=error.expected_revision or "the required revision")
    return f"Database {target}: {detail}"


def operator_message(exception: Exception) -> str:
    """Return the exception's own message, with what the command line adds to it.

    The stored-selection error names the entry and its state; the command that removes it is the CLI's to offer. The
    database error states the database's state; the target and the remedy are the CLI's to add.
    """
    if isinstance(exception, DatabaseError):
        return database_message(exception)
    message = str(exception)
    if isinstance(exception, StoredSelectionError) and exception.watchlist_name is not None:
        message += f' Remove it with: ian watchlist remove-entry "{exception.watchlist_name}" {exception.entry_number}'
    return message


def fail_with(exception: Exception, *, json_output: bool = False) -> NoReturn:
    """Report a classified failure with the exception's own sanitized message and exit 1."""
    classification = classify_failure(exception)
    envelope = failure_envelope(classification.reason_code, operator_message(exception), cause=exception)
    report_failure(envelope, json_output=json_output)


@contextmanager
def watchlist_action(command: str, parameters: Mapping[str, str], *, json_output: bool = False) -> Iterator[None]:
    """Report a failure of a watchlist action as :func:`workspace_failures` does, in the command's own spelling.

    ``parameters`` maps each parameter name the action rejects under to the argument or option of ``command``,
    so an action's parameter error is reported as the command has always spelled it.
    """
    with workspace_failures(command, json_output=json_output):
        try:
            yield
        except ActionParameterError as exc:
            raise exc.named(parameters) from None


def selection_detail_text(selection: AnalysisSelection) -> str:
    """Render a selection's distinguishing fields, excluding its own identifiers."""
    payload = selection.model_dump(mode="json")
    payload.pop("method_id", None)
    payload.pop("analysis_id", None)
    payload.pop("config_schema_version", None)
    return ", ".join(f"{key}={value}" for key, value in sorted(payload.items()))


def selection_summary(selection: AnalysisSelection) -> str:
    """Render one selection's method alias and distinguishing fields, compactly."""
    detail = selection_detail_text(selection)
    alias = alias_for_method_id(selection.method_id)
    return f"{alias}: {detail}" if detail else alias


def entry_line(entry: WatchlistEntry, *, group_by: str) -> str:
    """Render one entry's line, showing whichever axis isn't already the group heading."""
    if group_by == "method":
        detail = selection_detail_text(entry.selection)
        return f"{entry.ticker}: {detail}" if detail else entry.ticker
    return selection_summary(entry.selection)


def watchlist_summary_text(summary: WatchlistSummary) -> str:
    """Render a watchlist's name, ID and number of entries."""
    return "\n".join(
        (f"Watchlist: {summary.display_name}", f"ID: {summary.watchlist_id}", f"Entries: {summary.entry_count}")
    )


def watchlist_page_text(page: WatchlistEntryPage, *, group_by: str = "ticker") -> str:
    """Render one page of a watchlist's entries, numbered from 1 and grouped by ticker or method.

    The numbers are the entries' positions in the whole watchlist. A line after the page names the ``--offset`` of the
    next page when more entries follow.
    """
    summary = page.summary
    last_index = page.first_index + len(page.entries) - 1
    shown = (
        f"Entries ({summary.entry_count}):"
        if page.first_index == 1 and not page.has_more
        else f"Entries {page.first_index} to {last_index} of {summary.entry_count}:"
    )
    lines = [f"Watchlist: {summary.display_name}", f"ID: {summary.watchlist_id}", shown]
    if not page.entries:
        lines.append("  (none)")
        return "\n".join(lines)

    key_of: Callable[[WatchlistEntry], str] = (
        (lambda entry: alias_for_method_id(entry.selection.method_id))
        if group_by == "method"
        else (lambda entry: entry.ticker)
    )
    groups: dict[str, list[tuple[int, WatchlistEntry]]] = {}
    for index, entry in enumerate(page.entries, start=page.first_index):
        groups.setdefault(key_of(entry), []).append((index, entry))
    for key, members in groups.items():
        lines.append(f"  {key}:")
        lines.extend(f"    [{index}] {entry_line(entry, group_by=group_by)}" for index, entry in members)
    if page.has_more:
        lines.append(f"More entries follow; show them with --offset {last_index}.")
    return "\n".join(lines)


def document_json(document: BaseModel) -> str:
    """Serialize a typed document as the one line of JSON a command writes."""
    return json.dumps(document.model_dump(mode="json"), ensure_ascii=False, allow_nan=False)


_ADD_SELECTION_PARAMETERS = {"tickers": "TICKER"}


def entries_added_text(watchlist: WatchlistSummary, warnings: Sequence[EntryWarning]) -> str:
    """Render the watchlist's summary, then a ``Warnings:`` section when there are warnings."""
    lines = [watchlist_summary_text(watchlist)]
    if warnings:
        lines.append("Warnings:")
        lines.extend(f"  {warning.message}" for warning in warnings)
    return "\n".join(lines)


def add_selection_entries(name: str, tickers: Sequence[str], selection: SelectionMember, *, json_output: bool) -> None:
    """Add one entry per ticker for ``selection`` to the named watchlist and print the result.

    Used by every strategy's ``add-selection`` command once it has built its selection. Every ticker is checked once,
    after the entries are added; a ticker that could not be confirmed is a warning and never a failure. The result is
    printed as text, the watchlist and then its warnings, or with ``json_output`` as the entries-added document.
    """
    entries = [(ticker, selection) for ticker in tickers]
    with watchlist_action("watchlist add-selection", _ADD_SELECTION_PARAMETERS, json_output=json_output):
        added = add_watchlist_entries_checked(application_context(), WatchlistName(name), entries)
    if json_output:
        typer.echo(document_json(build_entries_added_document(added.watchlist, added.warnings)))
    else:
        typer.echo(entries_added_text(added.watchlist, added.warnings))
