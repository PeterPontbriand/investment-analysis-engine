"""The listing match judgement and its OpenFIGI request, with identities shaped as the live service gave them."""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.listing_match import (
    ListingMatch,
    ListingMatchReason,
    ListingMatchResult,
    ListingQuery,
    listing_query,
    match_listings,
)
from investment_analysis_engine.data.openfigi.client import OpenFigiClient

NOW = datetime(2026, 12, 29, tzinfo=UTC)
FUND = "Mutual Fund"
SHARE = "Common Stock"


class Service:
    """Answer each job from a table of (share-class identifier, security type) rows; record every body sent."""

    def __init__(self, table: Mapping[str, Sequence[tuple[str, str]]], *, fail: ProviderFailureKind | None = None):
        """Hold the table, and the failure to raise instead of answering, if any."""
        self.table = table
        self.fail = fail
        self.sent: list[Any] = []

    def __call__(self, url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:
        assert url.endswith("/mapping")
        assert "User-Agent" in headers
        self.sent.append(body)
        if self.fail is not None:
            raise FinancialProviderError("down", kind=self.fail, provider_id=provider_id)
        assert isinstance(body, list)
        return [
            {"data": [{"shareClassFIGI": figi, "securityType2": kind} for figi, kind in self.table[job["idValue"]]]}
            if job["idValue"] in self.table
            else {"warning": "No identifier found."}
            for job in body
        ]


def judge(first: str, second: str, service: Service, *, free: bool = True) -> ListingMatchResult:
    return match_listings(first, second, source=OpenFigiClient(poster=service), acquire=lambda: free, clock=lambda: NOW)


@pytest.mark.parametrize(
    ("ticker", "query"),
    [
        ("NTR", ListingQuery("NTR", exchange_code="US")),
        ("BRK-B", ListingQuery("BRK/B", exchange_code="US")),
        ("DLR.TO", ListingQuery("DLR", mic_code="XTSE")),
        ("DLR-U.TO", ListingQuery("DLR/U", mic_code="XTSE")),
        ("REI-UN.TO", ListingQuery("REI-U", mic_code="XTSE")),
        ("ADK.V", ListingQuery("ADK", mic_code="XTSX")),
        ("DLR.U", None),
        ("BP.L", None),
        ("ENB-PA.TO", None),
    ],
)
def test_a_ticker_is_spelled_as_the_service_spells_it(ticker: str, query: ListingQuery | None) -> None:
    assert listing_query(ticker) == query


def test_one_identifier_for_both_tickers_is_same_in_one_request() -> None:
    service = Service({"DLR": [("F1", FUND)], "DLR/U": [("F1", FUND)]})

    result = judge("DLR.TO", "DLR-U.TO", service)

    assert (result.answer, result.reason, result.asked) == (ListingMatch.SAME, None, True)
    assert service.sent == [
        [
            {"idType": "TICKER", "idValue": "DLR", "micCode": "XTSE"},
            {"idType": "TICKER", "idValue": "DLR/U", "micCode": "XTSE"},
        ]
    ]


@pytest.mark.parametrize("kinds", [(SHARE, SHARE), ("Depositary Receipt", SHARE)])
def test_differing_identifiers_of_company_shares_are_different(kinds: tuple[str, str]) -> None:
    service = Service({"AAA": [("F1", kinds[0])], "BBB": [("F2", kinds[1])]})

    assert judge("AAA", "BBB", service).answer is ListingMatch.DIFFERENT


@pytest.mark.parametrize(
    ("table", "reason"),
    [
        ({"AAA": [("F1", FUND)], "BBB": [("F2", FUND)]}, ListingMatchReason.FUND_IDENTIFIERS_DIFFER),
        ({"AAA": [("F1", SHARE)], "BBB": [("F2", "REIT")]}, ListingMatchReason.FUND_IDENTIFIERS_DIFFER),
        ({"AAA": [("F1", SHARE)]}, ListingMatchReason.TICKER_NOT_FOUND),
        ({"AAA": [("F1", SHARE), ("F3", SHARE)], "BBB": [("F1", SHARE)]}, ListingMatchReason.SHARE_CLASS_AMBIGUOUS),
    ],
)
def test_a_doubtful_case_is_unknown_with_its_reason(
    table: dict[str, list[tuple[str, str]]], reason: ListingMatchReason
) -> None:
    result = judge("AAA", "BBB", Service(table))

    assert (result.answer, result.reason) == (ListingMatch.UNKNOWN, reason)


@pytest.mark.parametrize(
    ("kind", "reason"),
    [
        (ProviderFailureKind.UNREACHABLE, ListingMatchReason.SOURCE_UNAVAILABLE),
        (ProviderFailureKind.RATE_LIMITED, ListingMatchReason.SOURCE_BUSY),
    ],
)
def test_a_source_that_fails_is_unknown(kind: ProviderFailureKind, reason: ListingMatchReason) -> None:
    result = judge("AAA", "BBB", Service({}, fail=kind))

    assert (result.answer, result.reason, result.asked) == (ListingMatch.UNKNOWN, reason, False)


def test_no_request_is_sent_without_a_free_slot_or_for_an_unsupported_form() -> None:
    service = Service({})

    assert judge("AAA", "BBB", service, free=False).reason is ListingMatchReason.SOURCE_BUSY
    assert judge("AAA", "BP.L", service).reason is ListingMatchReason.TICKER_FORM_NOT_SUPPORTED
    assert service.sent == []
