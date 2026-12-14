"""A share count that the fact check refuses is a missing value, not an unreadable SEC answer."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.resolver import InputResolutionResult
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputResolver
from tests._sec_ticker_file import one_row_file

NOW = datetime(2026, 8, 23, 16, 0, tzinfo=UTC)
EARLY_ACCESSION = "0001-18"
LATE_ACCESSION = "0001-26"


class _Fetcher:
    """Return one SEC Company Facts payload with minimal ticker and submission files."""

    def __init__(self, payload: object) -> None:
        self._payload = payload

    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG002
        not_found: ProviderFailureKind,  # noqa: ARG002
        provider_id: str,  # noqa: ARG002
    ) -> object:
        if "company_tickers_exchange.json" in url:
            return one_row_file(cik=123456, ticker="SYN", name="Synthetic Corp")
        if "/companyfacts/" in url:
            return self._payload
        if "/submissions/" in url:
            return {
                "filings": {
                    "recent": {
                        "accessionNumber": [EARLY_ACCESSION, LATE_ACCESSION],
                        "acceptanceDateTime": ["2018-02-16T14:00:00Z", "2026-02-17T14:00:00Z"],
                    }
                }
            }
        msg = f"Unexpected URL: {url}"
        raise AssertionError(msg)


def _observation(end: str, value: float, accession: str, filed: str) -> dict[str, Any]:
    return {"end": end, "val": value, "accn": accession, "fy": int(end[:4]), "fp": "FY", "form": "10-K", "filed": filed}


def _payload(concept: str, values: list[tuple[str, float, str, str]]) -> dict[str, Any]:
    observations = [_observation(*item) for item in values]
    return {"facts": {"us-gaap": {concept: {"units": {"shares": observations}}}}}


def _adapter(payload: object) -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=_Fetcher(payload),
        clock=lambda: NOW,
        user_agent="Fixture Tester fixture@example.com",
    )


def _request(field: FinancialField) -> FinancialFactRequest:
    return FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="SYN",
        field_name=field,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
    )


def _resolve(payload: object, field: FinancialField) -> InputResolutionResult:
    resolver = GrahamNumberInputResolver(provider=_adapter(payload), clock=lambda: NOW)
    if field is FinancialField.BVPS:
        request = FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id="SYN",
            field_name=field,
            provider_id=SEC_PROVIDER_ID,
        )
        return resolver.resolve_bvps(request, use_cache=True)
    return resolver.resolve(_request(field), use_cache=True)


COMMON = "CommonStockSharesOutstanding"
PREFERRED = "PreferredStockSharesOutstanding"
ZERO_THEN_VALID = [
    ("2014-12-31", 0.0, EARLY_ACCESSION, "2018-02-16"),
    ("2016-12-31", 0.0, EARLY_ACCESSION, "2018-02-16"),
    ("2025-12-31", 50_975_185.0, LATE_ACCESSION, "2026-02-17"),
]
VALID_THEN_ZERO = [
    ("2024-12-31", 50_000_000.0, EARLY_ACCESSION, "2025-02-17"),
    ("2025-12-31", 0.0, LATE_ACCESSION, "2026-02-17"),
]


def test_zero_common_shares_in_early_years_do_not_block_the_latest_count() -> None:
    """Early zero counts are skipped and the latest year gives its own fact."""
    facts = _adapter(_payload(COMMON, ZERO_THEN_VALID)).fetch_facts(
        _request(FinancialField.COMMON_SHARES_OUTSTANDING), effective_as_of=NOW
    )

    assert len(facts) == 1
    assert facts[0].value == 50_975_185.0
    assert any(f"accession={LATE_ACCESSION}" in note for note in facts[0].notes)


def test_zero_latest_common_shares_give_no_fact_and_no_earlier_value() -> None:
    """A refused latest count is not replaced by an earlier valid count."""
    facts = _adapter(_payload(COMMON, VALID_THEN_ZERO)).fetch_facts(
        _request(FinancialField.COMMON_SHARES_OUTSTANDING), effective_as_of=NOW
    )

    assert facts == ()


def test_refused_value_filed_before_a_valid_one_for_the_same_period_does_not_block_it() -> None:
    """A later valid version of the same period wins over an earlier refused version."""
    values = [
        ("2025-12-31", 0.0, EARLY_ACCESSION, "2026-02-10"),
        ("2025-12-31", 40_000_000.0, LATE_ACCESSION, "2026-02-17"),
    ]
    facts = _adapter(_payload(COMMON, values)).fetch_facts(
        _request(FinancialField.COMMON_SHARES_OUTSTANDING), effective_as_of=NOW
    )

    assert [fact.value for fact in facts] == [40_000_000.0]


def test_refused_value_not_yet_available_at_the_boundary_is_ignored() -> None:
    """A zero filed after the as-of boundary does not hide the count known at that time."""
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="SYN",
        field_name=FinancialField.COMMON_SHARES_OUTSTANDING,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
        as_of=datetime(2025, 6, 1, tzinfo=UTC),
    )
    facts = _adapter(_payload(COMMON, VALID_THEN_ZERO)).fetch_facts(request, effective_as_of=NOW)

    assert [fact.value for fact in facts] == [50_000_000.0]


def test_negative_preferred_shares_follow_the_same_rules() -> None:
    """A negative latest preferred count gives no fact, and a negative early count is skipped."""
    early_negative = [
        ("2020-12-31", -5.0, EARLY_ACCESSION, "2021-02-17"),
        ("2025-12-31", 1_000.0, LATE_ACCESSION, "2026-02-17"),
    ]
    latest_negative = [
        ("2024-12-31", 1_000.0, EARLY_ACCESSION, "2025-02-17"),
        ("2025-12-31", -5.0, LATE_ACCESSION, "2026-02-17"),
    ]
    request = _request(FinancialField.PREFERRED_SHARES_OUTSTANDING)

    kept = _adapter(_payload(PREFERRED, early_negative)).fetch_facts(request, effective_as_of=NOW)
    refused = _adapter(_payload(PREFERRED, latest_negative)).fetch_facts(request, effective_as_of=NOW)

    assert [fact.value for fact in kept] == [1_000.0]
    assert refused == ()


def test_resolver_reports_a_missing_fact_for_a_refused_latest_count() -> None:
    """The resolver reports a missing fact, not a provider error."""
    result = _resolve(_payload(COMMON, VALID_THEN_ZERO), FinancialField.COMMON_SHARES_OUTSTANDING)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.MISSING_FACT
    assert result.provider_failure is None


def test_resolver_gives_the_count_when_only_early_years_are_refused() -> None:
    """The resolver gives the latest count when only early years hold zeros."""
    result = _resolve(_payload(COMMON, ZERO_THEN_VALID), FinancialField.COMMON_SHARES_OUTSTANDING)

    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None
    assert result.resolved_input.value == 50_975_185.0


def _with_equity(payload: dict[str, Any]) -> dict[str, Any]:
    equity = [_observation("2025-12-31", 1_000_000_000.0, LATE_ACCESSION, "2026-02-17")]
    payload["facts"]["us-gaap"]["StockholdersEquity"] = {"units": {"USD": equity}}
    preferred = [_observation("2025-12-31", 0.0, LATE_ACCESSION, "2026-02-17")]
    payload["facts"]["us-gaap"][PREFERRED] = {"units": {"shares": preferred}}
    return payload


def test_book_value_per_share_resolves_when_only_early_counts_are_zero() -> None:
    """A company with early zero counts gets a book value per share."""
    result = _resolve(_with_equity(_payload(COMMON, ZERO_THEN_VALID)), FinancialField.BVPS)

    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None


def test_book_value_per_share_is_unavailable_not_a_provider_error_for_a_refused_latest_count() -> None:
    """A refused latest count leaves the book value per share unavailable, with no provider error."""
    result = _resolve(_with_equity(_payload(COMMON, VALID_THEN_ZERO)), FinancialField.BVPS)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.MISSING_FACT
    assert result.provider_failure is None
