"""The local network server of a service: when it is built, and what it reports when it cannot listen."""

import socket
import ssl
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from investment_analysis_engine.api.lan import LanBinding, LanStatusHolder
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.group import (
    CERTIFICATE_FILE_NAME,
    KEY_FILE_NAME,
    change_group,
    create_group,
    set_listening,
)
from investment_analysis_engine.application.group_documents import LanStatus
from investment_analysis_engine.cli_lan_server import LanServer, LanSupervisor, lan_binding
from investment_analysis_engine.config import ProjectSettings


def _app() -> Starlette:
    def hello(_request: Request) -> PlainTextResponse:
        return PlainTextResponse("hello")

    return Starlette(routes=[Route("/", hello)])


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def test_there_is_no_binding_without_a_group_or_an_address(isolated_cli_settings: ProjectSettings) -> None:
    context = ApplicationContext(settings=isolated_cli_settings)
    assert lan_binding(context) is None

    create_group(isolated_cli_settings.config_dir)
    assert lan_binding(context) is None

    set_listening(isolated_cli_settings.config_dir, "192.168.1.20", 50100)
    assert lan_binding(context) == LanBinding(address="192.168.1.20", port=50100)

    set_listening(isolated_cli_settings.config_dir, None)
    assert lan_binding(context) is None


def test_an_address_that_is_not_on_this_computer_is_reported_and_stops_nothing(tmp_path: Path) -> None:
    create_group(tmp_path)
    status = LanStatusHolder()
    server = LanServer(_app(), LanBinding(address="192.0.2.77", port=_free_port()), tmp_path, status)

    server.start()
    server.stop()

    report = status.get()
    assert report is not None
    assert report.state == "unavailable"
    assert report.detail is not None
    assert "192.0.2.77" in report.detail


def test_a_missing_certificate_is_reported(tmp_path: Path) -> None:
    status = LanStatusHolder()

    LanServer(_app(), LanBinding(address="127.0.0.1", port=_free_port()), tmp_path, status).start()

    assert status.get() == LanStatus(
        state="unavailable", detail="The group's certificate or key is missing from the settings folder."
    )


def test_the_server_serves_over_tls_with_the_group_certificate_and_stops(tmp_path: Path) -> None:
    create_group(tmp_path)
    assert (tmp_path / CERTIFICATE_FILE_NAME).is_file()
    assert (tmp_path / KEY_FILE_NAME).is_file()
    port = _free_port()
    status = LanStatusHolder()
    server = LanServer(_app(), LanBinding(address="127.0.0.1", port=port), tmp_path, status)

    server.start()
    try:
        assert status.get() == LanStatus(state="listening")
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
        with socket.create_connection(("127.0.0.1", port), timeout=10) as raw, context.wrap_socket(raw) as tls:
            tls.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
            reply = b""
            while chunk := tls.recv(4096):
                reply += chunk
        assert reply.startswith(b"HTTP/1.1 200")
        assert reply.endswith(b"hello")
    finally:
        server.stop()

    with pytest.raises(ConnectionRefusedError), socket.create_connection(("127.0.0.1", port), timeout=2):
        pass


def test_the_supervisor_starts_and_stops_the_server_as_the_group_changes(tmp_path: Path) -> None:
    context = ApplicationContext(settings=ProjectSettings(config_dir=tmp_path))
    status = LanStatusHolder()
    built: list[LanBinding] = []

    def build(binding: LanBinding) -> Starlette:
        built.append(binding)
        return _app()

    supervisor = LanSupervisor(context, build, status, poll_seconds=0.01)
    supervisor.start()
    try:
        assert status.get() is None
        create_group(tmp_path)
        port = _free_port()
        change_group(
            tmp_path,
            lambda state: (state.model_copy(update={"listen_address": "127.0.0.1", "listen_port": port}), None),
        )
        _wait_until(lambda: status.get() == LanStatus(state="listening"))
        assert built == [LanBinding(address="127.0.0.1", port=port)]
        change_group(tmp_path, lambda state: (state.model_copy(update={"listen_address": None}), None))
        _wait_until(lambda: status.get() is None)
    finally:
        supervisor.stop()


def _wait_until(condition: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 10.0
    while not condition():
        assert time.monotonic() < deadline
        time.sleep(0.01)
