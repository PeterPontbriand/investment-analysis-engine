"""The ``user`` command group: show or set the name and email of the engine's user.

The name and email are the SEC identity of the user's databases: the engine sends them to SEC with each request. They
live in the service store in the settings folder, so a running service uses a change at its next request. On the
command line, the ``SEC_USER_AGENT`` environment variable, or the same entry of the settings folder's ``.env`` file,
comes before them, for developers' scripts and tests.
"""

from pathlib import Path
from typing import Annotated, Final

import typer

from investment_analysis_engine.application.service_store import StoredUser, load_store
from investment_analysis_engine.application.users import build_user_document, identity_of, set_name_and_email
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures

user_app = typer.Typer(help="Show or set your name and email, which the engine sends to SEC as its identity.")

_JSON_OPTION: Final = typer.Option("--json", help="Emit the user document.")


def _settings_folder() -> Path:
    return application_context().settings.config_dir


def _text(user: StoredUser) -> str:
    if identity_of(user) is None:
        return "Name and email: not set. Run `ian user set --name NAME --email EMAIL` to set them."
    return f"Name: {user.name}\nEmail: {user.email}"


def _report(user: StoredUser, *, json_output: bool) -> None:
    typer.echo(document_json(build_user_document(user)) if json_output else _text(user))


@user_app.command("show")
def user_show(*, json_output: Annotated[bool, _JSON_OPTION] = False) -> None:
    """Show the name and email of the engine's user."""
    with workspace_failures("user show", json_output=json_output):
        user = load_store(_settings_folder()).administrator()
    _report(user, json_output=json_output)


@user_app.command("set")
def user_set(
    *,
    name: Annotated[str, typer.Option("--name", help='Your name, such as "Your Name".')],
    email: Annotated[str, typer.Option("--email", help="Your email address, such as your-email@example.com.")],
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Set the name and email of the engine's user.

    The next request to SEC uses them; a running service needs no restart.
    """
    with workspace_failures("user set", json_output=json_output):
        folder = _settings_folder()
        user = set_name_and_email(folder, load_store(folder).administrator().user_id, name, email)
    _report(user, json_output=json_output)


def register(app: typer.Typer) -> None:
    """Register the ``user`` group on the root Typer app."""
    app.add_typer(user_app, name="user")


__all__ = ["register", "user_app"]
