"""The ``listing-match`` command: say whether two tickers are listings of one instrument."""

from typing import Annotated

import typer

from investment_analysis_engine.application.listing_match import look_up_listing_match
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.reporting.documents.listing_match import (
    build_listing_match_document,
    render_listing_match_text,
)


def listing_match(
    first: Annotated[str, typer.Argument(help="One ticker, such as DLR.TO.")],
    second: Annotated[str, typer.Argument(help="The other ticker, such as DLR-U.TO.")],
    *,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the listing match document.")] = False,
) -> None:
    """Say whether two tickers are listings of one instrument: same, different or unknown.

    The answer comes from share-class identifiers, never from names. Only the two tickers and their exchange codes
    are sent to OpenFIGI. Nothing is saved.
    """
    with workspace_failures("listing-match", json_output=json_output):
        result = look_up_listing_match(application_context(), first, second)
        document = build_listing_match_document(result)
    typer.echo(document_json(document) if json_output else render_listing_match_text(document))


def register(app: typer.Typer) -> None:
    """Register the ``listing-match`` command on the root Typer app."""
    app.command("listing-match")(listing_match)
