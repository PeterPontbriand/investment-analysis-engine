"""Read a company's common shares from the XBRL instance of its annual filing, where it states them for each class.

A company with several classes of common stock often states a share count only for each class. Company Facts leaves such
counts out, so they are read from the filing's own instance and added up. The caller decides whether the classes may be
added; this module refuses only counts that are not certain.

The rules are written in the "Companies with several classes of common stock" section of ``docs/user/FINANCE_MATH.md``.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final
from xml.etree.ElementTree import Element  # noqa: S405 - a type only; nothing is parsed here

from investment_analysis_engine.data.sec_edgar.filing_instance import InstanceFact, fact_instants, facts_at

YEAR_END_CONCEPT: Final = "CommonStockSharesOutstanding"
COVER_CONCEPT: Final = "EntityCommonStockSharesOutstanding"

_US_GAAP_NAMESPACE_MARKER = "fasb.org/us-gaap/"
_COVER_NAMESPACE_MARKER = "xbrl.sec.gov/dei/"
_CLASS_AXIS = "StatementClassOfStockAxis"
_SHARE_UNITS = frozenset({"shares", "xbrli:shares"})
# A member that can stand for common stock as a whole, and so repeat the counts of the classes, or for the one class of
# a company that calls it "Common Stock" beside, for example, "Class B Stock".
_WHOLE_MEMBER = "CommonStockMember"


@dataclass(frozen=True)
class ClassShareCount:
    """The common shares of every class at one date.

    Attributes:
        day: The date of the counts.
        classes: Each class and its count, by member name; always two or more.
    """

    day: date
    classes: tuple[tuple[str, Decimal], ...]

    @property
    def total(self) -> Decimal:
        """The shares of every class together."""
        return sum((count for _, count in self.classes), Decimal(0))


def read_class_shares_at(root: Element, day: date) -> ClassShareCount | None:
    """Return the balance-sheet share count of each class at ``day``, or ``None`` when it is not certain."""
    return _count(
        facts_at(root, instant=day.isoformat(), namespace_marker=_US_GAAP_NAMESPACE_MARKER), YEAR_END_CONCEPT, day
    )


def read_cover_class_shares(root: Element) -> ClassShareCount | None:
    """Return the cover-page share count of each class, or ``None`` when it is not certain.

    The classes of one cover can have counts of different dates. They are not added then.
    """
    instants = fact_instants(root, concept=COVER_CONCEPT, namespace_marker=_COVER_NAMESPACE_MARKER)
    if len(instants) != 1:
        return None
    instant = next(iter(instants))
    try:
        day = date.fromisoformat(instant)
    except ValueError:
        return None
    return _count(facts_at(root, instant=instant, namespace_marker=_COVER_NAMESPACE_MARKER), COVER_CONCEPT, day)


def _count(facts: list[InstanceFact], concept: str, day: date) -> ClassShareCount | None:
    """Return the counts of two or more classes, each stated as one positive number, or ``None``."""
    found: dict[str, Decimal] = {}
    for fact in facts:
        if fact.concept != concept or fact.unit not in _SHARE_UNITS:
            continue
        if not fact.dimensions:
            return None  # The filing states a count for the whole company, which Company Facts holds.
        if len(fact.dimensions) != 1 or fact.dimensions[0][0] != _CLASS_AXIS:
            continue
        member = fact.dimensions[0][1]
        if "Preferred" in member:
            continue
        if fact.value < 0 or found.setdefault(member, fact.value) != fact.value:
            return None
    rest = sum((count for member, count in found.items() if member != _WHOLE_MEMBER), Decimal(0))
    if found.get(_WHOLE_MEMBER) == rest:
        del found[_WHOLE_MEMBER]
    held = {member: count for member, count in found.items() if count > 0}
    return ClassShareCount(day, tuple(sorted(held.items()))) if len(held) > 1 else None
