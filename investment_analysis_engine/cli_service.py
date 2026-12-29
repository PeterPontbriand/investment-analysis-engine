"""The ``service`` command group: run the engine as one long-lived service that every application on the computer uses.

``ian service run`` runs the service in the foreground; the start at login runs this command. The other commands find
the running service through the files in the settings folder (see
:mod:`investment_analysis_engine.application.service`): ``start`` starts it in the background when none runs, ``stop``
asks it to stop through ``POST /v1/service/stop``, ``status`` reports it, and ``enable`` and ``disable`` set the
start at login. ``ian serve`` stays the command for a single client that starts and stops its own engine.
"""

import logging
import os
import subprocess
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Annotated, ClassVar, Final

import typer

from investment_analysis_engine.api.documents import API_VERSIONS, installed_engine_version
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database_care import OperationInProgressError
from investment_analysis_engine.application.diagnostics import build_diagnostic_report
from investment_analysis_engine.application.engine_uninstall import (
    check_runtime_folder,
    remove_client_registrations,
    remove_path_entry,
    remove_runtime_folder,
)
from investment_analysis_engine.application.login_start import (
    ENTRY_MODULE,
    LingerControl,
    LoginStartUnavailableError,
    login_command,
    login_start_for_this_computer,
    windowless_interpreter,
)
from investment_analysis_engine.application.service import (
    StopAnswer,
    add_allowed_origins,
    administrator_credential,
    allowed_origins_of,
    ask_service_to_stop,
    engine_status_of,
    lock_is_held,
    remove_allowed_origins,
    remove_service_file,
    running_service,
    service_lock,
    write_service_file,
)
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.workspaces import command_line_user_id
from investment_analysis_engine.cli_database_target import file_backed_settings
from investment_analysis_engine.cli_serve import allowed_origins, bind_loopback, prepare_database, run_server
from investment_analysis_engine.cli_support import application_context, document_json, workspace_failures
from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace_documents.service import (
    KeptFoldersDocument,
    ServiceFileDocument,
    ServiceOriginsDocument,
    ServiceStatusDocument,
    ServiceUninstallDocument,
)

logger = logging.getLogger(__name__)

START_TIMEOUT_SECONDS: Final = 30.0
"""How long ``ian service start`` waits for the service it started to answer."""

STOP_TIMEOUT_SECONDS: Final = 30.0
"""How long ``ian service stop`` waits for the service's process to end."""

POLL_SECONDS: Final = 0.2
"""How often ``start`` and ``stop`` check the service while they wait."""

service_app = typer.Typer(
    help="Run the engine as one service that every application on this computer uses, and start it at login."
)


class ServiceStartFailedError(RuntimeError):
    """The service that ``ian service start`` started did not answer in time."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.SERVICE_START_FAILED


class ServiceStopFailedError(RuntimeError):
    """The service did not end in time after it was asked to stop."""


def _settings_folder() -> Path:
    return application_context().settings.config_dir


def _status(service: ServiceFileDocument | None) -> ServiceStatusDocument:
    engine = None if service is None else engine_status_of(_settings_folder(), service)
    return ServiceStatusDocument(
        running=service is not None,
        service=service,
        login_start=login_start_for_this_computer().enabled(),
        engine=engine,
    )


def _lingering() -> bool:
    """Return whether this Linux user's services start with no login; false on any other system."""
    return sys.platform.startswith("linux") and LingerControl().enabled()


def _text(status: ServiceStatusDocument) -> str:
    login = "It starts at login." if status.login_start else "It does not start at login."
    if status.login_start and _lingering():
        login += " It also starts when no one is logged in."
    if status.service is None:
        return f"The engine service is not running. {login}"
    service = status.service
    text = (
        f"The engine service is running on port {service.port} (process {service.pid}, engine "
        f"{service.engine_version}). {login}"
    )
    engine = status.engine
    if engine is None:
        return text
    refresh = (
        "No refresh runs."
        if engine.running_refresh_id is None
        else f"Refresh {engine.running_refresh_id} runs and {len(engine.queued_refresh_ids)} wait."
    )
    latest = engine.latest_error
    error = (
        "It has had no error."
        if latest is None
        else (
            f"Its latest error was {latest.reason_code} at {latest.occurred_at:%Y-%m-%d %H:%M:%S} UTC "
            f"(request {latest.request_id})."
        )
    )
    scheduled = (
        ""
        if engine.next_scheduled_run is None
        else f" Its next scheduled refresh starts at {engine.next_scheduled_run:%Y-%m-%d %H:%M} UTC."
    )
    return f"{text}\n{refresh} {error}{scheduled}"


