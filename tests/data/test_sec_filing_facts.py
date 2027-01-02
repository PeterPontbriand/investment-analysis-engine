"""An annual report that Company Facts lacks is read from the filing's own XBRL instance."""

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from investment_analysis_engine.analysis.shared.anchor_filing import READ_FROM_FILING_WARNING, filing_source_warnings
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import (
    READ_FROM_FILING_NOTE,
    FactsNotAvailableAsOf,
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
)
from investment_analysis_engine.data.financial.provenance import (
    ComponentLineage,
    FinancialSubjectKind,
    ResolvedInput,
    SourceKind,
)
from investment_analysis_engine.data.repositories.filing_facts import SQLiteFilingFactsRepository
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.filing_facts import (
    FilingReference,
    InMemoryFilingFactsStore,
    add_filing_facts,
    read_filing_facts,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from tests._migrated_database import migrated_database_url
from tests._sec_instants import NOW, FixtureFetcher, load

_CIK = str(load("JPM")["cik"]).zfill(10)
_NEW = "0000019617-26-000001"
_AMENDMENT = "0000019617-26-000002"
_OLD = "0000019617-25-000001"
_AS_OF = datetime(2026, 6, 30, tzinfo=UTC)


def _filing(accession: str = _NEW, form: str = "40-F") -> FilingReference:
    return FilingReference(_CIK, accession, form, datetime(2026, 2, 15).date(), datetime(2025, 12, 31).date())


def _instance(*, facts: str | None = None, period_end: str = "2025-12-31", cik: str = _CIK) -> str:
    body = (
        facts
        if facts is not None
        else (
            '<ifrs-full:Assets contextRef="end" unitRef="cad" decimals="-6">9000000000</ifrs-full:Assets>'
            '<ifrs-full:DilutedEarningsLossPerShare contextRef="year" unitRef="eps" decimals="2">9.94'
            "</ifrs-full:DilutedEarningsLossPerShare>"
            '<ifrs-full:DilutedEarningsLossPerShare contextRef="prior" unitRef="eps" decimals="2">11.0'
            "</ifrs-full:DilutedEarningsLossPerShare>"
            '<ifrs-full:DilutedEarningsLossPerShare contextRef="segment" unitRef="eps" decimals="2">1.00'
            "</ifrs-full:DilutedEarningsLossPerShare>"
        )
    )
    duration = (
        '<context id="{0}"><entity><identifier scheme="s">1</identifier></entity>'
        "<period><startDate>{1}</startDate><endDate>{2}</endDate></period></context>"
    )
    return (
        '<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns="http://www.xbrl.org/2003/instance" '
        'xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2025-03-27/ifrs-full" '
        'xmlns:dei="http://xbrl.sec.gov/dei/2025" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">'
        + duration.format("year", "2025-01-01", "2025-12-31")
        + duration.format("prior", "2024-01-01", "2024-12-31")
        + '<context id="segment"><entity><identifier scheme="s">1</identifier><segment>'
        '<xbrldi:explicitMember dimension="a">b</xbrldi:explicitMember></segment></entity>'
        "<period><startDate>2025-01-01</startDate><endDate>2025-12-31</endDate></period></context>"
        '<context id="end"><entity><identifier scheme="s">1</identifier></entity>'
        "<period><instant>2025-12-31</instant></period></context>"
        '<unit id="cad"><measure>iso4217:CAD</measure></unit>'
        '<unit id="eps"><divide><unitNumerator><measure>iso4217:CAD</measure></unitNumerator>'
        "<unitDenominator><measure>xbrli:shares</measure></unitDenominator></divide></unit>"
        f'<dei:DocumentPeriodEndDate contextRef="year">{period_end}</dei:DocumentPeriodEndDate>'
        f'<dei:EntityCentralIndexKey contextRef="year">{cik}</dei:EntityCentralIndexKey>'
        f"{body}</xbrli:xbrl>"
    )


def test_the_whole_company_figures_are_read_in_the_company_facts_shape() -> None:
    reading = read_filing_facts(_instance().encode(), _filing())

    assert reading is not None
    observations = reading["ifrs-full"]["DilutedEarningsLossPerShare"]["CAD/shares"]
    assert sorted((item["end"], item["val"]) for item in observations) == [("2024-12-31", 11), ("2025-12-31", 9.94)]
    assert observations[0] == {
        "start": "2025-01-01",
        "end": "2025-12-31",
        "val": 9.94,
        "accn": _NEW,
        "fy": 2025,
        "fp": "FY",
        "form": "40-F",
        "filed": "2026-02-15",
    }
    assert reading["ifrs-full"]["Assets"]["CAD"][0]["val"] == 9_000_000_000


@pytest.mark.parametrize(
    "instance",
    [
        "not xml",
        "<!DOCTYPE x><x/>",
        _instance(period_end="2024-12-31"),
        _instance(cik="0000000001"),
        _instance(facts=""),
    ],
    ids=["unreadable", "doctype", "other period", "other company", "no statements"],
)
def test_an_instance_that_does_not_give_the_statements_is_refused(instance: str) -> None:
    assert read_filing_facts(instance.encode(), _filing()) is None


def test_two_values_of_one_figure_agree_by_rounding_or_are_left_out() -> None:
    assets = '<ifrs-full:Assets contextRef="end" unitRef="cad" decimals="{0}">{1}</ifrs-full:Assets>'
    profit = '<ifrs-full:ProfitLoss contextRef="year" unitRef="cad" decimals="{0}">{1}</ifrs-full:ProfitLoss>'
    body = assets.format("-9", "9000000000") + assets.format("-6", "9124000000")
    body += profit.format("-6", "5000000") + profit.format("-6", "7000000")

    reading = read_filing_facts(_instance(facts=body).encode(), _filing())

    assert reading is not None
    assert reading["ifrs-full"]["Assets"]["CAD"][0]["val"] == 9_124_000_000
    assert "ProfitLoss" not in reading["ifrs-full"]


def test_adding_a_reading_leaves_the_served_document_unchanged() -> None:
    served = {"cik": 19617, "facts": {"ifrs-full": {"Assets": {"units": {"CAD": [{"accn": _OLD}]}}}}}
    reading = read_filing_facts(_instance().encode(), _filing())
    assert reading is not None

    merged: Any = add_filing_facts(served, reading, cik=_CIK)

    assert [item["accn"] for item in merged["facts"]["ifrs-full"]["Assets"]["units"]["CAD"]] == [_OLD, _NEW]
    assert served == {"cik": 19617, "facts": {"ifrs-full": {"Assets": {"units": {"CAD": [{"accn": _OLD}]}}}}}


def _submissions(*rows: tuple[str, str, str, str]) -> dict[str, Any]:
    accessions, forms, filed, reported = (list(column) for column in zip(*rows, strict=True))
    return {
        "tickers": ["JPM"],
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


def _company_facts() -> dict[str, Any]:
    """Return Company Facts that hold the two years before the newest report."""
    observations = [
        {
            "start": f"{year}-01-01",
            "end": f"{year}-12-31",
            "val": value,
            "accn": _OLD,
            "fy": 2024,
            "fp": "FY",
            "form": "40-F",
            "filed": "2025-02-15",
        }
        for year, value in ((2023, 8.0), (2024, 11.0))
    ]
    return {
        "cik": load("JPM")["cik"],
        "entityName": "JPM",
        "facts": {"ifrs-full": {"DilutedEarningsLossPerShare": {"units": {"CAD/shares": observations}}}},
    }


class _Instances:
    """Serve one instance for each accession that has one, and count the requests."""

    def __init__(self, instances: Mapping[str, str], *, failure: ProviderFailureKind | None = None) -> None:
        self.instances = dict(instances)
        self.failure = failure
        self.urls: list[str] = []

    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG002
        policy: FilingReaderPolicy,  # noqa: ARG002
        not_found: ProviderFailureKind,
        provider_id: str,
    ) -> str:
        self.urls.append(url)
        if self.failure is not None:
            raise FinancialProviderError("Synthetic failure.", kind=self.failure, provider_id=provider_id)
        folder = url.split("/")[-2]
        accession = next((item for item in self.instances if item.replace("-", "") == folder), None)
        if accession is None:
            raise FinancialProviderError("Synthetic 404.", kind=not_found, provider_id=provider_id)
        if url.endswith("index.json"):
            return json.dumps({"directory": {"item": [{"name": "report_htm.xml"}]}}, ensure_ascii=False)
        return self.instances[accession]


_OLD_ROW = (_OLD, "40-F", "2025-02-15", "2024-12-31")
_NEW_ROW = (_NEW, "40-F", "2026-02-15", "2025-12-31")
_AMENDMENT_ROW = (_AMENDMENT, "40-F/A", "2026-03-15", "2025-12-31")


def _adapter(
    instances: _Instances, *rows: tuple[str, str, str, str], store: InMemoryFilingFactsStore | None = None
) -> SecEdgarFinancialFactsAdapter:
    fetcher = FixtureFetcher("JPM", companyfacts=_company_facts(), submissions=_submissions(*rows))
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=fetcher,
        clock=lambda: NOW,
        user_agent="Synthetic test",
        instance_fetcher=instances,
        filing_facts=store,
    )


