"""Choose the filed amounts that make up a company's goodwill and other intangible assets.

A filing can state the same assets more than once: in total, by class, or as one line that includes goodwill. The
choice here counts each asset once. The rules are written in the "Book value per common share" section of
``docs/user/FINANCE_MATH.md``.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

Parts = tuple[tuple[str, Decimal], ...]


@dataclass(frozen=True)
class IntangibleConcepts:
    """The concepts of one taxonomy that state goodwill and other intangible assets.

    Attributes:
        goodwill: Goodwill alone.
        other_total: Every intangible asset except goodwill.
        with_goodwill: Every intangible asset, goodwill included.
        finite_lived: The intangible assets that are amortized.
        indefinite_lived: The intangible assets that are not amortized, except goodwill; the first one stated is read.
        other_partial: A line for other intangible assets that may leave some out.
    """

    goodwill: str
    other_total: str
    with_goodwill: str
    finite_lived: str | None = None
    indefinite_lived: tuple[str, ...] = ()
    other_partial: str | None = None

    @property
    def names(self) -> tuple[str, ...]:
        """Return every concept, in reading order."""
        optional = (self.finite_lived, *self.indefinite_lived, self.other_partial)
        return (self.goodwill, self.other_total, self.with_goodwill, *(name for name in optional if name is not None))


US_GAAP_INTANGIBLES: Final = IntangibleConcepts(
    goodwill="Goodwill",
    other_total="IntangibleAssetsNetExcludingGoodwill",
    with_goodwill="IntangibleAssetsNetIncludingGoodwill",
    finite_lived="FiniteLivedIntangibleAssetsNet",
    indefinite_lived=("IndefiniteLivedIntangibleAssetsExcludingGoodwill", "IndefiniteLivedTrademarks"),
    other_partial="OtherIntangibleAssetsNet",
)
IFRS_INTANGIBLES: Final = IntangibleConcepts(
    goodwill="Goodwill",
    other_total="IntangibleAssetsOtherThanGoodwill",
    with_goodwill="IntangibleAssetsAndGoodwill",
)


def _total(parts: Parts) -> Decimal:
    return sum((amount for _, amount in parts), Decimal(0))


def _stated(stated: Mapping[str, Decimal], *names: str | None) -> Parts:
    return tuple((name, stated[name]) for name in names if name is not None and name in stated)


def intangible_parts(stated: Mapping[str, Decimal], concepts: IntangibleConcepts) -> Parts:
    """Return the amounts that add up to goodwill and other intangible assets, each asset counted once.

    Goodwill plus a complete amount of the other intangible assets is used when the filing states both. Otherwise the
    line that includes goodwill is used, unless the separate amounts add up to more. When two amounts measure the same
    assets, the larger one is used, so the book value is never overstated by the choice.

    Args:
        stated: The amounts one filing states at the balance-sheet date, by concept.
        concepts: The concepts of the filing's taxonomy.

    Returns:
        The concepts used and their amounts; empty when the filing states none of them.
    """
    indefinite = next((name for name in concepts.indefinite_lived if name in stated), None)
    by_life = _stated(stated, concepts.finite_lived, indefinite)
    complete = [
        parts for parts in (_stated(stated, concepts.other_total), by_life if len(by_life) == 2 else ()) if parts
    ]
    goodwill = _stated(stated, concepts.goodwill)
    if goodwill and complete:
        return goodwill + max(complete, key=_total)
    others = max((*complete, by_life, _stated(stated, concepts.other_partial)), key=_total)
    return max(
        (_stated(stated, concepts.with_goodwill), goodwill + others), key=lambda parts: (_total(parts), bool(parts))
    )
