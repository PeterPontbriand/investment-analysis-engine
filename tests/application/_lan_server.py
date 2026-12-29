"""A real local network server for tests: the group's TLS application served on a loopback address."""

import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import uvicorn

from investment_analysis_engine.api.app import create_app, lan_app_of
from investment_analysis_engine.api.lan import LanBinding
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group import (
    CERTIFICATE_FILE_NAME,
    KEY_FILE_NAME,
    change_group,
    create_group,
)
from investment_analysis_engine.config import ProjectSettings

STARTUP_SECONDS = 10.0


@dataclass(frozen=True)
class RunningLan:
    """What a test needs of the running server."""

    address: str
    port: int
    folder: Path


@contextmanager
def running_lan(settings: ProjectSettings, *, name: str = "host") -> Iterator[RunningLan]:
    """Create a group in ``settings``' folder and serve its local network application with TLS on 127.0.0.1."""
    folder = settings.config_dir
    create_group(folder, name=name)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = int(listener.getsockname()[1])
    change_group(
        folder,
        lambda state: ((after := state.model_copy(update={"listen_address": "127.0.0.1", "listen_port": port})), after),
    )
    app = create_app(
        context=ApplicationContext(settings=settings),
        token="credential-0123456789",
        port=0,
        stop_server=lambda: None,
        clients=True,
        lan=LanBinding(address="127.0.0.1", port=port),
    )
    lan_app = lan_app_of(app)
    assert lan_app is not None
    server = uvicorn.Server(
        uvicorn.Config(
            lan_app,
            log_config=None,
            access_log=False,
            lifespan="off",
            ssl_certfile=str(folder / CERTIFICATE_FILE_NAME),
            ssl_keyfile=str(folder / KEY_FILE_NAME),
        )
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + STARTUP_SECONDS
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        yield RunningLan(address="127.0.0.1", port=port, folder=folder)
    finally:
        server.should_exit = True
        thread.join(STARTUP_SECONDS)
        listener.close()
