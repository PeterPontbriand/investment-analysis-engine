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


def test_financial_share_class_dimension_still_rejects() -> None:
    markup = filing_markup().replace("g:StatementEquityComponentsAxis", "g:StatementClassOfStockAxis")
    with pytest.raises(UnitMappingError, match="Class-specific financial input"):
        parse_unit_document(markup, cik="21344", ticker="KO")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("Common Stock, $0.25 Par Value", "Class A Common Stock"),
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
        "Class A Subordinate Voting Shares",
        "Common Shares, $1 par value",
        "Preferred Shares",
    ],
)
def test_other_share_titles_still_fail_closed(title: str) -> None:
    with pytest.raises(UnitMappingError, match="Unsupported registered class"):
        parse_unit_document(filing_markup().replace("Common Stock, $0.25 Par Value", title), cik="21344", ticker="KO")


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
