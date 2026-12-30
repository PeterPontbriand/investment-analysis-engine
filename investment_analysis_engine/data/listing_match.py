"""Whether two tickers are listings of one instrument, judged from share-class identifiers and never from names.

The judgement is conservative, because a wrong answer would merge or split holdings in a client's records. ``SAME``
needs one equal share-class identifier for both tickers. ``DIFFERENT`` needs two differing identifiers that both belong
to company shares: the two currency lines of one fund can carry different identifiers, so differing identifiers prove
nothing about a fund. Every other case is ``UNKNOWN`` with a reason. The answer is about today's listings, because a
ticker can be reused after a change.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Protocol

from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.listing_link import venue_request

COMPANY_SHARE_TYPES: Final = frozenset({"Common Stock", "Depositary Receipt"})
"""The security types for which two differing share-class identifiers mean two instruments."""

_US_EXCHANGE_CODE: Final = "US"
_US_TICKER: Final = re.compile(r"^([A-Z0-9]+)(?:-([A-Z]))?$")
_CANADIAN_UNIT_TICKER: Final = re.compile(r"^([A-Z0-9]+)-UN\.(TO|V|NE|CN)$")


class ListingMatch(StrEnum):
    """The answer about two tickers."""

    SAME = "same"
    DIFFERENT = "different"
    UNKNOWN = "unknown"


class ListingMatchReason(StrEnum):
    """Why the answer is ``UNKNOWN``."""

    TICKER_FORM_NOT_SUPPORTED = "ticker_form_not_supported"
    TICKER_NOT_FOUND = "ticker_not_found"
    SHARE_CLASS_AMBIGUOUS = "share_class_ambiguous"
    FUND_IDENTIFIERS_DIFFER = "fund_identifiers_differ"
    SOURCE_UNAVAILABLE = "source_unavailable"
    SOURCE_BUSY = "source_busy"


LISTING_MATCH_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        ListingMatch.SAME.value: "listing-match",
        ListingMatch.DIFFERENT.value: "listing-match",
        ListingMatch.UNKNOWN.value: "listing-match-unknown",
    }
)
"""The glossary term that explains each answer."""

LISTING_MATCH_REASON_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {reason.value: "listing-match-unknown" for reason in ListingMatchReason}
)
"""The glossary term that explains each reason."""


@dataclass(frozen=True)
class ListingQuery:
    """One ticker as the identifier service is asked about it: its spelling and its market or exchange code."""

    symbol: str
    mic_code: str | None = None
    exchange_code: str | None = None


@dataclass(frozen=True)
class ListingIdentity:
    """What the identifier service holds under one query.

    ``share_class_figis`` is every share-class identifier it gave, and ``security_types`` every security type.
    """

    share_class_figis: frozenset[str]
    security_types: frozenset[str]


class ListingIdentitySource(Protocol):
    """Reads the identity of several listings from an identifier service in one request."""

    def identify(self, queries: Sequence[ListingQuery]) -> Sequence[ListingIdentity]:
        """Return one identity for each query, in order.

        Raises:
            FinancialProviderError: If the service cannot be reached, refuses the request or answers in another shape.
        """
        ...


@dataclass(frozen=True)
class ListingMatchResult:
    """The answer about two tickers, and when it was given.

    ``asked`` says whether the identifier service answered, so whether the result holds its data.
    """

    first: str
    second: str
    answer: ListingMatch
    reason: ListingMatchReason | None
    checked_at: datetime
    asked: bool


def listing_query(ticker: str) -> ListingQuery | None:
    """Return how the identifier service is asked about a Yahoo-style ``ticker``, or ``None`` when it is not asked.

    A ticker with no suffix is a US listing. ``.TO``, ``.V``, ``.NE`` and ``.CN`` name a Canadian venue, where a
    trust unit written ``-UN`` is spelled ``-U`` by the service. Any other form is not looked up.
    """
    upper = ticker.upper()
    unit = _CANADIAN_UNIT_TICKER.match(upper)
    if unit is not None:
        plain = venue_request(f"{unit.group(1)}.{unit.group(2)}")
        assert plain is not None
        return ListingQuery(f"{plain[0]}-U", mic_code=plain[1])
    canadian = venue_request(upper)
    if canadian is not None:
        return ListingQuery(canadian[0], mic_code=canadian[1])
    american = _US_TICKER.match(upper)
    if american is None:
        return None
    symbol, share_class = american.groups()
    spelled = symbol if share_class is None else f"{symbol}/{share_class}"
    return ListingQuery(spelled, exchange_code=_US_EXCHANGE_CODE)


def _judge(one: ListingIdentity, other: ListingIdentity) -> tuple[ListingMatch, ListingMatchReason | None]:
    """Compare two identities."""
    identities = (one, other)
    if any(not identity.share_class_figis for identity in identities):
        return ListingMatch.UNKNOWN, ListingMatchReason.TICKER_NOT_FOUND
    if any(len(identity.share_class_figis) > 1 for identity in identities):
        return ListingMatch.UNKNOWN, ListingMatchReason.SHARE_CLASS_AMBIGUOUS
    if one.share_class_figis == other.share_class_figis:
        return ListingMatch.SAME, None
    if all(identity.security_types and identity.security_types <= COMPANY_SHARE_TYPES for identity in identities):
        return ListingMatch.DIFFERENT, None
    return ListingMatch.UNKNOWN, ListingMatchReason.FUND_IDENTIFIERS_DIFFER


def match_listings(
    first: str,
    second: str,
    *,
    source: ListingIdentitySource,
    acquire: Callable[[], bool],
    clock: Callable[[], datetime] = utc_now,
) -> ListingMatchResult:
    """Return whether ``first`` and ``second``, two normalized tickers, are listings of one instrument.

    Args:
        first: One ticker.
        second: The other ticker.
        source: The identifier service; it is asked once, about both tickers.
        acquire: Takes a request slot of the service's limiter; ``False`` when none is free soon.
        clock: The time source of the answer.
    """
    queries = (listing_query(first), listing_query(second))

    def answered(answer: ListingMatch, reason: ListingMatchReason | None, *, asked: bool) -> ListingMatchResult:
        return ListingMatchResult(first, second, answer, reason, clock(), asked)

    wanted = [query for query in queries if query is not None]
    if len(wanted) != len(queries):
        return answered(ListingMatch.UNKNOWN, ListingMatchReason.TICKER_FORM_NOT_SUPPORTED, asked=False)
    if not acquire():
        return answered(ListingMatch.UNKNOWN, ListingMatchReason.SOURCE_BUSY, asked=False)
    try:
        one, other = source.identify(wanted)
    except FinancialProviderError as error:
        busy = error.kind is ProviderFailureKind.RATE_LIMITED
        reason = ListingMatchReason.SOURCE_BUSY if busy else ListingMatchReason.SOURCE_UNAVAILABLE
        return answered(ListingMatch.UNKNOWN, reason, asked=False)
    return answered(*_judge(one, other), asked=True)


__all__ = [
    "COMPANY_SHARE_TYPES",
    "LISTING_MATCH_REASON_TERMS",
    "LISTING_MATCH_TERMS",
    "ListingIdentity",
    "ListingIdentitySource",
    "ListingMatch",
    "ListingMatchReason",
    "ListingMatchResult",
    "ListingQuery",
    "listing_query",
    "match_listings",
]
