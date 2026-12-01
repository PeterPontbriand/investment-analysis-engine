"""The ``workspace`` and ``sample`` command groups: which workspace the engine works on, and the sample it can open.

Both groups call the same application operations as the API's ``/v1/workspace`` and ``/v1/sample`` endpoints. No
output names a storage path. While the sample workspace is active, every command other than these two groups prints
:data:`SAMPLE_WORKSPACE_NOTICE` on standard error, so ``--json`` output on standard output is unchanged.
"""

from typing import Annotated, Final

import typer

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sample import build_sample
from investment_analysis_engine.application.sample_documents import build_sample_document, build_workspace_document
from investment_analysis_engine.application.workspaces import (
    SampleActiveError,
    SampleStatus,
    WorkspaceStatus,
    remove_sample,
    sample_status,
    use_own_workspace,
    use_sample,
    workspace_status,
)
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.cli_workspace import _stdin_is_interactive
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.database_errors import DatabaseError
from investment_analysis_engine.data.repositories.workspaces import (
    SampleNotBuiltError,
    WorkspaceKind,
    active_workspace,
    pristine_sample,
)

SAMPLE_WORKSPACE_NOTICE: Final = (
    "Sample workspace: anything you add is discarded when you switch back. Run `ian workspace use mine` to return."
)
"""The one line every command prints on standard error while the sample workspace is active."""

workspace_app = typer.Typer(help="Show or switch the workspace: your own, or the sample.")
sample_app = typer.Typer(help="Build or remove the sample that the sample workspace opens.")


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
    return f"Sample: {status.state.value}"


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
    """Show the workspace the engine works on, and the state of the sample."""
    with workspace_failures("workspace show", json_output=json_output):
        status = workspace_status(_context())
    typer.echo(document_json(build_workspace_document(status, None, None)) if json_output else _workspace_text(status))


@workspace_app.command("use")
def workspace_use(
    workspace: Annotated[str, typer.Argument(help="sample, or mine for your own workspace.")],
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Switch without asking for confirmation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the workspace document.")] = False,
) -> None:
    """Switch to the sample workspace, or back to your own.

    Opening the sample always starts from a fresh copy of the built sample. Switching back discards that copy and
    everything added to it. Asks for confirmation on an interactive terminal; without one, --yes is required.
    """
    context = _context()
    with workspace_failures("workspace use", json_output=json_output):
        if workspace not in ("sample", "mine"):
            raise InvalidParameterError("WORKSPACE must be sample or mine.", parameters=("WORKSPACE",))
        if workspace == "sample":
            if not pristine_sample(context.settings).exists:
                raise SampleNotBuiltError("The sample workspace has not been built. Build it first.")
            confirm_action(
                "Open the sample workspace? It starts from a fresh copy of the built sample, and anything you add "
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
    typer.echo(document_json(build_workspace_document(status, None, None)) if json_output else _workspace_text(status))


@sample_app.command("build")
def sample_build(
    *, json_output: Annotated[bool, typer.Option("--json", help="Emit the sample document.")] = False
) -> None:
    """Build, or rebuild, the sample from the sample definition.

    This asks the data sources for real data, so it needs a network connection and can take a few minutes.
    """
    context = _context()

    def on_step(done: int, total: int) -> None:
        if not json_output and done > 0:
            typer.echo(f"Building the sample: step {done} of {total}.", err=True)

    with workspace_failures("sample build", json_output=json_output):
        build_sample(context, on_step)
        status = sample_status(context)
    text = f"Sample built. {_sample_line(status)}"
    typer.echo(document_json(build_sample_document(status, None, None)) if json_output else text)


@sample_app.command("remove")
def sample_remove(
    *,
    yes: Annotated[bool, typer.Option("--yes", help="Remove without asking for confirmation.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit the sample document.")] = False,
) -> None:
    """Remove the built sample. It cannot be removed while the sample workspace is active."""
    context = _context()
    with workspace_failures("sample remove", json_output=json_output):
        if active_workspace(context.settings) is WorkspaceKind.SAMPLE:
            raise SampleActiveError("The sample workspace is active. Switch back to your own workspace first.")
        confirm_action("Remove the built sample? It can be built again.", yes=yes)
        remove_sample(context)
        status = sample_status(context)
    text = f"Sample removed. {_sample_line(status)}"
    typer.echo(document_json(build_sample_document(status, None, None)) if json_output else text)


def register(app: typer.Typer) -> None:
    """Register the ``workspace`` and ``sample`` groups on the root Typer app."""
    app.add_typer(workspace_app, name="workspace")
    app.add_typer(sample_app, name="sample")


__all__ = [
    "SAMPLE_WORKSPACE_NOTICE",
    "confirm_action",
    "print_sample_notice",
    "register",
    "sample_app",
    "workspace_app",
]
