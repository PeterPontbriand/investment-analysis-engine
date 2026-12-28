"""The Market beta strategy's CLI functions.

They are the direct command and the watchlist ``add-selection`` command. Both declare the same selection options and
build their selection through the same option table; the direct command then calls the direct-analysis operation.

The two month options default to the strategy's settings: when one is left out, the selection's builder fills it in from
the user's settings file, or from the shipped one.
"""

from typing import Annotated

import typer

from investment_analysis_engine.cli_support import (
    AS_OF_OPTION,
    NO_PROVIDER_CHECK_OPTION,
    SAVE_RUN_OPTION,
    SelectionOption,
    add_selection_entries,
    analysis_output,
    analyze_for_command,
    cache_enabled,
    emit_output,
    execution_errors,
    parameter_failures,
    parse_as_of_option,
    resolve_command_target,
    selection_from_options,
)
from investment_analysis_engine.config import settings
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings
from investment_analysis_engine.strategies.market_beta.vocabulary import METHOD_ID, SETTINGS_ALIAS
from investment_analysis_engine.workspace.strategy_types import SelectionMember

_CONFIGURED = load_component_settings(SETTINGS_ALIAS, MarketBetaSettings, settings.config_dir)
"""The settings in effect, which the help shows; the cached loader the startup check also uses."""


def _from_settings(value: object) -> str:
    """Return the text of the default shown in help for a value that the settings supply."""
    return f"from settings: {value}"


PERIODS_OPTION = Annotated[
    int | None,
    typer.Option(
        "--periods",
        help="Calendar months of returns, ending with the last complete month",
        show_default=_from_settings(_CONFIGURED.periods),
    ),
]
MINIMUM_PERIODS_OPTION = Annotated[
    int | None,
    typer.Option(
        "--minimum-periods",
        help="Fewest months with a return for both the instrument and the benchmark",
        show_default=_from_settings(_CONFIGURED.minimum_periods),
    ),
]
BENCHMARK_OPTION = Annotated[
    str | None,
    typer.Option(
        "--benchmark",
        help="Benchmark ticker",
        show_default=(
            f"from settings: {_CONFIGURED.usd_benchmark} for USD returns, {_CONFIGURED.cad_benchmark} for CAD returns"
        ),
    ),
]
RETURN_CURRENCY_OPTION = Annotated[
    str | None,
    typer.Option("--return-currency", help="USD or CAD", show_default="the instrument's quote currency"),
]
NO_CACHE_OPTION = Annotated[bool, typer.Option("--no-cache", help="Bypass historical price cache reads and writes")]

SELECTION_OPTIONS = (
    SelectionOption("periods", "periods", "--periods"),
    SelectionOption("minimum_periods", "minimum_periods", "--minimum-periods"),
    SelectionOption("benchmark", "benchmark", "--benchmark"),
    SelectionOption("return_currency", "return_currency", "--return-currency"),
    SelectionOption("as_of", "as_of", "--as-of", parse_as_of_option),
    SelectionOption("no_cache", "use_cache", "--no-cache", cache_enabled),
)
"""The selection field each selection option sets: this strategy's one table of options and fields."""


def _selection(  # noqa: PLR0913
    *,
    periods: int | None,
    minimum_periods: int | None,
    benchmark: str | None,
    return_currency: str | None,
    as_of: str | None,
    no_cache: bool,
) -> SelectionMember:
    """Build the Market beta selection from the selection options of either command."""
    return selection_from_options(
        METHOD_ID,
        SELECTION_OPTIONS,
        {
            "periods": periods,
            "minimum_periods": minimum_periods,
            "benchmark": benchmark,
            "return_currency": return_currency,
            "as_of": as_of,
            "no_cache": no_cache,
        },
    )


def command(  # noqa: PLR0913
    ticker: Annotated[str, typer.Argument(help="Target ticker symbol")],
    *,
    periods: PERIODS_OPTION = None,
    minimum_periods: MINIMUM_PERIODS_OPTION = None,
    benchmark: BENCHMARK_OPTION = None,
    return_currency: RETURN_CURRENCY_OPTION = None,
    as_of: AS_OF_OPTION = None,
    no_cache: NO_CACHE_OPTION = False,
    details: Annotated[bool, typer.Option("--details", help="Show the inputs")] = False,
    diagnostics: Annotated[bool, typer.Option("--diagnostics", help="Show how the result was assembled")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit stable machine-readable JSON")] = False,
    save_run: SAVE_RUN_OPTION = False,
    no_provider_check: NO_PROVIDER_CHECK_OPTION = False,
) -> None:
    """Measure how strongly a ticker's monthly returns move with a benchmark's (Market beta)."""
    provider_check = not no_provider_check

    with execution_errors(json_output=json_output, selection_type=MarketBetaSelection) as scope:
        target_ticker, mode = resolve_command_target(
            scope, ticker, None, command="beta", details=details, diagnostics=diagnostics, json_output=json_output
        )
        selection = _selection(
            periods=periods,
            minimum_periods=minimum_periods,
            benchmark=benchmark,
            return_currency=return_currency,
            as_of=as_of,
            no_cache=no_cache,
        )
        outcome = analyze_for_command(target_ticker, selection, save_run=save_run, provider_check=provider_check)
        output, exit_code = analysis_output(outcome, mode)
    emit_output(output, exit_code, mode)


def add_selection(  # noqa: PLR0913
    name: Annotated[str, typer.Argument(help="Watchlist name.")],
    tickers: Annotated[list[str], typer.Argument(help="Tickers to add this selection for.")],
    *,
    periods: PERIODS_OPTION = None,
    minimum_periods: MINIMUM_PERIODS_OPTION = None,
    benchmark: BENCHMARK_OPTION = None,
    return_currency: RETURN_CURRENCY_OPTION = None,
    as_of: AS_OF_OPTION = None,
    no_cache: NO_CACHE_OPTION = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the updated watchlist document.")] = False,
) -> None:
    """Add one Market beta entry per ticker to an existing watchlist."""
    with parameter_failures(json_output=json_output):
        selection = _selection(
            periods=periods,
            minimum_periods=minimum_periods,
            benchmark=benchmark,
            return_currency=return_currency,
            as_of=as_of,
            no_cache=no_cache,
        )
    add_selection_entries(name, tickers, selection, json_output=json_output)
