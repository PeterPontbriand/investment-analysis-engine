"""The ``host`` command group: make this computer the Engine host, or connect it to one through the Suite link.

The commands work on the files in the settings folder and on the link, so ``allow``, ``computers`` and ``remove`` need
no running service. The Engine host's service must run for another computer to reach it.
"""

from typing import Annotated

import typer

from investment_analysis_engine.application.engine_host import (
    ComputerNotFoundError,
    answer_request,
    forget_handover,
    forget_replacement,
    read_host,
    remove_computer,
    waiting_request,
)
from investment_analysis_engine.application.host_connection import (
    Connection,
    connect,
    pull_from_host,
    read_connection,
    use_this_computer,
)
from investment_analysis_engine.application.host_move import (
    HostMoveError,
    check_replaced,
    designate,
    keep_data,
    leave,
    promote_from,
    serving_host,
    stop_host,
    survey,
)
from investment_analysis_engine.application.link import LinkError, share, unshare
from investment_analysis_engine.application.service import running_service, work_is_running
from investment_analysis_engine.cli_support import application_context, workspace_failures
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.failover import read_failover_counter

host_app = typer.Typer(help="Make this computer the Engine host, or connect it to one through the Suite link.")


@host_app.command("promote")
def host_promote(
    backup: Annotated[
        str | None,
        typer.Option("--backup", help="On a connected computer, start from this backup instead of the newest one."),
    ] = None,
    yes: Annotated[bool, typer.Option("--yes", help="Continue without a question when a computer does not answer.")] = (
        False
    ),
) -> None:
    """Make this computer the Engine host.

    On a computer connected to a host, it takes the newest backup of that host's data that any paired computer holds,
    backs up its own data and takes over. On another computer, it offers that computer's current data. Only one
    computer can be the host: stop the old one first with `ian host stop`, unless it is gone.
    """
    with workspace_failures("host promote"):
        settings = application_context().settings
        folder = settings.config_dir
        _notice_a_successor(settings)
        if read_host(folder).offering:
            _share_if_running(settings)
            typer.echo("This computer already is the Engine host.")
            return
        connection = read_connection(folder)
        try:
            serving = serving_host(settings)
        except LinkError as exc:
            if connection is not None:
                raise
            typer.echo(f"Could not check for another Engine host: {exc}", err=True)
            serving = None
        if serving is not None:
            raise HostMoveError(f"{serving} is the Engine host. Run `ian host stop` on it first.")
        if connection is None:
            if backup is not None:
                raise InvalidParameterError(
                    "--backup applies to a computer connected to a host.", parameters=("--backup",)
                )
            designate(settings)
        else:
            _promote_connected(settings, backup, yes=yes)
        _share_if_running(settings)
        typer.echo("This computer is now the Engine host. On another computer, run `ian host use` with its link name.")


def _promote_connected(settings: ProjectSettings, backup: str | None, *, yes: bool) -> None:
    found = survey(settings)
    if not found.candidates:
        raise HostMoveError(
            "No computer that answers holds a copy of the Engine host's data, so there is nothing to start from."
        )
    chosen = found.candidates[0]
    if backup is not None:
        named = next((item for item in found.candidates if item.backup.record.id == backup), None)
        if named is None:
            raise InvalidParameterError("No computer that answers holds that backup.", parameters=("--backup",))
        chosen = named
    record = chosen.backup.record
    typer.echo(f"Starting from the backup {record.id}, made {record.created_at:%Y-%m-%d %H:%M} UTC.")
    if found.unanswered:
        typer.echo(
            f"These computers did not answer: {', '.join(found.unanswered)}. Start any that has the Engine, in case "
            "it holds a newer backup."
        )
        if not yes and not typer.confirm("Continue with this backup?"):
            typer.echo("Nothing changed.")
            raise typer.Exit(1)
    promote_from(settings, found, chosen)


def _notice_a_successor(settings: ProjectSettings) -> None:
    try:
        check_replaced(settings)
    except LinkError as exc:
        typer.echo(f"Could not ask the other computers: {exc}", err=True)


def _share_if_running(settings: ProjectSettings) -> None:
    service = running_service(settings.config_dir)
    if service is None:
        typer.echo("Start the Engine's service with `ian service start`, so that other computers can reach it.")
        return
    try:
        share(settings, service.port)
    except LinkError as exc:
        typer.echo(f"The link does not offer the engine yet: {exc}", err=True)


