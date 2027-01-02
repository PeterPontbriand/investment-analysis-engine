"""A ticker whose company only just replaced another one is read from the earlier company's annual report."""

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest

from investment_analysis_engine.analysis.shared.anchor_filing import filing_source_warnings
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import (
    EARLIER_COMPANY_CIK_NOTE,
    EARLIER_COMPANY_NOTE,
    FactsNotAvailableAsOf,
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
    ProviderFact,
)
from investment_analysis_engine.data.financial.provenance import (
    ComponentLineage,
    FinancialSubjectKind,
    ResolvedInput,
    SourceKind,
)
from investment_analysis_engine.data.instrument_profile import InstrumentProfile, complete_security_unit_profile
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from investment_analysis_engine.data.security_identity import SecurityIdentity
from investment_analysis_engine.data.security_unit import (
    SecurityUnitEvidence,
    SecurityUnitKind,
    SecurityUnitProvenance,
    SecurityUnitRequest,
    SecurityUnitResolution,
    SecurityUnitResolutionReason,
)
from tests._sec_instants import NOW
from tests._sec_ticker_file import one_row_file

_NEW = "0000000777"
_OLD = "0000000111"
_ANNUAL = "0000000111-26-000001"
_SHARED = "0000000111-26-000009"
_OWN = "0000000777-26-000002"
_YEAR_END = "2025-12-31"

Row = tuple[str, str, str, str]
_ANNUAL_ROW: Row = (_ANNUAL, "10-K", "2026-02-15", _YEAR_END)
_SHARED_ROW: Row = (_SHARED, "10-Q", "2026-08-01", "2026-06-30")
_OWN_ROW: Row = (_OWN, "10-Q", "2026-10-20", "2026-09-30")


def _submissions(name: str, tickers: list[str], *rows: Row) -> dict[str, Any]:
    accessions, forms, filed, reported = (list(column) for column in zip(*rows, strict=True))
    return {
        "name": name,
        "tickers": tickers,
        "filings": {
            "recent": {
                "accessionNumber": accessions,
                "form": forms,
                "filingDate": filed,
                "reportDate": reported,
                "acceptanceDateTime": [f"{day}T12:00:00.000Z" for day in filed],
                "primaryDocument": [f"{accession}.htm" for accession in accessions],
            },
            "files": [],
        },
    }


def _facts(accession: str, form: str, *, equity: int = 5_000, shares: int = 100) -> dict[str, Any]:
    def stated(unit: str, value: int) -> dict[str, Any]:
        item = {"end": _YEAR_END, "val": value, "accn": accession, "fy": 2025, "fp": "FY", "form": form}
        return {"units": {unit: [{**item, "filed": "2026-02-15"}]}}

    concepts = {
        "StockholdersEquity": stated("USD", equity),
        "CommonStockSharesOutstanding": stated("shares", shares),
    }
    return {"facts": {"us-gaap": concepts}}


def _documents() -> dict[str, Any]:
    """Return the SEC documents of a synthetic company that replaced another one in July 2026."""
    return {
        f"companyfacts/CIK{_NEW}": _facts(_OWN, "10-Q"),
        f"submissions/CIK{_NEW}": _submissions("Newer Holdings Inc.", ["NEW"], _OWN_ROW, _SHARED_ROW),
        f"companyfacts/CIK{_OLD}": _facts(_ANNUAL, "10-K"),
        f"submissions/CIK{_OLD}": _submissions("Older Inc.", [], _SHARED_ROW, _ANNUAL_ROW),
    }


class _Fetcher:
    """Serve each company's documents by CIK, and answer 404 for the rest."""

    def __init__(self, documents: Mapping[str, Any]) -> None:
        self.documents = documents
        self.calls: list[str] = []

    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG002
        not_found: ProviderFailureKind,
        provider_id: str,
    ) -> object:
        self.calls.append(url)
        if "company_tickers_exchange" in url:
            return one_row_file(cik=int(_NEW), ticker="NEW", name="Newer Holdings Inc.")
        for marker, document in self.documents.items():
            if marker in url:
                return document
        raise FinancialProviderError("Synthetic 404.", kind=not_found, provider_id=provider_id)


def _adapter(fetcher: _Fetcher, overrides: Mapping[str, str] | None = None) -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=fetcher, clock=lambda: NOW, user_agent="Synthetic test", ticker_overrides=overrides or {}
    )


