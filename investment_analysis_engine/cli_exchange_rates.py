"""The ``exchange-rates`` command: show the newest published exchange rate, or the rates of a range of days."""

from datetime import date
from typing import Annotated

import typer

from investment_analysis_engine.application.exchange_rates import MAX_RANGE_DAYS, look_up_exchange_rates
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.reporting.documents.exchange_rates import (
    build_exchange_rates_document,
    render_exchange_rates_text,
)


def _day(value: str | None, option: str) -> date | None:
    """Return the option's value as a date, or ``None`` when it is not given.

    Raises:
        InvalidParameterError: If the value is not a date written YYYY-MM-DD.
    """
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InvalidParameterError(f"{option} must be a date written YYYY-MM-DD.", parameters=(option,)) from None


def exchange_rates(
    *,
    start: Annotated[
        str | None,
        typer.Option("--start", help="The first day of a range (YYYY-MM-DD). Give it with --end."),
    ] = None,
    end: Annotated[
        str | None,
        typer.Option(
            "--end",
            help=(
                f"The last day of a range (YYYY-MM-DD), no later than today in UTC and at most {MAX_RANGE_DAYS} days "
                "after --start. Give it with --start."
            ),
        ),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the exchange-rate document.")] = False,
) -> None:
    """Show the newest published Bank of Canada rate, or with --start and --end every published rate of that range.

    The rate is Canadian dollars for one US dollar. A rate is read from the Bank of Canada only for the days the
    engine has not read before, and is kept in the workspace's database. A day with no published rate, such as a
    weekend, is not listed. No run is saved.
    """
    with workspace_failures("exchange-rates", json_output=json_output):
        context = application_context()
        result = look_up_exchange_rates(context, start=_day(start, "--start"), end=_day(end, "--end"))
        document = build_exchange_rates_document(result)
    typer.echo(document_json(document) if json_output else render_exchange_rates_text(document))


def register(app: typer.Typer) -> None:
    """Register the ``exchange-rates`` command on the root Typer app."""
    app.command("exchange-rates")(exchange_rates)
