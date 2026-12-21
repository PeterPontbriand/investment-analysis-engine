"""Tests for the documentation website builder: the real site, the checks, and the zip."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path

import pytest

from scripts.build_docs_site import (
    EXPLICIT_GROUPS,
    DocsSiteError,
    build_site,
    heading_slug,
    main,
    page_address,
    write_zip,
)
from scripts.release_assets import normalize_version, read_project_version
from scripts.repository_root import REPOSITORY_ROOT

VERSION = "9.8.7"


def tiny_tree(tmp_path: Path, files: dict[str, str]) -> Path:
    """Return a repository folder whose ``docs/user`` holds ``files``."""
    root = tmp_path / "repository"
    for name, text in files.items():
        path = root / "docs" / "user" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def listed_files(extra: dict[str, str] | None = None) -> dict[str, str]:
    """Return a file for every page the groups list, so only the test's own defect can fail the build."""
    files = {"README.md": "# Home\n"}
    for _, members in EXPLICIT_GROUPS:
        for member in members:
            files[member] = f"# {member}\n"
    files.update(extra or {})
    return files


def build_error(tmp_path: Path, extra: dict[str, str]) -> str:
    root = tiny_tree(tmp_path, listed_files(extra))
    with pytest.raises(DocsSiteError) as caught:
        build_site(root, tmp_path / "out", VERSION)
    return str(caught.value)


@pytest.fixture(scope="module")
def real_site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("site") / "out"
    build_site(REPOSITORY_ROOT, out, VERSION)
    return out


def test_page_addresses() -> None:
    assert page_address("README.md") == "index.html"
    assert page_address("MCP_ADAPTER.md") == "mcp-adapter.html"
    assert page_address("strategies/README.md") == "strategies/index.html"
    assert page_address("strategies/GRAHAM_GROWTH.md") == "strategies/graham-growth.html"


def test_heading_slug_matches_github() -> None:
    assert heading_slug("BVPS (Book Value Per Share)") == "bvps-book-value-per-share"
    assert heading_slug("`ian serve` — local API") == "ian-serve--local-api"


def test_real_site_has_a_page_for_every_source_file(real_site: Path) -> None:
    sources = sorted((REPOSITORY_ROOT / "docs" / "user").rglob("*.md"))
    pages = sorted(path.relative_to(real_site).as_posix() for path in real_site.rglob("*.html"))
    expected = sorted(page_address(path.relative_to(REPOSITORY_ROOT / "docs" / "user").as_posix()) for path in sources)
    assert pages == expected


def test_every_real_page_prints_the_version_and_links_to_the_download_page(real_site: Path) -> None:
    for page in real_site.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert f"Describes Investment Analysis Engine {VERSION}" in text, page
        assert 'href="' + "../" * page.relative_to(real_site).as_posix().count("/") + '../"' in text, page


def test_real_pages_keep_glossary_anchors_and_headings(real_site: Path) -> None:
    text = (real_site / "glossary.html").read_text(encoding="utf-8")
    assert '<a id="bvps"></a>\n<h3 id="bvps-book-value-per-share">' in text


def test_real_pages_link_only_to_files_that_exist(real_site: Path) -> None:
    for page in real_site.rglob("*.html"):
        for href in re.findall(r'href="([^"#:]+)(?:#[^"]*)?"', page.read_text(encoding="utf-8")):
            if href.startswith("http"):
                continue
            assert (page.parent / href).resolve().exists(), (page, href)


def test_links_outside_the_user_documents_point_to_the_release_tag(real_site: Path) -> None:
    text = (real_site / "usage.html").read_text(encoding="utf-8")
    assert f"/blob/v{VERSION}/docs/project/PROVIDER_DEBUGGING.md" in text


def test_search_index_lists_pages_and_headings(real_site: Path) -> None:
    entries = json.loads((real_site / "search-index.json").read_text(encoding="utf-8"))
    assert {"page": "Glossary", "heading": "", "url": "glossary.html"} in entries
    assert any(entry["url"].startswith("your-data-and-backups.html#") and entry["heading"] for entry in entries)


def test_site_holds_its_assets_and_no_external_address(real_site: Path) -> None:
    assert (real_site / "style.css").is_file()
    assert (real_site / "search.js").is_file()
    for name in ("style.css", "search.js"):
        assert "http://" not in (real_site / name).read_text(encoding="utf-8")
    assert "src=\"http" not in (real_site / "index.html").read_text(encoding="utf-8")


