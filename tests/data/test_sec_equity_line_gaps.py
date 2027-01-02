"""The equity line a filing does not tag, derived only where the filing's own figures prove it.

The figures are those SEC Company Facts gave on 2026-12-30 for the newest annual reports of Microsoft and Caterpillar,
in millions of US dollars.
"""

from __future__ import annotations

from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    InstantAbsenceReason,
    ProviderAmountSource,
    ProviderFact,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_DERIVED_STOCKHOLDERS_EQUITY_FIELD,
    SEC_PROVIDER_ID,
)
from tests.analysis.graham_value.test_sec_bvps_hardening import ACCESSION, NOW, _adapter, _resolve_bvps
from tests.analysis.graham_value.test_sec_equity_lines_preferred import _observation, _payload
from tests.data.test_instant_series import _MID, _NEW, _Y25, _reasons, _row, _series

_TOTAL = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
_PARENT = "StockholdersEquity"
_REDEEMABLE = "RedeemableNoncontrollingInterestEquityCarryingAmount"
_MSFT = {"Liabilities": 315_989.0, _PARENT: 442_387.0, "LiabilitiesAndStockholdersEquity": 758_376.0}
_CAT = {_TOTAL: 21_318.0, "MinorityInterest": 0.0}
_CAT_LINES = {
    "CommonStocksIncludingAdditionalPaidInCapital": 6_403.0,
    "RetainedEarningsAccumulatedDeficit": 62_413.0,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": -2_498.0,
    "TreasuryStockCommonValue": 45_000.0,
}


def _concepts(values: dict[str, float], accn: str = _NEW) -> dict[str, list[tuple[str, list[dict[str, Any]]]]]:
    return {name: [("USD", [_row("2025-12-31", value, accn)])] for name, value in values.items()}


def test_total_equity_is_stockholders_equity_where_the_balance_sheet_proves_it() -> None:
    result = _series(_concepts(_MSFT), FinancialField.TOTAL_EQUITY, ends=(_Y25,))

    fact = result.facts[0]
    assert fact.value == 442_387.0
    assert fact.provider_field.startswith("derived:us-gaap:StockholdersEquity-us-gaap:Liabilities-")
    assert fact.source_transformation is not None
    assert [source.value for source in fact.source_facts if isinstance(source, ProviderAmountSource)] == [
        442_387.0,
        315_989.0,
        758_376.0,
    ]


def test_total_equity_adds_a_tagged_noncontrolling_interest_and_proves_temporary_equity() -> None:
    values = {
        "Liabilities": 500.0,
        _PARENT: 100.0,
        "MinorityInterest": 20.0,
        _REDEEMABLE: 5.0,
        "LiabilitiesAndStockholdersEquity": 625.0,
    }

    result = _series(_concepts(values), FinancialField.TOTAL_EQUITY, ends=(_Y25,))

    assert result.facts[0].value == 120.0
    assert len(result.facts[0].source_facts) == 5


@pytest.mark.parametrize(
    "values",
    [
        _MSFT | {"LiabilitiesAndStockholdersEquity": 758_377.0},
        {name: value for name, value in _MSFT.items() if name != "LiabilitiesAndStockholdersEquity"},
    ],
    ids=["off_by_one", "no_total"],
)
def test_total_equity_is_unavailable_when_the_filing_does_not_prove_it(values: dict[str, float]) -> None:
    result = _series(_concepts(values), FinancialField.TOTAL_EQUITY, ends=(_Y25,))

    assert result.facts == ()
    assert _reasons(result) == {_Y25: InstantAbsenceReason.NOT_TAGGED}


_NO_LIABILITIES = {name: value for name, value in _MSFT.items() if name != "Liabilities"}


def test_a_balance_sheet_with_no_total_of_liabilities_gives_both_totals() -> None:
    equity = _series(_concepts(_NO_LIABILITIES), FinancialField.TOTAL_EQUITY, ends=(_Y25,))
    liabilities = _series(_concepts(_NO_LIABILITIES), FinancialField.TOTAL_LIABILITIES, ends=(_Y25,))
    assert [fact.value for fact in equity.facts] == [442_387.0]
    assert [fact.value for fact in liabilities.facts] == [315_989.0]

    shared = _concepts(_NO_LIABILITIES | {"MinorityInterest": 1_000.0})
    assert _series(shared, FinancialField.TOTAL_EQUITY, ends=(_Y25,)).facts[0].value == 443_387.0
    assert _series(shared, FinancialField.TOTAL_LIABILITIES, ends=(_Y25,)).facts[0].value == 314_989.0


