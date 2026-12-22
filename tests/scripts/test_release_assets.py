"""Tests for the release-assets commands that need no network: the tag check, the checksums and the notes check."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from scripts.release_assets import (
    REQUIRED_HEADINGS,
    ReleaseError,
    check_notes,
    checksum_text,
    is_prerelease,
    main,
    normalize_version,
    provider_health_gate,
    read_project_version,
    verify_tag,
    write_checksums,
)
from scripts.repository_root import REPOSITORY_ROOT


def project_file(directory: Path, version: str) -> Path:
    path = directory / "pyproject.toml"
    path.write_text(f'[project]\nname = "x"\nversion = "{version}"\n', encoding="utf-8")
    return path


def test_verify_tag_match(tmp_path: Path) -> None:
    assert verify_tag("v0.2.0a1", project_file(tmp_path, "0.2.0a1")) == "0.2.0a1"


def test_verify_tag_normalises_spellings(tmp_path: Path) -> None:
    assert verify_tag("v0.2.0a1", project_file(tmp_path, "0.2.0.alpha.1")) == "0.2.0a1"


def test_verify_tag_mismatch(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="does not match"):
        verify_tag("v0.2.0", project_file(tmp_path, "0.2.0a1"))


def test_verify_tag_release_candidate(tmp_path: Path) -> None:
    assert verify_tag("v0.2.0rc1", project_file(tmp_path, "0.2.0rc1")) == "0.2.0rc1"
    with pytest.raises(ReleaseError):
        verify_tag("v0.2.0rc2", project_file(tmp_path, "0.2.0rc1"))


@pytest.mark.parametrize("tag", ["0.2.0a1", "v", "v0.2", "v0.2.0-dev", "vx.y.z"])
def test_verify_tag_malformed(tmp_path: Path, tag: str) -> None:
    with pytest.raises(ReleaseError):
        verify_tag(tag, project_file(tmp_path, "0.2.0a1"))


def test_verify_tag_malformed_project_version(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="unrecognised version"):
        verify_tag("v1.0.0", project_file(tmp_path, "1.0.0.post1"))


def test_is_prerelease() -> None:
    assert is_prerelease("0.2.0a1") is True
    assert is_prerelease("0.2.0b3") is True
    assert is_prerelease("0.2.0rc1") is True
    assert is_prerelease("0.2.0") is False


def test_normalize_version_strips_leading_zeros() -> None:
    assert normalize_version("0.02.0") == "0.2.0"


def make_release_folder(directory: Path) -> dict[str, bytes]:
    wheel, adapter, requirements = b"wheel bytes", b"adapter bytes", b"requirements bytes\n"
    others = {
        "requirements-mcp.txt": b"adapter requirements\n",
        "install_engine.py": b"script\n",
        "install.sh": b"#!/bin/sh\n",
        "install.ps1": b"param()\n",
    }
    for name, content in others.items():
        (directory / name).write_bytes(content)
    (directory / "investment_analysis_engine-0.2.0a1-py3-none-any.whl").write_bytes(wheel)
    (directory / "investment_analysis_mcp-0.2.0a1-py3-none-any.whl").write_bytes(adapter)
    (directory / "requirements.txt").write_bytes(requirements)
    return {
        "investment_analysis_engine-0.2.0a1-py3-none-any.whl": wheel,
        "investment_analysis_mcp-0.2.0a1-py3-none-any.whl": adapter,
        "requirements.txt": requirements,
        **others,
    }


def test_checksums_known_bytes_order_and_line_endings(tmp_path: Path) -> None:
    contents = make_release_folder(tmp_path)
    out = tmp_path / "SHA256SUMS"
    write_checksums(tmp_path, out)
    names = sorted(contents)
    assert names == [
        "install.ps1",
        "install.sh",
        "install_engine.py",
        "investment_analysis_engine-0.2.0a1-py3-none-any.whl",
        "investment_analysis_mcp-0.2.0a1-py3-none-any.whl",
        "requirements-mcp.txt",
        "requirements.txt",
    ]
    expected = "".join(f"{hashlib.sha256(contents[name]).hexdigest()}  {name}\n" for name in names)
    assert out.read_bytes() == expected.encode()
    assert b"\r" not in out.read_bytes()
    assert checksum_text(tmp_path) == expected


def test_checksums_include_the_documentation_zip_when_there_is_one(tmp_path: Path) -> None:
    contents = make_release_folder(tmp_path)
    (tmp_path / "docs-site-0.2.0a1.zip").write_bytes(b"zip")
    names = [line.split("  ")[1] for line in checksum_text(tmp_path).splitlines()]
    assert names == sorted([*contents, "docs-site-0.2.0a1.zip"])


def test_checksums_refuse_two_documentation_zips(tmp_path: Path) -> None:
    make_release_folder(tmp_path)
    (tmp_path / "docs-site-0.2.0a1.zip").write_bytes(b"zip")
    (tmp_path / "docs-site-0.2.0a2.zip").write_bytes(b"zip")
    with pytest.raises(ReleaseError, match="at most one documentation zip"):
        checksum_text(tmp_path)


def test_checksums_need_both_wheels_the_requirements_and_the_install_files(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="exactly two wheels"):
        checksum_text(tmp_path)
    (tmp_path / "investment_analysis_engine-0.2.0a1-py3-none-any.whl").write_bytes(b"x")
    (tmp_path / "a-1-py3-none-any.whl").write_bytes(b"x")
    with pytest.raises(ReleaseError, match="is not"):
        checksum_text(tmp_path)
    (tmp_path / "a-1-py3-none-any.whl").unlink()
    (tmp_path / "investment_analysis_mcp-0.2.0a2-py3-none-any.whl").write_bytes(b"x")
    with pytest.raises(ReleaseError, match="different versions"):
        checksum_text(tmp_path)
    (tmp_path / "investment_analysis_mcp-0.2.0a2-py3-none-any.whl").rename(
        tmp_path / "investment_analysis_mcp-0.2.0a1-py3-none-any.whl"
    )
    with pytest.raises(ReleaseError, match="does not exist"):
        checksum_text(tmp_path)


def test_the_adapter_has_the_engine_version() -> None:
    adapter_file = REPOSITORY_ROOT / "mcp_adapter" / "pyproject.toml"
    assert read_project_version(adapter_file) == read_project_version(REPOSITORY_ROOT / "pyproject.toml")


def write_notes(repository: Path, version: str, headings: tuple[str, ...]) -> None:
    folder = repository / "docs" / "releases"
    folder.mkdir(parents=True)
    (folder / f"{version}.md").write_text("\n\n".join(f"{h}\n\ntext" for h in headings) + "\n", encoding="utf-8")


def test_check_notes_present(tmp_path: Path) -> None:
    write_notes(tmp_path, "0.2.0a1", REQUIRED_HEADINGS)
    assert check_notes("0.2.0a1", tmp_path).name == "0.2.0a1.md"


def test_the_notes_of_the_project_version_have_every_required_heading() -> None:
    version = normalize_version(read_project_version(REPOSITORY_ROOT / "pyproject.toml"))
    assert check_notes(version, REPOSITORY_ROOT).is_file()


def test_check_notes_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="do not exist"):
        check_notes("0.2.0a1", tmp_path)


def test_check_notes_missing_heading(tmp_path: Path) -> None:
    write_notes(tmp_path, "0.2.0a1", REQUIRED_HEADINGS[:-1])
    with pytest.raises(ReleaseError, match="Not in this release"):
        check_notes("0.2.0a1", tmp_path)


def test_main_prints_one_line_and_exits_one_on_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["verify-tag", "--tag", "v9.9.9", "--version-file", str(project_file(tmp_path, "0.2.0a1"))])
    captured = capsys.readouterr()
    assert code == 1
    assert captured.out == ""
    assert len(captured.err.strip().splitlines()) == 1


def test_project_version_prints_the_normalised_version(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["project-version", "--version-file", str(project_file(tmp_path, "0.2.0.a1"))]) == 0
    assert capsys.readouterr().out == "0.2.0a1\n"


def test_provider_health_gate_passes_a_successful_run() -> None:
    assert provider_health_gate("1.0.0", "success") == "the latest Provider Health run passed"


def test_provider_health_gate_warns_for_a_pre_release() -> None:
    line = provider_health_gate("1.0.0rc1", "failure")
    assert line.startswith("::warning::")
    assert "'failure'" in line


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "none"])
def test_provider_health_gate_stops_a_release(conclusion: str) -> None:
    with pytest.raises(ReleaseError, match="needs a passing run"):
        provider_health_gate("1.0.0", conclusion)
