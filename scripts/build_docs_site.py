"""Build the documentation website from ``docs/user`` and pack it for a release.

The website is plain HTML. The Markdown files in ``docs/user`` stay the only source: nobody edits a generated page.
The release workflow runs ``python -m scripts.build_docs_site --out <folder> --zip <file>``. The Suite repository
downloads the zip from the release and publishes its files under ``/docs/`` on its GitHub Pages site.

The build fails, and lists every problem, when:

* a Markdown file in ``docs/user`` is not in a page group (see ``EXPLICIT_GROUPS``) or a listed file is missing;
* two files give the same page address;
* a page has no level 1 heading;
* a link points to a file or a heading that does not exist;
* a page holds raw HTML other than an ``<a id="..."></a>`` anchor.

A link to a repository file outside ``docs/user`` becomes a link to that file at the release tag on GitHub. A link to
another web site stays as written, and the build does not fetch it.
"""

from __future__ import annotations

import argparse
import html
import json
import posixpath
import re
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.token import Token

from scripts.release_assets import ReleaseError, normalize_version, read_project_version

SOURCE_FOLDER = "docs/user"
"""The folder of Markdown files that becomes the website, relative to the repository root."""
HOME_FILE = "README.md"
STRATEGY_FOLDER = "strategies"
REPOSITORY_URL = "https://github.com/PeterPontbriand/investment-analysis-engine"
SUITE_DOWNLOAD_NOTE = "Download the suite"
EXPLICIT_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Get the application running", ("INSTALLATION.md", "DATABASE.md", "QUICKSTART.md", "HARDWARE.md")),
    ("Use the application", ("USAGE.md", "WORKSPACE.md", "API.md", "MCP_ADAPTER.md", "SMOKE_TESTING.md")),
    (
        "Understand the terms and the calculations",
        (
            "BEGINNER_GUIDE.md",
            "YOUR_DATA_AND_BACKUPS.md",
            "WATCHLISTS_RUNS_AND_REFRESHES.md",
            "FINANCE_MATH.md",
            "GLOSSARY.md",
        ),
    ),
)
"""The page groups in the side list. Every file in a strategy guide folder joins the last group automatically."""
STRATEGY_GROUP = "Analysis strategy guides"
ASSET_FOLDER = Path(__file__).resolve().parent / "docs_site"
ASSET_FILES = ("style.css", "search.js")
ANCHOR_HTML = re.compile(r'^<a id="([A-Za-z0-9_-]+)"></a>$')
COMMENT_HTML = re.compile(r"^<!--.*-->$")
"""A comment on its own line, such as the marker the help bundle uses; it is not shown in a page."""
EXTERNAL_SCHEMES = ("http", "https", "mailto")
ZIP_TIME = (1980, 1, 1, 0, 0, 0)
"""A fixed time stamp, so the same input gives the same zip bytes."""


class DocsSiteError(Exception):
    """The site cannot be built; the message lists every problem found."""


@dataclass
class Heading:
    """A heading that a page links to or lists in its table of contents."""

    level: int
    text: str
    slug: str


@dataclass
class Page:
    """One Markdown file and the page it becomes."""

    source: str
    """The path of the Markdown file below ``docs/user``, with forward slashes."""
    address: str
    """The path of the HTML file in the site, with forward slashes."""
    tokens: list[Token]
    title: str
    headings: list[Heading]
    anchors: set[str]
    group: str


def page_address(source: str) -> str:
    """Return the site path of the page for a Markdown path below ``docs/user``."""
    path = Path(source)
    if path.name == HOME_FILE:
        return (path.parent / "index.html").as_posix()
    name = path.stem.lower().replace("_", "-")
    return (path.parent / f"{name}.html").as_posix()


def heading_slug(text: str) -> str:
    """Return the anchor for a heading, the way GitHub forms it, so existing links keep working."""
    lowered = re.sub(r"[`*_]", "", text).strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", lowered)
    return re.sub(r"\s", "-", cleaned)


def inline_text(token: Token) -> str:
    """Return the plain text of an inline token."""
    parts: list[str] = []
    for child in token.children or []:
        if child.type in {"text", "code_inline"}:
            parts.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
    return "".join(parts).strip()


def new_parser() -> MarkdownIt:
    """Return the Markdown parser: CommonMark with tables, and raw HTML kept for the checks."""
    return MarkdownIt("commonmark", {"html": True}).enable("table")


def source_files(root: Path) -> list[str]:
    """Return the Markdown paths below ``docs/user``, sorted, with forward slashes."""
    base = root / SOURCE_FOLDER
    return sorted(path.relative_to(base).as_posix() for path in base.rglob("*.md"))