@pytest.mark.parametrize("name", [_REDEEMABLE, "TemporaryEquityCarryingAmountAttributableToParent"])
def test_an_amount_of_outside_owners_that_has_no_place_leaves_both_totals_unavailable(name: str) -> None:
    for field in (FinancialField.TOTAL_EQUITY, FinancialField.TOTAL_LIABILITIES):
        assert _series(_concepts(_NO_LIABILITIES | {name: 5.0}), field, ends=(_Y25,)).facts == ()
        assert len(_series(_concepts(_NO_LIABILITIES | {name: 0.0}), field, ends=(_Y25,)).facts) == 1


def test_total_equity_terms_come_from_one_filing_in_one_currency_without_a_conflict() -> None:
    split = _concepts(_MSFT) | _concepts({_PARENT: 442_387.0}, _MID)
    assert _series(split, FinancialField.TOTAL_EQUITY, ends=(_Y25,)).facts == ()
    mixed = _concepts(_MSFT)
    mixed[_PARENT] = [("EUR", [_row("2025-12-31", 442_387.0, _NEW)])]
    assert _reasons(_series(mixed, FinancialField.TOTAL_EQUITY, ends=(_Y25,))) == {
        _Y25: InstantAbsenceReason.BASIS_MISMATCH
    }
    twice = _concepts(_MSFT)
    twice[_PARENT][0][1].append(_row("2025-12-31", 1.0, _NEW))
    assert _reasons(_series(twice, FinancialField.TOTAL_EQUITY, ends=(_Y25,))) == {_Y25: InstantAbsenceReason.CONFLICT}


def test_a_tagged_total_equity_wins_and_ifrs_is_never_derived() -> None:
    tagged = _series(_concepts(_MSFT | {_TOTAL: 400.0}), FinancialField.TOTAL_EQUITY, ends=(_Y25,))
    assert tagged.facts[0].value == 400.0
    assert tagged.facts[0].source_facts == ()
    ifrs = _series(_concepts(_MSFT), FinancialField.TOTAL_EQUITY, ends=(_Y25,), namespace="ifrs-full")
    assert ifrs.facts == ()


def _equity(values: dict[str, float]) -> tuple[ProviderFact, ...]:
    return _adapter("CAT", _payload(values)).fetch_facts(
        FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id="CAT",
            field_name=FinancialField.STOCKHOLDERS_EQUITY,
            provider_id=SEC_PROVIDER_ID,
            basis="fiscal_year_end",
            as_of=NOW,
        ),
        effective_as_of=NOW,
    )


@pytest.mark.parametrize(("noncontrolling", "expected"), [(0.0, 21_318.0), (40.0, 21_278.0)])
def test_stockholders_equity_is_total_equity_less_a_stated_noncontrolling_interest(
    noncontrolling: float, expected: float
) -> None:
    facts = _equity(_CAT | {"MinorityInterest": noncontrolling})

    assert facts[0].value == expected
    assert facts[0].provider_field == SEC_DERIVED_STOCKHOLDERS_EQUITY_FIELD
    assert f"accession={ACCESSION}" in facts[0].notes
    assert [source.value for source in facts[0].source_facts if isinstance(source, ProviderAmountSource)] == [
        21_318.0,
        noncontrolling,
    ]


def test_total_equity_alone_is_stockholders_equity_only_when_nothing_belongs_to_outside_owners() -> None:
    (alone,) = _equity({_TOTAL: 21_318.0})
    assert (alone.value, alone.provider_field) == (21_318.0, f"us-gaap:{_TOTAL}")
    assert _equity({_TOTAL: 21_318.0, "NetIncomeLossAttributableToNoncontrollingInterest": 7.0}) == ()


def test_a_tagged_stockholders_equity_wins() -> None:
    tagged = _equity(_CAT | {_PARENT: 21_000.0})
    assert [(fact.value, fact.source_facts) for fact in tagged] == [(21_000.0, ())]


def test_a_newer_year_is_derived_over_an_older_tagged_line() -> None:
    payload = _payload(_CAT)
    older = _observation(19_000.0, accession="0000-25", filed="2025-02-20") | {"end": "2024-12-31"}
    payload["facts"]["us-gaap"][_PARENT] = {"units": {"USD": [older]}}

    result = _resolve_bvps("CAT", payload | {})

    assert result.status is not CalculationStatus.PROVIDER_ERROR
    facts = _adapter("CAT", payload).fetch_facts(
        FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id="CAT",
            field_name=FinancialField.STOCKHOLDERS_EQUITY,
            provider_id=SEC_PROVIDER_ID,
            basis="fiscal_year_end",
            as_of=NOW,
        ),
        effective_as_of=NOW,
    )
    assert [fact.value for fact in facts] == [21_318.0]


def test_book_value_per_share_resolves_from_a_derived_stockholders_equity() -> None:
    result = _resolve_bvps("CAT", _payload(_CAT | _CAT_LINES, shares=470.0))

    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(21_318.0 / 470.0)
