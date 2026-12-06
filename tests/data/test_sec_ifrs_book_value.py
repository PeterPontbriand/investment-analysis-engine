"""A filing tagged in IFRS is reported as not mapped for book value, never as having no data."""

from __future__ import annotations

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
    ProviderFact,
    UnsupportedMappingError,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from investment_analysis_engine.evaluation.fixtures.sec_edgar_fpi import SEC_FPI_FIXTURE_ROOT
from tests._ifrs_instance import nutrien, serve
from tests._sec_ticker_file import exchange_file

NOW = datetime(2026, 9, 1, 14, 0, tzinfo=UTC)
_USER_AGENT = "ifrs book value tests@example.invalid"


def _fixture(name: str) -> Any:
    return json.loads((SEC_FPI_FIXTURE_ROOT / name).read_text(encoding="utf-8"))


class _Fetcher:
    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],  # noqa: ARG002
        not_found: ProviderFailureKind,  # noqa: ARG002
        provider_id: str,  # noqa: ARG002
    ) -> object:
        if "company_tickers_exchange.json" in url:
            return exchange_file(_fixture("company_tickers.json"))
        if "/companyfacts/" in url:
            return _fixture("ntr_companyfacts.json")
        if "/submissions/" in url:
            return _fixture("ntr_submissions.json")
        raise AssertionError(f"Unexpected SEC URL: {url}")


def _adapter() -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=_Fetcher(), clock=lambda: NOW, user_agent=_USER_AGENT, instance_fetcher=serve(nutrien())
    )


def _request(field: FinancialField) -> FinancialFactRequest:
    return FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="NTR",
        field_name=field,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
        observation_count=1,
    )


@pytest.mark.parametrize("field", [FinancialField.STOCKHOLDERS_EQUITY, FinancialField.PREFERRED_SHARES_OUTSTANDING])
def test_the_adapter_reports_an_ifrs_balance_sheet_field_as_not_mapped(field: FinancialField) -> None:
    adapter = _adapter()

    with (
        adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None),
        pytest.raises(UnsupportedMappingError) as raised,
    ):
        adapter.fetch_facts(_request(field), effective_as_of=NOW)

    assert (raised.value.field_name, raised.value.taxonomy) == (field, "ifrs-full")


def test_the_adapter_still_answers_common_shares_for_an_ifrs_filer() -> None:
    adapter = _adapter()

    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None):
        facts = adapter.fetch_facts(_request(FinancialField.COMMON_SHARES_OUTSTANDING), effective_as_of=NOW)

    assert isinstance(facts, tuple)


def test_a_filing_without_an_ifrs_snapshot_is_read_as_before() -> None:
    adapter = _adapter()

    facts = adapter.fetch_facts(_request(FinancialField.STOCKHOLDERS_EQUITY), effective_as_of=NOW)

    assert facts == ()


class _UnmappedProvider:
    def fetch_facts(self, request: FinancialFactRequest, *, effective_as_of: datetime) -> tuple[ProviderFact, ...]:  # noqa: ARG002
        raise UnsupportedMappingError(request.field_name, "ifrs-full")


def _bvps_request() -> FinancialFactRequest:
    return FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="NTR",
        field_name=FinancialField.BVPS,
        provider_id=SEC_PROVIDER_ID,
        as_of=None,
    )


def test_the_resolver_gives_an_unavailable_input_with_the_unsupported_mapping_code() -> None:
    resolver = InputResolver(_UnmappedProvider(), clock=lambda: NOW)

    result = resolver.resolve(_request(FinancialField.STOCKHOLDERS_EQUITY), use_cache=False)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.UNSUPPORTED_MAPPING
    assert result.provider_failure is None
    assert result.reason == "This application does not yet read stockholders' equity from IFRS filings."
    assert result.resolution_trace is not None


def test_book_value_per_share_names_book_value_without_a_component_prefix() -> None:
    resolver = InputResolver(_UnmappedProvider(), clock=lambda: NOW)

    result = resolver.resolve_bvps(_bvps_request(), use_cache=False)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.UNSUPPORTED_MAPPING
    assert result.reason == "This application cannot read book value from this company's IFRS filing."
