"""Tests for the agent skill folders: equal copies, and the rules each skill follows."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.repository_root import REPOSITORY_ROOT
from scripts.sync_skills import (
    AUTHORITY_STATEMENT,
    FIX_COMMAND,
    GENERATED_FOLDER,
    MAXIMUM_LINES,
    SOURCE_FOLDER,
    check_repository,
    check_skill,
    differences,
    main,
    read_files,
    write_generated,
)

_GOOD = f"""---
name: sample
description: Use when a sample is needed.
---

# Sample

{AUTHORITY_STATEMENT}

See [the rules](../../../AGENTS.md#2-documentation-precedence).
"""


def test_the_generated_folder_equals_the_source_folder() -> None:
    """A difference means the source changed without a rewrite: the failure names the command that fixes it."""
    found = differences(read_files(REPOSITORY_ROOT / SOURCE_FOLDER), read_files(REPOSITORY_ROOT / GENERATED_FOLDER))
    assert not found, f"Run `{FIX_COMMAND}`. " + " ".join(found)


def test_every_skill_in_the_repository_follows_the_rules() -> None:
    assert check_repository(REPOSITORY_ROOT) == []


def test_the_repository_has_the_strategy_proposal_skill() -> None:
    assert "strategy-proposal/SKILL.md" in read_files(REPOSITORY_ROOT / SOURCE_FOLDER)


def test_a_skill_that_follows_every_rule_has_no_finding() -> None:
    assert check_skill("sample", _GOOD) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (_GOOD.replace("---\nname", "name", 1), "front matter"),
        (_GOOD.replace("name: sample", "name: other"), "folder name"),
        (_GOOD.replace("description: Use when a sample is needed.\n", ""), "no description"),
        (_GOOD.replace("Use when a sample is needed.", "x" * 201), "201 characters"),
        (_GOOD + "line\n" * MAXIMUM_LINES, "lines; the most is"),
        (_GOOD.replace(AUTHORITY_STATEMENT, "Nothing here."), "authority statement"),
        (_GOOD.replace("](../../../AGENTS.md#2-documentation-precedence)", "](#a)"), "link to AGENTS.md"),
        (_GOOD + "Score = a ratio\n", "formula"),
        (_GOOD + "It is at least 3 ≥ 2.\n", "formula"),
    ],
)
def test_each_rule_fails_on_a_skill_that_breaks_it(text: str, expected: str) -> None:
    assert any(expected in finding for finding in check_skill("sample", text))


def test_the_differences_name_a_missing_an_extra_and_a_changed_file() -> None:
    found = differences({"a/SKILL.md": b"1", "b/SKILL.md": b"1"}, {"b/SKILL.md": b"2", "c/SKILL.md": b"1"})
    assert [line.split(" ")[0].removeprefix(f"{GENERATED_FOLDER}/") for line in found] == [
        "a/SKILL.md",
        "c/SKILL.md",
        "b/SKILL.md",
    ]


def test_writing_replaces_the_generated_folder_and_removes_a_stale_file(tmp_path: Path) -> None:
    (tmp_path / SOURCE_FOLDER / "one").mkdir(parents=True)
    (tmp_path / SOURCE_FOLDER / "one" / "SKILL.md").write_text("new", encoding="utf-8")
    (tmp_path / GENERATED_FOLDER / "old").mkdir(parents=True)
    (tmp_path / GENERATED_FOLDER / "old" / "SKILL.md").write_text("stale", encoding="utf-8")
    write_generated(tmp_path)
    assert read_files(tmp_path / GENERATED_FOLDER) == {"one/SKILL.md": b"new"}


def test_writing_with_no_source_leaves_no_generated_folder(tmp_path: Path) -> None:
    (tmp_path / GENERATED_FOLDER).mkdir(parents=True)
    write_generated(tmp_path)
    assert not (tmp_path / GENERATED_FOLDER).exists()


def test_reading_a_missing_folder_gives_nothing(tmp_path: Path) -> None:
    assert read_files(tmp_path / "absent") == {}


def test_check_reports_a_rule_break_of_a_source_skill(tmp_path: Path) -> None:
    skill = tmp_path / SOURCE_FOLDER / "sample"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("no front matter", encoding="utf-8")
    write_generated(tmp_path)
    found = check_repository(tmp_path)
    assert found
    assert all(line.startswith(f"{SOURCE_FOLDER}/sample/SKILL.md: ") for line in found)


def test_the_check_option_exits_zero_on_this_repository(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--check"]) == 0
    assert capsys.readouterr().out == ""