_EQUITY = FinancialFactRequest(
    FinancialSubjectKind.SECURITY,
    "NEW",
    FinancialField.STOCKHOLDERS_EQUITY,
    SEC_PROVIDER_ID,
    basis="fiscal_year_end",
)


def _equity(adapter: SecEdgarFinancialFactsAdapter) -> tuple[ProviderFact, ...]:
    with adapter.analysis_scope(subject_id="NEW", provider_id=SEC_PROVIDER_ID, as_of=None):
        return adapter.fetch_facts(_EQUITY, effective_as_of=NOW)


_EXPLANATION = (
    "The figures come from the annual report of Older Inc. Newer Holdings Inc. replaced it as the listed company and "
    "has not filed an annual report. The new company's quarterly report states the same equity and the same number of "
    "shares for 2025-12-31."
)


@pytest.mark.parametrize("scoped", [True, False], ids=["in an analysis", "one request"])
def test_the_earlier_annual_report_is_read_and_named(scoped: bool) -> None:
    adapter = _adapter(_Fetcher(_documents()))

    facts = _equity(adapter) if scoped else adapter.fetch_facts(_EQUITY, effective_as_of=NOW)

    assert [(fact.value, fact.subject_id) for fact in facts] == [(5_000, "NEW")]
    assert f"{EARLIER_COMPANY_NOTE}={_EXPLANATION}" in facts[0].notes
    assert f"{EARLIER_COMPANY_CIK_NOTE}={_OLD}" in facts[0].notes


def test_a_second_analysis_uses_the_earlier_company_without_proving_it_again() -> None:
    fetcher = _Fetcher(_documents())
    adapter = _adapter(fetcher)
    _equity(adapter)
    fetcher.calls.clear()

    assert _equity(adapter)[0].value == 5_000
    assert not [url for url in fetcher.calls if _NEW in url]


def test_the_analysis_of_a_past_date_says_why_it_reads_the_earlier_company() -> None:
    request = replace(_EQUITY, as_of=datetime(2026, 6, 1, tzinfo=UTC))

    facts = _adapter(_Fetcher(_documents())).fetch_facts(request, effective_as_of=datetime(2026, 6, 1, tzinfo=UTC))

    assert facts[0].value == 5_000
    assert any(note.startswith(EARLIER_COMPANY_NOTE) for note in facts[0].notes)


def _refused(name: str) -> dict[str, Any]:  # noqa: C901
    documents = _documents()
    new_facts, old_facts = documents[f"companyfacts/CIK{_NEW}"], documents[f"companyfacts/CIK{_OLD}"]
    if name == "different equity":
        documents[f"companyfacts/CIK{_NEW}"] = _facts(_OWN, "10-Q", equity=4_999)
    elif name == "two old shares for one new":
        documents[f"companyfacts/CIK{_NEW}"] = _facts(_OWN, "10-Q", shares=50)
    elif name == "no share count":
        del new_facts["facts"]["us-gaap"]["CommonStockSharesOutstanding"]
    elif name == "two share counts":
        observations = new_facts["facts"]["us-gaap"]["CommonStockSharesOutstanding"]["units"]["shares"]
        observations.append({**observations[0], "val": 101})
    elif name == "only the shared report states it":
        documents[f"companyfacts/CIK{_NEW}"] = _facts(_SHARED, "10-Q")
    elif name == "the report is not the earlier company's too":
        documents[f"submissions/CIK{_OLD}"] = _submissions("Older Inc.", [], _ANNUAL_ROW)
    elif name == "the earlier company has no annual report":
        documents[f"submissions/CIK{_OLD}"] = _submissions("Older Inc.", [], _SHARED_ROW)
    elif name == "a filing agent submitted it":
        del documents[f"submissions/CIK{_OLD}"]
    elif name == "malformed figures":
        old_facts["facts"]["us-gaap"]["StockholdersEquity"]["units"] = {"USD": "none"}
    return documents


@pytest.mark.parametrize(
    "name",
    [
        "different equity",
        "two old shares for one new",
        "no share count",
        "two share counts",
        "only the shared report states it",
        "the report is not the earlier company's too",
        "the earlier company has no annual report",
        "a filing agent submitted it",
        "malformed figures",
    ],
)
def test_the_earlier_report_is_not_used_without_the_full_proof(name: str) -> None:
    adapter = _adapter(_Fetcher(_refused(name)))

    with pytest.raises((FactsNotAvailableAsOf, FinancialProviderError)):
        adapter.fetch_facts(_EQUITY, effective_as_of=NOW)


