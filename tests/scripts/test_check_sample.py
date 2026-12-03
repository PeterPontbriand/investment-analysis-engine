"""The offline sample check: integrity, definition version, size and age, with no network."""

from datetime import date, timedelta
from pathlib import Path

import pytest

from investment_analysis_engine.application.sample_definition import SAMPLE_DEFINITION_VERSION
from investment_analysis_engine.data.repositories.workspaces import BUNDLE_DATABASE_NAME, MAX_BUNDLE_BYTES
from scripts.check_sample import main, problems
from tests._sample_bundle import TEST_BUILT_ON, write_test_bundle

TODAY = TEST_BUILT_ON + timedelta(days=100)


def test_a_current_intact_bundle_has_no_problem(tmp_path: Path) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample")
    assert problems(today=TODAY, max_age_days=120, directory=tmp_path / "bundle") == []


def test_a_missing_bundle_is_a_problem_that_names_the_refresh_command(tmp_path: Path) -> None:
    found = problems(today=TODAY, max_age_days=None, directory=tmp_path)
    assert len(found) == 1
    assert "missing or damaged" in found[0]
    assert "scripts.build_sample" in found[0]


def test_a_bundle_changed_after_it_was_described_is_damaged(tmp_path: Path) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample")
    with (tmp_path / "bundle" / BUNDLE_DATABASE_NAME).open("ab") as handle:
        handle.write(b"x")
    assert "missing or damaged" in problems(today=TODAY, max_age_days=None, directory=tmp_path / "bundle")[0]


def test_a_bundle_over_the_size_limit_is_a_problem(tmp_path: Path) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample")
    (tmp_path / "bundle" / BUNDLE_DATABASE_NAME).write_bytes(b"\0" * (MAX_BUNDLE_BYTES + 1))
    assert any(
        "larger than" in line for line in problems(today=TODAY, max_age_days=None, directory=tmp_path / "bundle")
    )


def test_a_bundle_prepared_from_another_definition_version_is_a_problem(tmp_path: Path) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample", definition_version=SAMPLE_DEFINITION_VERSION - 1)
    found = problems(today=TODAY, max_age_days=None, directory=tmp_path / "bundle")
    assert len(found) == 1
    assert f"version {SAMPLE_DEFINITION_VERSION - 1}" in found[0]


@pytest.mark.parametrize(("days", "expected"), [(180, 0), (181, 1)])
def test_age_is_checked_against_the_limit_given(tmp_path: Path, days: int, expected: int) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample")
    found = problems(today=TEST_BUILT_ON + timedelta(days=days), max_age_days=180, directory=tmp_path / "bundle")
    assert len(found) == expected
    assert all("180 days" in line for line in found)


def test_without_a_limit_age_is_not_checked(tmp_path: Path) -> None:
    write_test_bundle(tmp_path / "bundle", tmp_path, "Sample", built_on=date(2000, 1, 1))
    assert problems(today=TODAY, max_age_days=None, directory=tmp_path / "bundle") == []


def test_the_command_reports_the_shipped_sample_and_exits_by_the_result(
    bundled_sample_directory: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main([]) == 1
    assert "missing or damaged" in capsys.readouterr().out
    write_test_bundle(bundled_sample_directory, tmp_path, "Sample", built_on=date.today())
    assert main(["--max-age-days", "120"]) == 0
    assert "intact and current" in capsys.readouterr().out
