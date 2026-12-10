"""The ``client`` command group: the applications registered to use the engine service.

The commands work on the service store in the settings folder directly, as the engine's administrator, so they need no
running service; a running service applies a change at its next request. ``add`` prints the new client's token once:
the engine keeps only a hash of it.
"""

from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

import typer

from investment_analysis_engine.application.clients import (
    COMMAND_LINE_CLIENT_NAME,
    RegisteredClient,
    administrator_caller,
    build_client_document,
    build_client_list_document,
    build_registered_document,
    change_client_scopes,
    clients_of,
    register_client,
    remove_client,
)
from investment_analysis_engine.application.service_store import StoredClient, load_store
from investment_analysis_engine.cli_serve import allowed_origins
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.scopes import SCOPE_NAMES, Scope

client_app = typer.Typer(help="List, add, change or remove the applications that may use the engine service.")

_SCOPE_HELP: Final = f"A scope the client gets; repeat it for several. One of: {', '.join(SCOPE_NAMES)}."
_CLIENT_ID_ARGUMENT: Final = typer.Argument(help="The client's ID, as `ian client list` shows it.")


def _settings_folder() -> Path:
    return application_context().settings.config_dir


def _scopes(values: list[str]) -> tuple[Scope, ...]:
    try:
        return tuple(Scope(value) for value in values)
    except ValueError:
        raise InvalidParameterError(
            f"--scope must be one of: {', '.join(SCOPE_NAMES)}.", parameters=("--scope",)
        ) from None


def _client_id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise InvalidParameterError(
            f"CLIENT_ID {value!r} is not a valid client ID.", parameters=("CLIENT_ID",)
        ) from None


def _line(client: StoredClient) -> str:
    origin = "" if client.origin is None else f", origin {client.origin}"
    scopes = ", ".join(scope.value for scope in client.scopes)
    return f"{client.client_id}  {client.name} ({scopes}{origin}), registered {client.created_at:%Y-%m-%d %H:%M} UTC"


def _registered_text(registered: RegisteredClient) -> str:
    return (
        f"Registered: {_line(registered.client)}\n"
        f"Token: {registered.token}\n"
        "Keep the token now: the engine keeps only a hash of it and cannot show it again."
    )


@client_app.command("list")
def client_list(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the client list document.")] = False
) -> None:
    """List the applications registered to use the engine service, oldest first."""
    with workspace_failures("client list", json_output=json_output):
        store = load_store(_settings_folder())
        clients = clients_of(store, store.administrator().user_id)
    if json_output:
        typer.echo(document_json(build_client_list_document(clients)))
    else:
        typer.echo("\n".join(_line(client) for client in clients) if clients else "No client is registered.")


@client_app.command("add")
def client_add(
    name: Annotated[str, typer.Argument(help="The application's name, as it appears in the list of clients.")],
    *,
    scope: Annotated[list[str], typer.Option("--scope", help=_SCOPE_HELP)],
    origin: Annotated[
        str | None, typer.Option("--origin", help="The origin of the client's pages, for a client that is a web page.")
    ] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the registration document.")] = False,
) -> None:
    """Register an application and print its token once. The engine keeps only a hash of the token."""
    with workspace_failures("client add", json_output=json_output):
        folder = _settings_folder()
        normalized = None if origin is None else allowed_origins([origin], parameter="--origin")[0]
        caller = administrator_caller(load_store(folder), COMMAND_LINE_CLIENT_NAME)
        registered = register_client(folder, caller, name=name, scopes=_scopes(scope), origin=normalized)
    typer.echo(document_json(build_registered_document(registered)) if json_output else _registered_text(registered))


@client_app.command("scopes")
def client_scopes(
    client_id: Annotated[str, _CLIENT_ID_ARGUMENT],
    *,
    scope: Annotated[list[str], typer.Option("--scope", help=_SCOPE_HELP)],
    json_output: Annotated[bool, typer.Option("--json", help="Emit the client document.")] = False,
) -> None:
    """Replace the scopes of one client. A running service applies them at its next request."""
    with workspace_failures("client scopes", json_output=json_output):
        folder = _settings_folder()
        caller = administrator_caller(load_store(folder), COMMAND_LINE_CLIENT_NAME)
        client = change_client_scopes(folder, caller, _client_id(client_id), _scopes(scope))
    typer.echo(document_json(build_client_document(client)) if json_output else f"Changed: {_line(client)}")


@client_app.command("remove")
def client_remove(
    client_id: Annotated[str, _CLIENT_ID_ARGUMENT],
    *,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the removed client's document.")] = False,
) -> None:
    """Remove one client, so its token stops working at once."""
    with workspace_failures("client remove", json_output=json_output):
        folder = _settings_folder()
        user_id = load_store(folder).administrator().user_id
        client = remove_client(folder, user_id, _client_id(client_id))
    typer.echo(document_json(build_client_document(client)) if json_output else f"Removed: {_line(client)}")


def register(app: typer.Typer) -> None:
    """Register the ``client`` group on the root Typer app."""
    app.add_typer(client_app, name="client")


__all__ = ["client_app", "register"]
