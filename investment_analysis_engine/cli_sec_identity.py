"""The ``sec-identity`` command group: show, set or clear the SEC identity the engine sends with its requests.

The group calls the same application operations as the API's ``/v1/sec-identity`` endpoints. A stored identity lives in
the user's own database and comes before the ``SEC_USER_AGENT`` environment variable and the settings folder's ``.env``
file; the settings folder is never written to.
"""

from typing import Annotated, Final

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sec_identity import (
    SecIdentitySource,
    SecIdentityStatus,
    build_sec_identity_document,
    clear_sec_identity,
    sec_identity_status,
    set_sec_identity,
)
from investment_analysis_engine.cli_sample_workspace import confirm_action
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures

sec_identity_app = typer.Typer(help="Show, set or clear the SEC identity: who you tell SEC is asking for its filings.")

_IDENTITY_PARAMETER: Final = "IDENTITY"

_SOURCE_TEXT: Final = {
    SecIdentitySource.ENVIRONMENT: "from the SEC_USER_AGENT environment variable",
    SecIdentitySource.SETTINGS_FILE: "from the SEC_USER_AGENT entry of the settings folder's .env file",
}


def _context() -> ApplicationContext:
    return application_context()


def _text(status: SecIdentityStatus) -> str:
    if status.stored is not None:
        return f"SEC identity: {status.stored} (stored)"
    if status.source is SecIdentitySource.NONE:
        return "SEC identity: not set. Run `ian sec-identity set` with a name and an email address."
    return f"SEC identity: set, {_SOURCE_TEXT[status.source]}."


def _report(status: SecIdentityStatus, *, json_output: bool) -> None:
    typer.echo(document_json(build_sec_identity_document(status)) if json_output else _text(status))


@sec_identity_app.command("show")
def sec_identity_show(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the SEC identity document.")] = False
) -> None:
    """Show whether an SEC identity is set and where it comes from.

    An identity stored through the engine is shown; one from the environment or the settings folder never is.
    """
    with workspace_failures("sec-identity show", json_output=json_output):
        status = sec_identity_status(_context())
    _report(status, json_output=json_output)


@sec_identity_app.command("set")
def sec_identity_set(
    identity: Annotated[
        str, typer.Argument(help='A name and an email address, such as "Your Name your-email@example.com".')
    ],
    *,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the SEC identity document.")] = False,
) -> None:
    """Store the SEC identity. The next request to SEC uses it; a running server needs no restart.

    A stored identity comes before the SEC_USER_AGENT environment variable and the settings folder's .env file.
    """
    with workspace_failures("sec-identity set", json_output=json_output):
        status = set_sec_identity(_context(), identity, parameter=_IDENTITY_PARAMETER)
    _report(status, json_output=json_output)


@sec_identity_app.command("clear")
def sec_identity_clear(
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Clear without asking for confirmation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the SEC identity document.")] = False,
) -> None:
    """Remove the stored SEC identity, so the environment variable and the settings file apply again.

    Asks for confirmation on an interactive terminal; without one, --yes is required.
    """
    context = _context()
    with workspace_failures("sec-identity clear", json_output=json_output):
        confirm_action("Remove the stored SEC identity?", yes=yes)
        status = clear_sec_identity(context)
    _report(status, json_output=json_output)


def register(app: typer.Typer) -> None:
    """Register the ``sec-identity`` group on the root Typer app."""
    app.add_typer(sec_identity_app, name="sec-identity")


__all__ = ["register", "sec_identity_app"]
