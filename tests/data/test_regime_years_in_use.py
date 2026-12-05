"""The same-taxonomy check covers the years an analysis uses, not the whole history of the filer.

The shape is a filer whose oldest filing tags two taxonomies (a change of accounting standard) while the recent
filings tag one: the recent years must stay readable, and a mixed filing under a year in use must still reject.
"""

from datetime import UTC, datetime
from typing import Any

from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from tests._sec_instants import NOW, FixtureFetcher, load

_CONCEPT = "NetCashProvidedByUsedInOperatingActivities"
_AS_OF = datetime(2025, 6, 30, tzinfo=UTC)
_ACCESSIONS = {
    2021: "0000019617-22-000001",
    2022: "0000019617-23-000001",
    2023: "0000019617-24-000001",
    2024: "0000019617-25-000001",
}


def _submissions() -> dict[str, Any]:
    accessions = list(_ACCESSIONS.values())
    return {
        "tickers": ["JPM"],
        "filings": {
            "recent": {
                "accessionNumber": accessions,
                "form": ["10-K"] * 4,
                "filingDate": [f"{year + 1}-02-15" for year in _ACCESSIONS],
                "reportDate": [f"{year}-12-31" for year in _ACCESSIONS],
                "acceptanceDateTime": [f"{year + 1}-02-15T12:00:00.000Z" for year in _ACCESSIONS],
                "primaryDocument": [f"{accession}.htm" for accession in accessions],
            },
            "files": [],
        },
    }


def _facts(mixed_year: int) -> dict[str, Any]:
    """Return Company Facts where the filing of ``mixed_year`` also tags a concept of another taxonomy."""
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
        for year, accession in _ACCESSIONS.items()
    ]
    other = [{**observations[0], "accn": _ACCESSIONS[mixed_year]}]
    return {
        "cik": load("JPM")["cik"],
        "entityName": "JPM",
        "facts": {
            "us-gaap": {_CONCEPT: {"units": {"USD": observations}}},
            "ifrs-full": {"Revenue": {"units": {"USD": other}}},
        },
    }


def _years(mixed_year: int, count: int) -> list[int]:
    fetcher = FixtureFetcher("JPM", companyfacts=_facts(mixed_year), submissions=_submissions())
    adapter = SecEdgarFinancialFactsAdapter(json_fetcher=fetcher, clock=lambda: NOW, user_agent="Synthetic test")
    request = FinancialFactRequest(
        FinancialSubjectKind.SECURITY,
        "JPM",
        FinancialField.OPERATING_CASH_FLOW,
        SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=count,
    )
    with adapter.analysis_scope(subject_id="JPM", provider_id=SEC_PROVIDER_ID, as_of=_AS_OF):
        facts = adapter.fetch_annual_series(request, effective_as_of=NOW).facts
    return sorted(fact.observation_period_end.year for fact in facts if fact.observation_period_end)


def test_an_old_filing_that_tags_two_taxonomies_does_not_discard_the_years_in_use() -> None:
    assert _years(mixed_year=2021, count=3) == [2022, 2023, 2024]


def test_a_filing_that_tags_two_taxonomies_under_a_year_in_use_rejects_the_series() -> None:
    assert _years(mixed_year=2023, count=3) == []


def test_asking_for_the_old_year_brings_the_mixed_filing_into_use_and_rejects() -> None:
    assert _years(mixed_year=2021, count=4) == []
