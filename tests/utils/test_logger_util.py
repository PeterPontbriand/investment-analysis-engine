"""Unit tests for validating the custom thread-safe size-aware rotating logging handler."""

import logging
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from investment_analysis_engine.utils.logger_util import (
    ThreadSafeSizeAwareTimedRotatingFileHandler,
    wait_for_log_compression_shutdown,
)
from scripts.repository_root import REPOSITORY_ROOT


@pytest.fixture
def temp_log_dir(tmp_path: Path) -> Path:
    """Fixture providing an isolated temporary directory for logging tests."""
    return tmp_path


def test_size_based_rollover_with_zip_compression(temp_log_dir: Path) -> None:
    """Verify log files properly roll over and compress to .zip files when reaching max size."""
    log_file = temp_log_dir / "test_size_rollover.log"

    # Setup handler with a tiny max_bytes bound (100 bytes) to force instant rotation
    handler = ThreadSafeSizeAwareTimedRotatingFileHandler(
        filename=str(log_file),
        max_bytes=100,
        backup_count=2,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter("%(message)s"))

    logger = logging.getLogger("test_size_rollover")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)

    # Write some logs exceeding 100 bytes
    logger.info("Line 1: A very long string designed to fill the log handler buffer up immediately.")
    logger.info("Line 2: Triggering the rollover limit on this second write.")

    # Force close the stream to trigger flush
    handler.close()
    logger.removeHandler(handler)

    # Ensure background compression thread executes completely
    wait_for_log_compression_shutdown()

    # Assertions
    # 1. The active log file should exist (or be clean)
    assert log_file.exists()

    # 2. There should be exactly ONE active .log file and ONE compressed .zip file in the directory
    all_files = list(temp_log_dir.glob("*"))
    log_files = [f for f in all_files if f.suffix == ".log"]
    zip_files = [f for f in all_files if f.suffix == ".zip"]

    assert len(log_files) == 1
    assert len(zip_files) >= 1

    # 3. Read the ZIP archive to verify contents were rotated and zipped safely
    rotated_zip = zip_files[0]
    with zipfile.ZipFile(rotated_zip, "r") as zip_ref:
        namelist = zip_ref.namelist()
        assert len(namelist) == 1
        # Extract and verify the file content inside the ZIP is indeed our first write
        content = zip_ref.read(namelist[0]).decode("utf-8")
        assert "Line 1" in content


def _handler(log_file: Path, max_bytes: int = 10_000, backup_count: int = 5) -> logging.Handler:
    handler = ThreadSafeSizeAwareTimedRotatingFileHandler(
        filename=str(log_file), max_bytes=max_bytes, backup_count=backup_count, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    return handler


def _record(message: str, created: float) -> logging.LogRecord:
    record = logging.LogRecord("test", logging.INFO, "test.py", 1, message, None, None)
    record.created = created
    return record


def _noon(day: int) -> float:
    return datetime(2026, 3, day, 12).astimezone().timestamp()


def _rotated_text(folder: Path) -> str:
    text = ""
    for path in sorted(folder.glob("app.log.*")):
        with zipfile.ZipFile(path) as archive:
            text += archive.read(archive.namelist()[0]).decode("utf-8")
    return text


def test_a_new_day_starts_a_new_file_named_after_the_old_one(tmp_path: Path) -> None:
    log_file = tmp_path / "app.log"
    handler = _handler(log_file)
    handler.handle(_record("first", _noon(1)))
    handler.handle(_record("same day", _noon(1) + 3 * 3600))
    assert not list(tmp_path.glob("app.log.*"))

    # A second handler stands for another process that starts later: it reads the day from the file itself.
    handler.close()
    later = _handler(log_file)
    later.handle(_record("next day", _noon(2)))
    later.close()
    wait_for_log_compression_shutdown()

    assert [path.name for path in tmp_path.glob("app.log.*")] == ["app.log.2026-03-01.zip"]
    assert "same day" in _rotated_text(tmp_path)
    assert "next day" in log_file.read_text(encoding="utf-8")


def test_the_file_is_not_held_open_between_records(tmp_path: Path) -> None:
    handler = ThreadSafeSizeAwareTimedRotatingFileHandler(
        filename=str(tmp_path / "app.log"), max_bytes=10_000, backup_count=1, encoding="utf-8"
    )
    handler.handle(_record("one", _noon(1)))
    assert handler.stream is None
    handler.close()


def test_a_rename_that_fails_keeps_the_records_and_is_tried_again(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    log_file = tmp_path / "app.log"
    handler = _handler(log_file)
    handler.handle(_record("first", _noon(1)))
    with patch("os.rename", side_effect=PermissionError("held by another program")):
        handler.handle(_record("second", _noon(2)))
        handler.handle(_record("third", _noon(2)))

    kept = log_file.read_text(encoding="utf-8")
    assert all(message in kept for message in ("first", "second", "third"))
    assert kept.count("Failed to rotate log file") == 1
    assert capsys.readouterr().err == ""

    handler.handle(_record("fourth", _noon(2)))
    handler.close()
    wait_for_log_compression_shutdown()
    assert "third" in _rotated_text(tmp_path)


_WRITER = """
import logging, sys
from investment_analysis_engine.utils.logger_util import (
    ThreadSafeSizeAwareTimedRotatingFileHandler, wait_for_log_compression_shutdown,
)
handler = ThreadSafeSizeAwareTimedRotatingFileHandler(sys.argv[1], max_bytes=2000, backup_count=1000, encoding="utf-8")
for number in range(150):
    handler.handle(logging.LogRecord("w", logging.INFO, "w.py", 1, f"writer {sys.argv[2]} line {number};", None, None))
handler.close()
wait_for_log_compression_shutdown()
"""


def test_several_processes_rotate_one_file_without_errors_or_lost_records(tmp_path: Path) -> None:
    log_file = tmp_path / "app.log"
    writers = [
        subprocess.Popen(  # noqa: S603
            [sys.executable, "-c", _WRITER, str(log_file), str(writer)],
            cwd=REPOSITORY_ROOT,
            stderr=subprocess.PIPE,
            text=True,
        )
        for writer in range(4)
    ]
    for writer in writers:
        _, errors = writer.communicate(timeout=120)
        assert writer.returncode == 0, errors
        assert "rotate" not in errors, errors
        assert "Error" not in errors, errors

    text = _rotated_text(tmp_path) + log_file.read_text(encoding="utf-8")
    assert "Failed to rotate" not in text
    assert all(f"writer {writer} line {number};" in text for writer in range(4) for number in range(150))
