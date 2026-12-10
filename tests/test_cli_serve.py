"""``ian serve``: each launch failure is an envelope on standard output with exit 1, and one process serves."""

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.cli_serve import allowed_origins
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.refresh_records import NewRefreshRecord
from investment_analysis_engine.workspace.repositories.refresh_records import SQLiteRefreshRecordRepository
from scripts.repository_root import REPOSITORY_ROOT
from tests._migrated_database import migrated_database_url
from tests._older_database import older_database_settings

runner = CliRunner()


def _database_url(directory: Path) -> str:
    return f"sqlite:///{(directory / 'serve.sqlite3').as_posix()}"


def _failure(arguments: list[str]) -> dict[str, object]:
    result = runner.invoke(app, ["serve", *arguments])
    assert result.exit_code == 1, result.output
    assert result.stderr == ""
    document: dict[str, object] = json.loads(result.stdout)
    assert document["result"] is None
    return document


@pytest.mark.parametrize("port", ["-1", "65536", "99999"])
def test_a_port_outside_the_range_is_an_invalid_parameter(port: str, tmp_path: Path) -> None:
    document = _failure(["--port", port, "--database-url", _database_url(tmp_path)])
    assert (document["reason_code"], document["status"], document["parameters"]) == (
        "invalid_parameter",
        "error",
        ["--port"],
    )


@pytest.mark.parametrize(
    "origin",
    ["*", "null", "tauri://localhost/", "tauri://localhost/path", "localhost", "http://", "http://host:99999", ""],
)
def test_a_malformed_allowed_origin_is_an_invalid_parameter_naming_the_option(origin: str, tmp_path: Path) -> None:
    document = _failure(["--allow-origin", origin, "--database-url", _database_url(tmp_path)])
    assert (document["reason_code"], document["parameters"]) == ("invalid_parameter", ["--allow-origin"])


def test_a_good_origin_followed_by_a_bad_one_still_fails(tmp_path: Path) -> None:
    document = _failure(
        ["--allow-origin", "tauri://localhost", "--allow-origin", "*", "--database-url", _database_url(tmp_path)]
    )
    assert document["parameters"] == ["--allow-origin"]


def testallowed_origins_are_normalized_and_deduplicated() -> None:
    assert allowed_origins(["TAURI://Localhost", "tauri://localhost", "http://tauri.localhost", "http://h:81"]) == (
        "tauri://localhost",
        "http://tauri.localhost",
        "http://h:81",
    )
    with pytest.raises(InvalidParameterError) as caught:
        allowed_origins(["null"])
    assert caught.value.parameters == ("--allow-origin",)


def test_a_private_memory_database_url_is_an_invalid_parameter() -> None:
    document = _failure(["--database-url", "sqlite:///:memory:"])
    assert (document["reason_code"], document["parameters"]) == ("invalid_parameter", ["--database-url"])


def test_a_port_that_is_in_use_is_port_unavailable(tmp_path: Path) -> None:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as held:
        held.bind(("127.0.0.1", 0))
        held.listen()
        port = held.getsockname()[1]
        document = _failure(["--port", str(port), "--database-url", _database_url(tmp_path)])
    assert (document["reason_code"], document["status"], document["parameters"]) == (
        "port_unavailable",
        "error",
        None,
    )
    assert str(port) in str(document["reason"])


