"""Two engines for tests: a stand-in Suite link and a served engine service."""

import socket
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import uvicorn

from investment_analysis_engine.api.app import create_app
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.database import open_database
from investment_analysis_engine.application.engine_host import answer_request, offer, waiting_request
from investment_analysis_engine.application.host_move import sync_once
from investment_analysis_engine.application.service import administrator_credential
from investment_analysis_engine.config import ProjectSettings

_STAND_IN = """
import json, pathlib, sys
ME = __ME__
state = pathlib.Path(__file__).with_name("network.json")
known = json.loads(state.read_text()) if state.exists() else {}
command, args = sys.argv[1], sys.argv[2:]
mine = known.setdefault(ME, {})
if command == "share":
    mine["port"] = int(args[1])
    print(json.dumps({"reply": "sharing", "service": args[0], "port": mine["port"]}))
elif command == "unshare":
    mine.pop("port", None)
    print(json.dumps({"reply": "unshared"}))
elif command == "list":
    computers = [{"name": name, "this": name == ME} for name in sorted(known)]
    print(json.dumps({"reply": "computers", "computers": computers}))
elif command == "open" and "port" in known.get(args[2], {}):
    address = f"127.0.0.1:{known[args[2]]['port']}"
    print(json.dumps({"reply": "opened", "address": address, "host": address, "reached": True}))
else:
    print(json.dumps({"reply": "failed", "reason": "unknown_computer", "message": "No computer has that name."}))
    sys.exit(1)
state.write_text(json.dumps(known))
"""


def write_link_program(tmp_path: Path, me: str = "desk") -> str:
    """Return a stand-in for ian-link on the computer ``me``; the computers of one folder reach each other."""
    script = tmp_path / f"stand_in_link_{me}.py"
    script.write_text(_STAND_IN.replace("__ME__", repr(me)), encoding="utf-8")
    if sys.platform == "win32":
        launcher = tmp_path / f"ian-link-{me}.cmd"
        launcher.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        launcher = tmp_path / f"ian-link-{me}"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        launcher.chmod(0o700)
    return str(launcher)


def settings_of(folder: Path, link_program: str) -> ProjectSettings:
    return ProjectSettings(
        config_dir=folder / "config",
        data_dir=folder / "data",
        database_url=f"sqlite:///{(folder / 'data' / 'engine.sqlite3').as_posix()}",
        link_program=link_program,
    )


@contextmanager
def served(settings: ProjectSettings, *, offering: bool = False) -> Iterator[int]:
    """Serve the engine of one computer and yield its port; an offering one is shared through the stand-in link."""
    context = ApplicationContext(settings=settings)
    with open_database(context):
        pass
    if offering:
        offer(settings.config_dir)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    app = create_app(
        context=context,
        token=administrator_credential(settings.config_dir),
        port=port,
        stop_server=lambda: None,
        clients=True,
    )
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    if offering:
        sync_once(settings, port)
    try:
        yield port
    finally:
        server.should_exit = True
        thread.join()
        listener.close()


def allow(host: ProjectSettings, *, allowed: bool = True) -> None:
    """Answer the connection request that waits on ``host``."""
    pending = waiting_request(host.config_dir)
    assert pending is not None
    answer_request(host.config_dir, pending.request_id, allow=allowed)