def _report(status: ServiceStatusDocument, *, json_output: bool) -> None:
    typer.echo(document_json(status) if json_output else _text(status))


_JSON_OPTION: Final = typer.Option("--json", help="Emit the service status document.")
_REPORT_JSON_OPTION: Final = typer.Option("--json", help="Write the report to standard output, not to a file.")
_ORIGINS_JSON_OPTION: Final = typer.Option("--json", help="Emit the service origins document.")


@service_app.command("run")
def service_run(
    *,
    port: Annotated[int, typer.Option("--port", help="Loopback port to listen on; 0 lets the system choose.")] = 0,
) -> None:
    """Run the engine service in the foreground until it is asked to stop.

    It stops on `ian service stop`, on POST /v1/service/stop, on Ctrl+C and at logout. A second service for the same
    user is refused with service_already_running. It writes nothing to standard output once it runs; its log says what
    happens.
    """
    folder = _settings_folder()
    with ExitStack() as stack:
        with workspace_failures("service run", json_output=True):
            context = ApplicationContext(settings=file_backed_settings(None))
            stack.enter_context(service_lock(folder))
            prepare_database(context)
            credential = administrator_credential(folder)
            load_store(folder)
            listener = bind_loopback(port)
        bound_port = int(listener.getsockname()[1])
        pid = os.getpid()
        document = ServiceFileDocument(
            port=bound_port,
            pid=pid,
            engine_version=installed_engine_version(),
            api_versions=API_VERSIONS,
            started_at=utc_now(),
        )
        logger.info("The engine service listens on port %d.", bound_port)
        run_server(
            context,
            listener=listener,
            token=credential,
            allowed_origins=lambda: allowed_origins_of(folder),
            on_started=lambda: write_service_file(folder, document),
            on_stopped=lambda: remove_service_file(folder, pid),
            stop_on_stdin_end=False,
            clients=True,
        )
        logger.info("The engine service has stopped.")


@service_app.command("diagnostics")
def service_diagnostics(
    *,
    output: Annotated[
        Path | None,
        typer.Option("--output", help="The file to write; the default is a new file in the engine's log folder."),
    ] = None,
    json_output: Annotated[bool, _REPORT_JSON_OPTION] = False,
) -> None:
    """Make the diagnostic report, a file to attach to a problem report. Nothing is sent anywhere.

    The report holds the versions, the workspaces, the state of your own database, what the running service reports
    and the last 1,000 lines of the engine's log. Every token, user name and email address is removed from it. It
    works when no service runs.
    """
    folder = _settings_folder()
    with workspace_failures("service diagnostics", json_output=json_output):
        context = application_context()
        running = running_service(folder)
        report = build_diagnostic_report(
            context, command_line_user_id(context), None if running is None else engine_status_of(folder, running)
        )
        if json_output:
            typer.echo(document_json(report))
            return
        target = output or context.settings.log_dir / f"diagnostics-{report.generated_at:%Y%m%d-%H%M%S}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(document_json(report) + "\n", encoding="utf-8")
    typer.echo(f"The diagnostic report is in {target}. Nothing was sent. Attach the file to your problem report.")


