"""The sample workspace's definition: which companies, strategies and as-of dates make a good demonstration.

The definition is analysis content that the engine owns; the desktop application and every other client ask for the
sample and never define content of their own. A change to any entry raises :data:`SAMPLE_DEFINITION_VERSION`; the
bundled sample records the version it was prepared from, and a test fails while the two differ, which is the prompt to
prepare it again.
"""

from dataclasses import dataclass
from typing import Final

SAMPLE_DEFINITION_VERSION: Final = 3
"""The version of this definition, stored with the bundled sample."""

SAMPLE_WATCHLIST_NAME: Final = "Sample: well-known US companies"
"""The name of the one watchlist the sample holds."""


@dataclass(frozen=True)
class SampleEntry:
    """One entry of the sample watchlist.

    Attributes:
        ticker: The company's ticker.
        alias: The strategy's command alias, which names the strategy without repeating its identifiers here.
        as_of: A past date, as ``YYYY-MM-DD``, that pins the entry to what was known then; ``None`` means now.
        inputs: The selection fields the strategy requires of the caller, as ``(field, value)`` pairs.
    """

    ticker: str
    alias: str
    as_of: str | None = None
    inputs: tuple[tuple[str, float], ...] = ()

    def selection_fields(self) -> dict[str, object]:
        """Return the fields the entry's selection is built from: its inputs and, when set, its ``as_of``."""
        fields: dict[str, object] = dict(self.inputs)
        if self.as_of is not None:
            fields["as_of"] = self.as_of
        return fields


SAMPLE_ENTRIES: Final = (
    SampleEntry("MSFT", "fcf-growth", as_of="2025-06-30"),
    SampleEntry("KO", "graham-number"),
    SampleEntry("JNJ", "graham-growth", inputs=(("expected_growth", 5.3), ("aaa_yield_override", 3.6))),
    SampleEntry("CVX", "piotroski"),
)
"""The watchlist's entries, in order. Momentum is left out on purpose: its prices come from a data source whose figures
the engine does not redistribute, and a user adds a Momentum entry to the sample to try it."""

SAMPLE_DIRECT_ANALYSIS: Final = SampleEntry("MSFT", "piotroski")
"""The one analysis the sample saves outside the refresh."""

__all__ = [
    "SAMPLE_DEFINITION_VERSION",
    "SAMPLE_DIRECT_ANALYSIS",
    "SAMPLE_ENTRIES",
    "SAMPLE_WATCHLIST_NAME",
    "SampleEntry",
]
