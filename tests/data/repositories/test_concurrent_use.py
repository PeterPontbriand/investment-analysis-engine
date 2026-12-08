"""Several threads of one process use the same database at once: checks, inspections and writes.

A refresh runs its entries on worker threads and the local server answers requests on a thread pool, so each of these
happens in ordinary use.
"""

import os
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import readiness
from investment_analysis_engine.data.repositories.database_errors import DatabaseError, DatabaseReason
from investment_analysis_engine.data.repositories.readiness import (
    DatabaseState,
    ReadinessOutcome,
    ensure_database_ready,
    inspect_database,
)
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from tests._older_database import older_database_settings

THREADS = 8
"""How many threads each concurrent test starts."""


def _file(settings: ProjectSettings) -> Path:
    return Path(settings.database_url.removeprefix("sqlite:///"))


def _all_at_once(work: Callable[[], object], count: int = THREADS) -> list[object]:
    """Run ``work`` on ``count`` threads released together; return each result or the exception it raised."""
    barrier = threading.Barrier(count)
    results: list[object] = []
    guard = threading.Lock()

    def run() -> None:
        barrier.wait(10)
        try:
            outcome: object = work()
        except Exception as exc:  # noqa: BLE001 - the test compares every outcome, errors included
            outcome = exc
        with guard:
            results.append(outcome)

    threads = [threading.Thread(target=run) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    assert len(results) == count
    return results


def _ready(settings: ProjectSettings) -> object:
    database = SQLiteDatabase(settings)
    try:
        return ensure_database_ready(database)
    except DatabaseError as exc:
        return exc.reason
    finally:
        database.close()


def _state(settings: ProjectSettings) -> object:
    database = SQLiteDatabase(settings)
    try:
        return inspect_database(database).state
    finally:
        database.close()


def test_concurrent_checks_of_a_database_that_needs_its_upgrade_all_say_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(readiness, "_ANCESTOR_REFERENCES", {}, raising=False)
    settings = older_database_settings(tmp_path)

    states = _all_at_once(lambda: _state(settings))
    reasons = _all_at_once(lambda: _ready(settings))
    mixed = _all_at_once(lambda: (_state(settings), _ready(settings)))

    assert states == [DatabaseState.UPGRADE_REQUIRED] * THREADS
    assert reasons == [DatabaseReason.UPGRADE_REQUIRED] * THREADS
    assert mixed == [(DatabaseState.UPGRADE_REQUIRED, DatabaseReason.UPGRADE_REQUIRED)] * THREADS


def test_concurrent_checks_of_a_ready_database_all_pass(isolated_cli_settings: ProjectSettings) -> None:
    assert _all_at_once(lambda: _ready(isolated_cli_settings), 16) == [ReadinessOutcome.READY] * 16


def test_concurrent_checks_of_a_missing_database_initialize_it_once(tmp_path: Path) -> None:
    settings = ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'new.sqlite3').as_posix()}")

    outcomes = _all_at_once(lambda: _ready(settings))

    assert sorted(map(str, outcomes)) == ["initialized"] + ["ready"] * (THREADS - 1)


def test_a_write_that_reads_first_waits_for_another_writer_instead_of_failing(tmp_path: Path) -> None:
    settings = ProjectSettings(database_url=f"sqlite:///{(tmp_path / 'w.sqlite3').as_posix()}")
    database = SQLiteDatabase(settings)
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
    first_read = threading.Event()
    order: list[str] = []

    def second_writer() -> None:
        assert first_read.wait(10)
        with database.transaction() as connection:
            connection.exec_driver_sql("INSERT INTO sample VALUES (2)")
        order.append("second committed")

    peer = threading.Thread(target=second_writer)
    peer.start()
    try:
        with database.transaction() as connection:
            count = connection.exec_driver_sql("SELECT count(*) FROM sample").scalar_one()
            first_read.set()
            time.sleep(0.2)
            connection.exec_driver_sql(f"INSERT INTO sample VALUES ({count + 1})")
            order.append("first writing")
    finally:
        peer.join(10)
    with database.read() as connection:
        rows = connection.exec_driver_sql("SELECT id FROM sample ORDER BY id").scalars().all()
    database.close()

    assert order == ["first writing", "second committed"]
    assert rows == [1, 2]


def test_a_read_scope_does_not_block_a_writer(tmp_path: Path) -> None:
    settings = ProjectSettings(
        database_url=f"sqlite:///{(tmp_path / 'r.sqlite3').as_posix()}", database_busy_timeout_ms=100
    )
    database = SQLiteDatabase(settings)
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
    with database.read() as reader:
        assert reader.exec_driver_sql("SELECT count(*) FROM sample").scalar_one() == 0
        with database.transaction() as writer:
            writer.exec_driver_sql("INSERT INTO sample VALUES (1)")
        assert reader.exec_driver_sql("SELECT count(*) FROM sample").scalar_one() == 0
    with database.read() as connection:
        assert connection.exec_driver_sql("SELECT count(*) FROM sample").scalar_one() == 1
    database.close()


@contextmanager
def _no_full_check(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Fail the test if the readiness lock is taken, which only the full check does."""

    def forbidden(path: Path | None, timeout_ms: int) -> None:
        del path, timeout_ms
        raise AssertionError("The full readiness check ran.")

    with monkeypatch.context() as patched:
        patched.setattr(readiness, "readiness_lock", forbidden)
        yield


def test_a_verified_file_is_checked_again_without_the_readiness_lock(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _ready(isolated_cli_settings) is ReadinessOutcome.READY

    with _no_full_check(monkeypatch):
        assert _ready(isolated_cli_settings) is ReadinessOutcome.READY


def test_a_schema_change_runs_the_full_check_again(isolated_cli_settings: ProjectSettings) -> None:
    assert _ready(isolated_cli_settings) is ReadinessOutcome.READY
    database = SQLiteDatabase(isolated_cli_settings)
    with database.transaction() as connection:
        connection.exec_driver_sql("CREATE TABLE unexpected (id INTEGER)")
    database.close()

    assert _ready(isolated_cli_settings) is DatabaseReason.INCOMPATIBLE_SCHEMA


def test_a_replaced_file_runs_the_full_check_again(isolated_cli_settings: ProjectSettings, tmp_path: Path) -> None:
    assert _ready(isolated_cli_settings) is ReadinessOutcome.READY
    older = _file(older_database_settings(tmp_path / "older"))
    target = _file(isolated_cli_settings)
    staged = target.with_name("staged.sqlite3")
    shutil.copyfile(older, staged)
    os.replace(staged, target)

    assert _ready(isolated_cli_settings) is DatabaseReason.UPGRADE_REQUIRED


def test_a_removed_file_is_initialized_again(isolated_cli_settings: ProjectSettings) -> None:
    assert _ready(isolated_cli_settings) is ReadinessOutcome.READY
    target = _file(isolated_cli_settings)
    for suffix in ("", "-wal", "-shm"):
        Path(f"{target}{suffix}").unlink(missing_ok=True)

    assert _ready(isolated_cli_settings) is ReadinessOutcome.INITIALIZED