def test_zip_is_the_same_for_the_same_site(tmp_path: Path, real_site: Path) -> None:
    write_zip(real_site, tmp_path / "a.zip")
    write_zip(real_site, tmp_path / "b.zip")
    assert (tmp_path / "a.zip").read_bytes() == (tmp_path / "b.zip").read_bytes()
    with zipfile.ZipFile(tmp_path / "a.zip") as archive:
        names = archive.namelist()
    assert names == sorted(names)
    assert "index.html" in names
    assert "strategies/index.html" in names


def test_missing_link_target_fails(tmp_path: Path) -> None:
    assert "NOPE.md: no such file" in build_error(tmp_path, {"README.md": "# Home\n\n[x](NOPE.md)\n"})


def test_missing_anchor_fails(tmp_path: Path) -> None:
    message = build_error(tmp_path, {"README.md": "# Home\n\n[x](USAGE.md#no-such-heading)\n"})
    assert "no heading or anchor named no-such-heading in USAGE.md" in message


def test_missing_anchor_in_the_same_page_fails(tmp_path: Path) -> None:
    assert "no heading or anchor named gone" in build_error(tmp_path, {"README.md": "# Home\n\n[x](#gone)\n"})


def test_a_link_that_leaves_the_repository_fails(tmp_path: Path) -> None:
    assert "leaves the repository" in build_error(tmp_path, {"README.md": "# Home\n\n[x](../../../../etc/passwd)\n"})


def test_raw_html_other_than_an_anchor_fails(tmp_path: Path) -> None:
    assert "raw HTML other than an anchor or a comment" in build_error(
        tmp_path, {"README.md": "# Home\n\n<script>alert(1)</script>\n"}
    )


def test_page_without_a_level_one_heading_fails(tmp_path: Path) -> None:
    assert "README.md has no level 1 heading" in build_error(tmp_path, {"README.md": "## Only second level\n"})


def test_file_in_no_group_fails(tmp_path: Path) -> None:
    assert "EXTRA.md is in no page group" in build_error(tmp_path, {"EXTRA.md": "# Extra\n"})


def test_listed_file_that_is_missing_fails(tmp_path: Path) -> None:
    files = listed_files()
    del files["USAGE.md"]
    root = tiny_tree(tmp_path, files)
    with pytest.raises(DocsSiteError, match="USAGE.md is in a page group but"):
        build_site(root, tmp_path / "out", VERSION)


def test_anchor_line_keeps_its_heading(tmp_path: Path) -> None:
    root = tiny_tree(
        tmp_path, listed_files({"README.md": '# Home\n\n<a id="term"></a>\n### Term\nText.\n\n[t](#term)\n'})
    )
    out = tmp_path / "out"
    build_site(root, out, VERSION)
    text = (out / "index.html").read_text(encoding="utf-8")
    assert '<a id="term"></a>\n<h3 id="term">Term</h3>' in text


def test_output_folder_must_be_empty(tmp_path: Path) -> None:
    root = tiny_tree(tmp_path, listed_files())
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.html").write_text("old", encoding="utf-8")
    with pytest.raises(DocsSiteError, match="is not empty"):
        build_site(root, out, VERSION)


def test_command_builds_the_site_and_the_zip(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(
        [
            "--out",
            str(tmp_path / "site"),
            "--zip",
            str(tmp_path / "docs.zip"),
            "--version-file",
            str(REPOSITORY_ROOT / "pyproject.toml"),
        ]
    )
    version = normalize_version(read_project_version(REPOSITORY_ROOT / "pyproject.toml"))
    assert code == 0
    assert f"for version {version}" in capsys.readouterr().out
    assert (tmp_path / "docs.zip").is_file()
    assert f"Describes Investment Analysis Engine {version}" in (tmp_path / "site" / "index.html").read_text(
        encoding="utf-8"
    )


def test_command_reports_problems_on_standard_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tiny_tree(tmp_path, {"README.md": "# Home\n"})
    (root / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "1.0.0"\n', encoding="utf-8")
    code = main(["--out", str(tmp_path / "site"), "--version-file", str(root / "pyproject.toml")])
    assert code == 1
    assert "build_docs_site:" in capsys.readouterr().err
