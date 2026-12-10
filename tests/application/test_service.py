"""The engine service's files: one lock holder, a kept credential, the service file and the allowed origins."""

import json
import stat
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from investment_analysis_engine.application.service import (
    CREDENTIAL_FILE_NAME,
    ORIGINS_FILE_NAME,
    SERVICE_FILE_NAME,
    ServiceAlreadyRunningError,
    add_allowed_origins,
    administrator_credential,
    allowed_origins_of,
    lock_is_held,
    read_credential,
    read_service_file,
    remove_allowed_origins,
    remove_service_file,
    running_service,
    service_lock,
    write_service_file,
)
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.workspace_documents.service import ServiceFileDocument


def _document(pid: int = 4242) -> ServiceFileDocument:
    return ServiceFileDocument(
        port=51234,
        pid=pid,
        engine_version="0.2.0a9",
        api_versions=("v1",),
        started_at=datetime(2026, 12, 10, 14, 3, 11, tzinfo=UTC),
    )


def test_a_second_holder_of_the_lock_is_refused_and_the_lock_is_free_again_afterwards(tmp_path: Path) -> None:
    folder = tmp_path / "config"
    assert not lock_is_held(folder)
    with service_lock(folder):
        assert lock_is_held(folder)
        with pytest.raises(ServiceAlreadyRunningError) as caught, service_lock(folder):
            pass
        assert caught.value.reason_code is FailureReasonCode.SERVICE_ALREADY_RUNNING
    assert not lock_is_held(folder)


def test_the_credential_is_created_once_and_kept(tmp_path: Path) -> None:
    assert read_credential(tmp_path) is None
    first = administrator_credential(tmp_path)
    assert len(first) >= 40
    assert administrator_credential(tmp_path) == first
    assert read_credential(tmp_path) == first
    if sys.platform != "win32":
        assert stat.S_IMODE((tmp_path / CREDENTIAL_FILE_NAME).stat().st_mode) == 0o600


def test_the_service_file_is_written_read_and_removed_only_by_its_own_process(tmp_path: Path) -> None:
    write_service_file(tmp_path, _document())
    stored = json.loads((tmp_path / SERVICE_FILE_NAME).read_text(encoding="utf-8"))
    assert list(stored) == ["schema_version", "port", "pid", "engine_version", "api_versions", "started_at"]
    assert stored["schema_version"] == 1
    assert read_service_file(tmp_path) == _document()

    remove_service_file(tmp_path, pid=1)
    assert read_service_file(tmp_path) == _document()
    remove_service_file(tmp_path, pid=4242)
    assert read_service_file(tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_an_unreadable_service_file_counts_as_absent(tmp_path: Path) -> None:
    (tmp_path / SERVICE_FILE_NAME).write_text("{not json", encoding="utf-8")
    assert read_service_file(tmp_path) is None


def test_no_service_runs_without_the_lock_even_when_a_service_file_is_left_over(tmp_path: Path) -> None:
    write_service_file(tmp_path, _document())
    administrator_credential(tmp_path)
    assert running_service(tmp_path) is None


def test_a_service_that_holds_the_lock_but_does_not_answer_is_not_running(tmp_path: Path) -> None:
    write_service_file(tmp_path, _document())
    administrator_credential(tmp_path)
    with service_lock(tmp_path):
        assert running_service(tmp_path) is None


def test_origins_are_added_once_in_order_and_removed(tmp_path: Path) -> None:
    assert allowed_origins_of(tmp_path) == ()
    add_allowed_origins(tmp_path, ("tauri://localhost", "http://tauri.localhost"))
    document = add_allowed_origins(tmp_path, ("tauri://localhost", "http://localhost:5173"))
    assert document.origins == ("tauri://localhost", "http://tauri.localhost", "http://localhost:5173")
    assert allowed_origins_of(tmp_path) == document.origins

    remaining = remove_allowed_origins(tmp_path, ("http://tauri.localhost", "http://not-there"))
    assert remaining.origins == ("tauri://localhost", "http://localhost:5173")
    assert json.loads((tmp_path / ORIGINS_FILE_NAME).read_text(encoding="utf-8")) == {
        "schema_version": 1,
        "origins": ["tauri://localhost", "http://localhost:5173"],
    }


def test_an_unreadable_origins_file_allows_no_origin(tmp_path: Path) -> None:
    (tmp_path / ORIGINS_FILE_NAME).write_text('{"schema_version": 1, "origins": "tauri://localhost"}', encoding="utf-8")
    assert allowed_origins_of(tmp_path) == ()
