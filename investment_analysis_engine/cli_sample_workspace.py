"""The ``workspace`` command group: which workspace the engine works on, and the sample it can open.

The group calls the same application operations as the API's ``/v1/workspace`` endpoints. No output names a storage
path. While the sample workspace is active, every command other than this group and ``db`` prints
:data:`SAMPLE_WORKSPACE_NOTICE` on standard error, so ``--json`` output on standard output is unchanged.
"""

from typing import Annotated, Final

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample_documents import build_workspace_document
from investment_analysis_engine.application.workspaces import (
    SampleStatus,
    WorkspaceStatus,
    use_own_workspace,
    use_sample,
    workspace_status,
)
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.cli_workspace import _stdin_is_interactive
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import (
    SampleUnavailableError,
    WorkspaceKind,
    active_workspace,
    bundled_sample,
)

SAMPLE_WORKSPACE_NOTICE: Final = (
    "Sample workspace: anything you add is discarded when you switch back. Run `ian workspace use mine` to return."
)
"""The one line every command prints on standard error while the sample workspace is active."""

workspace_app = typer.Typer(help="Show or switch the workspace: your own, or the sample.")


def _context() -> ApplicationContext:
    return application_context()


def print_sample_notice() -> None:
    """Write the sample workspace notice to standard error when the sample is the active workspace."""
    try:
        active = active_workspace(_context().settings)
    except DatabaseError:
        return  # the command that follows reports a database problem itself
    if active is WorkspaceKind.SAMPLE:
        typer.echo(SAMPLE_WORKSPACE_NOTICE, err=True)


def _sample_line(status: SampleStatus) -> str:
    if not status.available:
        return "Sample: unavailable (this installation lacks its sample; reinstall the engine)"
    return f"Sample: available (prepared on {status.built_on})"


def _workspace_text(status: WorkspaceStatus) -> str:
    name = "sample" if status.active is WorkspaceKind.SAMPLE else "your own"
    return f"Workspace: {name}\n{_sample_line(status.sample)}"


def confirm_action(question: str, *, yes: bool) -> None:
    """Ask for confirmation on an interactive terminal; without one, ``--yes`` is required."""
    if yes:
        return
    if not _stdin_is_interactive():
        raise InvalidParameterError("--yes is required when input is not interactive.", parameters=("--yes",))
    if not typer.confirm(question):
        typer.echo("Nothing was changed.")
        raise typer.Exit(code=1)


@workspace_app.command("show")
def workspace_show(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the workspace document.")] = False
) -> None:
    """Show the workspace the engine works on, and whether the sample can be opened."""
    with workspace_failures("workspace show", json_output=json_output):
        status = workspace_status(_context())
    typer.echo(document_json(build_workspace_document(status)) if json_output else _workspace_text(status))


@workspace_app.command("use")
def workspace_use(
    workspace: Annotated[str, typer.Argument(help="sample, or mine for your own workspace.")],
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Switch without asking for confirmation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the workspace document.")] = False,
) -> None:
    """Switch to the sample workspace, or back to your own.

    Opening the sample always starts from a fresh copy of the sample this engine ships. Switching back discards that
    copy and
    everything added to it. Asks for confirmation on an interactive terminal; without one, --yes is required.
    """
    context = _context()
    with workspace_failures("workspace use", json_output=json_output):
        if workspace not in ("sample", "mine"):
            raise InvalidParameterError("WORKSPACE must be sample or mine.", parameters=("WORKSPACE",))
        if workspace == "sample":
            if not bundled_sample().available:
                raise SampleUnavailableError("This engine installation lacks its sample. Reinstall the engine.")
            confirm_action(
                "Open the sample workspace? It starts from a fresh copy of the sample, and anything you add "
                "there is discarded when you switch back.",
                yes=yes,
            )
            use_sample(context)
        else:
            if active_workspace(context.settings) is WorkspaceKind.SAMPLE:
                confirm_action(
                    "Switch back to your own workspace? The sample workspace's copy and every change made in it "
                    "are discarded.",
                    yes=yes,
                )
            use_own_workspace(context)
        status = workspace_status(context)
    typer.echo(document_json(build_workspace_document(status)) if json_output else _workspace_text(status))


def register(app: typer.Typer) -> None:
    """Register the ``workspace`` group on the root Typer app."""
    app.add_typer(workspace_app, name="workspace")


__all__ = [
    "SAMPLE_WORKSPACE_NOTICE",
    "confirm_action",
    "print_sample_notice",
    "register",
    "workspace_app",
]
