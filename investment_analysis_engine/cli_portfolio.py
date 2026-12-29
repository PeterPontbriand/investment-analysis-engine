"""The portfolio strategies' direct commands: ``portfolio-beta``.

A portfolio command reads the holdings from a JSON file, runs in the foreground with one progress line for each
holding on standard error, and writes the text or, with ``--json``, the document on standard output.
"""

import json
import threading
from pathlib import Path
from typing import Annotated

import typer
from pydantic import JsonValue, ValidationError

from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.run_models import RunOutcome
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.application.analysis import exit_code_of
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.portfolio_analyses import (
    execute_portfolio_analysis,
    prepare_portfolio_analysis,
)
from investment_analysis_engine.cli_support import (
    AS_OF_OPTION,
    application_context,
    cache_enabled,
    emit_output,
    execution_errors,
    presentation_mode,
)
from investment_analysis_engine.config import settings
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategies.portfolio_beta.settings import PortfolioBetaSettings
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from investment_analysis_engine.workspace.refresh_records import ORIGIN_COMMAND_LINE

_CONFIGURED = load_component_settings(PORTFOLIO_BETA.alias, PortfolioBetaSettings, settings.config_dir)
"""The settings in effect, which the help shows."""


def _read_portfolio(path: Path) -> PortfolioInput:
    """Return the portfolio the request file holds.

    Raises:
        InvalidParameterError: If the file cannot be read or holds no valid portfolio (parameter ``--request``).
    """
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise InvalidParameterError(
            f"--request could not be read: {error.__class__.__name__}.", parameters=("--request",)
        ) from None
    try:
        return PortfolioInput.model_validate(json.loads(text))
    except json.JSONDecodeError:
        raise InvalidParameterError("--request must hold one JSON object.", parameters=("--request",)) from None
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False)[0]
        where = ".".join(str(part) for part in first["loc"]) or "request"
        message = first["msg"].removeprefix("Value error, ")
        raise InvalidParameterError(
            f"--request is not a valid portfolio: {where}: {message}", parameters=("--request",)
        ) from None


def _progress(progress: HoldingProgress) -> None:
    typer.echo(f"Read {progress.ticker} ({progress.finished} of {progress.total})", err=True)


def portfolio_beta(  # noqa: PLR0913
    *,
    request: Annotated[
        Path,
        typer.Option("--request", help="JSON file with the portfolio: return currency, lines and cash"),
    ],
    periods: Annotated[
        int | None,
        typer.Option(
            "--periods",
            help="Calendar months of returns, ending with the last complete month",
            show_default=f"from settings: {_CONFIGURED.periods}",
        ),
    ] = None,
    minimum_periods: Annotated[
        int | None,
        typer.Option(
            "--minimum-periods",
            help="Fewest months with a return for every included holding and the benchmark",
            show_default=f"from settings: {_CONFIGURED.minimum_periods}",
        ),
    ] = None,
    benchmark: Annotated[
        str | None,
        typer.Option("--benchmark", help="Benchmark ticker", show_default="the default of the return currency"),
    ] = None,
    as_of: AS_OF_OPTION = None,
    no_cache: Annotated[
        bool, typer.Option("--no-cache", help="Bypass historical price cache reads and writes")
    ] = False,
    save: Annotated[
        bool, typer.Option("--save", help="Keep the completed analysis as a saved portfolio analysis")
    ] = False,
    details: Annotated[bool, typer.Option("--details", help="Show the inputs")] = False,
    diagnostics: Annotated[bool, typer.Option("--diagnostics", help="Show how the result was assembled")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit stable machine-readable JSON")] = False,
) -> None:
    """Measure how strongly a whole portfolio's monthly returns move with a benchmark's (Portfolio beta)."""
    with execution_errors(json_output=json_output, selection_type=PortfolioBetaSelection) as scope:
        mode = presentation_mode(details=details, diagnostics=diagnostics, json_output=json_output)
        scope.mode = mode
        portfolio = _read_portfolio(request)
        fields: dict[str, JsonValue] = {}
        for name, value in (("periods", periods), ("minimum_periods", minimum_periods), ("benchmark", benchmark)):
            if value is not None:
                fields[name] = value
        if as_of is not None:
            fields["as_of"] = as_of
        if no_cache:
            fields["use_cache"] = cache_enabled(no_cache)
        options = {
            "periods": "--periods",
            "minimum_periods": "--minimum-periods",
            "benchmark": "--benchmark",
            "as_of": "--as-of",
            "use_cache": "--no-cache",
        }
        context = application_context()
        try:
            prepared = prepare_portfolio_analysis(
                context, PORTFOLIO_BETA.method_id, fields, portfolio, save=save, origin=ORIGIN_COMMAND_LINE
            )
        except ActionParameterError as error:
            raise error.named(options) from None
        finished = execute_portfolio_analysis(context, prepared, threading.Event(), _progress)
        result = finished.result
        assert result is not None  # nothing sets the cancellation of a command
        identifier = str(prepared.portfolio_analysis_id) if finished.saved else None
        output = PORTFOLIO_BETA.behavior.render_of(result, mode, identifier)
        status = PORTFOLIO_BETA.behavior.native_status_of(result)
        if finished.saved:
            typer.echo(f"Saved portfolio analysis {prepared.portfolio_analysis_id}", err=True)
    emit_output(output, exit_code_of(RunOutcome.from_status(status)), mode)


def register(app: typer.Typer) -> None:
    """Add each portfolio strategy's direct command to ``app`` under the strategy's alias."""
    app.command(name=PORTFOLIO_BETA.alias)(portfolio_beta)
