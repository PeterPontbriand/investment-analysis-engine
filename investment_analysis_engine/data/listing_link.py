"""The link from a Canadian-listed ticker to the US listing of the same share class, and its stored record.

A link is found from share-class identifiers, never from company names. This module holds the vocabulary the SEC
adapter, the OpenFIGI reader and the repository share: the closed set of outcomes, the way a Yahoo-style ticker is
written for the identifier service, the freshness rule and the in-memory store.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final, Protocol

LISTING_LINK_SCHEMA_VERSION: Final = 1
"""The version of the stored record's shape; a row under another version counts as absent."""

LINKED_TTL: Final = timedelta(days=30)
"""How long a found link is reused: the company behind a share class changes rarely, and a new check costs two calls."""

NO_LINK_TTL: Final = timedelta(days=1)
"""How long the answer that no link exists is reused: short, so a listing the service later learns is picked up."""


class ListingLinkOutcome(StrEnum):
    """What looking for the US listing of a Canadian ticker's share class found."""

    LINKED = "linked"
    TICKER_NOT_FOUND = "ticker_not_found"
    SHARE_CLASS_AMBIGUOUS = "share_class_ambiguous"
    NO_US_LISTING = "no_us_listing"
    US_LISTING_AMBIGUOUS = "us_listing_ambiguous"
    NOT_IN_SEC_LIST = "not_in_sec_list"
    SEC_FILER_AMBIGUOUS = "sec_filer_ambiguous"


@dataclass(frozen=True)
class ListingLookup:
    """What the identifier service alone says about one Canadian ticker.

    ``outcome`` is ``LINKED`` when exactly one share class and exactly one US ticker were found; any other value is
    the reason there is none, and the fields it did not reach are empty.
    """

    outcome: ListingLinkOutcome
    share_class_figi: str | None = None
    us_ticker: str | None = None


@dataclass(frozen=True)
class ListingLinkRecord:
    """One stored link, or the stored answer that there is none, for a Canadian ticker."""

    ticker: str
    outcome: ListingLinkOutcome
    resolved_at: datetime
    cik: str | None = None
    share_class_figi: str | None = None
    us_ticker: str | None = None

    def __post_init__(self) -> None:
        """Keep the outcome and the fields it needs coherent, and require an aware time."""
        if self.resolved_at.tzinfo is None or self.resolved_at.tzinfo.utcoffset(self.resolved_at) is None:
            raise ValueError("resolved_at must be timezone-aware.")
        linked = self.outcome is ListingLinkOutcome.LINKED
        if linked != (self.cik is not None):
            raise ValueError("A record holds a CIK exactly when it is linked.")
        if linked and (self.share_class_figi is None or self.us_ticker is None):
            raise ValueError("A linked record holds its share-class FIGI and its US ticker.")


class ListingSource(Protocol):
    """Reads the US listing of a Canadian ticker's share class from an identifier service."""

    def find(self, ticker: str) -> ListingLookup:
        """Return what the service says about ``ticker``, a ticker that :func:`venue_request` accepts."""
        ...


class ListingLinkStore(Protocol):
    """Keeps the current link record of each Canadian ticker."""

    def current(self, ticker: str) -> ListingLinkRecord | None:
        """Return the current record of ``ticker``, or ``None`` when there is none."""
        ...

    def put(self, record: ListingLinkRecord) -> None:
        """Keep ``record`` as the current one; an earlier record that differs is superseded, not deleted."""
        ...


class InMemoryListingLinkStore:
    """A store that lives as long as its owner, for a run that has no database open."""

    def __init__(self) -> None:
        """Start empty."""
        self._records: dict[str, ListingLinkRecord] = {}

    def current(self, ticker: str) -> ListingLinkRecord | None:
        """Return the record held for ``ticker``, if any."""
        return self._records.get(ticker)

    def put(self, record: ListingLinkRecord) -> None:
        """Hold ``record`` in place of any earlier one."""
        self._records[record.ticker] = record


def is_fresh(record: ListingLinkRecord, now: datetime) -> bool:
    """Return whether a record is young enough to use without asking the service again."""
    lifetime = LINKED_TTL if record.outcome is ListingLinkOutcome.LINKED else NO_LINK_TTL
    return now - record.resolved_at < lifetime


# The Canadian venues the application knows, by the suffix a Yahoo-style ticker carries, with the market identifier
# code the identifier service takes. The codes are the ones recorded in the venue glossary entries.
_VENUE_CODES: Final = {"TO": "XTSE", "V": "XTSX", "NE": "NEOE", "CN": "XCNQ"}
_VENUE_TICKER: Final = re.compile(r"^([A-Z0-9]+)(?:-([A-Z]))?\.(TO|V|NE|CN)$")


def venue_request(ticker: str) -> tuple[str, str] | None:
    """Return the ticker as the identifier service spells it and the venue's market identifier code, or ``None``.

    A Yahoo-style Canadian ticker is a symbol, an optional single-letter share class after a hyphen, and a venue
    suffix. The service spells the class with a slash, so ``TECK-B.TO`` is asked as ``TECK/B`` on ``XTSE``. Any other
    form is not looked up, so a ticker that is not a Canadian listing never causes a request.
    """
    match = _VENUE_TICKER.match(ticker.upper())
    if match is None:
        return None
    symbol, share_class, suffix = match.groups()
    spelled = symbol if share_class is None else f"{symbol}/{share_class}"
    return spelled, _VENUE_CODES[suffix]


__all__ = [
    "LINKED_TTL",
    "LISTING_LINK_SCHEMA_VERSION",
    "NO_LINK_TTL",
    "InMemoryListingLinkStore",
    "ListingLinkOutcome",
    "ListingLinkRecord",
    "ListingLinkStore",
    "ListingLookup",
    "ListingSource",
    "is_fresh",
    "venue_request",
]
