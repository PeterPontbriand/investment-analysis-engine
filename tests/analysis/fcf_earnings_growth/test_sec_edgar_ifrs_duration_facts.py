"""Step 2.5A B1-B exact IFRS duration-fact mapping tests."""

from __future__ import annotations

import json
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, datetime
from typing import Any

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    UnsupportedMappingError,
)
from investment_analysis_engine.data.financial.provenance import CapitalExpenditureSign, FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_IFRS_CAPITAL_EXPENDITURES_FIELD,
    SEC_IFRS_EPS_FIELD,
    SEC_IFRS_OPERATING_CASH_FLOW_FIELD,
    SEC_IFRS_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD,
    SEC_PROVIDER_ID,
    SecEdgarFinancialFactsAdapter,
)
from investment_analysis_engine.evaluation.fixtures.sec_edgar_fpi import SEC_FPI_FIXTURE_ROOT
from tests._ifrs_instance import nutrien, serve
from tests._sec_ticker_file import exchange_file

NOW = datetime(2026, 9, 1, 14, 0, tzinfo=UTC)


def _fixture(name: str) -> Any:
    """Load one approved minimized D0 evidence fragment."""
    return json.loads((SEC_FPI_FIXTURE_ROOT / name).read_text(encoding="utf-8"))


class _IfrsFetcher:
    """Serve one deterministic foreign-private-issuer fixture set."""

    def __init__(self, *, company_facts: object, submissions: object) -> None:
        self._company_facts = company_facts
        self._submissions = submissions

    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        not_found: ProviderFailureKind,  # noqa: ARG002
        provider_id: str,  # noqa: ARG002
    ) -> object:
        assert headers["User-Agent"] == "B1-B fixture tests@example.invalid"
        if "company_tickers_exchange.json" in url:
            return exchange_file(_fixture("company_tickers.json"))
        if "/companyfacts/" in url:
            return self._company_facts
        if "/submissions/" in url:
            return self._submissions
        raise AssertionError(f"Unexpected SEC URL: {url}")


def _adapter(issuer: str, *, company_facts: object | None = None) -> SecEdgarFinancialFactsAdapter:
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=_IfrsFetcher(
            company_facts=company_facts or _fixture(f"{issuer}_companyfacts.json"),
            submissions=_fixture(f"{issuer}_submissions.json"),
        ),
        clock=lambda: NOW,
        user_agent="B1-B fixture tests@example.invalid",
        instance_fetcher=serve(nutrien()),
    )


def _request(ticker: str, field: FinancialField) -> FinancialFactRequest:
    return FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id=ticker,
        field_name=field,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year",
        observation_count=1,
    )


@pytest.mark.parametrize(
    ("field", "expected_value", "provider_field"),
    [
        (FinancialField.EPS, 4.66, SEC_IFRS_EPS_FIELD),
        (
            FinancialField.WEIGHTED_AVERAGE_DILUTED_SHARES,
            486_518_000.0,
            SEC_IFRS_WEIGHTED_AVERAGE_DILUTED_SHARES_FIELD,
        ),
        (FinancialField.OPERATING_CASH_FLOW, 4_007_000_000.0, SEC_IFRS_OPERATING_CASH_FLOW_FIELD),
        (FinancialField.CAPITAL_EXPENDITURES, 1_882_000_000.0, SEC_IFRS_CAPITAL_EXPENDITURES_FIELD),
    ],
)
def test_ntr_exact_ifrs_duration_facts_preserve_lineage(
    field: FinancialField,
    expected_value: float,
    provider_field: str,
) -> None:
    adapter = _adapter("ntr")

    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None):
        facts = adapter.fetch_facts(_request("NTR", field), effective_as_of=NOW)

    assert len(facts) == 1
    assert facts[0].value == pytest.approx(expected_value)
    assert facts[0].provider_field == provider_field
    assert facts[0].provider_fact_id is not None
    assert provider_field in facts[0].provider_fact_id
    assert "accession=0001193125-26-081326" in facts[0].notes
    assert facts[0].fiscal_year == 2025


def test_ifrs_capex_uses_positive_expenditure_without_absolute_value() -> None:
    payload: dict[str, Any] = deepcopy(_fixture("ntr_companyfacts.json"))
    observations = payload["facts"]["ifrs-full"]["PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"][
        "units"
    ]["USD"]
    observations[0]["val"] = -1_882_000_000
    adapter = _adapter("ntr", company_facts=payload)

    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None):
        facts = adapter.fetch_facts(_request("NTR", FinancialField.CAPITAL_EXPENDITURES), effective_as_of=NOW)

    assert facts == ()


def test_ifrs_capex_lineage_declares_positive_expenditure_sign() -> None:
    adapter = _adapter("ntr")

    with adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None):
        facts = adapter.fetch_facts(_request("NTR", FinancialField.CAPITAL_EXPENDITURES), effective_as_of=NOW)

    assert facts[0].capital_expenditure_sign is CapitalExpenditureSign.POSITIVE_EXPENDITURE


def test_sap_broader_capex_concept_is_not_substituted_or_summed() -> None:
    adapter = _adapter("sap")

    with adapter.analysis_scope(subject_id="SAP", provider_id=SEC_PROVIDER_ID, as_of=None):
        operating_cash_flow = adapter.fetch_facts(
            _request("SAP", FinancialField.OPERATING_CASH_FLOW), effective_as_of=NOW
        )
        capital_expenditures = adapter.fetch_facts(
            _request("SAP", FinancialField.CAPITAL_EXPENDITURES), effective_as_of=NOW
        )

    assert len(operating_cash_flow) == 1
    assert operating_cash_flow[0].provider_field == SEC_IFRS_OPERATING_CASH_FLOW_FIELD
    assert capital_expenditures == ()


def test_ifrs_mapping_does_not_enable_instant_bvps_components() -> None:
    adapter = _adapter("ntr")
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="NTR",
        field_name=FinancialField.STOCKHOLDERS_EQUITY,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
        observation_count=1,
    )

    with (
        adapter.analysis_scope(subject_id="NTR", provider_id=SEC_PROVIDER_ID, as_of=None),
        pytest.raises(UnsupportedMappingError),
    ):
        adapter.fetch_facts(request, effective_as_of=NOW)
