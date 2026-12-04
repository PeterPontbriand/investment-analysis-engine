"""The commands that back up, restore and erase the database, and the backup an upgrade makes first."""

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from tests._older_database import older_database_settings

runner = CliRunner()


def _url(folder: Path) -> list[str]:
    return ["--database-url", f"sqlite:///{(folder / 'older.sqlite3').as_posix()}"]


def _invoke(*arguments: str, folder: Path) -> tuple[int, str, dict[str, Any] | None]:
    result = runner.invoke(app, ["db", *arguments, *_url(folder)])
    try:
        document: dict[str, Any] | None = json.loads(result.stdout)
    except ValueError:
        document = None
    return result.exit_code, result.stdout, document


def test_backup_lists_restore_and_delete_round_trip_through_json(tmp_path: Path) -> None:
    older_database_settings(tmp_path)

    code, _text, made = _invoke("backup", "--json", folder=tmp_path)
    assert code == 0
    assert made is not None
    backup_id = str(made["id"])
    _code, _text, listed = _invoke("backups", "--json", folder=tmp_path)
    assert listed is not None
    assert [item["id"] for item in listed["backups"]] == [backup_id]
    code, _text, restored = _invoke("restore", backup_id, "--yes", "--json", folder=tmp_path)
    assert code == 0
    assert restored is not None
    assert (restored["state"], restored["upgrade_needed"], restored["backups"]) == ("upgrade_required", True, 2)
    code, _text, remaining = _invoke("backup-delete", backup_id, "--yes", "--json", folder=tmp_path)
    assert code == 0
    assert remaining is not None
    assert len(remaining["backups"]) == 1


def test_text_output_names_the_backup_and_says_when_there_are_none(tmp_path: Path) -> None:
    older_database_settings(tmp_path)

    _code, none, _document = _invoke("backups", folder=tmp_path)
    _code, made, _document = _invoke("backup", folder=tmp_path)

    assert none.strip() == "There are no backups."
    assert made.startswith("Backup made: bk-")


def test_restore_delete_and_erase_need_yes_when_input_is_not_interactive(tmp_path: Path) -> None:
    older_database_settings(tmp_path)
    _code, _text, made = _invoke("backup", "--json", folder=tmp_path)
    assert made is not None

    for arguments in (("restore", str(made["id"])), ("backup-delete", str(made["id"])), ("erase",)):
        code, _text, document = _invoke(*arguments, "--json", folder=tmp_path)
        assert code == 1
        assert document is not None
        assert document["reason_code"] == "invalid_parameter"
    assert (tmp_path / "older.sqlite3").exists()


def test_an_unknown_backup_is_not_found(tmp_path: Path) -> None:
    older_database_settings(tmp_path)

    code, _text, document = _invoke("restore", "bk-20200101T000000Z", "--yes", "--json", folder=tmp_path)

    assert code == 1
    assert document is not None
    assert document["reason_code"] == "backup_not_found"


def test_erase_deletes_the_database_and_keeps_the_backups(tmp_path: Path) -> None:
    older_database_settings(tmp_path)
    _invoke("backup", folder=tmp_path)

    code, _text, status = _invoke("erase", "--yes", "--json", folder=tmp_path)
    _code, text, _document = _invoke("erase", "--yes", folder=tmp_path)

    assert code == 0
    assert status is not None
    assert (status["state"], status["backups"]) == ("missing", 1)
    assert not (tmp_path / "older.sqlite3").exists()
    assert (tmp_path / "backups").exists()
    assert "1 backup(s) were kept" in text


def test_erase_with_delete_backups_also_deletes_the_backups(tmp_path: Path) -> None:
    older_database_settings(tmp_path)
    _invoke("backup", folder=tmp_path)

    code, _text, status = _invoke("erase", "--delete-backups", "--yes", "--json", folder=tmp_path)

    assert code == 0
    assert status is not None
    assert (status["state"], status["backups"]) == ("missing", 0)
    assert not (tmp_path / "backups").exists()


def test_deleting_the_backups_needs_its_own_confirmation_when_input_is_interactive(tmp_path: Path) -> None:
    older_database_settings(tmp_path)
    _invoke("backup", folder=tmp_path)

    with patch("investment_analysis_engine.cli_sample_workspace._stdin_is_interactive", return_value=True):
        result = runner.invoke(app, ["db", "erase", "--delete-backups", *_url(tmp_path)], input="y\nn\n")

    assert result.exit_code == 1
    assert "Also permanently delete your 1 backup(s)?" in result.stdout
    assert "Nothing was changed." in result.stdout
    assert (tmp_path / "backups").exists()
    assert (tmp_path / "older.sqlite3").exists()


def test_the_upgrade_makes_a_backup_first_unless_told_not_to(tmp_path: Path) -> None:
    older_database_settings(tmp_path)

    code, text, _document = _invoke("upgrade", folder=tmp_path)

    assert code == 0
    assert "A backup of your data was made first: bk-" in text
    _code, _text, listed = _invoke("backups", "--json", folder=tmp_path)
    assert listed is not None
    assert [item["kind"] for item in listed["backups"]] == ["before_upgrade"]


def test_the_upgrade_without_a_backup_makes_none(tmp_path: Path) -> None:
    older_database_settings(tmp_path)

    code, text, _document = _invoke("upgrade", "--no-backup", folder=tmp_path)

    assert code == 0
    assert "backup" not in text.lower()
    _code, _text, listed = _invoke("backups", "--json", folder=tmp_path)
    assert listed is not None
    assert listed["backups"] == []