def _eps_request() -> FinancialFactRequest:
    return FinancialFactRequest(
        FinancialSubjectKind.SECURITY,
        "JPM",
        FinancialField.EPS,
        SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=3,
        as_of=_AS_OF,
    )


def _series(adapter: SecEdgarFinancialFactsAdapter) -> dict[int, tuple[float, bool]]:
    with adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=_AS_OF):
        facts = adapter.fetch_annual_series(_eps_request(), effective_as_of=_AS_OF).facts
    return {
        fact.observation_period_end.year: (fact.value, READ_FROM_FILING_NOTE in fact.notes)
        for fact in facts
        if fact.observation_period_end is not None
    }


def test_the_missing_report_joins_the_years_company_facts_holds_and_says_so() -> None:
    series = _series(_adapter(_Instances({_NEW: _instance()}), _OLD_ROW, _NEW_ROW))

    assert series == {2023: (8.0, False), 2024: (11.0, True), 2025: (9.94, True)}


def test_a_filing_is_read_once_and_kept() -> None:
    store = InMemoryFilingFactsStore()
    _series(_adapter(_Instances({_NEW: _instance()}), _OLD_ROW, _NEW_ROW, store=store))
    later = _Instances({})

    series = _series(_adapter(later, _OLD_ROW, _NEW_ROW, store=store))

    assert series[2025] == (9.94, True)
    assert later.urls == []


