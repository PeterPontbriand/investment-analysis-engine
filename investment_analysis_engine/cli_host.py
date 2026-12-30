"""The ``host`` command group: the Engine's group, its pairing codes and its listening on the local network.

The commands work on the group's files in the settings folder directly, so they need no running service, except that
a computer joins another Engine's group over the network. A running service listens on the local network at its next
start.
"""

from typing import Annotated, Final
from uuid import UUID

import typer

from investment_analysis_engine.application.group import (
    DEFAULT_LISTEN_PORT,
    GroupState,
    certificate_fingerprint,
    create_group,
    display_code,
    leave_group,
    open_pairing,
    read_group,
    remove_member,
    require_group,
    set_listening,
    system_lan_address,
)
from investment_analysis_engine.application.group_backups import sync_once
from investment_analysis_engine.application.group_documents import build_group_document, build_member_document
from investment_analysis_engine.application.group_join import join_group
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.workspace_documents.group import GroupDocument, GroupMemberDocument, PairingCodeDocument
from investment_analysis_engine.workspace_documents.group_backups import GroupPullDocument

host_app = typer.Typer(help="Make a group of computers that share one Engine host, and pair them with a code.")

_JSON_OPTION: Final = typer.Option("--json", help="Emit the group document.")
_RESTART_NOTE: Final = (
    "The running service listens there at its next start: run `ian service stop`, then `ian service start`."
)


def _document() -> GroupDocument:
    folder = application_context().settings.config_dir
    return build_group_document(
        read_group(folder), fingerprint=certificate_fingerprint(folder), lan=None, now=utc_now()
    )


def _listening_text(document: GroupDocument) -> str:
    listening = document.listening
    if listening.address is None:
        return "This Engine does not listen on the network. Set an address with `ian host listen`."
    return f"This Engine is set to listen on {listening.address}:{listening.port}."


def _text(document: GroupDocument) -> str:
    if not document.in_group:
        return "This Engine has no group. Create one with `ian host group`, or join one with `ian host join`.\n" + (
            _listening_text(document)
        )
    way = "created this group" if document.membership == "created" else "joined this group"
    lines = [
        f"This Engine ({document.engine_name}) {way}.",
        f"Group ID: {document.group_id}",
        f"Certificate fingerprint: {document.certificate_fingerprint}",
    ]
    if document.host is not None:
        lines.append(f"Engine joined: {document.host.name} at {document.host.address}:{document.host.port}")
    lines.append(f"Computers that joined this Engine: {len(document.members)}")
    if document.pairing_open and document.pairing_expires_at is not None:
        lines.append(f"A pairing code is open until {document.pairing_expires_at:%H:%M} UTC.")
    lines.append(_listening_text(document))
    return "\n".join(lines)


def _member_line(member: GroupMemberDocument) -> str:
    return f"{member.member_id}  {member.name}, joined {member.joined_at:%Y-%m-%d %H:%M} UTC"


def _echo(document: GroupDocument, *, json_output: bool) -> None:
    typer.echo(document_json(document) if json_output else _text(document))