@host_app.command("stop")
def host_stop() -> None:
    """Stop being the Engine host, to move the role to another computer or to keep this one to itself.

    It makes a last backup and goes on offering it. When you then run `ian host promote` on another computer, the
    other computers, this one included, follow it by themselves. This computer keeps its data and backups.
    """
    with workspace_failures("host stop"):
        settings = application_context().settings
        folder = settings.config_dir
        _notice_a_successor(settings)
        replaced = read_host(folder).replaced
        if replaced is not None:
            typer.echo(_replaced_text(replaced.computer))
            return
        if not read_host(folder).offering:
            typer.echo("This computer is not the Engine host.")
            return
        service = running_service(folder)
        if service is not None and work_is_running(folder, service):
            raise HostMoveError("A refresh or an analysis runs. Wait for it to finish, then run `ian host stop` again.")
        if stop_host(settings):
            typer.echo(
                "This computer is no longer the Engine host. To move the role, run `ian host promote` on the other "
                "computer while this one stays on."
            )
        else:
            typer.echo("This computer is no longer the Engine host.")


@host_app.command("use")
def host_use(
    computer: Annotated[
        str | None, typer.Argument(help="The Engine host's name on the link, as `ian-link list` shows it.")
    ] = None,
    this_computer: Annotated[bool, typer.Option("--this-computer", help="Use this computer's own data again.")] = False,
) -> None:
    """Use an Engine host's data in the apps on this computer, or use this computer's own data again.

    A new connection shows a number; run `ian host allow` on the Engine host and compare it. While this computer uses a
    host, only the `ian host`, `ian service`, `ian client` and `ian about` commands run here.
    """
    with workspace_failures("host use"):
        settings = application_context().settings
        if this_computer == (computer is not None):
            raise InvalidParameterError("Give the Engine host's name, or --this-computer.", parameters=())
        state = read_host(settings.config_dir)
        if computer is None:
            if state.replaced is not None:
                keep_data(settings)
                forget_replacement(settings.config_dir)
                typer.echo("This computer keeps using its own data, and no longer holds still.")
                return
            kept = use_this_computer(settings.config_dir)
            if kept is None:
                typer.echo("This computer is not connected to an Engine host; it uses its own data.")
            else:
                typer.echo(f"Apps here use this computer's own data again. `ian host use {kept.host}` switches back.")
            return
        if state.offering:
            raise InvalidParameterError("This computer is the Engine host. Run `ian host stop` first.", parameters=())
        previous = None
        if state.replaced is not None:
            keep_data(settings)
            if state.own is not None:
                previous = Connection(
                    host=computer,
                    engine_name=computer,
                    credential=state.own.credential,
                    backup_key=state.backup_key,
                    counter=read_failover_counter(settings),
                )
        connection = connect(
            settings,
            computer,
            previous=previous,
            show_number=lambda number: typer.echo(
                f"Number: {number}\nRun `ian host allow` on {computer} and check that it shows the same number."
            ),
        )
        forget_handover(settings.config_dir)
        forget_replacement(settings.config_dir)
        typer.echo(
            f"Connected to {connection.engine_name}. Apps here now use its data, and this computer copies its backups. "
            "`ian host use --this-computer` switches back."
        )


@host_app.command("leave")
def host_leave() -> None:
    """Leave the Engine host: delete this computer's credential and use its own data again.

    The backups copied from the host stay. On the Engine host itself, use `ian host stop`.
    """
    with workspace_failures("host leave"):
        settings = application_context().settings
        if read_host(settings.config_dir).offering:
            raise HostMoveError("This computer is the Engine host. Run `ian host stop` instead.")
        ended = leave(settings)
        if ended is None:
            typer.echo("This computer is not connected to an Engine host.")
            return
        try:
            unshare(settings)
        except LinkError as exc:
            typer.echo(f"The link still offers this computer's engine: {exc}", err=True)
        typer.echo(
            f"This computer left the Engine host {ended.engine_name} and uses its own data. The copied backups stay. "
            f"On {ended.host}, `ian host remove` ends this computer's access there."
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
        if state.replaced is not None:
            typer.echo(_replaced_text(state.replaced.computer))
        elif state.offering:
            typer.echo(f"This computer is the Engine host. Confirmed computers: {len(state.computers)}.")
        elif connection is not None:
            typer.echo(f"Connected to the Engine host {connection.engine_name} ({connection.host}).")
            typer.echo("Apps here use its data." if connection.active else "Apps here use this computer's own data.")
        else:
            typer.echo("This computer is not the Engine host and is not connected to one.")


def _replaced_text(computer: str) -> str:
    return (
        f"{computer} replaced this computer as the Engine host. This computer holds still: it serves no other "
        "computer and its schedules wait. Its apps use its own data, which may be older. Run `ian host use` with "
        "the host's name to use the host's data, or `ian host use --this-computer` to keep this data. Either one "
        "backs it up first."
    )


def register(app: typer.Typer) -> None:
    """Register the ``host`` group on the root Typer app."""
    app.add_typer(host_app, name="host")


__all__ = ["host_app", "register"]
