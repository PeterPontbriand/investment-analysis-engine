"""The vocabulary of a Canadian listing link: the ticker forms looked up, the freshness rule and the records."""

from datetime import UTC, datetime, timedelta

import pytest

from investment_analysis_engine.data.listing_link import (
    LINKED_TTL,
    NO_LINK_TTL,
    InMemoryListingLinkStore,
    ListingLinkOutcome,
    ListingLinkRecord,
    is_fresh,
    venue_request,
)

NOW = datetime(2026, 12, 6, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("ticker", "expected"),
    [
        ("NTR.TO", ("NTR", "XTSE")),
        ("ntr.to", ("NTR", "XTSE")),
        ("TECK-B.TO", ("TECK/B", "XTSE")),
        ("CNR.TO", ("CNR", "XTSE")),
        ("ADK.V", ("ADK", "XTSX")),
        ("GRGD.NE", ("GRGD", "NEOE")),
        ("RFR.CN", ("RFR", "XCNQ")),
    ],
)
def test_a_canadian_ticker_is_written_for_the_identifier_service(ticker: str, expected: tuple[str, str]) -> None:
    assert venue_request(ticker) == expected


@pytest.mark.parametrize("ticker", ["NTR", "T", "BIP-UN.TO", "NTR.L", "BRK.B", "TECK-BB.TO", "-B.TO", ".TO", ""])
def test_any_other_form_is_never_looked_up(ticker: str) -> None:
    assert venue_request(ticker) is None


def _record(outcome: ListingLinkOutcome, resolved_at: datetime) -> ListingLinkRecord:
    if outcome is ListingLinkOutcome.LINKED:
        return ListingLinkRecord("NTR.TO", outcome, resolved_at, "0001725964", "BBG00JM9SM69", "NTR")
    return ListingLinkRecord("NTR.TO", outcome, resolved_at)


def test_a_link_is_fresh_for_thirty_days_and_a_missing_link_for_one() -> None:
    linked = _record(ListingLinkOutcome.LINKED, NOW)
    none = _record(ListingLinkOutcome.NO_US_LISTING, NOW)
    assert is_fresh(linked, NOW + LINKED_TTL - timedelta(seconds=1))
    assert not is_fresh(linked, NOW + LINKED_TTL)
    assert is_fresh(none, NOW + NO_LINK_TTL - timedelta(seconds=1))
    assert not is_fresh(none, NOW + NO_LINK_TTL)


def test_a_record_holds_a_cik_exactly_when_it_is_linked() -> None:
    with pytest.raises(ValueError, match="CIK"):
        ListingLinkRecord("NTR.TO", ListingLinkOutcome.LINKED, NOW, share_class_figi="BBG00JM9SM69", us_ticker="NTR")
    with pytest.raises(ValueError, match="CIK"):
        ListingLinkRecord("NTR.TO", ListingLinkOutcome.NO_US_LISTING, NOW, cik="0001725964")
    with pytest.raises(ValueError, match="FIGI"):
        ListingLinkRecord("NTR.TO", ListingLinkOutcome.LINKED, NOW, cik="0001725964")
    with pytest.raises(ValueError, match="timezone"):
        ListingLinkRecord("NTR.TO", ListingLinkOutcome.NO_US_LISTING, datetime(2026, 12, 6, 12))


def test_the_in_memory_store_holds_the_latest_record_of_a_ticker() -> None:
    store = InMemoryListingLinkStore()
    assert store.current("NTR.TO") is None
    first = _record(ListingLinkOutcome.NO_US_LISTING, NOW)
    second = _record(ListingLinkOutcome.LINKED, NOW + timedelta(hours=1))
    store.put(first)
    store.put(second)
    assert store.current("NTR.TO") == second
