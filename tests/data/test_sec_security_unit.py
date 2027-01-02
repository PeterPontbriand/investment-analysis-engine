"""Synthetic filing shapes for source-unit validation; no downloaded filings."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind, ProviderFailureRecord
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, complete_security_unit_profile
from investment_analysis_engine.data.listing_link import ListingLinkOutcome, ListingLookup
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy, fetch_filing, filing_url
from investment_analysis_engine.data.sec_edgar.financial_facts import SecEdgarFinancialFactsAdapter
from investment_analysis_engine.data.sec_edgar.security_unit import (
    LINKED_LISTING_MAPPING_ID,
    MAPPING_ID,
    UnitMappingError,
    parse_unit_document,
    source_accession,
)
from investment_analysis_engine.data.security_identity import SecurityIdentity
from investment_analysis_engine.data.security_unit import (
    SecurityUnitRequest,
    SecurityUnitResolution,
    SecurityUnitResolutionReason,
)
from tests._sec_ticker_file import one_row_file

NOW = datetime(2026, 9, 9, tzinfo=UTC)
ACCESSION = "0001628280-26-010047"


def filing_markup() -> str:
    """Return a reduced synthetic KO-shaped filing, including a debt registration."""
    contexts = []
    facts = []
    for year, eps in ((2023, 2), (2024, 3), (2025, 4)):
        contexts.append(
            f'<x:context id="y{year}"><x:entity><x:identifier>0000021344</x:identifier></x:entity>'
            f"<x:period><x:startDate>{year}-01-01</x:startDate><x:endDate>{year}-12-31</x:endDate></x:period></x:context>"
        )
        facts.append(
            f'<i:nonFraction name="g:EarningsPerShareDiluted" contextRef="y{year}" unitRef="per">{eps}</i:nonFraction>'
        )
    contexts.append(
        '<x:context id="balance"><x:entity><x:identifier>0000021344</x:identifier></x:entity>'
        "<x:period><x:instant>2025-12-31</x:instant></x:period></x:context>"
    )
    for concept, value, unit in (
        ("StockholdersEquity", 1000, "usd"),
        ("CommonStockSharesIssued", 200, "shares"),
        ("TreasuryStockCommonShares", 100, "shares"),
    ):
        facts.append(f'<i:nonFraction name="g:{concept}" contextRef="balance" unitRef="{unit}">{value}</i:nonFraction>')
    # The real filing repeats equity in component and investee contexts. These
    # disclosures are not competing entity-wide totals or separate share classes.
    for context, axis, member, value in (
        ("equity_component", "StatementEquityComponentsAxis", "CommonStockMember", 200),
        ("investee", "EquityMethodInvestmentNonconsolidatedInvesteeAxis", "InvesteeMember", 1500),
    ):
        contexts.append(
            f'<x:context id="{context}"><x:entity><x:identifier>0000021344</x:identifier>'
            f'<x:segment><d:explicitMember dimension="g:{axis}">g:{member}</d:explicitMember>'
            "</x:segment></x:entity><x:period><x:instant>2025-12-31</x:instant></x:period></x:context>"
        )
        facts.append(
            f'<i:nonFraction name="g:StockholdersEquity" contextRef="{context}" unitRef="usd">{value}</i:nonFraction>'
        )
    for context, member, title, symbol in (
        ("common", "CommonMember", "Common Stock, $0.25 Par Value", "KO"),
        ("debt", "DebtMember", "1.875% Notes Due 2026", "KO26"),
    ):
        contexts.append(
            f'<x:context id="{context}"><x:entity><x:identifier>0000021344</x:identifier>'
            f'<x:segment><d:explicitMember dimension="g:StatementClassOfStockAxis">ko:{member}</d:explicitMember>'
            "</x:segment></x:entity><x:period><x:startDate>2025-01-01</x:startDate>"
            "<x:endDate>2025-12-31</x:endDate></x:period></x:context>"
        )
        for concept, text in (("Security12bTitle", title), ("TradingSymbol", symbol), ("SecurityExchangeName", "NYSE")):
            facts.append(f'<i:nonNumeric name="dei:{concept}" contextRef="{context}">{text}</i:nonNumeric>')
    return (
        '<html xmlns:x="http://www.xbrl.org/2003/instance" xmlns:i="http://www.xbrl.org/2013/inlineXBRL" '
        'xmlns:g="http://fasb.org/us-gaap/2025" xmlns:dei="http://xbrl.sec.gov/dei/2025" '
        'xmlns:d="http://xbrl.org/2006/xbrldi" xmlns:ko="http://example.test/ko" '
        'xmlns:iso="http://www.xbrl.org/2003/iso4217">'
        + "".join(contexts)
        + '<x:unit id="usd"><x:measure>iso:USD</x:measure></x:unit>'
        '<x:unit id="shares"><x:measure>x:shares</x:measure></x:unit>'
        '<x:unit id="per"><x:divide><x:unitNumerator><x:measure>iso:USD</x:measure></x:unitNumerator>'
        "<x:unitDenominator><x:measure>x:shares</x:measure></x:unitDenominator></x:divide></x:unit>"
        + "".join(facts)
        + "</html>"
    )


def company_facts() -> dict[str, Any]:
    """Build matching synthetic source facts for the real SEC adapter."""
    concepts: dict[str, Any] = {}
    for concept, values, units in (
        ("EarningsPerShareDiluted", [(2023, 2), (2024, 3), (2025, 4)], "USD/shares"),
        ("StockholdersEquity", [(2025, 1000)], "USD"),
        ("CommonStockSharesIssued", [(2025, 200)], "shares"),
        ("TreasuryStockCommonShares", [(2025, 100)], "shares"),
    ):
        observations = []
        for year, value in values:
            item: dict[str, Any] = {
                "end": f"{year}-12-31",
                "val": value,
                "accn": ACCESSION,
                "fy": 2025,
                "fp": "FY",
                "form": "10-K",
                "filed": "2026-02-20",
            }
            if concept == "EarningsPerShareDiluted":
                item["start"] = f"{year}-01-01"
            observations.append(item)
        concepts[concept] = {"units": {units: observations}}
    return {"cik": 21344, "entityName": "Synthetic KO", "facts": {"us-gaap": concepts}}


class FilingFixture:
    """Inject SEC JSON and documents; reject every unexpected URL."""

    def __init__(self) -> None:
        """Prepare isolated synthetic payloads and fetch records."""
        self.markup = filing_markup()
        self.facts = company_facts()
        self.documents: list[str] = []
        self.submissions: dict[str, Any] = {
            "cik": "0000021344",
            "tickers": ["KO"],
            "filings": {
                "recent": {
                    "accessionNumber": [ACCESSION],
                    "form": ["10-K"],
                    "acceptanceDateTime": ["2026-02-20T14:46:00Z"],
                    "primaryDocument": ["ko-20251231.htm"],
                    "filingDate": ["2026-02-20"],
                    "reportDate": ["2025-12-31"],
                }
            },
        }

    def json(self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str) -> object:  # noqa: ARG002
        assert headers["User-Agent"]
        if url.endswith("company_tickers_exchange.json"):
            return one_row_file(cik=21344, ticker="KO", name="Synthetic KO")
        if "/companyfacts/" in url:
            return self.facts
        if "/submissions/" in url:
            return self.submissions
        raise AssertionError(url)

    def document(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        policy: FilingReaderPolicy,
        not_found: ProviderFailureKind,  # noqa: ARG002
        provider_id: str,  # noqa: ARG002
    ) -> str:
        assert headers["User-Agent"]
        assert policy.max_documents == 4
        assert url == filing_url("21344", ACCESSION, "ko-20251231.htm")
        self.documents.append(url)
        return self.markup


def eps_input() -> ResolvedInput:
    return ResolvedInput(
        field_name="eps",
        value=4,
        source_kind=SourceKind.PROVIDER,
        resolved_at=NOW,
        provider_id="sec_edgar",
        provider_field="us-gaap:EarningsPerShareDiluted",
        units="currency_per_share",
        currency="USD",
        retrieved_at=NOW,
        observation_period_start=datetime(2025, 1, 1, tzinfo=UTC),
        observation_period_end=datetime(2025, 12, 31, tzinfo=UTC),
        provider_fact_id=f"{ACCESSION}:us-gaap:EarningsPerShareDiluted:USD:2025-01-01:2025-12-31",
    )


def test_context_join_and_exact_source_value() -> None:
    parsed = parse_unit_document(filing_markup(), cik="21344", ticker="KO")
    assert parsed.class_contexts == ("common",)
    assert parsed.verify(eps_input()) == ("y2025",)
    with pytest.raises(UnitMappingError):
        parsed.verify(replace(eps_input(), value=4.1))
    with pytest.raises(UnitMappingError):
        parse_unit_document(filing_markup(), cik="21344", ticker="KO26")


def equity_input() -> ResolvedInput:
    """Return the synthetic aggregate equity source, not an equity component."""
    return replace(
        eps_input(),
        field_name="stockholders_equity",
        value=1000,
        provider_field="us-gaap:StockholdersEquity",
        units="currency",
        observation_period_start=None,
    )


def test_equity_components_do_not_override_entity_wide_total() -> None:
    parsed = parse_unit_document(filing_markup(), cik="21344", ticker="KO")
    assert parsed.verify(equity_input()) == ("balance",)
    # Neither a component nor an investee value can substitute for the total.
    for value in (200, 1500):
        with pytest.raises(UnitMappingError, match="absent or contradictory"):
            parsed.verify(replace(equity_input(), value=value))


def test_equity_total_is_required_and_conflicting_totals_still_reject() -> None:
    aggregate = '<i:nonFraction name="g:StockholdersEquity" contextRef="balance" unitRef="usd">1000</i:nonFraction>'
    markup = filing_markup()
    assert aggregate in markup
    parsed = parse_unit_document(markup.replace(aggregate, ""), cik="21344", ticker="KO")
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(equity_input())
    conflict = aggregate.replace(">1000<", ">1001<")
    parsed = parse_unit_document(markup.replace("</html>", conflict + "</html>"), cik="21344", ticker="KO")
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(equity_input())


def test_an_amount_of_one_share_class_never_stands_for_the_company() -> None:
    markup = filing_markup().replace("g:StatementEquityComponentsAxis", "g:StatementClassOfStockAxis")
    parsed = parse_unit_document(markup, cik="21344", ticker="KO")
    assert parsed.verify(equity_input()) == ("balance",)
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(replace(equity_input(), value=200))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Common Stock, $0.25 Par Value", "American Depositary Shares"),
        ("Common Stock, $0.25 Par Value", "Preferred Stock"),
        ("1.875% Notes Due 2026", "Unrecognized Units"),
        ('contextRef="common">KO<', 'contextRef="common">OTHER<'),
        ('name="dei:Security12bTitle"', 'continuedAt="unknown" name="dei:Security12bTitle"'),
        ("0000021344", "0000021345"),
    ],
)
def test_unsupported_evidence_fails_closed(old: str, new: str) -> None:
    with pytest.raises(UnitMappingError):
        parse_unit_document(filing_markup().replace(old, new), cik="21344", ticker="KO")


@pytest.mark.parametrize("filename", ["../other.htm", "https://example.com/x.htm", "x.htm?secret=1", "x%2f.htm"])
def test_document_url_rejects_escape(filename: str) -> None:
    with pytest.raises(ValueError, match="Invalid primary document"):
        filing_url("21344", ACCESSION, filename)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('id="y2023"', 'id="y2025"'),
        ('id="usd"', 'id="shares"'),
        ('unitRef="per">4', 'unitRef="usd">4'),
        ('unitRef="per">4', 'unitRef="per" scale="21">4'),
        ('unitRef="per">4', 'unitRef="per" format="g:unknown">4'),
        ('unitRef="per">4', 'unitRef="per">NaN'),
        ('unitRef="per">4', 'unitRef="per"><i:exclude>4</i:exclude>'),
        ('unitRef="per">4', 'unitRef="per" continuedAt="other">4'),
        ('unitRef="per">4', 'unitRef="per" xmlns:z="http://www.w3.org/2001/XMLSchema-instance" z:nil="true">4'),
        ("1.875% Notes Due 2026", "Common Stock"),
        ("</html>", ""),
        ('unitRef="shares">200', 'unitRef="shares">0'),
        ('dimension="g:StatementClassOfStockAxis"', 'dimension="ko:StatementClassOfStockAxis"'),
    ],
)
def test_malformed_or_ambiguous_financial_evidence(old: str, new: str) -> None:
    with pytest.raises(UnitMappingError):
        parse_unit_document(filing_markup().replace(old, new), cik="21344", ticker="KO").verify(eps_input())


def test_nested_scaled_numeric_and_conflicting_duplicate() -> None:
    markup = filing_markup().replace('unitRef="per">4', 'unitRef="per" scale="-1"><span>40</span>')
    parsed = parse_unit_document(markup, cik="21344", ticker="KO")
    assert parsed.verify(eps_input()) == ("y2025",)
    duplicate = '<i:nonFraction name="g:EarningsPerShareDiluted" contextRef="y2025" unitRef="per">5</i:nonFraction>'
    parsed = parse_unit_document(markup.replace("</html>", duplicate + "</html>"), cik="21344", ticker="KO")
    with pytest.raises(UnitMappingError, match="contradictory"):
        parsed.verify(eps_input())


def test_transport_enforces_size_timeout_user_agent_and_no_redirects() -> None:
    policy = FilingReaderPolicy(timeout_seconds=3, max_document_bytes=8)
    url = filing_url("21344", ACCESSION, "ko.htm")
    opener = MagicMock()
    response = opener.open.return_value.__enter__.return_value
    response.read.return_value = b"<html />"
    with patch(
        "investment_analysis_engine.data.sec_edgar.filing_document.build_opener", return_value=opener
    ) as builder:
        assert fetch_filing(url, headers={"User-Agent": "Synthetic"}, policy=policy, **_FILING_KEYWORDS) == "<html />"
        opener.open.assert_called_once()
        assert opener.open.call_args.kwargs["timeout"] == 3
        assert opener.open.call_args.args[0].get_header("User-agent") == "Synthetic"
        response.read.assert_called_once_with(9)
        assert builder.call_args.args[0].redirect_request() is None
        response.read.return_value = b"123456789"
        with pytest.raises(FinancialProviderError, match="size limit") as oversized:
            fetch_filing(url, headers={"User-Agent": "Synthetic"}, policy=policy, **_FILING_KEYWORDS)
        assert oversized.value.kind is ProviderFailureKind.UNEXPECTED_RESPONSE
    with pytest.raises(ValueError, match="User-Agent"):
        fetch_filing(url, headers={}, policy=policy, **_FILING_KEYWORDS)
    with pytest.raises(ValueError, match="Unsupported filing URL"):
        fetch_filing(
            "https://example.test/x.htm", headers={"User-Agent": "Synthetic"}, policy=policy, **_FILING_KEYWORDS
        )


_FILING_KEYWORDS: dict[str, Any] = {"not_found": ProviderFailureKind.NO_DATA, "provider_id": "sec_edgar"}


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("legacy", "missing_evidence"),
        ("historical", "unsupported_temporal_evidence"),
        ("primary", "unsupported_evidence"),
        ("provider", "provider_unsupported"),
        ("symbol", "source_mismatch"),
        ("overflow", "unsupported_evidence"),
        ("transport", "provider_error"),
    ],
)
def test_acquisition_boundaries(case: str, reason: str) -> None:
    fixture = FilingFixture()
    source = eps_input()
    inputs: tuple[ResolvedInput, ...] = (source,)
    if case == "legacy":
        inputs = (replace(source, provider_fact_id=None),)
    if case == "primary":
        fixture.submissions["filings"]["recent"]["primaryDocument"] = []
    if case == "symbol":
        fixture.submissions["tickers"] = ["OTHER"]
    if case == "overflow":
        inputs = tuple(replace(source, provider_fact_id=f"0001628280-26-{i:06}:source") for i in range(5))
    request = SecurityUnitRequest(
        "KO",
        "sec_edgar",
        NOW if case == "historical" else None,
        inputs,
        replace(source, provider_id="other" if case == "provider" else "yfinance"),
    )
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    with adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None):
        if case == "transport":
            failure = FinancialProviderError(
                "private transport detail", kind=ProviderFailureKind.UNREACHABLE, provider_id="sec_edgar"
            )
            with patch.object(adapter, "_filing_fetcher", side_effect=failure):
                resolution = adapter.resolve_security_unit(request)
        else:
            resolution = adapter.resolve_security_unit(request)
    assert resolution.reason.value == reason
    assert resolution.evidence is None
    assert fixture.documents == []


def test_four_original_accessions_are_each_verified_once() -> None:
    fixture = FilingFixture()
    accessions = [f"0001628280-26-{i:06}" for i in range(4)]
    for concept in fixture.facts["facts"]["us-gaap"].values():
        for observations in concept["units"].values():
            for observation in observations:
                observation["accn"] = accessions[-1]
    recent = fixture.submissions["filings"]["recent"]
    recent["accessionNumber"] = accessions
    for name in ("form", "acceptanceDateTime", "primaryDocument"):
        recent[name] *= 4
    inputs = tuple(replace(eps_input(), provider_fact_id=f"{accession}:source") for accession in accessions)
    seen: list[str] = []

    def document(
        url: str,
        *,
        headers: Mapping[str, str],
        policy: FilingReaderPolicy,
        not_found: ProviderFailureKind,  # noqa: ARG001
        provider_id: str,  # noqa: ARG001
    ) -> str:
        assert headers["User-Agent"]
        assert policy.max_documents == 4
        seen.append(url)
        return fixture.markup

    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=document, clock=lambda: NOW, user_agent="Synthetic"
    )
    request = SecurityUnitRequest("KO", "sec_edgar", None, inputs, replace(eps_input(), provider_id="yfinance"))
    with adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None):
        result = adapter.resolve_security_unit(request)
    assert result.reason.value == "resolved"
    assert result.provenance is not None
    assert {item.accession for item in result.provenance.documents} == set(accessions)
    assert len(seen) == len(set(seen)) == 4


def test_conflicting_registered_titles_fail_closed() -> None:
    fact = '<i:nonNumeric name="dei:Security12gTitle" contextRef="common">Preferred Stock</i:nonNumeric>'
    with pytest.raises(UnitMappingError, match="Conflicting registered"):
        parse_unit_document(filing_markup().replace("</html>", fact + "</html>"), cik="21344", ticker="KO")


def _transport_request() -> SecurityUnitRequest:
    source = eps_input()
    return SecurityUnitRequest("KO", "sec_edgar", None, (source,), replace(source, provider_id="yfinance"))


@pytest.mark.parametrize(
    "fault",
    [
        FinancialProviderError("typed", kind=ProviderFailureKind.NO_DATA, provider_id="sec_edgar"),
        FinancialProviderError("unclassified"),
        DataFetchError("typed", kind=ProviderFailureKind.UNREACHABLE, provider_id="sec_edgar"),
    ],
)
def test_a_typed_provider_failure_is_a_provider_error_resolution(fault: Exception) -> None:
    fixture = FilingFixture()
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    with (
        adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None),
        patch.object(adapter, "_filing_fetcher", side_effect=fault),
    ):
        resolution = adapter.resolve_security_unit(_transport_request())
    assert resolution.reason is SecurityUnitResolutionReason.PROVIDER_ERROR
    assert isinstance(fault, FinancialProviderError | DataFetchError)
    expected = None if fault.kind is None else ProviderFailureRecord(kind=fault.kind, provider_id="sec_edgar")
    assert resolution.provider_failure == expected


@pytest.mark.parametrize(
    "defect", [OSError("not a typed failure"), ValueError("not a typed failure"), RuntimeError("x")]
)
def test_a_non_provider_exception_inside_the_filing_read_propagates(defect: Exception) -> None:
    fixture = FilingFixture()
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    with (
        adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None),
        patch.object(adapter, "_filing_fetcher", side_effect=defect),
        pytest.raises(type(defect)) as caught,
    ):
        adapter.resolve_security_unit(_transport_request())
    assert caught.value is defect


def test_a_filing_the_provider_lists_but_cannot_be_addressed_is_an_unexpected_response_resolution() -> None:
    fixture = FilingFixture()
    fixture.submissions["filings"]["recent"]["primaryDocument"] = ["../escape.htm"] * len(
        fixture.submissions["filings"]["recent"]["primaryDocument"]
    )
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    with adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None):
        resolution = adapter.resolve_security_unit(_transport_request())
    assert resolution.reason is SecurityUnitResolutionReason.PROVIDER_ERROR
    assert resolution.provider_failure == ProviderFailureRecord(
        kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id="sec_edgar"
    )


# --- Canadian wording of the common class -------------------------------------------------------------------------


@pytest.mark.parametrize("title", ["Common Shares", "Common Shares, no par value", "Common Shares, without par value"])
def test_the_canadian_wording_of_a_single_common_class_is_accepted(title: str) -> None:
    markup = filing_markup().replace("Common Stock, $0.25 Par Value", title)
    parsed = parse_unit_document(markup, cik="21344", ticker="KO")
    assert parsed.class_title == title.lower()
    assert parsed.verify(eps_input()) == ("y2025",)


@pytest.mark.parametrize(
    "title",
    [
        "Common Shares, without par value, of Synthetic Limited",
        "Class A Limited Voting Shares",
        "Common Shares, par value of some kind",
    ],
)
def test_other_share_titles_still_fail_closed(title: str) -> None:
    with pytest.raises(UnitMappingError, match="Unsupported registered class"):
        parse_unit_document(filing_markup().replace("Common Stock, $0.25 Par Value", title), cik="21344", ticker="KO")


def test_a_cover_with_preferred_shares_alone_has_no_common_class() -> None:
    markup = filing_markup().replace("Common Stock, $0.25 Par Value", "Preferred Shares")
    with pytest.raises(UnitMappingError, match="Single common class is not established"):
        parse_unit_document(markup, cik="21344", ticker="KO")


# --- a quote from a linked listing ----------------------------------------------------------------------------------

_LINKED_TICKER = "KO.TO"
_FIGI = "BBG000BMX289"


class _Listing:
    """Answer every Canadian ticker with one fixed lookup."""

    def __init__(self, lookup: ListingLookup) -> None:
        self.lookup = lookup

    def find(self, ticker: str) -> ListingLookup:  # noqa: ARG002
        return self.lookup


def _linked_resolution(
    fixture: FilingFixture,
    *,
    lookup: ListingLookup | None = None,
    overrides: Mapping[str, str] | None = None,
) -> SecurityUnitResolution:
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json,
        filing_fetcher=fixture.document,
        clock=lambda: NOW,
        user_agent="Synthetic",
        ticker_overrides=overrides,
        listing_source=_Listing(lookup or ListingLookup(ListingLinkOutcome.LINKED, _FIGI, "KO")),
    )
    request = SecurityUnitRequest(
        _LINKED_TICKER, "sec_edgar", None, (eps_input(),), replace(eps_input(), provider_id="yfinance")
    )
    with adapter.analysis_scope(subject_id=_LINKED_TICKER, provider_id="sec_edgar", as_of=None):
        return adapter.resolve_security_unit(request)


def test_a_linked_listing_is_matched_through_the_us_ticker_on_the_cover_page() -> None:
    fixture = FilingFixture()
    resolution = _linked_resolution(fixture)
    assert resolution.reason is SecurityUnitResolutionReason.RESOLVED
    assert resolution.evidence is not None
    assert resolution.evidence.ticker == _LINKED_TICKER
    assert resolution.evidence.source == LINKED_LISTING_MAPPING_ID
    assert resolution.provenance is not None
    assert resolution.provenance.mapping_id == LINKED_LISTING_MAPPING_ID
    assert resolution.provenance.cik == "0000021344"
    assert len(fixture.documents) == 1


def test_a_direct_us_ticker_keeps_the_domestic_mapping() -> None:
    fixture = FilingFixture()
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    request = SecurityUnitRequest("KO", "sec_edgar", None, (eps_input(),), replace(eps_input(), provider_id="yfinance"))
    with adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None):
        resolution = adapter.resolve_security_unit(request)
    assert resolution.provenance is not None
    assert resolution.provenance.mapping_id == MAPPING_ID


def test_a_cover_page_naming_another_symbol_refuses_the_linked_listing() -> None:
    fixture = FilingFixture()
    fixture.markup = fixture.markup.replace('contextRef="common">KO<', 'contextRef="common">OTHER<')
    resolution = _linked_resolution(fixture)
    assert resolution.reason is SecurityUnitResolutionReason.UNSUPPORTED_EVIDENCE
    assert resolution.evidence is None


def test_a_linked_us_ticker_the_filer_no_longer_lists_is_a_source_mismatch() -> None:
    fixture = FilingFixture()
    fixture.submissions["tickers"] = ["OTHER"]
    resolution = _linked_resolution(fixture)
    assert resolution.reason is SecurityUnitResolutionReason.SOURCE_MISMATCH
    assert fixture.documents == []


def test_a_cik_override_alone_does_not_match_a_canadian_listing() -> None:
    fixture = FilingFixture()
    resolution = _linked_resolution(fixture, overrides={_LINKED_TICKER: "0000021344"})
    assert resolution.reason is SecurityUnitResolutionReason.SOURCE_MISMATCH
    assert fixture.documents == []


def test_a_canadian_listing_with_no_link_gets_no_share_unit_evidence() -> None:
    fixture = FilingFixture()
    resolution = _linked_resolution(fixture, lookup=ListingLookup(ListingLinkOutcome.TICKER_NOT_FOUND))
    assert resolution.evidence is None
    assert fixture.documents == []


def test_the_profile_keeps_a_linked_listing_resolution_for_the_same_filer() -> None:
    fixture = FilingFixture()
    resolution = _linked_resolution(fixture)

    class _Resolved:
        def resolve_security_unit(self, request: SecurityUnitRequest) -> SecurityUnitResolution:  # noqa: ARG002
            return resolution

    identity = SecurityIdentity(
        ticker=_LINKED_TICKER, provider_id="sec_edgar", resolved_at=NOW, issuer_identifier="0000021344"
    )
    profile = InstrumentProfile(ticker=_LINKED_TICKER, identity=identity, kind_evidence=None, diagnostics=())
    request = SecurityUnitRequest(
        _LINKED_TICKER, "sec_edgar", None, (eps_input(),), replace(eps_input(), provider_id="yfinance")
    )
    completed = complete_security_unit_profile(profile, _Resolved(), request)
    assert resolution.evidence is not None
    assert completed.security_unit_resolution is resolution
    assert completed.security_unit_evidence is resolution.evidence


def test_a_document_over_eight_megabytes_is_read_within_the_default_limit() -> None:
    assert FilingReaderPolicy().max_document_bytes == 96 * 1024 * 1024
    assert FilingReaderPolicy().max_index_bytes == 8 * 1024 * 1024


def test_the_reader_keeps_only_what_it_checks_and_finds_facts_nested_in_a_text_block() -> None:
    plain = parse_unit_document(filing_markup(), cik="0000021344", ticker="KO")
    padding = "<table>" + "<tr><td>unrelated text</td></tr>" * 50 + "</table>"
    wrapped = filing_markup().replace(
        "<i:nonFraction", f'{padding}<i:nonNumeric name="g:PolicyTextBlock" contextRef="y2025"><i:nonFraction', 1
    )
    wrapped = wrapped.replace("</i:nonFraction>", "</i:nonFraction></i:nonNumeric>", 1)
    parsed = parse_unit_document(wrapped, cik="0000021344", ticker="KO")
    assert parsed.class_title == plain.class_title
    assert len(parsed.facts) == len(plain.facts)
    assert all(not isinstance(part, str) or "unrelated" not in part for fact in parsed.facts for part in fact.parts)


def _registering(*rows: tuple[str, str, str]) -> str:
    """Return the synthetic filing with more securities on its cover, each a (class member, title, symbol)."""
    extra = ""
    for index, (member, title, symbol) in enumerate(rows):
        context = f"extra{index}"
        extra += (
            f'<x:context id="{context}"><x:entity><x:identifier>0000021344</x:identifier>'
            f'<x:segment><d:explicitMember dimension="g:StatementClassOfStockAxis">ko:{member}</d:explicitMember>'
            "</x:segment></x:entity><x:period><x:startDate>2025-01-01</x:startDate>"
            "<x:endDate>2025-12-31</x:endDate></x:period></x:context>"
        )
        for concept, text in (("Security12bTitle", title), ("TradingSymbol", symbol), ("SecurityExchangeName", "NYSE")):
            extra += f'<i:nonNumeric name="dei:{concept}" contextRef="{context}">{text}</i:nonNumeric>'
    return filing_markup().replace("</html>", extra + "</html>")


@pytest.mark.parametrize(
    "title",
    [
        "Common Stock, $0.00000625 par value per share",
        "Common Stock, $0.00001 par value per share",
    ],
)
def test_par_value_per_share_wording_is_accepted(title: str) -> None:
    markup = filing_markup().replace("Common Stock, $0.25 Par Value", title)
    assert parse_unit_document(markup, cik="21344", ticker="KO").class_title == title.lower()


@pytest.mark.parametrize(
    ("member", "title"),
    [
        (
            "DDMember",
            "Depositary Shares, each representing a one-four hundredth interest in a share of 5.75% "
            "Non-Cumulative Preferred Stock, Series DD",
        ),
        ("SeriesLMember", "7.25% Non-Cumulative Perpetual Convertible Preferred Stock, Series L"),
        ("SeriesEPreferredStockMember", "Depositary Shares, each representing a 1/1,000th interest in a share"),
        ("NotesMember", "Guarantee of Callable Fixed Rate Notes due June 10, 2032 of Synthetic Financial LLC"),
        ("EtnMember", "Guarantee of Alerian MLP Index ETNs due January 28, 2044 of Synthetic Financial LLC"),
        ("HitsMember", "Floating Rate Preferred Hybrid Income Term Securities of Synthetic Capital"),
        ("IconsMember", "Income Capital Obligation Notes initially due December 15, 2066 of"),
        ("StepUpMember", "Senior Medium-Term Notes, Series A, Step Up Callable Notes, due"),
    ],
)
def test_preferred_and_debt_securities_do_not_make_a_second_class(member: str, title: str) -> None:
    parsed = parse_unit_document(_registering((member, title, "KOX")), cik="21344", ticker="KO")
    assert parsed.class_contexts == ("common",)


@pytest.mark.parametrize(
    ("member", "title"),
    [
        ("AdsMember", "American Depositary Shares, each representing one preferred share"),
        ("PreferredMember", "Participating Preferred Stock"),
        ("RightsMember", "Common Stock Purchase Rights"),
        ("UnitsMember", "Corporate Units"),
        ("SharesMember", "Depositary Shares, each representing a 1/1,000th interest in a share"),
        ("ConvertibleMember", "Notes Convertible into Common Stock"),
    ],
)
def test_a_title_that_can_be_common_equity_still_rejects(member: str, title: str) -> None:
    with pytest.raises(UnitMappingError, match="Unsupported registered class"):
        parse_unit_document(_registering((member, title, "KOX")), cik="21344", ticker="KO")


def _series_figure(concept: str, member: str) -> str:
    return filing_markup().replace(
        "</html>",
        '<x:context id="series"><x:entity><x:identifier>0000021344</x:identifier>'
        f'<x:segment><d:explicitMember dimension="g:StatementClassOfStockAxis">ko:{member}</d:explicitMember>'
        "</x:segment></x:entity><x:period><x:instant>2025-12-31</x:instant></x:period></x:context>"
        f'<i:nonFraction name="g:{concept}" contextRef="series" unitRef="shares">7</i:nonFraction></html>',
    )


def test_a_preferred_figure_stated_for_a_preferred_series_is_accepted() -> None:
    markup = _series_figure("PreferredStockSharesOutstanding", "SeriesBPreferredStockMember")
    assert parse_unit_document(markup, cik="21344", ticker="KO").class_contexts == ("common",)


@pytest.mark.parametrize(
    ("member", "title"),
    [
        ("ClassBMember", "Class B Common Stock"),
        ("OrdinaryMember", "Ordinary Shares"),
        ("ClassCMember", "Class C Capital Stock"),
    ],
)
def test_a_second_listed_class_of_common_stock_still_rejects(member: str, title: str) -> None:
    with pytest.raises(UnitMappingError, match="symbol or exchange is unverified"):
        parse_unit_document(_registering((member, title, "KOX")), cik="21344", ticker="KO")
    # The same is true when the company lists both classes under one symbol.
    with pytest.raises(UnitMappingError, match="Single common class is not established"):
        parse_unit_document(_registering((member, title, "KO")), cik="21344", ticker="KO")


@pytest.mark.parametrize(
    "title",
    [
        "Common Stock, par value $.01 per share",
        "Common Stock ($1.00 par value)",
        "Common Stock, $.005 Par Value",
        "Common Stock, Par Value $1.00",
        "Common Stock, without Par Value",
        "Common Shares (Par Value $1.00 Per Share)",
        "Class A Common Stock, $0.000006 par value",
        "Class A Common Stock, par value $0.001 per share",
        "Class A Subordinate Voting Shares",
    ],
)
def test_the_titles_of_well_known_companies_are_accepted(title: str) -> None:
    markup = filing_markup().replace("Common Stock, $0.25 Par Value", title)
    assert parse_unit_document(markup, cik="21344", ticker="KO").class_title == title.lower()


@pytest.mark.parametrize(
    "title",
    [
        "5.3% Debentures due September 15, 2035",
        "1.150% Notes Due November 2028",
        "3.250% EUR Notes due 2026",
        "Synthetic Inc. 3.550% Global Notes due November 18, 2025",
        "2.350% Fixed Rate Notes due 2028",
        "Depositary Shares, each representing a 1/1000th interest in a share "
        "of5.000% Perpetual Preferred Stock, Series A",
    ],
)
def test_the_debt_and_preferred_titles_of_well_known_companies_are_passed_over(title: str) -> None:
    parsed = parse_unit_document(_registering(("OtherMember", title, "KOX")), cik="21344", ticker="KO")
    assert parsed.class_contexts == ("common",)


def test_one_class_listed_on_two_exchanges_is_one_class() -> None:
    markup = _registering(("CommonMember", "Common Stock, $0.25 Par Value", "KO"))
    second = (
        '<d:explicitMember dimension="dei:EntityListingsExchangeAxis">ko:NasdaqMember</d:explicitMember></x:segment>'
    )
    head, extra, tail = markup.partition('<x:context id="extra0">')
    parsed = parse_unit_document(
        head + extra + tail.replace("</x:segment>", second, 1).replace(">NYSE<", ">NASDAQ<"), cik="21344", ticker="KO"
    )
    assert parsed.class_contexts == ("common", "extra0")
    assert parsed.listing_venue == "NASDAQ; NYSE"


def _class_figure(concept: str, member: str, value: str, *, unit: str = "shares", namespace: str = "g") -> str:
    """Return one figure that a filing states for a class at the balance-sheet date."""
    context = f"{concept}{member}"
    return (
        f'<x:context id="{context}"><x:entity><x:identifier>0000021344</x:identifier>'
        f'<x:segment><d:explicitMember dimension="g:StatementClassOfStockAxis">g:{member}</d:explicitMember>'
        "</x:segment></x:entity><x:period><x:instant>2025-12-31</x:instant></x:period></x:context>"
        f'<i:nonFraction name="{namespace}:{concept}" contextRef="{context}" unitRef="{unit}">{value}</i:nonFraction>'
    )


def _class_eps(value: int) -> str:
    return (
        '<x:context id="eps_b"><x:entity><x:identifier>0000021344</x:identifier>'
        '<x:segment><d:explicitMember dimension="g:StatementClassOfStockAxis">g:CommonClassBMember</d:explicitMember>'
        "</x:segment></x:entity><x:period><x:startDate>2025-01-01</x:startDate><x:endDate>2025-12-31</x:endDate>"
        "</x:period></x:context>"
        f'<i:nonFraction name="g:EarningsPerShareDiluted" contextRef="eps_b" unitRef="per">{value}</i:nonFraction>'
    )


def _two_classes(*more: str) -> str:
    """Return a filing that counts its shares only for each of two classes, one of them listed."""
    markup = filing_markup().replace("Common Stock, $0.25 Par Value", "Class A Common Stock")
    for concept, value in (("CommonStockSharesIssued", 200), ("TreasuryStockCommonShares", 100)):
        markup = markup.replace(
            f'<i:nonFraction name="g:{concept}" contextRef="balance" unitRef="shares">{value}</i:nonFraction>', ""
        )
    counts = (
        _class_figure("CommonStockSharesOutstanding", "CommonClassAMember", "90"),
        _class_figure("CommonStockSharesOutstanding", "CommonClassBMember", "10"),
    )
    return markup.replace("</html>", "".join((*counts, *more)) + "</html>")


def _class_count(member: str, value: int, concept: str = "us-gaap:CommonStockSharesOutstanding") -> ResolvedInput:
    return replace(
        equity_input(),
        field_name="common_shares_outstanding",
        value=value,
        units="shares",
        currency=None,
        provider_field=f"{concept}[{member}]",
    )


@pytest.mark.parametrize("more", [(), (_class_eps(4),)])
def test_several_classes_with_one_eps_and_one_listed_class_are_accepted(more: tuple[str, ...]) -> None:
    parsed = parse_unit_document(_two_classes(*more), cik="21344", ticker="KO")
    assert parsed.verify(eps_input()) == ("y2025",)
    assert parsed.verify(_class_count("CommonClassAMember", 90)) == ("CommonStockSharesOutstandingCommonClassAMember",)
    assert parsed.verify(_class_count("CommonClassBMember", 10)) == ("CommonStockSharesOutstandingCommonClassBMember",)
    for wrong in (_class_count("CommonClassAMember", 10), _class_count("CommonClassCMember", 90)):
        with pytest.raises(UnitMappingError, match="absent or contradictory"):
            parsed.verify(wrong)


def test_several_classes_with_different_earnings_still_reject() -> None:
    with pytest.raises(UnitMappingError, match="do not share one EPS"):
        parse_unit_document(_two_classes(_class_eps(5)), cik="21344", ticker="KO")
    without_company_eps = _two_classes().replace("g:EarningsPerShareDiluted", "g:EarningsPerShareBasic")
    with pytest.raises(UnitMappingError, match="do not share one EPS"):
        parse_unit_document(without_company_eps, cik="21344", ticker="KO")


def test_a_share_count_of_the_cover_page_is_checked() -> None:
    cover = (
        '<i:nonFraction name="dei:EntityCommonStockSharesOutstanding" contextRef="balance" unitRef="shares">'
        "95</i:nonFraction>"
    )
    by_class = _class_figure("EntityCommonStockSharesOutstanding", "CommonClassBMember", "10", namespace="dei")
    parsed = parse_unit_document(
        filing_markup().replace("</html>", cover + by_class + "</html>"), cik="21344", ticker="KO"
    )
    concept = "dei:EntityCommonStockSharesOutstanding"
    whole = replace(_class_count("x", 95), provider_field=concept)
    assert parsed.verify(whole) == ("balance",)
    assert source_accession(whole) == ACCESSION
    assert parsed.verify(_class_count("CommonClassBMember", 10, concept)) == (
        "EntityCommonStockSharesOutstandingCommonClassBMember",
    )
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(replace(whole, value=96))


_XBRL_FORMATS = "http://www.xbrl.org/inlineXBRL/transformation/2020-02-12"
_SEC_FORMATS = "http://www.sec.gov/inlineXBRL/transformation/2015-08-31"


def _zero_preferred(formats: str, local: str, text: str) -> str:
    fact = (
        f'<i:nonFraction xmlns:t="{formats}" name="g:PreferredStockSharesOutstanding" contextRef="balance" '
        f'unitRef="shares" format="t:{local}">{text}</i:nonFraction>'
    )
    return filing_markup().replace("</html>", fact + "</html>")


@pytest.mark.parametrize(
    ("formats", "local", "text"),
    [
        (_XBRL_FORMATS, "fixed-zero", "\u2014"),
        (_XBRL_FORMATS, "fixed-zero", "no"),
        (_XBRL_FORMATS, "zerodash", "-"),
        (_XBRL_FORMATS, "numdash", "\u2013"),
        (_SEC_FORMATS, "numwordsen", "None"),
        (_SEC_FORMATS, "numwordsen", "no"),
    ],
)
def test_a_zero_shown_as_a_sign_or_a_word_is_zero(formats: str, local: str, text: str) -> None:
    parsed = parse_unit_document(_zero_preferred(formats, local, text), cik="21344", ticker="KO")
    none = replace(_class_count("x", 0), provider_field="us-gaap:PreferredStockSharesOutstanding")
    assert parsed.verify(none) == ("balance",)
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(replace(none, value=1))


@pytest.mark.parametrize(
    ("formats", "local", "text"),
    [(_XBRL_FORMATS, "fixed-zero", "12"), (_SEC_FORMATS, "numwordsen", "twelve"), (_SEC_FORMATS, "durwordsen", "no")],
)
def test_a_format_that_does_not_give_zero_is_refused(formats: str, local: str, text: str) -> None:
    parsed = parse_unit_document(_zero_preferred(formats, local, text), cik="21344", ticker="KO")
    with pytest.raises(UnitMappingError):
        parsed.verify(replace(_class_count("x", 0), provider_field="us-gaap:PreferredStockSharesOutstanding"))


def test_shares_counted_for_a_preferred_series_do_not_make_a_second_class() -> None:
    for concept, member in (
        ("CommonStockSharesOutstanding", "SeriesBPreferredStockMember"),
        ("PreferredStockSharesOutstanding", "PreferenceSharesSeries19Member"),
    ):
        parsed = parse_unit_document(_series_figure(concept, member), cik="21344", ticker="KO")
        assert parsed.class_contexts == ("common",)


def _preferred_filing(amount: int, arrears: int = 0) -> str:
    facts = (
        '<i:nonFraction name="g:PreferredStockLiquidationPreferenceValue" contextRef="balance" unitRef="usd">'
        f"{amount}</i:nonFraction>"
    )
    if arrears:
        facts += (
            '<i:nonFraction name="g:PreferredStockAmountOfPreferredDividendsInArrears" contextRef="balance" '
            f'unitRef="usd">{arrears}</i:nonFraction>'
        )
    return filing_markup().replace("</html>", facts + "</html>")


def preferred_input(amount: int, arrears: int = 0) -> ResolvedInput:
    """Return a preferred equity amount as the SEC adapter gives it."""
    provider_field = "us-gaap:PreferredStockLiquidationPreferenceValue"
    if arrears:
        provider_field = f"derived:{provider_field}+us-gaap:PreferredStockAmountOfPreferredDividendsInArrears"
    return replace(
        equity_input(),
        field_name="preferred_equity",
        value=amount + arrears,
        provider_field=provider_field,
        notes=("amount_used=PreferredStockLiquidationPreferenceValue", f"preferred_dividends_in_arrears={arrears}"),
    )


@pytest.mark.parametrize("arrears", [0, 5])
def test_the_preferred_amount_is_checked_against_the_filing(arrears: int) -> None:
    parsed = parse_unit_document(_preferred_filing(100, arrears), cik="21344", ticker="KO")
    assert parsed.verify(preferred_input(100, arrears)) == ("balance",)
    assert source_accession(preferred_input(100, arrears)) == ACCESSION
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(preferred_input(101, arrears))
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(preferred_input(100, arrears + 1))


_PER_SHARE = "PreferredStockLiquidationPreference"


def _preferred_by_series() -> str:
    """Return a filing with two preferred series, each with its shares and the amount owed for one share."""
    facts = "".join(
        _class_figure("PreferredStockSharesOutstanding", member, str(shares))
        + _class_figure(_PER_SHARE, member, str(price), unit="per")
        + _class_figure("PreferredStockValue", member, str(stated), unit="usd")
        for member, shares, price, stated in (("SeriesAMember", 4, 25, 60), ("SeriesCMember", 6, 50, 70))
    )
    return filing_markup().replace("</html>", facts + "</html>")


def _series_input(concept: str, value: int, parts: str) -> ResolvedInput:
    return replace(
        preferred_input(value),
        provider_field=f"us-gaap:{concept}",
        notes=(f"amount_used={concept}", "preferred_dividends_in_arrears=0", f"share_classes[{concept}]={parts}"),
    )


@pytest.mark.parametrize(("concept", "first", "second"), [(_PER_SHARE, 100, 300), ("PreferredStockValue", 60, 70)])
def test_the_preferred_amounts_of_each_series_are_checked(concept: str, first: int, second: int) -> None:
    parsed = parse_unit_document(_preferred_by_series(), cik="21344", ticker="KO")
    parts = f"SeriesAMember={first}; SeriesCMember={second}"
    assert parsed.verify(_series_input(concept, first + second, parts))
    with pytest.raises(UnitMappingError, match="do not add up"):
        parsed.verify(_series_input(concept, first + second + 1, parts))
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(_series_input(concept, first + second, f"SeriesAMember={second}; SeriesCMember={first}"))


def test_one_price_times_all_preferred_shares_is_checked() -> None:
    facts = (
        '<i:nonFraction name="g:PreferredStockSharesIssued" contextRef="balance" unitRef="shares">4</i:nonFraction>'
        f'<i:nonFraction name="g:{_PER_SHARE}" contextRef="balance" unitRef="per">25</i:nonFraction>'
    )
    parsed = parse_unit_document(filing_markup().replace("</html>", facts + "</html>"), cik="21344", ticker="KO")
    source = replace(preferred_input(100), notes=(f"amount_used={_PER_SHARE}", "preferred_dividends_in_arrears=0"))
    assert parsed.verify(source) == ("balance",)
    with pytest.raises(UnitMappingError, match="absent or contradictory"):
        parsed.verify(replace(source, value=99))


def test_a_company_with_preferred_stock_gets_its_share_unit_check() -> None:
    fixture = FilingFixture()
    fixture.markup = _preferred_filing(100)
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json, filing_fetcher=fixture.document, clock=lambda: NOW, user_agent="Synthetic"
    )
    request = SecurityUnitRequest(
        "KO", "sec_edgar", None, (eps_input(), preferred_input(100)), replace(eps_input(), provider_id="yfinance")
    )
    with adapter.analysis_scope(subject_id="KO", provider_id="sec_edgar", as_of=None):
        assert adapter.resolve_security_unit(request).reason.value == "resolved"
