"""The ``host`` command group: the Engine's group, adding computers to it and its listening on the local network.

The commands work on the group's files in the settings folder directly, so they need no running service, except that
a computer joins another Engine's group over the network. A running service listens on the local network at its next
start.
"""

import time
from datetime import datetime
from pathlib import Path
from typing import Annotated, Final
from uuid import UUID

import typer

from investment_analysis_engine.application.group import (
    DEFAULT_LISTEN_PORT,
    PAIRING_WINDOW_MINUTES,
    GroupState,
    PairingFailedError,
    PairingRequest,
    certificate_fingerprint,
    create_group,
    leave_group,
    prepare_to_add_a_computer,
    read_group,
    remove_member,
    require_group,
    set_listening,
    system_lan_address,
)
from investment_analysis_engine.application.group_backups import sync_once
from investment_analysis_engine.application.group_documents import build_group_document, build_member_document
from investment_analysis_engine.application.group_join import start_join, wait_for_join
from investment_analysis_engine.application.group_pairing import decide, display_number
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.workspace_documents.group import GroupDocument, GroupMemberDocument
from investment_analysis_engine.workspace_documents.group_backups import GroupPullDocument

host_app = typer.Typer(
    help="Make a group of computers that share one Engine host, and pair them by comparing a number."
)

_JSON_OPTION: Final = typer.Option("--json", help="Emit the group document.")
_POLL_SECONDS: Final = 1.0
_APPLIES_NOTE: Final = "A running Engine service applies this within a few seconds."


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
        lines.append(f"A computer can be added until {document.pairing_expires_at:%H:%M} UTC.")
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


def _wait_for_request(folder: Path, expires_at: datetime) -> PairingRequest | None:
    """Wait until a computer's number is ready to confirm, at most until ``expires_at``."""
    while utc_now() < expires_at:
        state = require_group(folder)
        pairing = state.pairing
        if pairing is None:
            return None
        if pairing.request is not None and pairing.request.number is not None and not pairing.request.accepted:
            return pairing.request
        time.sleep(_POLL_SECONDS)
    return None


@host_app.command("add")
def host_add(
    *,
    name: Annotated[
        str | None, typer.Option("--name", help="The name of this Engine, when it has no group yet.")
    ] = None,
) -> None:
    """Add a computer: it joins when the number on both computers is the same and you confirm it."""
    with workspace_failures("host add", json_output=False):
        folder = application_context().settings.config_dir
        state, opened = prepare_to_add_a_computer(folder, name=name)
    typer.echo(f"Waiting for a computer until {opened.expires_at:%H:%M} UTC.")
    typer.echo(f"On the other computer, run `ian host join {state.listen_address}`.")
    typer.echo("The Engine service must be running here (`ian service start`).")
    with workspace_failures("host add", json_output=False):
        request = _wait_for_request(folder, opened.expires_at)
        if request is None or request.number is None:
            raise PairingFailedError("No computer asked to join. Run `ian host add` again.")
        accept = typer.confirm(
            f"{request.name} wants to join. Its number is {display_number(request.number)}. "
            "Does that computer show the same number?"
        )
        decide(folder, request.request_id, accept=accept)
    typer.echo(f"{request.name} can finish joining now." if accept else "Refused. Nothing was added.")


@host_app.command("join")
def host_join(
    address: Annotated[str, typer.Argument(help="The address the other Engine listens on, such as 192.168.1.20.")],
    *,
    port: Annotated[int, typer.Option("--port", help="The port the other Engine listens on.")] = DEFAULT_LISTEN_PORT,
    name: Annotated[
        str | None, typer.Option("--name", help="The name of this Engine in the group. Default: the computer's name.")
    ] = None,
) -> None:
    """Join the group of another Engine on your network, which is adding a computer."""
    folder = application_context().settings.config_dir
    with workspace_failures("host join", json_output=False):
        pending = start_join(folder, address=address, port=port, name=name)
    typer.echo(f"Number: {display_number(pending.number)}")
    if not typer.confirm(f"Does {pending.host_name} show the same number?"):
        typer.echo("Cancelled. Nothing was joined.")
        raise typer.Exit(code=1)
    typer.echo(f"Waiting for {pending.host_name} to confirm.")
    with workspace_failures("host join", json_output=False):
        wait_for_join(folder, pending, wait_seconds=PAIRING_WINDOW_MINUTES * 60)
    typer.echo(_text(_document()))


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
        typer.echo(_APPLIES_NOTE)


def register(app: typer.Typer) -> None:
    """Register the ``host`` group on the root Typer app."""
    app.add_typer(host_app, name="host")


__all__ = ["host_app", "register"]