@host_app.command("group")
def host_group(
    *,
    name: Annotated[
        str | None, typer.Option("--name", help="The name of this Engine in the group. Default: the computer's name.")
    ] = None,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Create this Engine's group, with a new certificate that every computer in the group pins."""
    with workspace_failures("host group", json_output=json_output):
        create_group(application_context().settings.config_dir, name=name)
        document = _document()
    _echo(document, json_output=json_output)


@host_app.command("status")
def host_status(*, json_output: Annotated[bool, _JSON_OPTION] = False) -> None:
    """Show this Engine's group, its members and whether it is set to listen on the network."""
    with workspace_failures("host status", json_output=json_output):
        document = _document()
    _echo(document, json_output=json_output)


@host_app.command("pairing-code")
def host_pairing_code(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the pairing code document.")] = False
) -> None:
    """Open a pairing code and print it once. It works once, for ten minutes."""
    with workspace_failures("host pairing-code", json_output=json_output):
        folder = application_context().settings.config_dir
        opened = open_pairing(folder)
        state = require_group(folder)
    document = PairingCodeDocument(code=display_code(opened.code), expires_at=opened.expires_at)
    if json_output:
        typer.echo(document_json(document))
        return
    where = (
        f"`ian host join {state.listen_address}`"
        if state.listen_address is not None
        else "`ian host join ADDRESS`, with this computer's address"
    )
    typer.echo(f"Pairing code: {document.code}")
    typer.echo(f"It works once, until {opened.expires_at:%H:%M} UTC, and the fifth wrong try cancels it.")
    typer.echo(f"On the other computer, run {where} and type the code.")
    if state.listen_address is None:
        typer.echo("This Engine does not listen on the network yet. Set an address with `ian host listen`.")


@host_app.command("join")
def host_join(  # noqa: PLR0913 - each option is one part of the request
    address: Annotated[str, typer.Argument(help="The address the other Engine listens on, such as 192.168.1.20.")],
    *,
    code: Annotated[
        str | None, typer.Option("--code", help="The pairing code the other Engine shows. Asked for when left out.")
    ] = None,
    port: Annotated[int, typer.Option("--port", help="The port the other Engine listens on.")] = DEFAULT_LISTEN_PORT,
    name: Annotated[
        str | None, typer.Option("--name", help="The name of this Engine in the group. Default: the computer's name.")
    ] = None,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Join the group of another Engine on your network, with the pairing code it shows."""
    typed = code if code is not None else typer.prompt("Pairing code", hide_input=True)
    with workspace_failures("host join", json_output=json_output):
        join_group(application_context().settings.config_dir, address=address, code=typed, port=port, name=name)
        document = _document()
    _echo(document, json_output=json_output)


@host_app.command("members")
def host_members(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the group document.")] = False
) -> None:
    """List the computers that joined this Engine."""
    with workspace_failures("host members", json_output=json_output):
        document = _document()
    if json_output:
        typer.echo(document_json(document))
    else:
        typer.echo("\n".join(_member_line(member) for member in document.members) or "No computer joined this Engine.")


@host_app.command("remove")
def host_remove(
    member_id: Annotated[str, typer.Argument(help="The member's ID, as `ian host members` shows it.")],
    *,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the removed member's document.")] = False,
) -> None:
    """Remove one member, so its credential stops working at once."""
    with workspace_failures("host remove", json_output=json_output):
        try:
            identifier = UUID(member_id)
        except ValueError:
            raise InvalidParameterError(
                f"MEMBER_ID {member_id!r} is not a valid member ID.", parameters=("MEMBER_ID",)
            ) from None
        removed = build_member_document(remove_member(application_context().settings.config_dir, identifier))
    typer.echo(document_json(removed) if json_output else f"Removed: {_member_line(removed)}")


def _pull_text(report: GroupPullDocument) -> str:
    lines: list[str] = []
    if report.made is not None:
        lines.append(f"Made a backup of this computer's data: {report.made}")
    if report.source is None:
        if report.made is None:
            lines.append("Nothing to copy. This Engine copies backups only when it has joined another Engine.")
        return "\n".join(lines)
    lines.append(f"Copied {len(report.copied)} backup(s) from {report.source}.")
    if report.failed:
        lines.append(
            f"{len(report.failed)} backup(s) could not be copied or failed their check: see `ian service status`."
        )
    return "\n".join(lines)


@host_app.command("pull")
def host_pull(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the result document.")] = False
) -> None:
    """Copy the backups of the Engine this one joined now, or make an Engine host's backup if its data changed."""
    with workspace_failures("host pull", json_output=json_output):
        done = sync_once(application_context().settings)
    document = GroupPullDocument(source=done.source, made=done.made, copied=done.copied, failed=done.failed)
    typer.echo(document_json(document) if json_output else _pull_text(document))


@host_app.command("leave")
def host_leave(*, json_output: Annotated[bool, _JSON_OPTION] = False) -> None:
    """Leave the group. This Engine keeps its data; its group files are removed."""
    with workspace_failures("host leave", json_output=json_output):
        leave_group(application_context().settings.config_dir)
        document = _document()
    _echo(document, json_output=json_output)


def _chosen_address(address: str | None, *, off: bool) -> str | None:
    if off and address is not None:
        raise InvalidParameterError("Give an address or --off, not both.", parameters=("--off", "ADDRESS"))
    if off:
        return None
    if address is not None:
        return address
    found = system_lan_address()
    if found is None:
        raise InvalidParameterError(
            "This computer has no network address to listen on. Give one, such as 192.168.1.20.",
            parameters=("ADDRESS",),
        )
    return found


@host_app.command("listen")
def host_listen(
    address: Annotated[
        str | None,
        typer.Argument(help="A private address of this computer, such as 192.168.1.20. Default: the one it uses."),
    ] = None,
    *,
    port: Annotated[int | None, typer.Option("--port", help="The port to listen on. Default: 49327.")] = None,
    off: Annotated[bool, typer.Option("--off", help="Stop listening on the network.")] = False,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Set the private network address this Engine listens on, so other computers can pair with it."""
    with workspace_failures("host listen", json_output=json_output):
        folder = application_context().settings.config_dir
        require_group(folder)
        state: GroupState = set_listening(folder, _chosen_address(address, off=off), port)
        document = _document()
    if json_output:
        typer.echo(document_json(document))
        return
    typer.echo(_listening_text(document))
    if state.listen_address is not None:
        typer.echo(_RESTART_NOTE)


def register(app: typer.Typer) -> None:
    """Register the ``host`` group on the root Typer app."""
    app.add_typer(host_app, name="host")


__all__ = ["host_app", "register"]