def group_of(files: list[str], problems: list[str]) -> dict[str, str]:
    """Return the group name of each file, and add a problem for each file or listing that does not match."""
    groups: dict[str, str] = {HOME_FILE: ""}
    listed: set[str] = {HOME_FILE}
    for name, members in EXPLICIT_GROUPS:
        for member in members:
            if member in listed:
                problems.append(f"{member} is listed in more than one page group")
            listed.add(member)
            groups[member] = name
            if member not in files:
                problems.append(f"{member} is in a page group but {SOURCE_FOLDER}/{member} does not exist")
    for file in files:
        if file.startswith(f"{STRATEGY_FOLDER}/"):
            groups[file] = STRATEGY_GROUP
        elif file not in listed:
            problems.append(f"{SOURCE_FOLDER}/{file} is in no page group; add it to EXPLICIT_GROUPS")
    return groups


def lift_anchor_lines(text: str) -> tuple[str, dict[int, str]]:
    """Blank each line that holds only an ``<a id>`` anchor and return the new text with the anchors by line number.

    CommonMark reads such a line as the start of a raw HTML block that swallows the heading below it. Blanking the
    line keeps the heading a heading, and ``attach_anchors`` puts the anchor back in front of the next block.
    """
    lines = text.split("\n")
    anchors: dict[int, str] = {}
    for number, line in enumerate(lines):
        found = ANCHOR_HTML.match(line.strip())
        if found:
            anchors[number] = found.group(1)
            lines[number] = ""
    return "\n".join(lines), anchors


def attach_anchors(tokens: list[Token], anchors: dict[int, str]) -> list[str]:
    """Insert each anchor before the first top-level block after its line; return the anchors that have no block."""
    pending = sorted(anchors.items())
    unplaced: list[str] = []
    output: list[Token] = []
    for token in tokens:
        if token.level == 0 and token.map is not None and token.nesting >= 0:
            while pending and pending[0][0] < token.map[0]:
                _, identifier = pending.pop(0)
                anchor = Token("html_block", "", 0)
                anchor.content = f'<a id="{identifier}"></a>\n'
                output.append(anchor)
        output.append(token)
    unplaced.extend(identifier for _, identifier in pending)
    tokens[:] = output
    return unplaced


def read_page(root: Path, source: str, group: str, parser: MarkdownIt, problems: list[str]) -> Page:
    """Parse one Markdown file; set the heading identifiers and collect the anchors."""
    raw = (root / SOURCE_FOLDER / source).read_text(encoding="utf-8")
    text, lifted = lift_anchor_lines(raw)
    tokens = parser.parse(text)
    for identifier in attach_anchors(tokens, lifted):
        problems.append(f"{SOURCE_FOLDER}/{source}: the anchor {identifier} has no block after it")
    title = ""
    headings: list[Heading] = []
    anchors: set[str] = set(lifted.values())
    used: dict[str, int] = {}
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            level = int(token.tag[1:])
            heading_text = inline_text(tokens[index + 1])
            base = heading_slug(heading_text)
            count = used.get(base, 0)
            used[base] = count + 1
            slug = base if count == 0 else f"{base}-{count}"
            token.attrSet("id", slug)
            anchors.add(slug)
            headings.append(Heading(level, heading_text, slug))
            if level == 1 and not title:
                title = heading_text
        elif token.type in {"html_block", "html_inline"}:
            check_raw_html(token.content, source, anchors, problems)
        for child in token.children or []:
            if child.type == "html_inline":
                check_raw_html(child.content, source, anchors, problems)
    if not title:
        problems.append(f"{SOURCE_FOLDER}/{source} has no level 1 heading")
    return Page(source, page_address(source), tokens, title or source, headings, anchors, group)


def check_raw_html(content: str, source: str, anchors: set[str], problems: list[str]) -> None:
    """Accept an anchor or a comment; add a problem for any other raw HTML."""
    for line in content.strip().splitlines():
        stripped = line.strip()
        found = ANCHOR_HTML.match(stripped)
        if found:
            anchors.add(found.group(1))
        elif stripped and not COMMENT_HTML.match(stripped):
            problems.append(f"{SOURCE_FOLDER}/{source}: raw HTML other than an anchor or a comment: {stripped[:60]}")


@dataclass(frozen=True)
class LinkContext:
    """What a link needs to be resolved: the repository, every page, and the release tag's GitHub addresses."""

    root: Path
    pages: dict[str, Page]
    tag_url: str
    tree_url: str


