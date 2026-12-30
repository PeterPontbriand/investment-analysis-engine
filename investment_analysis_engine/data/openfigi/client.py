"""Read share-class identifiers from OpenFIGI.

To compare two tickers, one request asks for both. To find the US listing of a Canadian ticker's share class, two
requests are made per ticker. The first asks for the ticker on its venue and gets the share-class FIGI, the identifier
that every listing of one share class carries. The second asks for every listing of that share class and takes the one
whose exchange code is ``US``, the US composite listing. Only the ticker, the venue code and the security type are
sent, with a generic client name: nothing about the user.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.http_json import JsonPoster, post_json
from investment_analysis_engine.data.listing_link import ListingLinkOutcome, ListingLookup, venue_request
from investment_analysis_engine.data.listing_match import ListingIdentity, ListingQuery

OPENFIGI_PROVIDER_ID: Final = "openfigi"
_MAPPING_URL: Final = "https://api.openfigi.com/v3/mapping"
_HEADERS: Final = {"User-Agent": "investment-analysis-engine", "Accept": "application/json"}
_US_COMPOSITE_EXCHANGE_CODE: Final = "US"
OPENFIGI_REQUESTS_PER_SECOND: Final = 20 / 60
"""The rate the engine sends at: OpenFIGI allows 25 mapping requests a minute without a key."""


def _unexpected(message: str) -> FinancialProviderError:
    """Return the failure for an answer that does not have the documented shape."""
    return FinancialProviderError(
        f"OpenFIGI's answer was not in the expected form: {message}.",
        kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
        provider_id=OPENFIGI_PROVIDER_ID,
    )


def _items(answer: object, jobs: int) -> Sequence[Mapping[str, object]]:
    """Return the items of an answer that must hold one item for each job."""
    if not isinstance(answer, list) or len(answer) != jobs or not all(isinstance(item, Mapping) for item in answer):
        raise _unexpected(f"a request of {jobs} must be answered by a list of as many items")
    return answer


def _listings(item: Mapping[str, object]) -> tuple[Sequence[Mapping[str, object]], bool]:
    """Return the listings of one job's answer and whether the service reported no identifier for the job."""
    if "error" in item:
        raise _unexpected(f"the service reported an error ({item['error']})")
    data = item.get("data")
    if data is None:
        return (), True
    if not isinstance(data, list) or not all(isinstance(entry, Mapping) for entry in data):
        raise _unexpected("the listings were not a list of objects")
    return data, False


def _identity(item: Mapping[str, object]) -> ListingIdentity:
    """Return the share-class identifiers and security types of one job's listings; a missing field adds none."""
    listings, _ = _listings(item)

    def texts(key: str) -> frozenset[str]:
        values = (entry.get(key) for entry in listings)
        return frozenset(value.strip() for value in values if isinstance(value, str) and value.strip())

    figis = texts("shareClassFIGI")
    types = texts("securityType2")
    complete = all(isinstance(entry.get("securityType2"), str) for entry in listings)
    return ListingIdentity(figis, types if complete else frozenset())


class OpenFigiClient:
    """Read share-class FIGIs and US listings from OpenFIGI, without a key."""

    def __init__(self, *, poster: JsonPoster = post_json) -> None:
        """Take the transport; the default makes real requests."""
        self._post = poster

    def find(self, ticker: str) -> ListingLookup:
        """Return what OpenFIGI says about a Canadian-listed ``ticker``.

        Raises:
            ValueError: If ``ticker`` is not a form that :func:`venue_request` accepts.
            FinancialProviderError: If OpenFIGI cannot be reached, refuses the request or answers in another shape.
        """
        request = venue_request(ticker)
        if request is None:
            raise ValueError(f"{ticker!r} is not a Canadian-listed ticker.")
        spelled, venue = request
        job = {"idType": "TICKER", "idValue": spelled, "micCode": venue, "securityType2": "Common Stock"}
        listings, none_found = self._ask(job)
        figis = {self._text(entry, "shareClassFIGI") for entry in listings}
        if none_found or not figis:
            return ListingLookup(ListingLinkOutcome.TICKER_NOT_FOUND)
        if len(figis) > 1:
            return ListingLookup(ListingLinkOutcome.SHARE_CLASS_AMBIGUOUS)
        figi = next(iter(figis))
        class_listings, _ = self._ask({"idType": "ID_BB_GLOBAL_SHARE_CLASS_LEVEL", "idValue": figi})
        us_tickers = {
            self._text(entry, "ticker")
            for entry in class_listings
            if entry.get("exchCode") == _US_COMPOSITE_EXCHANGE_CODE
        }
        if not us_tickers:
            return ListingLookup(ListingLinkOutcome.NO_US_LISTING, share_class_figi=figi)
        if len(us_tickers) > 1:
            return ListingLookup(ListingLinkOutcome.US_LISTING_AMBIGUOUS, share_class_figi=figi)
        return ListingLookup(ListingLinkOutcome.LINKED, share_class_figi=figi, us_ticker=next(iter(us_tickers)))

    def identify(self, queries: Sequence[ListingQuery]) -> Sequence[ListingIdentity]:
        """Return the identity of each query, asked in one request and not filtered by security type.

        Raises:
            FinancialProviderError: If OpenFIGI cannot be reached, refuses the request or answers in another shape.
        """
        jobs = [
            {"idType": "TICKER", "idValue": query.symbol}
            | ({"micCode": query.mic_code} if query.mic_code else {})
            | ({"exchCode": query.exchange_code} if query.exchange_code else {})
            for query in queries
        ]
        return tuple(_identity(item) for item in _items(self._send(jobs), len(jobs)))

    def _send(self, jobs: Sequence[Mapping[str, str]]) -> object:
        """Send mapping jobs and return the decoded answer."""
        return self._post(_MAPPING_URL, list(jobs), headers=_HEADERS, provider_id=OPENFIGI_PROVIDER_ID)

    def _ask(self, job: Mapping[str, str]) -> tuple[Sequence[Mapping[str, object]], bool]:
        """Send one mapping job and return its listings and whether the service found no identifier."""
        return _listings(_items(self._send([job]), 1)[0])

    @staticmethod
    def _text(entry: Mapping[str, object], key: str) -> str:
        """Return a required non-empty text field of a listing."""
        value = entry.get(key)
        if not isinstance(value, str) or not value.strip():
            raise _unexpected(f"a listing has no {key}")
        return value.strip()


__all__ = ["OPENFIGI_PROVIDER_ID", "OPENFIGI_REQUESTS_PER_SECOND", "OpenFigiClient"]
