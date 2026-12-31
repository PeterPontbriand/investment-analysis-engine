"""The ``host`` command group: make this computer the Engine host, or connect it to one through the Suite link.

The commands work on the files in the settings folder and on the link, so ``allow``, ``computers`` and ``remove`` need
no running service. The Engine host's service must run for another computer to reach it.
"""

from typing import Annotated

import typer

from investment_analysis_engine.application.engine_host import (
    ComputerNotFoundError,
    answer_request,
    offer,
    read_host,
    remove_computer,
    stop_offering,
    waiting_request,
)
from investment_analysis_engine.application.host_connection import (
    connect,
    forget_connection,
    host_answers,
    pull_from_host,
    read_connection,
)
from investment_analysis_engine.application.link import LinkError, share, unshare
from investment_analysis_engine.application.service import running_service
from investment_analysis_engine.cli_support import application_context, workspace_failures
from investment_analysis_engine.core.operator_errors import InvalidParameterError

host_app = typer.Typer(help="Make this computer the Engine host, or connect it to one through the Suite link.")


@host_app.command("promote")
def host_promote() -> None:
    """Make this computer the Engine host, with its current data.

    The user's other computers can then connect with `ian host use`. The link must be installed.
    """
    with workspace_failures("host promote"):
        settings = application_context().settings
        folder = settings.config_dir
        connection = read_connection(folder)
        if connection is not None and host_answers(settings, connection):
            raise InvalidParameterError(
                f"The Engine host {connection.engine_name} still answers. Run `ian host stop` on it first.",
                parameters=(),
            )
        offer(folder)
        forget_connection(folder)
        service = running_service(folder)
        if service is None:
            typer.echo("This computer is now the Engine host. Start its service with `ian service start`.")
            return
        share(settings, service.port)
        typer.echo("This computer is now the Engine host. On another computer, run `ian host use` with its link name.")


@host_app.command("stop")
def host_stop() -> None:
    """Stop being the Engine host. This computer keeps its data and backups and the computers it confirmed."""
    with workspace_failures("host stop"):
        settings = application_context().settings
        stop_offering(settings.config_dir)
        try:
            unshare(settings)
        except LinkError as exc:
            typer.echo(f"The link still lists the engine: {exc}", err=True)
        typer.echo("This computer is no longer the Engine host.")


@host_app.command("use")
def host_use(
    computer: Annotated[str, typer.Argument(help="The Engine host's name on the link, as `ian-link list` shows it.")],
) -> None:
    """Connect this computer to an Engine host and copy its backups.

    A new connection shows a number; run `ian host allow` on the Engine host and compare it. Apps on this computer
    still use this computer's own data.
    """
    with workspace_failures("host use"):
        settings = application_context().settings
        if read_host(settings.config_dir).offering:
            raise InvalidParameterError("This computer is the Engine host. Run `ian host stop` first.", parameters=())
        connection = connect(
            settings,
            computer,
            show_number=lambda number: typer.echo(
                f"Number: {number}\nRun `ian host allow` on {computer} and check that it shows the same number."
            ),
        )
        typer.echo(
            f"Connected to {connection.engine_name}. This computer now copies its backups. "
            "Apps here still use this computer's own data."
        )


@host_app.command("allow")
def host_allow() -> None:
    """Answer a computer that asks to connect to this Engine host, after you compare its number."""
    with workspace_failures("host allow"):
        folder = application_context().settings.config_dir
        pending = waiting_request(folder)
        if pending is None:
            typer.echo("No computer is asking to connect.")
            return
        allow = typer.confirm(f"{pending.name} asks to connect. Does it show the number {pending.number}? Allow?")
        answer_request(folder, pending.request_id, allow=allow)
        typer.echo("Allowed." if allow else "Refused.")


@host_app.command("computers")
def host_computers() -> None:
    """List the computers that this Engine host confirmed."""
    with workspace_failures("host computers"):
        computers = read_host(application_context().settings.config_dir).computers
        if not computers:
            typer.echo("No computer is connected.")
        for computer in computers:
            typer.echo(f"{computer.computer_id}  {computer.name}, allowed {computer.added_at:%Y-%m-%d %H:%M} UTC")


@host_app.command("remove")
def host_remove(
    computer: Annotated[str, typer.Argument(help="The computer's name or identifier, as `ian host computers` gives.")],
) -> None:
    """End one computer's access to this Engine host.

    It also holds the shared backup key. Remove it from the link too, so that it can no longer connect.
    """
    with workspace_failures("host remove"):
        try:
            removed = remove_computer(application_context().settings.config_dir, computer)
        except ComputerNotFoundError as exc:
            raise InvalidParameterError(str(exc), parameters=()) from exc
        typer.echo(f"{removed.name} is removed. Also remove it with `ian-link remove`.")


@host_app.command("pull")
def host_pull() -> None:
    """Copy the Engine host's backups now."""
    with workspace_failures("host pull"):
        report = pull_from_host(application_context().settings)
        if report is None:
            typer.echo("This computer is not connected to an Engine host. Connect it with `ian host use`.")
            return
        typer.echo(f"Copied {len(report.copied)} backup(s) from {report.source}.")
        if report.failed:
            typer.echo(f"{len(report.failed)} backup(s) could not be copied or failed their check.", err=True)
            raise typer.Exit(1)


@host_app.command("status")
def host_status() -> None:
    """Show whether this computer is the Engine host or is connected to one."""
    with workspace_failures("host status"):
        folder = application_context().settings.config_dir
        state = read_host(folder)
        connection = read_connection(folder)
        if state.offering:
            typer.echo(f"This computer is the Engine host. Confirmed computers: {len(state.computers)}.")
        elif connection is not None:
            typer.echo(f"Connected to the Engine host {connection.engine_name} ({connection.host}).")
            typer.echo("Apps here use this computer's own data.")
        else:
            typer.echo("This computer is not the Engine host and is not connected to one.")


def register(app: typer.Typer) -> None:
    """Register the ``host`` group on the root Typer app."""
    app.add_typer(host_app, name="host")


__all__ = ["host_app", "register"]
