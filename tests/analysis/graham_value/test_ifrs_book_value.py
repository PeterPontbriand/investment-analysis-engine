"""Book value per share for IFRS filers through the real SEC adapter, from the instance figures of TD, RY and Nutrien.

The filing list and Company Facts are Nutrien's captured fixtures, which only fix the anchor filing and its taxonomy.
The instance each test serves is built from ``CAN_IFRS_EQUITY.md``, so a test never reads a network.
"""

import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    FinancialProviderError,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from investment_analysis_engine.evaluation.fixtures.sec_edgar_fpi import SEC_FPI_FIXTURE_ROOT
from tests._ifrs_instance import Instance, nutrien, ry, serve, td
from tests._sec_ticker_file import exchange_file

NOW = datetime(2026, 9, 1, 14, 0, tzinfo=UTC)
_PERIOD = "2025-12-31"
_USER_AGENT = "ifrs book value tests@example.invalid"


def _fixture(name: str) -> Any:
    return json.loads((SEC_FPI_FIXTURE_ROOT / name).read_text(encoding="utf-8"))


def _json_fetcher(
    url: str,
    *,
    headers: Mapping[str, str],  # noqa: ARG001
    not_found: ProviderFailureKind,  # noqa: ARG001
    provider_id: str,  # noqa: ARG001
) -> object:
    if "company_tickers_exchange.json" in url:
        return exchange_file(_fixture("company_tickers.json"))
    if "/companyfacts/" in url:
        return _fixture("ntr_companyfacts.json")
    if "/submissions/" in url:
        return _fixture("ntr_submissions.json")
    raise AssertionError(f"Unexpected SEC URL: {url}")


def _resolve(instance: Instance, *, as_of: datetime | None = None) -> tuple[Any, list[str]]:
    requested: list[str] = []
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=_json_fetcher,
        clock=lambda: NOW,
        user_agent=_USER_AGENT,
        instance_fetcher=serve(instance, requested),
    )
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="NTR",
        field_name=FinancialField.BVPS,
        provider_id=SEC_PROVIDER_ID,
        as_of=as_of,
    )
    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=as_of):
        return InputResolver(adapter, clock=lambda: NOW).resolve_bvps(request, use_cache=False), requested


@pytest.mark.parametrize(
    ("instance", "expected"),
    [(td(_PERIOD), 69.19), (ry(_PERIOD), 97.23)],
    ids=["td", "ry"],
)
def test_a_reconciling_ifrs_filer_gets_book_value_per_ordinary_share(instance: Instance, expected: float) -> None:
    result, requested = _resolve(instance)

    assert result.status is CalculationStatus.OK
    bvps = result.resolved_input
    assert round(bvps.value, 2) == expected
    assert bvps.currency == "CAD"
    assert bvps.lineage.transformation == "(owners_equity - preference_capital) / ordinary_shares_outstanding"
    names = [component.field_name for component in bvps.lineage.components]
    assert names == ["stockholders_equity", "preference_capital", "ordinary_shares_outstanding"]
    assert all(component.available_at is not None for component in bvps.lineage.components)
    assert len(requested) == 2  # the index and the instance, read once for the three components


def test_a_filer_that_does_not_state_its_capital_by_class_stays_unsupported() -> None:
    result, _ = _resolve(nutrien())

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.UNSUPPORTED_MAPPING


def test_an_instance_that_cannot_be_read_is_a_provider_error_not_an_unsupported_mapping() -> None:
    adapter = SecEdgarFinancialFactsAdapter(
        json_fetcher=_json_fetcher,
        clock=lambda: NOW,
        user_agent=_USER_AGENT,
        instance_fetcher=_failing_fetcher,
    )
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="NTR",
        field_name=FinancialField.BVPS,
        provider_id=SEC_PROVIDER_ID,
        as_of=None,
    )
    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None):
        result = InputResolver(adapter, clock=lambda: NOW).resolve_bvps(request, use_cache=False)

    assert result.status is CalculationStatus.PROVIDER_ERROR


def _failing_fetcher(
    url: str,
    *,
    headers: Mapping[str, str],  # noqa: ARG001
    policy: FilingReaderPolicy,  # noqa: ARG001
    not_found: ProviderFailureKind,  # noqa: ARG001
    provider_id: str,
) -> str:
    raise FinancialProviderError(
        f"unreachable: {url}", kind=ProviderFailureKind.UNEXPECTED_RESPONSE, provider_id=provider_id
    )


def test_the_filing_is_not_read_before_it_was_public() -> None:
    result, requested = _resolve(td(_PERIOD), as_of=datetime(2026, 1, 15, tzinfo=UTC))

    assert result.status is not CalculationStatus.OK
    assert requested == []
