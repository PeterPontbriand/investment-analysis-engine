"""The two concept guides keep the headings that other applications link to, and hold no command-line text."""

from __future__ import annotations

import pytest

from investment_analysis_engine.help.bundle import HelpBundle, load_help_bundle
from investment_analysis_engine.help.locales import DEFAULT_LOCALE

EXPECTED_HEADINGS = {
    "your-data-and-backups": (
        "What the application keeps",
        "What a backup holds",
        "When backups are made",
        "Restoring a backup",
        "Upgrades after an update",
        "When your saved data cannot be used",
        "Erasing your data",
        "Guarding against a lost disk",
        "Where to go next",
    ),
    "watchlists-runs-and-refreshes": (
        "Watchlists and entries",
        "Saved runs",
        "Refreshing a watchlist",
        "Scheduled refreshes",
        "Saving and caching are different things",
        "Your own workspace and the sample workspace",
        "Comparing saved runs",
        "Where to go next",
    ),
}
MAX_SECTION_WORDS = 300
COMMAND_MARKERS = ("ian ", "--", "`")


@pytest.fixture(scope="module")
def bundle() -> HelpBundle:
    """Return the shipped help bundle."""
    return load_help_bundle(DEFAULT_LOCALE)


@pytest.mark.parametrize("document_id", sorted(EXPECTED_HEADINGS))
def test_the_guide_keeps_its_headings(bundle: HelpBundle, document_id: str) -> None:
    """A linked section must not be renamed or dropped without this list changing with it."""
    document = bundle.documents[document_id]
    headings = tuple(section.heading for section in document.sections if section.level == 2)
    assert headings == EXPECTED_HEADINGS[document_id]


@pytest.mark.parametrize("document_id", sorted(EXPECTED_HEADINGS))
def test_each_section_is_short_and_holds_no_command(bundle: HelpBundle, document_id: str) -> None:
    """A section is the unit of search and of a Learn more link, and the guides explain ideas, not commands."""
    for section in bundle.documents[document_id].sections:
        assert len(section.markdown.split()) <= MAX_SECTION_WORDS, section.heading
        for marker in COMMAND_MARKERS:
            assert marker not in section.markdown, (section.heading, marker)
