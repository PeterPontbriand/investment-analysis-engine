"""The cover listing check of a Canadian-listed ticker linked to a US listing: read under the linked US ticker."""

from collections.abc import Mapping
from datetime import UTC, datetime

from investment_analysis_engine.analysis.shared.market_cap import listing_check_from_resolution
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.listing_link import ListingLinkOutcome, ListingLookup
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CoverListingRequest,
    CoverReaderPolicy,
    ListingResolution,
    SecurityKind,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from tests._sec_ticker_file import one_row_file

COVERS = PACKAGE_ROOT / "evaluation" / "fixtures" / "sec_edgar" / "cover_pages"
NOW = datetime(2026, 10, 27, 12, tzinfo=UTC)
_ACCESSION = "0001628280-26-003942"
_ACCEPTED = "2026-01-29T00:13:46.000Z"
_URL = "https://www.sec.gov/Archives/edgar/data/1326801/000162828026003942/R1.htm"
_LINKED = "META.TO"
"""A synthetic Canadian listing, linked in these tests to the US ticker on the captured cover."""


class _Listing:
    """Answer every Canadian ticker with one fixed lookup."""

    def __init__(self, lookup: ListingLookup) -> None:
        self.lookup = lookup

    def find(self, ticker: str) -> ListingLookup:  # noqa: ARG002
        return self.lookup


class _Sec:
    """Serve one registrant's submissions and its captured latest annual cover."""

    def __init__(self, cover: str | None = None) -> None:
        self.cover_text = cover if cover is not None else (COVERS / "meta_fy2025.r1.htm").read_text(encoding="utf-8")
        self.cover_urls: list[str] = []

    def json(self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str) -> object:  # noqa: ARG002
        if url.endswith("company_tickers_exchange.json"):
            return one_row_file(cik=1326801, ticker="META", name="Meta Platforms, Inc.")
        if "/companyfacts/" in url:
            return {"cik": 1326801, "entityName": "Meta", "facts": {"us-gaap": {}}}
        return {
            "tickers": ["META"],
            "filings": {
                "recent": {
                    "accessionNumber": [_ACCESSION],
                    "form": ["10-K"],
                    "filingDate": [_ACCEPTED[:10]],
                    "acceptanceDateTime": [_ACCEPTED],
                    "primaryDocument": ["a.htm"],
                }
            },
        }

    def cover(
        self,
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG002
        policy: CoverReaderPolicy,  # noqa: ARG002
        not_found: ProviderFailureKind,
        provider_id: str,
    ) -> str:
        self.cover_urls.append(url)
        if url != _URL:
            raise FinancialProviderError("gone", kind=not_found, provider_id=provider_id)
        return self.cover_text


def _resolve(sec: _Sec, ticker: str, lookup: ListingLookup | None = None) -> ListingResolution:
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=sec.json,
        cover_fetcher=sec.cover,
        clock=lambda: NOW,
        user_agent="Fixture Tester fixture@example.com",
        listing_source=_Listing(lookup or ListingLookup(ListingLinkOutcome.LINKED, "BBG000MM2P62", "META")),
    )
    with adapter.analysis_scope(subject_id=ticker, provider_id=SEC_PROVIDER_ID, as_of=None):
        return adapter.resolve_cover_listing(CoverListingRequest(ticker, SEC_PROVIDER_ID))


def test_a_linked_canadian_ticker_is_affirmed_through_its_us_ticker_on_the_cover() -> None:
    sec = _Sec()
    resolution = _resolve(sec, _LINKED)

    assert resolution.evidence is not None
    assert resolution.evidence.kind is SecurityKind.SHARE
    assert (resolution.evidence.ticker, resolution.evidence.linked_us_ticker) == (_LINKED, "META")
    assert sec.cover_urls == [_URL]
    check = listing_check_from_resolution(resolution)
    assert check.affirmed
    assert (check.accession, check.linked_us_ticker) == (_ACCESSION, "META")


def test_a_direct_us_ticker_names_no_linked_ticker() -> None:
    resolution = _resolve(_Sec(), "META")

    assert resolution.evidence is not None
    assert (resolution.evidence.ticker, resolution.evidence.linked_us_ticker) == ("META", None)
    assert listing_check_from_resolution(resolution).linked_us_ticker is None


def test_a_cover_without_the_linked_us_ticker_refuses_and_names_both_tickers() -> None:
    sec = _Sec()
    sec.cover_text = sec.cover_text.replace(">META<", ">OTHER<")
    check = listing_check_from_resolution(_resolve(sec, _LINKED))

    assert not check.affirmed
    assert check.reason_code is ReasonCode.MISSING_FACT
    assert (
        check.reason
        == f"The cover of {_ACCESSION} does not list META, the linked US listing of {_LINKED}, under this CIK."
    )


def test_a_canadian_ticker_without_a_link_has_no_cover_to_read() -> None:
    resolution = _resolve(_Sec(), _LINKED, ListingLookup(ListingLinkOutcome.TICKER_NOT_FOUND))

    assert resolution.evidence is None
    assert not listing_check_from_resolution(resolution).affirmed