def test_an_amendment_without_statements_gives_way_to_the_original() -> None:
    instances = _Instances({_AMENDMENT: _instance(facts=""), _NEW: _instance()})

    assert _series(_adapter(instances, _OLD_ROW, _NEW_ROW, _AMENDMENT_ROW))[2025] == (9.94, True)


@pytest.mark.parametrize(
    "failure",
    [None, ProviderFailureKind.NO_DATA, ProviderFailureKind.UNEXPECTED_RESPONSE],
    ids=["no instance", "missing", "too large"],
)
def test_a_report_that_cannot_be_read_keeps_the_explanation(failure: ProviderFailureKind | None) -> None:
    adapter = _adapter(_Instances({}, failure=failure), _OLD_ROW, _NEW_ROW)

    with pytest.raises(FactsNotAvailableAsOf, match="not yet in SEC's structured financial data"):
        _series(adapter)


def test_an_unreachable_sec_is_a_failure_and_not_a_missing_report() -> None:
    adapter = _adapter(_Instances({}, failure=ProviderFailureKind.UNREACHABLE), _OLD_ROW, _NEW_ROW)

    with pytest.raises(FinancialProviderError) as caught:
        _series(adapter)
    assert caught.value.kind is ProviderFailureKind.UNREACHABLE


def test_a_report_that_company_facts_holds_is_not_read() -> None:
    instances = _Instances({})

    _series(_adapter(instances, _OLD_ROW))

    assert instances.urls == []


def test_a_reading_is_kept_in_the_database_and_replaced_by_a_newer_one(tmp_path: Path) -> None:
    database = SQLiteDatabase(ProjectSettings(database_url=migrated_database_url(tmp_path)))
    try:
        repository = SQLiteFilingFactsRepository(database)
        reading = read_filing_facts(_instance().encode(), _filing())
        assert reading is not None
        assert repository.get(_NEW) is None

        repository.put(_NEW, _CIK, {})
        repository.put(_NEW, _CIK, reading)

        assert repository.get(_NEW) == reading
    finally:
        database.close()


def test_the_warning_is_found_on_an_input_and_on_what_it_was_derived_from() -> None:
    plain = ResolvedInput(
        field_name="eps", value=1.0, source_kind=SourceKind.PROVIDER, provider_id=SEC_PROVIDER_ID, resolved_at=NOW
    )
    read = replace(plain, notes=(READ_FROM_FILING_NOTE,))
    derived = ResolvedInput(
        field_name="bvps",
        value=1.0,
        source_kind=SourceKind.DERIVED,
        resolved_at=NOW,
        lineage=ComponentLineage("equity per share", (read,)),
    )

    assert filing_source_warnings(plain, None) == ()
    assert filing_source_warnings(None, {"a": (derived,)}) == (READ_FROM_FILING_WARNING,)
