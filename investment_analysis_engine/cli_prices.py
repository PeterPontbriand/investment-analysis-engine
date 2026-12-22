"""The ``prices`` command: show the current prices, or the prices as of a date, of tickers, without an analysis."""

from datetime import date
from typing import Annotated

import typer

from investment_analysis_engine.application.prices import look_up_prices
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.price_lookup import MAX_PRICE_TICKERS
from investment_analysis_engine.reporting.documents.prices import build_prices_document, render_prices_text


def _as_of(value: str | None) -> date | None:
    """Return ``--as-of`` as a date, or ``None`` when it is not given.

    Raises:
        InvalidParameterError: If the value is not a date written YYYY-MM-DD.
    """
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise InvalidParameterError("--as-of must be a date written YYYY-MM-DD.", parameters=("--as-of",)) from None


def prices(
    tickers: Annotated[
        list[str],
        typer.Argument(help=f"The tickers, at most {MAX_PRICE_TICKERS}, each given once.", show_default=False),
    ],
    *,
    as_of: Annotated[
        str | None,
        typer.Option(
            "--as-of",
            help=(
                "Show the close of the last finished session on or before this date (YYYY-MM-DD) instead of the "
                "current price."
            ),
        ),
    ] = None,
    max_age_seconds: Annotated[
        int | None,
        typer.Option(
            "--max-age-seconds",
            min=0,
            help="For current prices, the oldest a price reused from the cache may be, in seconds.",
        ),
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the price document.")] = False,
) -> None:
    """Show the current price of each ticker, or with --as-of its price as of that date, without running an analysis.

    A price is reused from the engine's cache while the freshness rules allow and is otherwise asked of the data
    source. Prices are in the listing's own currency, written as the data source writes it (GBp is pence), and are
    not converted. A current price has no date, because the data source does not say when the market observed it. A
    ticker whose price cannot be found is shown with the reason. No run is saved.
    """
    with workspace_failures("prices", json_output=json_output):
        context = application_context()
        result = look_up_prices(context, tickers, as_of=_as_of(as_of), max_age_seconds=max_age_seconds)
        document = build_prices_document(result)
    typer.echo(document_json(document) if json_output else render_prices_text(document))


def register(app: typer.Typer) -> None:
    """Register the ``prices`` command on the root Typer app."""
    app.command("prices")(prices)