def rewrite_links(root: Path, pages: dict[str, Page], version: str, problems: list[str]) -> None:
    """Point each link at its page in the site, or at its file on GitHub, and report every link that fails."""
    context = LinkContext(
        root.resolve(), pages, f"{REPOSITORY_URL}/blob/v{version}", f"{REPOSITORY_URL}/tree/v{version}"
    )
    for page in pages.values():
        for token in page.tokens:
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                href = child.attrGet("href")
                if not isinstance(href, str):
                    problems.append(f"{SOURCE_FOLDER}/{page.source}: a link has no address")
                    continue
                child.attrSet("href", resolve_link(context, page, href, problems))


def resolve_link(context: LinkContext, page: Page, href: str, problems: list[str]) -> str:
    """Return the new address of one link, or add a problem and return it unchanged."""
    parts = urlsplit(href)
    where = f"{SOURCE_FOLDER}/{page.source}: {href}"
    fragment = unquote(parts.fragment)
    if parts.scheme in EXTERNAL_SCHEMES:
        return href
    if parts.scheme or parts.netloc:
        problems.append(f"{where}: unsupported link scheme")
    elif not parts.path:
        if fragment and fragment not in page.anchors:
            problems.append(f"{where}: no heading or anchor named {fragment}")
    else:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page.source), unquote(parts.path)))
        if target in context.pages:
            return resolve_page_link(context.pages[target], page, parts.fragment, where, problems)
        return resolve_repository_link(context, target, parts.fragment, where, problems) or href
    return href


def resolve_page_link(destination: Page, page: Page, fragment: str, where: str, problems: list[str]) -> str:
    """Return the relative address of a link to another page, and add a problem for a heading that is missing."""
    if fragment and unquote(fragment) not in destination.anchors:
        problems.append(f"{where}: no heading or anchor named {unquote(fragment)} in {destination.source}")
    relative = posixpath.relpath(destination.address, posixpath.dirname(page.address) or ".")
    return relative + (f"#{fragment}" if fragment else "")


def resolve_repository_link(context: LinkContext, target: str, fragment: str, where: str, problems: list[str]) -> str:
    """Return the GitHub address of a repository file outside ``docs/user``; add a problem and return "" if it fails."""
    outside = (context.root / SOURCE_FOLDER / target).resolve()
    try:
        repository_path = outside.relative_to(context.root).as_posix()
    except ValueError:
        problems.append(f"{where}: the link leaves the repository")
        return ""
    if not outside.exists():
        problems.append(f"{where}: no such file")
        return ""
    base = context.tree_url if outside.is_dir() else context.tag_url
    return f"{base}/{repository_path}" + (f"#{fragment}" if fragment else "")


def render_nav(pages: dict[str, Page], current: Page, prefix: str) -> str:
    """Return the side list of pages, grouped, with the current page marked."""
    order = [name for name, _ in EXPLICIT_GROUPS] + [STRATEGY_GROUP]
    lines = ['<nav class="pages" aria-label="Pages">']
    home = next(page for page in pages.values() if page.source == HOME_FILE)
    lines.append("<ul>" + nav_item(home, current, prefix) + "</ul>")
    for group in order:
        members = [page for page in pages.values() if page.group == group]
        if group == STRATEGY_GROUP:
            members.sort(key=lambda page: (posixpath.basename(page.source) != HOME_FILE, page.source))
        else:
            listed = dict(EXPLICIT_GROUPS)[group]
            members.sort(key=lambda page: listed.index(page.source))
        lines.append(f"<h2>{html.escape(group)}</h2>")
        lines.append("<ul>" + "".join(nav_item(page, current, prefix) for page in members) + "</ul>")
    lines.append("</nav>")
    return "\n".join(lines)


def nav_item(page: Page, current: Page, prefix: str) -> str:
    """Return one list item of the side list."""
    mark = ' class="current" aria-current="page"' if page is current else ""
    return f'<li{mark}><a href="{prefix}{html.escape(page.address)}">{html.escape(page.title)}</a></li>'


def render_contents(page: Page) -> str:
    """Return the table of contents of one page: its level 2 and level 3 headings."""
    items = [heading for heading in page.headings if heading.level in {2, 3}]
    if not items:
        return '<nav class="contents" aria-label="On this page"></nav>'
    lines = ['<nav class="contents" aria-label="On this page">', "<h2>On this page</h2>", "<ul>"]
    for heading in items:
        lines.append(
            f'<li class="level-{heading.level}">'
            f'<a href="#{html.escape(heading.slug)}">{html.escape(heading.text)}</a></li>'
        )
    lines += ["</ul>", "</nav>"]
    return "\n".join(lines)


