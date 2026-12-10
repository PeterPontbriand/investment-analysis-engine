"""The ``workspace`` command group: the user's workspaces, and the sample workspaces a user can create.

The group calls the same application operations as the API's ``/v1/workspaces`` endpoints. The command line acts for
the administrator, and works in the workspace ``--workspace`` names, or ``default``. No output names a storage path.
While a sample workspace is the one the command works in, every command other than this group and ``db`` prints
:func:`sample_workspace_notice` on standard error, so ``--json`` output on standard output is unchanged.
"""

from typing import Annotated

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_documents import build_workspace_document, build_workspaces_document
from investment_analysis_engine.application.service_store import StoredWorkspace
from investment_analysis_engine.application.workspaces import (
    SampleStatus,
    WorkspaceStatus,
    command_line_user_id,
    create_workspace,
    delete_workspace,
    resolve_workspace,
    workspace_status,
)
from investment_analysis_engine.cli_support import (
    application_context,
    document_json,
    selected_workspace,
    workspace_failures,
)
from investment_analysis_engine.cli_workspace import _stdin_is_interactive
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.workspaces import WorkspaceKind

workspace_app = typer.Typer(help="List, create and delete workspaces: your own, and sample workspaces.")


def sample_workspace_notice(name: str) -> str:
    """Return the one line every command prints on standard error while it works in the sample workspace ``name``."""
    return (
        f"Sample workspace {name}: anything you add is discarded when you delete it. "
        f"Run `ian workspace delete {name}` to remove it."
    )


def _context() -> ApplicationContext:
    return application_context()


def print_sample_notice() -> None:
    """Write the sample workspace notice to standard error when the run works in a sample workspace."""
    chosen = selected_workspace()
    if chosen is not None and chosen[1] is not None:
        typer.echo(sample_workspace_notice(chosen[0]), err=True)


def _sample_line(status: SampleStatus) -> str:
    if not status.available:
        return "Sample: unavailable (this installation lacks its sample; reinstall the engine)"
    return f"Sample: available (prepared on {status.built_on})"


def _workspaces_text(status: WorkspaceStatus) -> str:
    lines = [
        f"{entry.name} ({'your own' if entry.kind is WorkspaceKind.USER else 'sample'})" for entry in status.workspaces
    ]
    return "\n".join([*lines, _sample_line(status.sample)])


def _workspace_text(entry: StoredWorkspace, *, verb: str) -> str:
    return f"Workspace {entry.name} {verb}."


def confirm_action(question: str, *, yes: bool) -> None:
    """Ask for confirmation on an interactive terminal; without one, ``--yes`` is required."""
    if yes:
        return
    if not _stdin_is_interactive():
        raise InvalidParameterError("--yes is required when input is not interactive.", parameters=("--yes",))
    if not typer.confirm(question):
        typer.echo("Nothing was changed.")
        raise typer.Exit(code=1)


@workspace_app.command("list")
def workspace_list(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the workspaces document.")] = False
) -> None:
    """List your workspaces, and say whether the sample can be copied into a sample workspace."""
    context = _context()
    with workspace_failures("workspace list", json_output=json_output):
        status = workspace_status(context, command_line_user_id(context))
    typer.echo(document_json(build_workspaces_document(status)) if json_output else _workspaces_text(status))


@workspace_app.command("create")
def workspace_create(
    name: Annotated[str, typer.Argument(help="The new workspace's name.")],
    *,
    kind: Annotated[str, typer.Option("--kind", help="The kind of workspace; only sample is available.")] = "sample",
    json_output: Annotated[bool, typer.Option("--json", help="Emit the workspace document.")] = False,
) -> None:
    """Create a sample workspace: a fresh copy of the sample the engine ships, under a name you choose.

    Work in it with --workspace NAME on any command. Anything you add there is discarded when you delete it.
    """
    context = _context()
    with workspace_failures("workspace create", json_output=json_output):
        if kind not in ("sample", "user"):
            raise InvalidParameterError("--kind must be sample.", parameters=("--kind",))
        entry = create_workspace(context, command_line_user_id(context), name, WorkspaceKind(kind))
    typer.echo(
        document_json(build_workspace_document(entry)) if json_output else _workspace_text(entry, verb="created")
    )


@workspace_app.command("delete")
def workspace_delete(
    name: Annotated[str, typer.Argument(help="The name of the sample workspace to delete.")],
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Delete without asking for confirmation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the workspace document.")] = False,
) -> None:
    """Delete a sample workspace, and discard its copy and every change made in it.

    Asks for confirmation on an interactive terminal; without one, --yes is required.
    """
    context = _context()
    with workspace_failures("workspace delete", json_output=json_output):
        user_id = command_line_user_id(context)
        confirm_action(f"Delete the sample workspace {name}? Every change made in it is discarded.", yes=yes)
        _, entry = resolve_workspace(context, user_id, name)
        delete_workspace(context, user_id, name)
    typer.echo(
        document_json(build_workspace_document(entry)) if json_output else _workspace_text(entry, verb="deleted")
    )


def register(app: typer.Typer) -> None:
    """Register the ``workspace`` group on the root Typer app."""
    app.add_typer(workspace_app, name="workspace")


__all__ = [
    "confirm_action",
    "print_sample_notice",
    "register",
    "sample_workspace_notice",
    "workspace_app",
]