@contextmanager
def _serving(directory: Path) -> Iterator[subprocess.Popen[bytes]]:
    environment = dict(
        os.environ,
        IAN_CONFIG_DIR=str(directory / "config"),
        IAN_DATA_DIR=str(directory / "data"),
        IAN_LOG_DIR=str(directory / "logs"),
    )
    with subprocess.Popen(  # noqa: S603 - fixed argument list, no untrusted input
        [sys.executable, "-m", "investment_analysis_engine.main", "serve"],
        cwd=REPOSITORY_ROOT,
        env=environment,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.kill()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream is not None:
                    stream.close()


def test_one_process_prints_its_ready_line_serves_an_authenticated_request_and_exits_when_stdin_closes(
    tmp_path: Path,
) -> None:
    with _serving(tmp_path) as process:
        assert process.stdout is not None
        assert process.stdin is not None
        ready = json.loads(process.stdout.readline())
        assert list(ready) == ["port", "token"]
        assert 0 < ready["port"] < 65536
        base = f"http://127.0.0.1:{ready['port']}"

        request = urllib.request.Request(f"{base}/v1/info", headers={"Authorization": f"Bearer {ready['token']}"})
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - a loopback URL
            assert response.status == 200
            assert json.loads(response.read())["api_versions"] == ["v1"]
            assert response.headers.get("server") is None

        process.stdin.close()
        assert process.wait(timeout=30) == 0


def test_a_server_starts_over_a_database_that_needs_its_upgrade_and_says_so(tmp_path: Path) -> None:
    older_database_settings(tmp_path / "data", "investment-analysis-engine.sqlite3")
    with _serving(tmp_path) as process:
        assert process.stdout is not None
        assert process.stdin is not None
        ready = json.loads(process.stdout.readline())
        headers = {"Authorization": f"Bearer {ready['token']}"}
        request = urllib.request.Request(f"http://127.0.0.1:{ready['port']}/v1/database", headers=headers)
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - a loopback URL
            document = json.loads(response.read())
        process.stdin.close()
        process.wait(timeout=20)

    assert (document["state"], document["upgrade_needed"]) == ("upgrade_required", True)


def test_a_server_ends_the_refreshes_an_earlier_process_left_unfinished_as_interrupted(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    database_file = data / "investment-analysis-engine.sqlite3"
    shutil.copyfile(migrated_database_url(tmp_path / "template").removeprefix("sqlite:///"), database_file)
    refresh_id = UUID("eeeeeeee-0000-4000-8000-000000000001")
    database = SQLiteDatabase(ProjectSettings(database_url=f"sqlite:///{database_file.as_posix()}"))
    try:
        SQLiteRefreshRecordRepository(database).start(
            NewRefreshRecord(refresh_id, None, None, "api", 2), datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
        )
    finally:
        database.close()

    with _serving(tmp_path) as process:
        assert process.stdout is not None
        assert process.stdin is not None
        ready = json.loads(process.stdout.readline())
        headers = {"Authorization": f"Bearer {ready['token']}"}
        request = urllib.request.Request(f"http://127.0.0.1:{ready['port']}/v1/refreshes/{refresh_id}", headers=headers)
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - a loopback URL
            document = json.loads(response.read())
        process.stdin.close()
        process.wait(timeout=20)

    refresh = document["refresh"]
    assert (refresh["end_state"], refresh["unexpected_problem_count"], refresh["not_started_count"]) == (
        "interrupted",
        None,
        None,
    )
    assert refresh["started_at"] is not None
    assert refresh["ended_at"] is not None


def _get(port: int, token: str, path: str) -> tuple[int, dict[str, object]]:
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:  # noqa: S310 - a loopback URL
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        with error:
            return error.code, json.loads(error.read())


@pytest.mark.parametrize(
    ("content", "reason_code", "database_answers"),
    [
        ("incompatible", "database_incompatible_schema", True),
        ("not a database", "database_invalid_file", False),
    ],
)
def test_a_server_starts_over_a_database_that_is_not_ready_and_answers_with_its_code(
    tmp_path: Path, content: str, reason_code: str, *, database_answers: bool
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    database_file = data / "investment-analysis-engine.sqlite3"
    if content == "incompatible":
        with closing(sqlite3.connect(database_file)) as connection:
            connection.execute("CREATE TABLE private_records(value TEXT)")
            connection.commit()
    else:
        database_file.write_bytes(b"this is not a SQLite database file" * 8)

    with _serving(tmp_path) as process:
        assert process.stdout is not None
        assert process.stdin is not None
        ready = json.loads(process.stdout.readline())
        info = _get(ready["port"], ready["token"], "/v1/info")
        database = _get(ready["port"], ready["token"], "/v1/database")
        watchlists = _get(ready["port"], ready["token"], "/v1/watchlists")
        process.stdin.close()
        assert process.wait(timeout=30) == 0

    assert info[0] == 200
    assert info[1]["workspace"] == "user"
    if database_answers:
        assert (database[0], database[1]["state"]) == (200, "incompatible")
    else:
        assert (database[0], database[1]["reason_code"]) == (503, reason_code)
    assert (watchlists[0], watchlists[1]["reason_code"]) == (503, reason_code)