def render_page(parser: MarkdownIt, pages: dict[str, Page], page: Page, version: str) -> str:
    """Return the complete HTML of one page."""
    depth = page.address.count("/")
    prefix = "../" * depth
    body = parser.renderer.render(page.tokens, parser.options, {})
    source_url = f"{REPOSITORY_URL}/blob/v{version}/{SOURCE_FOLDER}/{page.source}"
    return f"""<!DOCTYPE html>
<html lang="en" data-root="{prefix}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(page.title)} | Investment Analysis Engine</title>
<link rel="stylesheet" href="{prefix}style.css">
</head>
<body>
<div class="band">
<span><strong>Investment Analysis Engine</strong> documentation</span>
<span class="version">Describes Investment Analysis Engine {html.escape(version)}</span>
<a href="{prefix}../">{SUITE_DOWNLOAD_NOTE}</a>
</div>
<div class="layout">
<div>
<form class="search" role="search">
<input id="search-input" type="search" placeholder="Search pages and headings" aria-label="Search pages and headings">
<ul id="search-results"></ul>
</form>
{render_nav(pages, page, prefix)}
</div>
<main>
{body}
<p><a href="{html.escape(source_url)}">View the source of this page on GitHub</a></p>
</main>
{render_contents(page)}
</div>
<script src="{prefix}search.js"></script>
</body>
</html>
"""


def search_entries(pages: dict[str, Page]) -> list[dict[str, str]]:
    """Return the search index: one entry for each page and one for each level 2 or 3 heading."""
    entries: list[dict[str, str]] = []
    for page in pages.values():
        entries.append({"page": page.title, "heading": "", "url": page.address})
        for heading in page.headings:
            if heading.level in {2, 3}:
                entries.append({"page": page.title, "heading": heading.text, "url": f"{page.address}#{heading.slug}"})
    return entries


def build_site(root: Path, out: Path, version: str) -> list[str]:
    """Write the site to ``out`` and return the page addresses. Raise ``DocsSiteError`` listing every problem."""
    if out.exists() and any(out.iterdir()):
        raise DocsSiteError(f"the output folder {out} is not empty")
    problems: list[str] = []
    parser = new_parser()
    files = source_files(root)
    groups = group_of(files, problems)
    pages: dict[str, Page] = {}
    seen: dict[str, str] = {}
    for source in files:
        page = read_page(root, source, groups.get(source, ""), parser, problems)
        if page.address in seen:
            problems.append(f"{source} and {seen[page.address]} both become {page.address}")
        seen[page.address] = source
        pages[source] = page
    rewrite_links(root, pages, version, problems)
    if problems:
        raise DocsSiteError("\n".join(sorted(set(problems))))
    out.mkdir(parents=True, exist_ok=True)
    for page in pages.values():
        destination = out / page.address
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(render_page(parser, pages, page, version), encoding="utf-8", newline="\n")
    (out / "search-index.json").write_text(
        json.dumps(search_entries(pages), indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    for name in ASSET_FILES:
        (out / name).write_text((ASSET_FOLDER / name).read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    return sorted(page.address for page in pages.values())


def write_zip(site: Path, archive: Path) -> None:
    """Pack the site into a zip whose bytes depend only on the site's files."""
    archive.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as handle:
        for path in sorted(site.rglob("*")):
            if path.is_file():
                info = zipfile.ZipInfo(path.relative_to(site).as_posix(), ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                handle.writestr(info, path.read_bytes())


def build_parser() -> argparse.ArgumentParser:
    """Return the command-line parser."""
    parser = argparse.ArgumentParser(
        prog="python -m scripts.build_docs_site", description="Build the documentation site."
    )
    parser.add_argument("--out", required=True, type=Path, help="an empty or missing folder for the pages")
    parser.add_argument("--zip", type=Path, dest="archive", help="also pack the pages into this zip file")
    parser.add_argument("--version-file", type=Path, default=Path("pyproject.toml"))
    return parser


def main(argv: list[str] | None = None) -> int:
    """Build the site; return 0 on success and 1 after printing the problems."""
    args = build_parser().parse_args(argv)
    root = args.version_file.resolve().parent
    try:
        version = normalize_version(read_project_version(args.version_file))
        addresses = build_site(root, args.out, version)
        if args.archive is not None:
            write_zip(args.out, args.archive)
    except (DocsSiteError, ReleaseError) as error:
        print(f"build_docs_site: {error}", file=sys.stderr)
        return 1
    print(f"built {len(addresses)} pages for version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
