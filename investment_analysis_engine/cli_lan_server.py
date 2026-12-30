"""The local network server: a second web server that serves the group's routes over TLS on one private address.

``ian service run`` runs a supervisor beside the loopback server. The supervisor starts the server when the Engine has
a group and a private address to listen on, and starts it again or stops it when that changes, so adding the first
computer needs no restart. The loopback server is unchanged. A server that cannot listen (the address is not on this
computer, the port is taken) does not stop the service: the service logs one warning, keeps serving on loopback and
reports ``unavailable`` in the group document.
"""

import logging
import socket
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Final

import uvicorn
from starlette.applications import Starlette

from investment_analysis_engine.api.lan import LanBinding, LanStatusHolder
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group import (
    CERTIFICATE_FILE_NAME,
    KEY_FILE_NAME,
    GroupUnreadableError,
    read_group,
)
from investment_analysis_engine.application.group_documents import LanStatus

logger = logging.getLogger(__name__)

STOP_WAIT_SECONDS: Final = 6.0
"""How long a stop waits for the server's thread to end: the graceful shutdown of a request, plus a margin."""

POLL_SECONDS: Final = 2.0
"""How often the supervisor reads the group to see whether what it should listen on has changed."""

GRACEFUL_SHUTDOWN_SECONDS: Final = 5
"""How long a request in flight may take to finish once the server is asked to stop."""


def lan_binding(context: ApplicationContext) -> LanBinding | None:
    """Return the address and port the Engine listens on, or ``None`` when it has no group or no address set."""
    state = read_group(context.settings.config_dir)
    if state is None or state.listen_address is None:
        return None
    return LanBinding(address=state.listen_address, port=state.listen_port)


class LanServer:
    """The local network server of one running service."""

    def __init__(self, app: Starlette, binding: LanBinding, folder: Path, status: LanStatusHolder) -> None:
        """Keep the application, the address, the folder of the certificate and key and the holder of the report."""
        self._app = app
        self._binding = binding
        self._folder = folder
        self._status = status
        self._server: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None
        self._listener: socket.socket | None = None

    def start(self) -> None:
        """Bind the address and serve on a thread; on a failure, report it and return."""
        if not (self._folder / CERTIFICATE_FILE_NAME).is_file() or not (self._folder / KEY_FILE_NAME).is_file():
            logger.warning("The group's certificate or key is missing; the Engine does not listen on the network.")
            self._status.set(
                LanStatus(
                    state="unavailable", detail="The group's certificate or key is missing from the settings folder."
                )
            )
            return
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            # A restart soon after a stop must bind again while closed connections wait out their time. On Windows the
            # option would let another program take the port, so it is not set there.
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind((self._binding.address, self._binding.port))
            listener.listen()
        except OSError as exc:
            listener.close()
            logger.warning("Could not listen on %s: %s", self._binding.host, exc)
            self._status.set(
                LanStatus(
                    state="unavailable",
                    detail=f"The address {self._binding.host} is not available on this computer: {exc.strerror}.",
                )
            )
            return
        config = uvicorn.Config(
            self._app,
            log_config=None,
            access_log=False,
            server_header=False,
            lifespan="off",
            timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_SECONDS,
            ssl_certfile=str(self._folder / CERTIFICATE_FILE_NAME),
            ssl_keyfile=str(self._folder / KEY_FILE_NAME),
        )
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, name="lan-server", daemon=True)
        self._server, self._thread, self._listener = server, thread, listener
        thread.start()
        self._status.set(LanStatus(state="listening"))
        logger.info("The Engine listens on the local network at %s.", self._binding.host)

    def stop(self) -> None:
        """Ask the server to stop, wait for its thread and close the listener; nothing happens when it never started."""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(STOP_WAIT_SECONDS)
        if self._listener is not None:
            self._listener.close()
        self._server = self._thread = self._listener = None


class LanSupervisor:
    """Keep the local network server of one running service in step with the group."""

    def __init__(
        self,
        context: ApplicationContext,
        app_factory: Callable[[LanBinding], Starlette],
        status: LanStatusHolder,
        *,
        poll_seconds: float = POLL_SECONDS,
    ) -> None:
        """Keep the context that names the settings folder, what builds the application and the holder of the report."""
        self._context = context
        self._app_factory = app_factory
        self._status = status
        self._poll_seconds = poll_seconds
        self._server: LanServer | None = None
        self._serving: tuple[LanBinding, int] | None = None
        self._stopping = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Listen now if the group says to, then watch the group on a thread."""
        self._stopping.clear()
        self.apply()
        self._thread = threading.Thread(target=self._watch, name="lan-supervisor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop watching, then stop the server."""
        self._stopping.set()
        if self._thread is not None:
            self._thread.join(STOP_WAIT_SECONDS)
            self._thread = None
        self._stop_server()

    def apply(self) -> None:
        """Start, replace or stop the server when the address, the port or the group's certificate has changed."""
        try:
            wanted = self._wanted()
        except (GroupUnreadableError, OSError) as exc:
            logger.warning("Could not read the group, so the network server is left as it is: %s", exc)
            return
        if wanted == self._serving:
            return
        self._stop_server()
        self._serving = wanted
        if wanted is None:
            self._status.set(None)
            return
        binding = wanted[0]
        folder = self._context.settings.config_dir
        self._server = LanServer(self._app_factory(binding), binding, folder, self._status)
        self._server.start()

    def _wanted(self) -> tuple[LanBinding, int] | None:
        binding = lan_binding(self._context)
        if binding is None:
            return None
        certificate = self._context.settings.config_dir / CERTIFICATE_FILE_NAME
        return binding, certificate.stat().st_mtime_ns if certificate.is_file() else 0

    def _watch(self) -> None:
        while not self._stopping.wait(self._poll_seconds):
            self.apply()

    def _stop_server(self) -> None:
        if self._server is not None:
            self._server.stop()
            self._server = None


__all__ = ["LanServer", "LanSupervisor", "lan_binding"]
