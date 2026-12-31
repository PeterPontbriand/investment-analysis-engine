"""Command Line Interface routing for the Investment Analysis Engine execution suite."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.host_connection import active_connection
from investment_analysis_engine.application.providers import load_all_component_settings
from investment_analysis_engine.application.service_store import WorkspaceNotFoundError
from investment_analysis_engine.cli_about import register as register_about_command
from investment_analysis_engine.cli_client import register as register_client_commands
from investment_analysis_engine.cli_database import app as database_app
from investment_analysis_engine.cli_exchange_rates import register as register_exchange_rates_command
from investment_analysis_engine.cli_health import register as register_health_command
from investment_analysis_engine.cli_host import register as register_host_commands
from investment_analysis_engine.cli_instrument import register as register_instrument_commands
from investment_analysis_engine.cli_listing_match import register as register_listing_match_command
from investment_analysis_engine.cli_portfolio import register as register_portfolio_commands
from investment_analysis_engine.cli_prices import register as register_prices_command
from investment_analysis_engine.cli_sample_workspace import print_sample_notice
from investment_analysis_engine.cli_sample_workspace import register as register_sample_workspace_commands
from investment_analysis_engine.cli_schedule import register as register_schedule_commands
from investment_analysis_engine.cli_serve import register as register_serve_command
from investment_analysis_engine.cli_service import register as register_service_commands
from investment_analysis_engine.cli_strategy_wiring import add_strategy_commands
from investment_analysis_engine.cli_support import (
    application_context,
    parameter_failures,
    select_workspace,
    workspace_failures,
)
from investment_analysis_engine.cli_user import register as register_user_commands
from investment_analysis_engine.cli_workspace import register as register_workspace_commands
from investment_analysis_engine.config import paths, settings
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.evaluation.catalog import (
    DETERMINISTIC_FIXTURE_SET_VERSION,
    DETERMINISTIC_SUITE_ID,
    DETERMINISTIC_SUITE_VERSION,
    build_deterministic_requests,
)
from investment_analysis_engine.evaluation.reporting import EvaluationReport
from investment_analysis_engine.evaluation.runner import DeterministicCaseRequest, run_deterministic_suite

load_all_component_settings(ApplicationContext(settings=settings))

app = typer.Typer(
    help="Analyze financial data with transparent calculations and supporting evidence.", add_completion=False
)
app.add_typer(database_app, name="db")
register_workspace_commands(app)
register_sample_workspace_commands(app)
register_user_commands(app)
register_schedule_commands(app)
register_instrument_commands(app)
register_exchange_rates_command(app)
register_listing_match_command(app)
register_prices_command(app)
register_about_command(app)
register_health_command(app)
register_serve_command(app)
register_service_commands(app)
register_host_commands(app)
register_client_commands(app)
add_strategy_commands(app)
register_portfolio_commands(app)


COMMANDS_WHILE_USING_A_HOST = frozenset({"host", "service", "client", "about"})
"""The commands that run while the apps on this computer use an Engine host: those that manage this computer."""

SAMPLE_WORKSPACE_GROUPS = frozenset({"workspace", "db"})
"""The command groups that report the workspace themselves, or that work on a database file and not on a workspace,
so they print no notice about it."""


class CommandWaitsForHostError(RuntimeError):
    """The command does not run on this computer while its apps use an Engine host."""

    reason_code = FailureReasonCode.CONFIGURATION_ERROR


def refuse_while_using_a_host(command: str | None) -> None:
    """Refuse a command that would work on this computer's data while its apps use an Engine host's.

    One computer then shows one set of data. A command is allowed here only when it is named in
    :data:`COMMANDS_WHILE_USING_A_HOST`, so a new command is refused until it is placed. Help always shows.
    """
    if command is None or command in COMMANDS_WHILE_USING_A_HOST or "--help" in sys.argv[1:]:
        return
    with workspace_failures(command):
        connection = active_connection(application_context().settings.config_dir)
        if connection is not None:
            raise CommandWaitsForHostError(
                f"This computer uses the Engine host {connection.engine_name}, and `ian {command}` would use this "
                "computer's own data, so it does not run. Use the apps, or run the command on the Engine host. "
                "`ian host use --this-computer` switches this computer back to its own data."
            )


@app.callback()
def main_entry_point(
    ctx: typer.Context,
    workspace: Annotated[
        str | None,
        typer.Option(
            "--workspace",
            envvar="IAN_WORKSPACE",
            help="The workspace to work in; your own workspace, default, when you name none. "
            "`ian workspace list` shows them.",
        ),
    ] = None,
) -> None:
    """Choose the workspace to work in, and note a sample workspace."""
    refuse_while_using_a_host(ctx.invoked_subcommand)
    if ctx.invoked_subcommand in SAMPLE_WORKSPACE_GROUPS:
        return
    with parameter_failures(json_output=False):
        try:
            select_workspace(workspace)
        except WorkspaceNotFoundError as exc:
            raise InvalidParameterError(str(exc), parameters=("--workspace",)) from exc
    if not any(argument == "--database-url" or argument.startswith("--database-url=") for argument in sys.argv[1:]):
        print_sample_notice()


@app.command(name="evaluate")
def evaluate(  # noqa: PLR0913
    *,
    case_id: str | None = typer.Option(None, "--case", help="Run one stable Golden case ID instead of the full suite"),
    report_path: Annotated[Path, typer.Option("--report", help="Explicit JSON report destination")],
    overwrite: bool = typer.Option(False, "--overwrite", help="Replace an existing report file"),
) -> None:
    """Run the versioned Golden Suite and write one machine-readable report."""
    with parameter_failures(json_output=False):
        try:
            paths.require_anchored_path(report_path.as_posix(), name="--report", windows=paths.is_windows())
        except ValueError as exc:
            raise InvalidParameterError(str(exc), parameters=("--report",)) from exc
        requests = _select_evaluation_requests(case_id)
        target = report_path.expanduser().resolve()
        if target.exists() and not overwrite:
            raise InvalidParameterError(
                f"--report target already exists: {target}. Use --overwrite to replace it.", parameters=("--report",)
            )

    try:
        result = asyncio.run(_run_evaluation_command(requests, executed_at=utc_now()))
        _write_evaluation_report(result, target=target, overwrite=overwrite)
    except (OSError, ValueError) as err:
        typer.echo(f"Evaluation failed: {err}", err=True)
        raise typer.Exit(code=1) from err
    except Exception as err:
        typer.echo(f"Evaluation failed unexpectedly: {err}", err=True)
        raise typer.Exit(code=1) from err

    passed, failed, skipped = result.passed_cases, result.failed_cases, result.skipped_cases
    typer.echo(f"Evaluation report written to {target} ({passed} passed, {failed} failed, {skipped} skipped).")
    if failed or skipped:
        for diagnostic in _evaluation_failure_diagnostics(result):
            typer.echo(diagnostic, err=True)
        raise typer.Exit(code=1)


def _select_evaluation_requests(case_id: str | None) -> tuple[DeterministicCaseRequest, ...]:
    """Return the full canonical catalog or one exact stable case."""
    requests = build_deterministic_requests()
    if case_id is None:
        return requests
    normalized = case_id.strip().upper()
    selected = tuple(request for request in requests if request.case.case_id == normalized)
    if selected:
        return selected
    available = ", ".join(request.case.case_id for request in requests)
    raise InvalidParameterError(
        f"Unknown Golden case ID {case_id!r} for --case. Available IDs: {available}.", parameters=("--case",)
    )


async def _run_evaluation_command(
    requests: tuple[DeterministicCaseRequest, ...],
    *,
    executed_at: datetime,
) -> EvaluationReport:
    """Run the requested cases through the reviewed deterministic runner."""
    return await run_deterministic_suite(
        requests,
        suite_id=DETERMINISTIC_SUITE_ID,
        suite_version=DETERMINISTIC_SUITE_VERSION,
        fixture_set_version=DETERMINISTIC_FIXTURE_SET_VERSION,
        executed_at=executed_at,
    )


def _write_evaluation_report(
    result: EvaluationReport,
    *,
    target: Path,
    overwrite: bool,
) -> None:
    """Serialize a complete report without replacing an existing file implicitly."""
    target.parent.mkdir(parents=True, exist_ok=True)
    mode = "w" if overwrite else "x"
    with target.open(mode, encoding="utf-8", newline="\n") as report_file:
        report_file.write(result.model_dump_json(indent=2))
        report_file.write("\n")


def _evaluation_failure_diagnostics(report: EvaluationReport) -> tuple[str, ...]:
    """Render concise case diagnostics for the failed and skipped cases."""
    diagnostics: list[str] = []
    for case in report.case_results:
        if case.failure_reasons:
            diagnostics.extend(f"{case.case_id}: {reason}" for reason in case.failure_reasons)
        elif case.skip_reason is not None:
            diagnostics.append(f"{case.case_id}: skipped: {case.skip_reason}")
    return tuple(diagnostics)


if __name__ == "__main__":
    app()
