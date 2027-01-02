"""The anchor is the newest filing of its fiscal year that has facts, and a year with none is explained.

The shapes are those SEC served for large cross-border filers: an amendment that only completes the report and has no
facts, a newest report that Company Facts does not hold yet, and a filer whose reports never carry facts.
"""

from datetime import UTC, datetime
from typing import Any

import pytest

from investment_analysis_engine.data.financial.facts import (
    FactsNotAvailableAsOf,
    FinancialFactRequest,
    FinancialField,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_PROVIDER_ID,
    SecEdgarFinancialFactsAdapter,
)
from tests._sec_instants import NOW, FixtureFetcher, load, no_filing_instance

_CONCEPT = "NetCashProvidedByUsedInOperatingActivities"
_ORIGINAL_2024 = "0000019617-25-000001"
_AMENDMENT_2024 = "0000019617-25-000002"
_ORIGINAL_2023 = "0000019617-24-000001"
_ORIGINAL_2022 = "0000019617-23-000001"
_ORIGINAL_2021 = "0000019617-22-000001"
_Row = tuple[str, str, str, str, str]


def _row(accession: str, form: str, accepted: str, report: str) -> _Row:
    return (accession, form, accepted, report, f"{accepted}T12:00:00.000Z")


def _submissions(*rows: _Row) -> dict[str, Any]:
    accessions, forms, filed, reported, accepted = (list(column) for column in zip(*rows, strict=True))
    return {
        "tickers": ["JPM"],
        "filings": {
            "recent": {
                "accessionNumber": accessions,
                "form": forms,
                "filingDate": filed,
                "reportDate": reported,
                "acceptanceDateTime": accepted,
                "primaryDocument": [f"{accession}.htm" for accession in accessions],
            },
            "files": [],
        },
    }


def _facts(*years: tuple[int, str]) -> dict[str, Any]:
    """Return Company Facts holding one operating cash flow value for each (fiscal year, accession)."""
    observations = [
        {
            "start": f"{year}-01-01",
            "end": f"{year}-12-31",
            "val": 100.0 + year,
            "accn": accession,
            "fy": year,
            "fp": "FY",
            "form": "10-K",
            "filed": f"{year + 1}-02-15",
        }
        for year, accession in years
    ]
    return {
        "cik": load("JPM")["cik"],
        "entityName": "JPM",
        "facts": {"us-gaap": {_CONCEPT: {"units": {"USD": observations}}}},
    }


def _request() -> FinancialFactRequest:
    return FinancialFactRequest(
        FinancialSubjectKind.SECURITY,
        "JPM",
        FinancialField.OPERATING_CASH_FLOW,
        SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=3,
    )


def _adapter(submissions: dict[str, Any], companyfacts: dict[str, Any]) -> SecEdgarFinancialFactsAdapter:
    fetcher = FixtureFetcher("JPM", companyfacts=companyfacts, submissions=submissions)
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=fetcher, clock=lambda: NOW, user_agent="Synthetic test", instance_fetcher=no_filing_instance
    )


_FILINGS = (
    _row(_ORIGINAL_2021, "10-K", "2022-02-15", "2021-12-31"),
    _row(_ORIGINAL_2022, "10-K", "2023-02-15", "2022-12-31"),
    _row(_ORIGINAL_2023, "10-K", "2024-02-15", "2023-12-31"),
    _row(_ORIGINAL_2024, "10-K", "2025-02-15", "2024-12-31"),
)
_SERIES = (
    (2021, _ORIGINAL_2021),
    (2022, _ORIGINAL_2022),
    (2023, _ORIGINAL_2023),
    (2024, _ORIGINAL_2024),
)


def test_a_part_three_amendment_with_no_facts_leaves_the_original_as_the_anchor() -> None:
    amendment = _row(_AMENDMENT_2024, "10-K/A", "2025-04-20", "2024-12-31")
    adapter = _adapter(_submissions(*_FILINGS, amendment), _facts(*_SERIES))
    snapshot = adapter.create_analysis_snapshot(subject_id="JPM", as_of=datetime(2025, 6, 30, tzinfo=UTC))
    assert snapshot.latest_annual_accession == _ORIGINAL_2024
    assert snapshot.taxonomy == "us-gaap"
    assert snapshot.anchor_without_facts_message is None
    with adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=datetime(2025, 6, 30, tzinfo=UTC)):
        facts = adapter.fetch_annual_series(_request(), effective_as_of=NOW).facts
    assert len(facts) >= 3


def test_an_amendment_that_has_facts_stays_the_anchor() -> None:
    amendment = _row(_AMENDMENT_2024, "10-K/A", "2025-04-20", "2024-12-31")
    facts = _facts(*_SERIES, (2024, _AMENDMENT_2024))
    snapshot = _adapter(_submissions(*_FILINGS, amendment), facts).create_analysis_snapshot(
        subject_id="JPM", as_of=datetime(2025, 6, 30, tzinfo=UTC)
    )
    assert snapshot.latest_annual_accession == _AMENDMENT_2024


def test_a_newest_report_that_company_facts_lacks_is_explained_and_no_earlier_year_stands_in() -> None:
    adapter = _adapter(_submissions(*_FILINGS), _facts(*_SERIES[:3]))
    as_of = datetime(2025, 6, 30, tzinfo=UTC)
    snapshot = adapter.create_analysis_snapshot(subject_id="JPM", as_of=as_of)
    assert snapshot.latest_annual_accession == _ORIGINAL_2024
    assert snapshot.anchor_without_facts_message is not None
    assert "not yet in SEC's structured financial data" in snapshot.anchor_without_facts_message
    assert "filed 2025-02-15" in snapshot.anchor_without_facts_message
    with (
        adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=as_of),
        pytest.raises(FactsNotAvailableAsOf, match="not yet in SEC's structured financial data"),
    ):
        adapter.fetch_annual_series(_request(), effective_as_of=NOW)


def test_a_filer_whose_reports_never_carry_facts_gets_the_plain_absence_and_no_message() -> None:
    adapter = _adapter(_submissions(*_FILINGS), {"cik": load("JPM")["cik"], "entityName": "JPM", "facts": {"dei": {}}})
    as_of = datetime(2025, 6, 30, tzinfo=UTC)
    snapshot = adapter.create_analysis_snapshot(subject_id="JPM", as_of=as_of)
    assert snapshot.anchor_without_facts_message is None
    with adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=as_of):
        assert adapter.fetch_annual_series(_request(), effective_as_of=NOW).facts == ()


def test_a_newest_report_is_explained_when_the_earlier_reports_have_left_the_recent_filings() -> None:
    # A company that files very often: only the newest annual report is still in the recent block.
    adapter = _adapter(_submissions(_FILINGS[-1]), _facts(*_SERIES[:3]))
    as_of = datetime(2025, 6, 30, tzinfo=UTC)
    snapshot = adapter.create_analysis_snapshot(subject_id="JPM", as_of=as_of)
    assert snapshot.latest_annual_accession == _ORIGINAL_2024
    assert snapshot.anchor_without_facts_message is not None
    assert "filed 2025-02-15" in snapshot.anchor_without_facts_message


def test_facts_of_a_report_filed_after_the_boundary_do_not_count_as_an_earlier_report() -> None:
    adapter = _adapter(_submissions(_FILINGS[0]), _facts(_SERIES[3]))
    snapshot = adapter.create_analysis_snapshot(subject_id="JPM", as_of=datetime(2022, 6, 30, tzinfo=UTC))
    assert snapshot.anchor_without_facts_message is None
