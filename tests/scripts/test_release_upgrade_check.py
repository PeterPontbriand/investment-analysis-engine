"""Tests for the parts of the release upgrade check that need no install: checksums, folders and the comparison."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts.release_assets import ReleaseError
from scripts.release_upgrade_check import (
    CHECKSUMS_NAME,
    DatabaseSnapshot,
    compare_snapshots,
    item_ids,
    main,
    new_install_folder,
    replace_database,
    verify_checksums,
)


def write_release(directory: Path, files: dict[str, bytes]) -> None:
    lines = []
    for name, content in files.items():
        (directory / name).write_bytes(content)
        lines.append(f"{hashlib.sha256(content).hexdigest()}  {name}\n")
    (directory / CHECKSUMS_NAME).write_text("".join(lines), encoding="utf-8", newline="\n")


def snapshot(runs: set[str], watchlists: set[str], opened: set[str]) -> DatabaseSnapshot:
    return DatabaseSnapshot(frozenset(runs), frozenset(watchlists), frozenset(opened))


def test_verify_checksums_accepts_matching_files(tmp_path: Path) -> None:
    write_release(tmp_path, {"a.whl": b"wheel", "requirements.txt": b"pins"})
    verify_checksums(tmp_path)


def test_verify_checksums_refuses_a_changed_file(tmp_path: Path) -> None:
    write_release(tmp_path, {"a.whl": b"wheel"})
    (tmp_path / "a.whl").write_bytes(b"other")
    with pytest.raises(ReleaseError, match="does not match"):
        verify_checksums(tmp_path)


def test_verify_checksums_refuses_a_missing_file(tmp_path: Path) -> None:
    write_release(tmp_path, {"a.whl": b"wheel"})
    (tmp_path / "a.whl").unlink()
    with pytest.raises(ReleaseError, match="does not exist"):
        verify_checksums(tmp_path)


@pytest.mark.parametrize("text", ["", "not a checksum line\n", f"{'0' * 64}  ../outside\n"])
def test_verify_checksums_refuses_an_empty_or_malformed_list(tmp_path: Path, text: str) -> None:
    (tmp_path / CHECKSUMS_NAME).write_text(text, encoding="utf-8")
    with pytest.raises(ReleaseError):
        verify_checksums(tmp_path)


def test_verify_checksums_refuses_a_missing_list(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="cannot read"):
        verify_checksums(tmp_path)


def test_compare_snapshots_accepts_more_after_the_upgrade() -> None:
    before = snapshot({"r1", "r2"}, {"w1"}, {"r1"})
    after = snapshot({"r1", "r2", "r3"}, {"w1", "w2"}, {"r1", "r2"})
    assert compare_snapshots(before, after) == []


def test_compare_snapshots_names_lost_runs_lost_watchlists_and_newly_refused_runs() -> None:
    before = snapshot({"r1", "r2"}, {"w1"}, {"r1", "r2"})
    after = snapshot({"r1"}, set(), set())
    assert compare_snapshots(before, after) == [
        "saved runs missing after the upgrade: r2",
        "watchlists missing after the upgrade: w1",
        "saved runs that the previous release opened and this release refuses: r1, r2",
    ]


def test_a_run_the_previous_release_refused_may_stay_refused() -> None:
    before = snapshot({"r1", "r2"}, set(), {"r1"})
    after = snapshot({"r1", "r2"}, set(), {"r1"})
    assert compare_snapshots(before, after) == []


def test_new_install_folder_returns_the_one_added_folder() -> None:
    assert new_install_folder({"0.2.0a17-1"}, {"0.2.0a17-1", "1.0.0rc1-1"}) == "1.0.0rc1-1"
    assert new_install_folder({"0.2.0a17-1"}, {"1.0.0rc1-1"}) == "1.0.0rc1-1"


@pytest.mark.parametrize("after", [{"a-1"}, {"b-1", "c-1"}])
def test_new_install_folder_refuses_none_or_several(after: set[str]) -> None:
    with pytest.raises(ReleaseError, match="expected one new install folder"):
        new_install_folder({"a-1"}, after)


def test_item_ids_reads_one_page() -> None:
    document = {"has_more": False, "items": [{"id": "x"}, {"id": "y"}, {"other": "z"}]}
    assert item_ids(document, "id", "list") == frozenset({"x", "y"})


def test_item_ids_refuses_more_pages_and_a_missing_list() -> None:
    with pytest.raises(ReleaseError, match="more than one page"):
        item_ids({"has_more": True, "items": []}, "id", "list")
    with pytest.raises(ReleaseError, match="no item list"):
        item_ids({"has_more": False}, "id", "list")


def test_replace_database_removes_the_journal_files_and_copies_the_source(tmp_path: Path) -> None:
    database = tmp_path / "data" / "engine.sqlite3"
    database.parent.mkdir()
    database.write_bytes(b"empty")
    (database.parent / "engine.sqlite3-wal").write_bytes(b"journal")
    source = tmp_path / "sample.sqlite3"
    source.write_bytes(b"sample")
    replace_database(database, source)
    assert database.read_bytes() == b"sample"
    assert not (database.parent / "engine.sqlite3-wal").exists()


def test_main_prints_one_line_and_exits_one_on_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--dir", str(tmp_path), "--previous-dir", str(tmp_path / "missing")]) == 1
    assert capsys.readouterr().err.startswith("release_upgrade_check: cannot read")
