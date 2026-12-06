"""The OpenFIGI reader, against answers shaped as the live service gave them in the CAN.1 capture."""

from collections.abc import Mapping
from typing import Any

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.listing_link import ListingLinkOutcome
from investment_analysis_engine.data.openfigi.client import OPENFIGI_PROVIDER_ID, OpenFigiClient


def _listing(ticker: str, exchange: str, figi: str) -> dict[str, str]:
    return {
        "ticker": ticker,
        "exchCode": exchange,
        "shareClassFIGI": figi,
        "name": "X",
        "securityType2": "Common Stock",
    }


class _Service:
    """Answer the two kinds of job from a table of venue tickers and share classes; record every body sent."""

    def __init__(self, classes: Mapping[str, list[dict[str, str]]], *, venue: Mapping[tuple[str, str], Any]) -> None:
        self.classes = classes
        self.venue = venue
        self.sent: list[Any] = []

    def __call__(self, url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:
        assert url == "https://api.openfigi.com/v3/mapping"
        assert provider_id == OPENFIGI_PROVIDER_ID
        assert set(headers) <= {"User-Agent", "Accept"}
        self.sent.append(body)
        assert isinstance(body, list)
        assert len(body) == 1
        job = body[0]
        if job["idType"] == "TICKER":
            return [self.venue.get((job["idValue"], job["micCode"]), {"warning": "No identifier found."})]
        return [{"data": self.classes[job["idValue"]]}]


_NTR = _listing("NTR", "CT", "BBG00JM9SM69")
_NTR_CLASS = [
    _NTR,
    _listing("NTR", "US", "BBG00JM9SM69"),
    _listing("NTR", "UN", "BBG00JM9SM69"),
    _listing("N7T", "GR", "BBG00JM9SM69"),
]


def test_the_us_listing_of_the_share_class_is_the_one_on_the_us_composite() -> None:
    service = _Service({"BBG00JM9SM69": _NTR_CLASS}, venue={("NTR", "XTSE"): {"data": [_NTR]}})
    lookup = OpenFigiClient(poster=service).find("NTR.TO")
    assert lookup.outcome is ListingLinkOutcome.LINKED
    assert (lookup.share_class_figi, lookup.us_ticker) == ("BBG00JM9SM69", "NTR")
    assert service.sent[0] == [
        {"idType": "TICKER", "idValue": "NTR", "micCode": "XTSE", "securityType2": "Common Stock"}
    ]
    assert service.sent[1] == [{"idType": "ID_BB_GLOBAL_SHARE_CLASS_LEVEL", "idValue": "BBG00JM9SM69"}]


@pytest.mark.parametrize(
    ("ticker", "venue_ticker", "mic", "canadian", "us"),
    [
        ("CNR.TO", "CNR", "XTSE", _listing("CNR", "CT", "BBG001S8WVQ7"), "CNI"),
        ("T.TO", "T", "XTSE", _listing("T", "CT", "BBG001S60K53"), "TU"),
        ("TECK-B.TO", "TECK/B", "XTSE", _listing("TECK/B", "CT", "BBG001S60LH8"), "TECK"),
        ("ADK.V", "ADK", "XTSX", _listing("ADK", "CV", "BBG001S5NM65"), "DGNOF"),
    ],
)
def test_the_us_ticker_may_differ_from_the_canadian_one(
    ticker: str, venue_ticker: str, mic: str, canadian: dict[str, str], us: str
) -> None:
    figi = canadian["shareClassFIGI"]
    service = _Service(
        {figi: [canadian, _listing(us, "US", figi), _listing(us, "UA", figi)]},
        venue={(venue_ticker, mic): {"data": [canadian]}},
    )
    lookup = OpenFigiClient(poster=service).find(ticker)
    assert (lookup.outcome, lookup.us_ticker) == (ListingLinkOutcome.LINKED, us)


def test_a_ticker_the_service_does_not_know_is_not_found_and_the_class_is_not_asked() -> None:
    service = _Service({}, venue={})
    lookup = OpenFigiClient(poster=service).find("NTR.TO")
    assert lookup.outcome is ListingLinkOutcome.TICKER_NOT_FOUND
    assert len(service.sent) == 1


def test_two_share_classes_for_one_ticker_are_ambiguous() -> None:
    other = _listing("NTR", "CT", "BBG000000002")
    service = _Service({}, venue={("NTR", "XTSE"): {"data": [_NTR, other]}})
    assert OpenFigiClient(poster=service).find("NTR.TO").outcome is ListingLinkOutcome.SHARE_CLASS_AMBIGUOUS


def test_a_share_class_with_no_us_composite_listing_has_no_us_listing() -> None:
    canadian = _listing("CYX/H", "CV", "BBG001S5YJ06")
    service = _Service(
        {"BBG001S5YJ06": [canadian, _listing("CLYXF", "UV", "BBG001S5YJ06")]},
        venue={("CYX/H", "XTSX"): {"data": [canadian]}},
    )
    lookup = OpenFigiClient(poster=service).find("CYX-H.V")
    assert (lookup.outcome, lookup.share_class_figi) == (ListingLinkOutcome.NO_US_LISTING, "BBG001S5YJ06")
    assert lookup.us_ticker is None


def test_two_different_us_tickers_for_one_share_class_are_ambiguous() -> None:
    service = _Service(
        {"BBG00JM9SM69": [_NTR, _listing("NTR", "US", "BBG00JM9SM69"), _listing("NTRX", "US", "BBG00JM9SM69")]},
        venue={("NTR", "XTSE"): {"data": [_NTR]}},
    )
    lookup = OpenFigiClient(poster=service).find("NTR.TO")
    assert lookup.outcome is ListingLinkOutcome.US_LISTING_AMBIGUOUS
    assert lookup.share_class_figi == "BBG00JM9SM69"


@pytest.mark.parametrize(
    "answer",
    [
        {"error": "Invalid idValue format."},
        {"data": "not a list"},
        {"data": [{"ticker": "NTR", "exchCode": "CT"}]},
        {"data": [None]},
    ],
)
def test_an_answer_in_another_shape_is_an_unexpected_response(answer: dict[str, Any]) -> None:
    service = _Service({}, venue={("NTR", "XTSE"): answer})
    with pytest.raises(FinancialProviderError) as caught:
        OpenFigiClient(poster=service).find("NTR.TO")
    assert caught.value.kind is ProviderFailureKind.UNEXPECTED_RESPONSE
    assert caught.value.provider_id == OPENFIGI_PROVIDER_ID


def test_an_answer_that_is_not_a_list_of_one_item_is_an_unexpected_response() -> None:
    def poster(url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:  # noqa: ARG001
        return {"data": []}

    with pytest.raises(FinancialProviderError) as caught:
        OpenFigiClient(poster=poster).find("NTR.TO")
    assert caught.value.kind is ProviderFailureKind.UNEXPECTED_RESPONSE


def test_a_transport_failure_propagates_unchanged() -> None:
    def poster(url: str, body: object, *, headers: Mapping[str, str], provider_id: str) -> object:  # noqa: ARG001
        raise FinancialProviderError("slow", kind=ProviderFailureKind.RATE_LIMITED, provider_id=provider_id)

    with pytest.raises(FinancialProviderError) as caught:
        OpenFigiClient(poster=poster).find("NTR.TO")
    assert caught.value.kind is ProviderFailureKind.RATE_LIMITED


def test_a_ticker_that_is_not_a_canadian_listing_is_refused() -> None:
    with pytest.raises(ValueError, match="not a Canadian-listed ticker"):
        OpenFigiClient(poster=_Service({}, venue={})).find("NTR")
