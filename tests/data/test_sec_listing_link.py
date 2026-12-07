"""A Canadian-listed ticker read as the SEC filer of the US listing of its share class."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.listing_link import (
    LINKED_TTL,
    NO_LINK_TTL,
    InMemoryListingLinkStore,
    ListingLinkOutcome,
    ListingLinkRecord,
    ListingLookup,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    CIK_SOURCE_FIGI_LINK,
    CIK_SOURCE_OVERRIDE,
    CIK_SOURCE_TICKER_FILE,
    SecEdgarFinancialFactsAdapter,
)
from tests.data.test_sec_ticker_identity import NOW, _ocf_request, _scope, _Sec, _submissions

_NUTRIEN = 1725964
_ATT = 732717
_FIGI = "BBG00JM9SM69"
_LINKED = ListingLookup(ListingLinkOutcome.LINKED, _FIGI, "NTR")


class _Source:
    """Answer each ticker from a table, or raise the given failure, and count the questions."""

    def __init__(self, answers: Mapping[str, ListingLookup] | None = None, failure: Exception | None = None) -> None:
        self.answers = dict(answers or {})
        self.failure = failure
        self.asked: list[str] = []

    def find(self, ticker: str) -> ListingLookup:
        self.asked.append(ticker)
        if self.failure is not None:
            raise self.failure
        return self.answers[ticker]


def _adapter(
    sec: _Sec,
    source: _Source,
    *,
    store: InMemoryListingLinkStore | None = None,
    overrides: Mapping[str, str] | None = None,
    now: datetime = NOW,
) -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=sec.json,
        cover_fetcher=sec.cover,
        clock=lambda: now,
        user_agent="Fixture Tester fixture@example.com",
        ticker_overrides=overrides,
        listing_source=source,
        listing_links=store,
    )


def _nutrien_sec(extra_rows: list[tuple[str, int]] | None = None) -> _Sec:
    return _Sec([("NTR", _NUTRIEN), *(extra_rows or [])], {_NUTRIEN: _submissions(_NUTRIEN)})


def _plain(notes: tuple[str, ...]) -> tuple[str, ...]:
    """Return the notes without the ones that say where the CIK came from."""
    return tuple(note for note in notes if not note.startswith(("cik_source", "listing_link_")))


def _missing(adapter: SecEdgarFinancialFactsAdapter, ticker: str) -> FinancialProviderError:
    """Return the failure that says no CIK could be named for the ticker."""
    snapshot = adapter.create_analysis_snapshot(subject_id=ticker, as_of=None)
    assert snapshot.missing_cik is not None
    return snapshot.missing_cik


def _facts(adapter: SecEdgarFinancialFactsAdapter, ticker: str) -> Any:
    with _scope(adapter, ticker=ticker):
        return adapter.fetch_facts(_ocf_request(ticker), effective_as_of=NOW)


def test_a_linked_ticker_gives_the_facts_of_an_override_and_says_it_was_linked() -> None:
    linked = _facts(_adapter(_nutrien_sec(), _Source({"NTR.TO": _LINKED})), "NTR.TO")
    declared = _facts(
        _adapter(_nutrien_sec(), _Source(), overrides={"NTR.TO": f"{_NUTRIEN:010d}"}),
        "NTR.TO",
    )

    assert linked
    assert [fact.value for fact in linked] == [fact.value for fact in declared]
    assert [_plain(fact.notes) for fact in linked] == [_plain(fact.notes) for fact in declared]
    assert all(fact.notes[-1] == "cik_source=override" for fact in declared)
    notes = linked[0].notes
    assert f"cik_source={CIK_SOURCE_FIGI_LINK}" in notes
    assert f"listing_link_share_class_figi={_FIGI}" in notes
    assert "listing_link_us_ticker=NTR" in notes
    assert f"listing_link_resolved_at={NOW.isoformat()}" in notes


def test_the_snapshot_of_a_linked_ticker_names_the_link_as_the_source_of_its_cik() -> None:
    adapter = _adapter(_nutrien_sec(), _Source({"NTR.TO": _LINKED}))
    snapshot = adapter.create_analysis_snapshot(subject_id="NTR.TO", as_of=None)
    assert snapshot.cik == f"{_NUTRIEN:010d}"
    assert snapshot.cik_source == CIK_SOURCE_FIGI_LINK


def test_a_fresh_record_is_used_without_asking_the_source_again() -> None:
    store = InMemoryListingLinkStore()
    first = _Source({"NTR.TO": _LINKED})
    _facts(_adapter(_nutrien_sec(), first, store=store), "NTR.TO")
    second = _Source()
    assert _facts(_adapter(_nutrien_sec(), second, store=store, now=NOW + timedelta(days=29)), "NTR.TO")
    assert first.asked == ["NTR.TO"]
    assert second.asked == []


def test_a_stale_link_is_asked_again_and_the_new_answer_is_kept() -> None:
    store = InMemoryListingLinkStore()
    _facts(_adapter(_nutrien_sec(), _Source({"NTR.TO": _LINKED}), store=store), "NTR.TO")
    later = NOW + LINKED_TTL + timedelta(seconds=1)
    source = _Source({"NTR.TO": _LINKED})
    _facts(_adapter(_nutrien_sec(), source, store=store, now=later), "NTR.TO")
    assert source.asked == ["NTR.TO"]
    record = store.current("NTR.TO")
    assert record is not None
    assert record.resolved_at == later


def test_the_answer_that_there_is_no_link_is_reused_for_a_day_and_then_asked_again() -> None:
    store = InMemoryListingLinkStore()
    none = ListingLookup(ListingLinkOutcome.NO_US_LISTING, _FIGI)
    first = _Source({"NTR.TO": none})
    assert _missing(_adapter(_nutrien_sec(), first, store=store), "NTR.TO") is not None
    soon = _Source()
    assert _missing(_adapter(_nutrien_sec(), soon, store=store, now=NOW + timedelta(hours=23)), "NTR.TO") is not None
    assert soon.asked == []
    next_day = _Source({"NTR.TO": _LINKED})
    assert _facts(_adapter(_nutrien_sec(), next_day, store=store, now=NOW + NO_LINK_TTL), "NTR.TO")
    assert next_day.asked == ["NTR.TO"]


def test_an_override_and_a_ticker_in_sec_s_list_never_reach_the_source() -> None:
    source = _Source()
    sec = _Sec([("NTR", _NUTRIEN), ("NTR.TO", _NUTRIEN)], {_NUTRIEN: _submissions(_NUTRIEN)})
    assert _facts(_adapter(sec, source), "NTR.TO")
    assert _facts(_adapter(_nutrien_sec(), source), "NTR")
    assert _facts(_adapter(_nutrien_sec(), source, overrides={"NTR.TO": f"{_NUTRIEN:010d}"}), "NTR.TO")
    assert source.asked == []


def test_a_ticker_that_is_not_a_canadian_listing_is_not_looked_up_and_keeps_its_message() -> None:
    source = _Source()
    assert "no CIK mapping" in str(_missing(_adapter(_nutrien_sec(), source), "ABCD"))
    assert source.asked == []


def test_toronto_t_is_never_read_as_the_american_company_with_that_ticker() -> None:
    sec = _Sec([("T", _ATT), ("TU", 868675)], {_ATT: _submissions(_ATT), 868675: _submissions(868675)})
    adapter = _adapter(sec, _Source({"T.TO": ListingLookup(ListingLinkOutcome.LINKED, "BBG001S60K53", "TU")}))
    snapshot = adapter.create_analysis_snapshot(subject_id="T.TO", as_of=None)
    assert snapshot.cik == f"{868675:010d}"
    assert not any(f"CIK{_ATT:010d}" in url for url in sec.urls)


_NO_FILER_TEXT = (
    "This application reads company statements from SEC filings only. "
    "A company that files only in Canada is not supported."
)


@pytest.mark.parametrize(
    ("lookup", "detail", "no_filer"),
    [
        (ListingLookup(ListingLinkOutcome.TICKER_NOT_FOUND), "OpenFIGI knows no common stock under NTR.TO.", False),
        (
            ListingLookup(ListingLinkOutcome.SHARE_CLASS_AMBIGUOUS),
            "OpenFIGI gives NTR.TO more than one share class.",
            False,
        ),
        (
            ListingLookup(ListingLinkOutcome.NO_US_LISTING, _FIGI),
            f"OpenFIGI shows no US listing of the share class of NTR.TO ({_FIGI}).",
            True,
        ),
        (
            ListingLookup(ListingLinkOutcome.US_LISTING_AMBIGUOUS, _FIGI),
            f"OpenFIGI shows more than one US listing of the share class of NTR.TO ({_FIGI}).",
            False,
        ),
        (
            ListingLookup(ListingLinkOutcome.LINKED, _FIGI, "CDNAF"),
            "its US listing CDNAF is not in SEC EDGAR's ticker list.",
            True,
        ),
    ],
)
def test_an_unlinked_ticker_says_why_and_offers_the_override_file_only_where_it_can_help(
    lookup: ListingLookup, detail: str, no_filer: bool
) -> None:
    store = InMemoryListingLinkStore()
    adapter = _adapter(_nutrien_sec(), _Source({"NTR.TO": lookup}), store=store)
    error = _missing(adapter, "NTR.TO")
    assert error.kind is ProviderFailureKind.NO_DATA
    assert error.message_is_shown
    assert error.ticker_unlisted
    message = str(error)
    assert message.startswith("SEC EDGAR's ticker list does not include NTR.TO, and NTR.TO could not be linked")
    assert detail in message
    if no_filer:
        assert message.endswith(_NO_FILER_TEXT)
        assert "providers/sec_edgar.toml" not in message
        assert "ticker_overrides" not in message
    else:
        assert _NO_FILER_TEXT not in message
        assert "providers/sec_edgar.toml" in message
        assert "[ticker_overrides] NTR.TO = <cik>" in message
    record = store.current("NTR.TO")
    assert record is not None
    assert record.cik is None


def test_a_us_ticker_that_sec_lists_under_two_ciks_is_not_linked() -> None:
    sec = _Sec([("NTR", _NUTRIEN), ("NTR", 42)], {_NUTRIEN: _submissions(_NUTRIEN)})
    store = InMemoryListingLinkStore()
    adapter = _adapter(sec, _Source({"NTR.TO": _LINKED}), store=store)
    assert "names its US listing NTR under more than one CIK" in str(_missing(adapter, "NTR.TO"))
    record = store.current("NTR.TO")
    assert record is not None
    assert record.outcome is ListingLinkOutcome.SEC_FILER_AMBIGUOUS


def test_lists_ticker_is_true_for_a_linked_ticker_and_false_for_an_unlinked_one() -> None:
    adapter = _adapter(
        _nutrien_sec(),
        _Source({"NTR.TO": _LINKED, "XYZ.TO": ListingLookup(ListingLinkOutcome.TICKER_NOT_FOUND)}),
    )
    assert adapter.lists_ticker("NTR.TO")
    assert not adapter.lists_ticker("XYZ.TO")
    assert not adapter.lists_ticker("ABCD")
    assert adapter.lists_ticker("NTR")


def test_a_source_failure_propagates_and_stores_nothing() -> None:
    store = InMemoryListingLinkStore()
    failure = FinancialProviderError("down", kind=ProviderFailureKind.UNREACHABLE, provider_id="openfigi")
    adapter = _adapter(_nutrien_sec(), _Source(failure=failure), store=store)
    with pytest.raises(FinancialProviderError) as caught:
        adapter.lists_ticker("NTR.TO")
    assert caught.value is failure
    assert store.current("NTR.TO") is None


def test_a_link_to_a_cik_sec_has_no_data_for_is_a_no_data_failure_that_names_the_link() -> None:
    sec = _Sec([("NTR", _NUTRIEN)], {})
    adapter = _adapter(sec, _Source({"NTR.TO": _LINKED}))
    with pytest.raises(FinancialProviderError) as caught:
        adapter.create_analysis_snapshot(subject_id="NTR.TO", as_of=None)
    assert caught.value.kind is ProviderFailureKind.NO_DATA
    assert "The link of NTR.TO to its US listing names a CIK" in str(caught.value)


def test_a_ticker_in_sec_s_list_says_the_ticker_file_is_its_source() -> None:
    adapter = _adapter(_nutrien_sec(), _Source())
    assert adapter.create_analysis_snapshot(subject_id="NTR", as_of=None).cik_source == CIK_SOURCE_TICKER_FILE
    declared = _adapter(_nutrien_sec(), _Source(), overrides={"NTR.TO": f"{_NUTRIEN:010d}"})
    assert declared.create_analysis_snapshot(subject_id="NTR.TO", as_of=None).cik_source == CIK_SOURCE_OVERRIDE


def test_a_record_the_store_holds_is_the_one_used() -> None:
    store = InMemoryListingLinkStore()
    store.put(ListingLinkRecord("NTR.TO", ListingLinkOutcome.LINKED, NOW, f"{_NUTRIEN:010d}", _FIGI, "NTR"))
    source = _Source()
    assert (
        _adapter(_nutrien_sec(), source, store=store).create_analysis_snapshot(subject_id="NTR.TO", as_of=None).cik
        == f"{_NUTRIEN:010d}"
    )
    assert source.asked == []


def test_the_default_store_keeps_an_answer_for_the_adapter_that_asked() -> None:
    source = _Source({"NTR.TO": _LINKED})
    adapter = _adapter(_nutrien_sec(), source)
    adapter.lists_ticker("NTR.TO")
    adapter.lists_ticker("NTR.TO")
    assert source.asked == ["NTR.TO"]


def test_the_sec_adapter_without_a_source_is_as_it_was() -> None:
    sec = _nutrien_sec()
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=sec.json,
        cover_fetcher=sec.cover,
        clock=lambda: NOW,
        user_agent="Fixture Tester fixture@example.com",
    )
    assert not adapter.lists_ticker("NTR.TO")
    assert UTC is not None