def test_a_company_with_its_own_annual_report_is_read_as_itself() -> None:
    documents = deepcopy(_documents())
    own = ("0000000777-26-000008", "10-K", "2026-10-21", _YEAR_END)
    documents[f"submissions/CIK{_NEW}"] = _submissions("Newer Holdings Inc.", ["NEW"], own, _OWN_ROW, _SHARED_ROW)
    documents[f"companyfacts/CIK{_NEW}"] = _facts(own[0], "10-K")
    fetcher = _Fetcher(documents)

    facts = _equity(_adapter(fetcher))

    assert facts[0].value == 5_000
    assert not any(note.startswith(EARLIER_COMPANY_NOTE) for note in facts[0].notes)
    assert not [url for url in fetcher.calls if _OLD in url]


def test_a_failure_to_reach_sec_is_not_mistaken_for_a_missing_proof() -> None:
    class _Failing(_Fetcher):
        def __call__(self, url: str, **kwargs: Any) -> object:
            if _OLD in url:
                raise FinancialProviderError(
                    "Synthetic outage.", kind=ProviderFailureKind.UNREACHABLE, provider_id=SEC_PROVIDER_ID
                )
            return super().__call__(url, **kwargs)

    with pytest.raises(FinancialProviderError, match="Synthetic outage"):
        _adapter(_Failing(_documents())).fetch_facts(_EQUITY, effective_as_of=NOW)


def test_a_cik_the_user_chose_is_read_as_chosen() -> None:
    fetcher = _Fetcher(_documents())

    with pytest.raises((FactsNotAvailableAsOf, FinancialProviderError)):
        _adapter(fetcher, {"NEW": _NEW}).fetch_facts(_EQUITY, effective_as_of=NOW)
    assert not [url for url in fetcher.calls if _OLD in url]


def _input(*notes: str) -> ResolvedInput:
    source = ResolvedInput(
        field_name="eps",
        value=7.5,
        source_kind=SourceKind.PROVIDER,
        provider_id=SEC_PROVIDER_ID,
        resolved_at=NOW,
        notes=notes,
    )
    return ResolvedInput(
        field_name="eps",
        value=7.5,
        source_kind=SourceKind.DERIVED,
        resolved_at=NOW,
        lineage=ComponentLineage("arithmetic_mean", (source,)),
    )


def test_a_result_says_that_its_figures_come_from_the_earlier_company() -> None:
    value = _input(f"{EARLIER_COMPANY_NOTE}={_EXPLANATION}")

    assert filing_source_warnings(value, value, _input(f"{EARLIER_COMPANY_NOTE}={_EXPLANATION}")) == (_EXPLANATION,)


class _Units:
    """Answer with unit evidence from a filing of the earlier company."""

    def resolve_security_unit(self, request: SecurityUnitRequest) -> SecurityUnitResolution:
        unit = SecurityUnitKind.ORDINARY_SHARE
        return SecurityUnitResolution(
            SecurityUnitResolutionReason.RESOLVED,
            SecurityUnitEvidence(request.ticker, unit, unit, 1.0, SEC_PROVIDER_ID, "Annual filing"),
            SecurityUnitProvenance("single_common_class", _OLD, "Common stock", ()),
        )


@pytest.mark.parametrize(
    ("notes", "reason"),
    [
        ((f"{EARLIER_COMPANY_CIK_NOTE}={_OLD}",), SecurityUnitResolutionReason.RESOLVED),
        ((f"{EARLIER_COMPANY_CIK_NOTE}=0000000222",), SecurityUnitResolutionReason.SOURCE_MISMATCH),
        ((), SecurityUnitResolutionReason.SOURCE_MISMATCH),
    ],
    ids=["named", "another company named", "not named"],
)
def test_the_price_is_compared_only_with_the_earlier_company_the_figures_name(
    notes: tuple[str, ...], reason: SecurityUnitResolutionReason
) -> None:
    identity = SecurityIdentity("NEW", SEC_PROVIDER_ID, NOW, issuer_identifier=_NEW)
    profile = InstrumentProfile("NEW", identity, None, ())
    value = _input(*notes)

    completed = complete_security_unit_profile(
        profile, _Units(), SecurityUnitRequest("NEW", SEC_PROVIDER_ID, None, (value,), value)
    )

    assert completed.security_unit_resolution is not None
    assert completed.security_unit_resolution.reason is reason