def _spawn_service(port: int) -> subprocess.Popen[bytes]:
    """Start ``ian service run`` as a background process that outlives this one."""
    arguments = [
        str(windowless_interpreter(Path(sys.executable), windows=sys.platform == "win32")),
        "-m",
        ENTRY_MODULE,
        "service",
        "run",
        "--port",
        str(port),
    ]
    if sys.platform == "win32":
        process = subprocess.Popen(  # noqa: S603 - the engine's own interpreter and fixed arguments
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW,
            close_fds=True,
        )
    else:
        process = subprocess.Popen(  # noqa: S603 - the engine's own interpreter and fixed arguments
            arguments,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
    return process


def start_service(folder: Path, *, port: int) -> ServiceFileDocument:
    """Return the running service of ``folder``, starting one in the background when none runs.

    Raises:
        ServiceStartFailedError: If the started service does not answer within :data:`START_TIMEOUT_SECONDS`.
    """
    existing = running_service(folder)
    if existing is not None:
        return existing
    process = _spawn_service(port)
    deadline = time.monotonic() + START_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        service = running_service(folder)
        if service is not None:
            return service
        if process.poll() is not None and not lock_is_held(folder):
            break
        time.sleep(POLL_SECONDS)
    raise ServiceStartFailedError(
        "The engine service did not start. Run `ian service run` to see why, or read the engine log."
    )


def stop_service(folder: Path, *, when_idle: bool = False) -> None:
    """Ask the running service of ``folder`` to stop, and wait until its process has ended; no service is not an error.

    With ``when_idle`` the service is not stopped while a refresh runs or waits.

    Raises:
        OperationInProgressError: If ``when_idle`` is set and a refresh runs or waits.
        ServiceStopFailedError: If the service does not accept the request, or does not end within
            :data:`STOP_TIMEOUT_SECONDS`.
    """
    service = running_service(folder)
    if service is None:
        return
    answer = ask_service_to_stop(folder, service, when_idle=when_idle)
    if answer is StopAnswer.BUSY:
        raise OperationInProgressError("The engine service was not stopped, because a refresh runs or waits.")
    if answer is not StopAnswer.ACCEPTED:
        raise ServiceStopFailedError("The engine service did not accept the request to stop.")
    deadline = time.monotonic() + STOP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if not lock_is_held(folder):
            return
        time.sleep(POLL_SECONDS)
    raise ServiceStopFailedError("The engine service did not stop in time.")


@service_app.command("start")
def service_start(
    *,
    port: Annotated[int, typer.Option("--port", help="Loopback port to listen on; 0 lets the system choose.")] = 0,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Start the engine service in the background, unless one already runs, and wait until it answers.

    --port applies only when a new service starts. A client then reads the service file and the credential in the
    settings folder.
    """
    folder = _settings_folder()
    with workspace_failures("service start", json_output=json_output):
        service = start_service(folder, port=port)
        status = _status(service)
    _report(status, json_output=json_output)


@service_app.command("stop")
def service_stop(
    *,
    when_idle: Annotated[
        bool,
        typer.Option(
            "--when-idle",
            help="Stop only when no refresh runs or waits; otherwise fail with operation_in_progress.",
        ),
    ] = False,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Stop the running engine service and wait until it has ended. No running service is not an error.

    Requests in flight and a running refresh get five seconds to finish. With --when-idle, the service is not
    stopped while a refresh runs or waits.
    """
    folder = _settings_folder()
    with workspace_failures("service stop", json_output=json_output):
        stop_service(folder, when_idle=when_idle)
        status = _status(None)
    _report(status, json_output=json_output)


def _uninstall_text(document: ServiceUninstallDocument) -> str:
    lines = [
        "The engine service was stopped." if document.service_stopped else "No engine service ran.",
        "The start at login was removed." if document.login_start_removed else "The engine did not start at login.",
        f"Registered clients removed: {document.clients_removed}.",
        "The engine was taken off the PATH." if document.path_entry_removed else "The engine was not on the PATH.",
    ]
    if document.runtime_folder_removed:
        lines.append(f"The runtime folder {document.runtime_folder} was deleted.")
    else:
        lines.append(
            f"The runtime folder {document.runtime_folder} could not be deleted completely, because a program uses a "
            "file in it. Delete the folder when this command has ended."
        )
    if _lingering():
        lines.append(
            "Systemd lingering for your user stays on, because other programs may use it. "
            f"To turn it off, run: sudo loginctl disable-linger {LingerControl().user}"
        )
    kept = document.kept
    lines.append(
        f"Your data stays: settings in {kept.settings_folder}, databases and backups in {kept.data_folder}, and "
        f"the log in {kept.log_folder}."
    )
    return "\n".join(lines)


@service_app.command("uninstall")
def service_uninstall(
    *,
    force: Annotated[
        bool,
        typer.Option("--force", help="Stop the service at once, even while a refresh runs or waits."),
    ] = False,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Remove the engine program from this computer and keep all your data.

    It stops the service, removes the start at login and the entry on the PATH, removes every registered client, and
    deletes the runtime folder. It keeps every database, backup, setting and log. It is refused while a refresh runs
    or waits, unless --force is given. A second run does nothing more, so a run that stopped half way can be repeated.
    """
    context = application_context()
    folder = context.settings.config_dir
    runtime_folder = context.settings.runtime_dir
    with workspace_failures("service uninstall", json_output=json_output):
        check_runtime_folder(runtime_folder)
        stopped = running_service(folder) is not None
        stop_service(folder, when_idle=not force)
        login = login_start_for_this_computer()
        login_removed = login.enabled()
        login.disable()
        clients = remove_client_registrations(folder)
        path_removed = remove_path_entry(runtime_folder, home=Path.home(), windows=sys.platform == "win32")
        removed = remove_runtime_folder(runtime_folder)
        document = ServiceUninstallDocument(
            service_stopped=stopped,
            login_start_removed=login_removed,
            clients_removed=clients,
            path_entry_removed=path_removed,
            runtime_folder=str(runtime_folder),
            runtime_folder_removed=removed,
            kept=KeptFoldersDocument(
                settings_folder=str(folder),
                data_folder=str(context.settings.data_dir),
                log_folder=str(context.settings.log_dir),
            ),
        )
    typer.echo(document_json(document) if json_output else _uninstall_text(document))


@service_app.command("status")
def service_status(*, json_output: Annotated[bool, _JSON_OPTION] = False) -> None:
    """Show whether the engine service runs, where it listens, and whether it starts at login."""
    folder = _settings_folder()
    with workspace_failures("service status", json_output=json_output):
        status = _status(running_service(folder))
    _report(status, json_output=json_output)


_WITHOUT_LOGIN_OPTION: Final = typer.Option(
    "--start-without-login",
    help=(
        "Linux only: also start the service when the computer starts, with no one logged in, by turning on systemd "
        "lingering for your user. This needs `loginctl`; when it needs administrator rights, the command says what to "
        "run."
    ),
)


@service_app.command("enable")
def service_enable(
    *,
    start_without_login: Annotated[bool, _WITHOUT_LOGIN_OPTION] = False,
    json_output: Annotated[bool, _JSON_OPTION] = False,
) -> None:
    """Start the engine service at login, through the operating system's own per-user mechanism.

    It needs no administrator rights and replaces an earlier start at login. It does not start the service now; run
    `ian service start` for that.
    """
    folder = _settings_folder()
    with workspace_failures("service enable", json_output=json_output):
        if start_without_login and not sys.platform.startswith("linux"):
            raise LoginStartUnavailableError("--start-without-login works only on Linux.")
        command = login_command(Path(sys.executable), environ=os.environ, windows=sys.platform == "win32")
        login_start_for_this_computer().enable(command)
        if start_without_login:
            LingerControl().enable()
        status = _status(running_service(folder))
    _report(status, json_output=json_output)


@service_app.command("disable")
def service_disable(*, json_output: Annotated[bool, _JSON_OPTION] = False) -> None:
    """Stop starting the engine service at login. A service that runs keeps running."""
    folder = _settings_folder()
    with workspace_failures("service disable", json_output=json_output):
        login_start_for_this_computer().disable()
        status = _status(running_service(folder))
    _report(status, json_output=json_output)


origins_app = typer.Typer(
    help="Show or change the origins whose pages may call the engine service, such as a desktop application's window."
)


def _origins_text(document: ServiceOriginsDocument) -> str:
    if not document.origins:
        return "No origin may call the engine service from a page."
    return "Origins allowed to call the engine service:\n" + "\n".join(f"  {item}" for item in document.origins)


def _report_origins(document: ServiceOriginsDocument, *, json_output: bool) -> None:
    typer.echo(document_json(document) if json_output else _origins_text(document))


_ORIGIN_ARGUMENT: Final = typer.Argument(help="Origins as scheme://host or scheme://host:port, with no path.")


@origins_app.command("list")
def service_origins_list(*, json_output: Annotated[bool, _ORIGINS_JSON_OPTION] = False) -> None:
    """List the origins whose pages may call the engine service."""
    with workspace_failures("service origins list", json_output=json_output):
        document = ServiceOriginsDocument(origins=allowed_origins_of(_settings_folder()))
    _report_origins(document, json_output=json_output)


@origins_app.command("add")
def service_origins_add(
    origin: Annotated[list[str], _ORIGIN_ARGUMENT],
    *,
    json_output: Annotated[bool, _ORIGINS_JSON_OPTION] = False,
) -> None:
    """Allow pages from these origins to call the engine service. A running service applies it at once."""
    with workspace_failures("service origins add", json_output=json_output):
        document = add_allowed_origins(_settings_folder(), allowed_origins(origin, parameter="ORIGIN"))
    _report_origins(document, json_output=json_output)


@origins_app.command("remove")
def service_origins_remove(
    origin: Annotated[list[str], _ORIGIN_ARGUMENT],
    *,
    json_output: Annotated[bool, _ORIGINS_JSON_OPTION] = False,
) -> None:
    """Stop allowing pages from these origins to call the engine service. An origin not in the list is ignored."""
    with workspace_failures("service origins remove", json_output=json_output):
        document = remove_allowed_origins(_settings_folder(), allowed_origins(origin, parameter="ORIGIN"))
    _report_origins(document, json_output=json_output)


service_app.add_typer(origins_app, name="origins")


def register(app: typer.Typer) -> None:
    """Register the ``service`` group on the root Typer app."""
    app.add_typer(service_app, name="service")


__all__ = [
    "POLL_SECONDS",
    "START_TIMEOUT_SECONDS",
    "STOP_TIMEOUT_SECONDS",
    "ServiceStartFailedError",
    "ServiceStopFailedError",
    "origins_app",
    "register",
    "service_app",
    "start_service",
    "stop_service",
]
