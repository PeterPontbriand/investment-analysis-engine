"""``ian service``: one service for each user, found through its files, stopped through the API, started at login."""

import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

import pytest
from typer.testing import CliRunner

from investment_analysis_engine import cli_service
from investment_analysis_engine.application.login_start import (
    LAUNCH_AGENT_LABEL,
    LoginStartUnavailableError,
    MacLoginStart,
)
from investment_analysis_engine.application.service import (
    CREDENTIAL_FILE_NAME,
    SERVICE_FILE_NAME,
    StopAnswer,
    read_service_file,
    service_lock,
)
from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from scripts.repository_root import REPOSITORY_ROOT

runner = CliRunner()

_WAIT_SECONDS = 30.0


def _environment(directory: Path) -> dict[str, str]:
    return dict(
        os.environ,
        IAN_CONFIG_DIR=str(directory / "config"),
        IAN_DATA_DIR=str(directory / "data"),
        IAN_LOG_DIR=str(directory / "logs"),
    )


def _ian(directory: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed argument list, no untrusted input
        [sys.executable, "-m", "investment_analysis_engine.main", *arguments],
        cwd=REPOSITORY_ROOT,
        env=_environment(directory),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def _wait_for_service_file(config: Path) -> None:
    deadline = time.monotonic() + _WAIT_SECONDS
    while read_service_file(config) is None:
        assert time.monotonic() < deadline, "the service did not write its service file in time"
        time.sleep(0.1)


def _request(
    config: Path, method: str, path: str, *, origin: str | None = None
) -> tuple[int, dict[str, object], dict[str, str]]:
    service = read_service_file(config)
    assert service is not None
    credential = (config / CREDENTIAL_FILE_NAME).read_text(encoding="utf-8").strip()
    headers = {"Authorization": f"Bearer {credential}"}
    if origin is not None:
        headers["Origin"] = origin
    request = urllib.request.Request(  # noqa: S310 - a loopback URL
        f"http://127.0.0.1:{service.port}{path}", method=method, headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - a loopback URL
            return response.status, json.loads(response.read()), dict(response.headers)
    except urllib.error.HTTPError as error:
        with error:
            return error.code, json.loads(error.read()), dict(error.headers)


@contextmanager
def _service(directory: Path) -> Iterator[subprocess.Popen[bytes]]:
    with subprocess.Popen(  # noqa: S603 - fixed argument list, no untrusted input
        [sys.executable, "-m", "investment_analysis_engine.main", "service", "run"],
        cwd=REPOSITORY_ROOT,
        env=_environment(directory),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=_WAIT_SECONDS)
            for stream in (process.stdout, process.stderr):
                if stream is not None:
                    stream.close()


@pytest.mark.slow
def test_one_service_runs_refuses_a_second_allows_added_origins_and_stops_through_the_api(tmp_path: Path) -> None:
    config = tmp_path / "config"
    with _service(tmp_path) as process:
        _wait_for_service_file(config)

        status, info, _headers = _request(config, "GET", "/v1/info")
        assert (status, info["api_versions"]) == (200, ["v1"])
        service = read_service_file(config)
        assert service is not None
        # On Windows a virtual environment's interpreter starts the real one as a child, so the process this test
        # started is not the service's own process.
        assert service.pid > 0
        if sys.platform != "win32":
            assert service.pid == process.pid

        second = _ian(tmp_path, "service", "run")
        assert second.returncode == 1
        assert json.loads(second.stdout)["reason_code"] == "service_already_running"

        shown = _ian(tmp_path, "service", "status", "--json")
        assert shown.returncode == 0, shown.stderr
        assert json.loads(shown.stdout)["running"] is True
        assert json.loads(shown.stdout)["service"]["port"] == service.port
        engine = json.loads(shown.stdout)["engine"]
        assert (engine["running_refresh_id"], engine["queued_refresh_ids"], engine["latest_error"]) == (None, [], None)
        text = _ian(tmp_path, "service", "status")
        assert "No refresh runs. It has had no error." in text.stdout
        assert "next scheduled refresh" not in text.stdout

        assert _ian(tmp_path, "watchlist", "create", "Core").returncode == 0
        scheduled = _ian(
            tmp_path, "schedule", "set", "Core", "--days", "mon", "--local-time", "09:30", "--time-zone", "UTC"
        )
        assert scheduled.returncode == 0, scheduled.stderr
        planned = _ian(tmp_path, "service", "status")
        assert "Its next scheduled refresh starts at " in planned.stdout
        assert planned.stdout.rstrip().endswith("09:30 UTC.")

        by_credential, report, headers = _request(config, "GET", "/v1/service")
        assert by_credential == 200
        assert report["started_at"] == engine["started_at"]
        assert len(headers["ian-request-id"]) == 16

        made = _ian(tmp_path, "service", "diagnostics", "--json")
        assert made.returncode == 0, made.stderr
        assert json.loads(made.stdout)["service"]["started_at"] == engine["started_at"]

        refused, document, _headers = _request(config, "GET", "/v1/info", origin="tauri://localhost")
        assert (refused, document["reason_code"]) == (400, "origin_not_allowed")
        added = _ian(tmp_path, "service", "origins", "add", "TAURI://Localhost", "--json")
        assert json.loads(added.stdout) == {"schema_version": 1, "origins": ["tauri://localhost"]}
        allowed, _document, headers = _request(config, "GET", "/v1/info", origin="tauri://localhost")
        assert allowed == 200
        assert headers["access-control-allow-origin"] == "tauri://localhost"

        stopped = _ian(tmp_path, "service", "stop", "--json")
        assert stopped.returncode == 0, stopped.stderr
        assert json.loads(stopped.stdout)["running"] is False
        assert process.wait(timeout=_WAIT_SECONDS) == 0
        assert process.stdout is not None
        assert process.stdout.read() == b""

    assert not (config / SERVICE_FILE_NAME).exists()
    assert (config / CREDENTIAL_FILE_NAME).is_file()


def test_the_api_stop_answers_before_the_service_ends(tmp_path: Path) -> None:
    config = tmp_path / "config"
    with _service(tmp_path) as process:
        _wait_for_service_file(config)
        status, document, _headers = _request(config, "POST", "/v1/service/stop")
        assert (status, document) == (202, {"schema_version": 1, "state": "stopping"})
        assert process.wait(timeout=_WAIT_SECONDS) == 0
    assert not (config / SERVICE_FILE_NAME).exists()


@pytest.mark.slow
def test_start_runs_the_service_in_the_background_and_a_second_start_finds_it(tmp_path: Path) -> None:
    config = tmp_path / "config"
    try:
        started = _ian(tmp_path, "service", "start", "--json")
        assert started.returncode == 0, started.stdout + started.stderr
        first = json.loads(started.stdout)
        assert first["running"] is True
        again = json.loads(_ian(tmp_path, "service", "start", "--json").stdout)
        assert again["service"] == first["service"]
    finally:
        stopped = _ian(tmp_path, "service", "stop", "--json")
        service = read_service_file(config)
        if service is not None:
            with suppress(OSError):
                os.kill(service.pid, signal.SIGTERM)
    assert stopped.returncode == 0, stopped.stderr
    assert json.loads(stopped.stdout)["running"] is False


@pytest.fixture
def service_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point the in-process commands at a settings folder under ``tmp_path`` and a fake start at login."""
    config = tmp_path / "config"
    monkeypatch.setattr(
        "investment_analysis_engine.cli_support.settings",
        ProjectSettings(config_dir=config, data_dir=tmp_path / "data", log_dir=tmp_path / "logs"),
    )
    agents = tmp_path / "LaunchAgents"
    monkeypatch.setattr(
        "investment_analysis_engine.cli_service.login_start_for_this_computer", lambda: MacLoginStart(agents)
    )
    monkeypatch.setattr("investment_analysis_engine.cli_service._lingering", lambda: False)
    return config


@pytest.mark.usefixtures("service_settings")
def test_status_and_stop_with_no_service_running_are_not_failures() -> None:
    status = runner.invoke(app, ["service", "status"])
    assert status.exit_code == 0, status.output
    assert status.stdout == "The engine service is not running. It does not start at login.\n"
    stopped = runner.invoke(app, ["service", "stop", "--json"])
    assert stopped.exit_code == 0, stopped.output
    assert json.loads(stopped.stdout) == {
        "schema_version": 4,
        "running": False,
        "service": None,
        "login_start": False,
        "engine": None,
    }


def test_diagnostics_writes_a_report_file_when_no_service_runs_and_sends_nothing(
    service_settings: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # On Windows the temporary folder lies inside the home folder, which the report writes as "~".
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "other-home")
    log = tmp_path / "logs" / "app.log"
    log.parent.mkdir(parents=True)
    log.write_text("one\nBearer abc.def-123 was used\nmail ada@example.test\n", encoding="utf-8")
    written = runner.invoke(app, ["service", "diagnostics"])
    assert written.exit_code == 0, written.output
    files = sorted((tmp_path / "logs").glob("diagnostics-*.json"))
    assert len(files) == 1
    assert str(files[0]) in written.stdout
    assert "Nothing was sent" in written.stdout
    report = json.loads(files[0].read_text(encoding="utf-8"))
    assert report["service"] is None
    assert report["log_lines"] == ["one", "Bearer [token removed] was used", "mail [email removed]"]
    assert [item["name"] for item in report["workspaces"]] == ["default"]
    assert report["settings_folder"] == str(service_settings)  # outside the home folder, so not shortened


def test_diagnostics_json_writes_the_report_to_standard_output_and_no_file(
    service_settings: Path, tmp_path: Path
) -> None:
    result = runner.invoke(app, ["service", "diagnostics", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout)["schema_version"] == 3  # noqa: PLR2004 - the diagnostic report's version
    assert not list((tmp_path / "logs").glob("diagnostics-*.json"))
    target = tmp_path / "somewhere" / "report.json"
    explicit = runner.invoke(app, ["service", "diagnostics", "--output", str(target)])
    assert explicit.exit_code == 0, explicit.output
    assert json.loads(target.read_text(encoding="utf-8"))["schema_version"] == 3  # noqa: PLR2004 - as above
    assert service_settings.is_dir()


@pytest.mark.usefixtures("service_settings")
def test_enable_sets_the_start_at_login_and_disable_removes_it(tmp_path: Path) -> None:
    enabled = runner.invoke(app, ["service", "enable", "--json"])
    assert enabled.exit_code == 0, enabled.output
    assert json.loads(enabled.stdout)["login_start"] is True
    assert (tmp_path / "LaunchAgents" / f"{LAUNCH_AGENT_LABEL}.plist").is_file()
    assert runner.invoke(app, ["service", "status"]).stdout.endswith("It starts at login.\n")

    disabled = runner.invoke(app, ["service", "disable", "--json"])
    assert disabled.exit_code == 0, disabled.output
    assert json.loads(disabled.stdout)["login_start"] is False


def test_a_service_that_holds_the_lock_refuses_the_second_run_in_process(service_settings: Path) -> None:
    with service_lock(service_settings):
        result = runner.invoke(app, ["service", "run"])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "service_already_running"


@pytest.mark.usefixtures("service_settings")
def test_origins_are_listed_added_and_removed_and_a_bad_origin_names_the_argument() -> None:
    assert runner.invoke(app, ["service", "origins", "list"]).stdout == (
        "No origin may call the engine service from a page.\n"
    )
    runner.invoke(app, ["service", "origins", "add", "http://tauri.localhost", "tauri://localhost"])
    listed = runner.invoke(app, ["service", "origins", "list"])
    assert listed.stdout == (
        "Origins allowed to call the engine service:\n  http://tauri.localhost\n  tauri://localhost\n"
    )
    removed = runner.invoke(app, ["service", "origins", "remove", "http://tauri.localhost", "--json"])
    assert json.loads(removed.stdout)["origins"] == ["tauri://localhost"]

    refused = runner.invoke(app, ["service", "origins", "add", "*", "--json"])
    assert refused.exit_code == 1
    assert json.loads(refused.stdout)["parameters"] == ["ORIGIN"]


@pytest.mark.usefixtures("service_settings")
def test_a_stop_when_idle_fails_with_operation_in_progress_when_the_service_answers_busy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[bool] = []

    def busy(_folder: Path, _service: object, *, when_idle: bool = False) -> StopAnswer:
        asked.append(when_idle)
        return StopAnswer.BUSY

    monkeypatch.setattr("investment_analysis_engine.cli_service.running_service", lambda _folder: object())
    monkeypatch.setattr("investment_analysis_engine.cli_service.ask_service_to_stop", busy)

    stopped = runner.invoke(app, ["service", "stop", "--when-idle", "--json"])

    assert stopped.exit_code == 1
    assert json.loads(stopped.stdout)["reason_code"] == "operation_in_progress"
    assert asked == [True]


@pytest.mark.usefixtures("service_settings")
def test_a_stop_without_the_option_asks_the_service_to_stop_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[bool] = []

    def refused(_folder: Path, _service: object, *, when_idle: bool = False) -> StopAnswer:
        asked.append(when_idle)
        return StopAnswer.FAILED

    monkeypatch.setattr("investment_analysis_engine.cli_service.running_service", lambda _folder: object())
    monkeypatch.setattr("investment_analysis_engine.cli_service.ask_service_to_stop", refused)

    stopped = runner.invoke(app, ["service", "stop", "--json"])

    assert stopped.exit_code == 1
    assert asked == [False]


_REAL_LINGERING = cli_service._lingering


class _FakeLinger:
    """Stands in for :class:`LingerControl`: lingering is off until ``enable`` runs, or refuses when told to."""

    refuse = False
    on = False
    enabled_calls = 0

    user = "sam"

    def enabled(self) -> bool:
        return type(self).on

    def enable(self) -> None:
        if type(self).refuse:
            raise LoginStartUnavailableError("Run this command: sudo loginctl enable-linger sam")
        type(self).enabled_calls += 1
        type(self).on = True


@pytest.fixture
def fake_linger(monkeypatch: pytest.MonkeyPatch, service_settings: Path) -> type[_FakeLinger]:
    """Replace the lingering control with a fake that changes nothing on this computer, on a Linux system."""
    assert service_settings.name == "config"  # this fixture runs after service_settings, so the real check below wins
    _FakeLinger.refuse = False
    _FakeLinger.on = False
    _FakeLinger.enabled_calls = 0
    monkeypatch.setattr("investment_analysis_engine.cli_service.LingerControl", _FakeLinger)
    monkeypatch.setattr("investment_analysis_engine.cli_service.sys.platform", "linux")
    monkeypatch.setattr("investment_analysis_engine.cli_service._lingering", _REAL_LINGERING)
    return _FakeLinger


@pytest.mark.usefixtures("service_settings")
def test_enable_with_start_without_login_turns_lingering_on_and_status_says_so(fake_linger: type[_FakeLinger]) -> None:
    result = runner.invoke(app, ["service", "enable", "--start-without-login"])

    assert result.exit_code == 0, result.output
    assert fake_linger.enabled_calls == 1
    assert result.stdout.endswith("It starts at login. It also starts when no one is logged in.\n")


@pytest.mark.usefixtures("service_settings")
def test_enable_without_the_option_leaves_lingering_alone(fake_linger: type[_FakeLinger]) -> None:
    result = runner.invoke(app, ["service", "enable"])

    assert result.exit_code == 0, result.output
    assert fake_linger.enabled_calls == 0
    assert result.stdout.endswith("It starts at login.\n")


@pytest.mark.usefixtures("service_settings")
def test_enable_names_the_command_to_run_when_lingering_needs_administrator_rights(
    fake_linger: type[_FakeLinger],
) -> None:
    fake_linger.refuse = True

    result = runner.invoke(app, ["service", "enable", "--start-without-login", "--json"])

    assert result.exit_code != 0
    assert "sudo loginctl enable-linger sam" in result.output


@pytest.mark.usefixtures("service_settings")
def test_start_without_login_is_refused_where_it_does_not_apply_and_changes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr("investment_analysis_engine.cli_service.sys.platform", "win32")

    result = runner.invoke(app, ["service", "enable", "--start-without-login", "--json"])

    assert result.exit_code != 0
    assert "works only on Linux" in result.output
    assert not (tmp_path / "LaunchAgents").exists()
