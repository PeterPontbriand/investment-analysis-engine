"""Zero preferred shares proven by equity lines that add up exactly to stockholders' equity.

The figures are those of the 2026-12-05 capture of SEC Company Facts for Microsoft, Apple, Costco, JPMorgan Chase and
Duke Energy (docs/project/milestones/v0.2/canadian-listings/CAN_EQUITY_LINES.md), in whole US dollars.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any, cast

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField, ProviderFact
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID
from tests.analysis.graham_value.test_sec_bvps_hardening import (
    ACCESSION,
    FILED,
    NOW,
    PERIOD_END,
    _adapter,
    _resolve_bvps,
)

ZERO_FIELD = "inferred:sec-company-facts:equity-lines-sum-no-preferred"
MSFT = {
    "StockholdersEquity": 442_387_000_000,
    "CommonStocksIncludingAdditionalPaidInCapital": 117_406_000_000,
    "RetainedEarningsAccumulatedDeficit": 328_265_000_000,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": -3_284_000_000,
}
AAPL = {
    "StockholdersEquity": 112_093_000_000,
    "CommonStocksIncludingAdditionalPaidInCapital": 104_815_000_000,
    "RetainedEarningsAccumulatedDeficit": 13_700_000_000,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": -6_422_000_000,
}
COST = {
    "StockholdersEquity": 35_803_000_000,
    "CommonStockValue": 2_000_000,
    "AdditionalPaidInCapitalCommonStock": 8_830_000_000,
    "RetainedEarningsAccumulatedDeficit": 28_591_000_000,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": -1_620_000_000,
}
JPM = {
    "StockholdersEquity": 362_438_000_000,
    "CommonStockValue": 4_105_000_000,
    "AdditionalPaidInCapitalCommonStock": 91_114_000_000,
    "RetainedEarningsAccumulatedDeficit": 416_055_000_000,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": -4_290_000_000,
    "TreasuryStockCommonValue": 164_591_000_000,
}
DUK = {
    "StockholdersEquity": 51_842_000_000,
    "CommonStockValue": 1_000_000,
    "AdditionalPaidInCapitalCommonStock": 45_614_000_000,
    "RetainedEarningsAccumulatedDeficit": 5_056_000_000,
    "AccumulatedOtherComprehensiveIncomeLossNetOfTax": 198_000_000,
}


def _observation(value: float, *, accession: str = ACCESSION, filed: str = FILED) -> dict[str, Any]:
    return {"end": PERIOD_END, "val": value, "accn": accession, "fy": 2025, "fp": "FY", "form": "10-K", "filed": filed}


def _payload(lines: Mapping[str, float], *, shares: float = 1_000_000_000.0) -> dict[str, Any]:
    us_gaap: dict[str, Any] = {name: {"units": {"USD": [_observation(value)]}} for name, value in lines.items()}
    us_gaap["CommonStockSharesOutstanding"] = {"units": {"shares": [_observation(shares)]}}
    return {"facts": {"us-gaap": us_gaap}}


def _preferred(ticker: str, payload: object) -> tuple[ProviderFact, ...]:
    return _adapter(ticker, payload).fetch_facts(
        FinancialFactRequest(
            subject_kind=FinancialSubjectKind.SECURITY,
            subject_id=ticker,
            field_name=FinancialField.PREFERRED_SHARES_OUTSTANDING,
            provider_id=SEC_PROVIDER_ID,
            basis="fiscal_year_end",
            as_of=NOW,
        ),
        effective_as_of=NOW,
    )


@pytest.mark.parametrize(("ticker", "lines"), [("MSFT", MSFT), ("AAPL", AAPL), ("COST", COST)])
def test_equity_lines_that_add_up_exactly_prove_zero_preferred_shares(ticker: str, lines: Mapping[str, float]) -> None:
    facts = _preferred(ticker, _payload(lines))

    assert len(facts) == 1
    assert facts[0].value == 0
    assert facts[0].provider_field == ZERO_FIELD
    notes = facts[0].notes
    assert any("evidence_pattern=equity lines add up exactly to stockholders' equity" in note for note in notes)
    equity_note = next(note for note in notes if note.startswith("equity_lines="))
    for name in lines:
        if name != "StockholdersEquity":
            assert name in equity_note


@pytest.mark.parametrize(("ticker", "lines"), [("MSFT", MSFT), ("AAPL", AAPL), ("COST", COST)])
def test_book_value_per_share_resolves_when_the_equity_lines_add_up(ticker: str, lines: Mapping[str, float]) -> None:
    result = _resolve_bvps(ticker, _payload(lines, shares=1_000_000_000.0))

    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(lines["StockholdersEquity"] / 1_000_000_000.0)


def test_treasury_stock_is_subtracted_and_the_sum_fails_on_a_stated_preferred_value() -> None:
    """JPMorgan's lines fall short of its equity by exactly its preferred stock, so no zero is proven."""
    payload = _payload(JPM)

    assert _preferred("JPM", payload) == ()

    with_preferred = copy.deepcopy(payload)
    cast(dict[str, Any], with_preferred["facts"]["us-gaap"])[
        "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount"
    ] = {"units": {"USD": [_observation(20_045_000_000)]}}
    assert _preferred("JPM", with_preferred) == ()


def test_treasury_stock_balances_the_sum_when_the_lines_match() -> None:
    lines = dict(JPM)
    lines["StockholdersEquity"] = 342_393_000_000

    facts = _preferred("JPM", _payload(lines))

    assert len(facts) == 1
    assert facts[0].provider_field == ZERO_FIELD


def test_duke_energy_lines_fall_short_without_any_preferred_concept() -> None:
    """The sum catches preferred equity that no concept name shows: 973 million short."""
    result = _resolve_bvps("DUK", _payload(DUK))

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.MISSING_FACT
    assert _preferred("DUK", _payload(DUK)) == ()


def test_a_sum_that_is_off_by_one_dollar_is_refused() -> None:
    lines = dict(MSFT)
    lines["RetainedEarningsAccumulatedDeficit"] += 1

    assert _preferred("MSFT", _payload(lines)) == ()


@pytest.mark.parametrize(
    "missing", ["CommonStocksIncludingAdditionalPaidInCapital", "RetainedEarningsAccumulatedDeficit"]
)
def test_a_missing_common_stock_or_retained_earnings_line_is_refused(missing: str) -> None:
    lines = {name: value for name, value in MSFT.items() if name != missing}
    lines["StockholdersEquity"] -= MSFT[missing]

    assert _preferred("MSFT", _payload(lines)) == ()


def test_lines_that_would_be_counted_twice_are_refused() -> None:
    lines = dict(MSFT)
    lines["CommonStockValue"] = 0

    assert _preferred("MSFT", _payload(lines)) == ()

    both_paid_in = dict(COST)
    both_paid_in["AdditionalPaidInCapital"] = 0
    assert _preferred("COST", _payload(both_paid_in)) == ()


def test_lines_of_another_accession_are_not_mixed_in() -> None:
    payload = _payload(MSFT)
    us_gaap = cast(dict[str, Any], payload["facts"]["us-gaap"])
    us_gaap["RetainedEarningsAccumulatedDeficit"]["units"]["USD"][0]["accn"] = "0002-26"

    assert _preferred("MSFT", payload) == ()


def test_a_later_restatement_of_a_line_does_not_change_the_result() -> None:
    """A 10-K/A filed after the as-of date states a different retained earnings; the anchor's own lines are used."""
    payload = _payload(MSFT)
    us_gaap = cast(dict[str, Any], payload["facts"]["us-gaap"])
    us_gaap["RetainedEarningsAccumulatedDeficit"]["units"]["USD"].append(
        _observation(1.0, accession="0003-27", filed="2027-03-01")
    )

    facts = _preferred("MSFT", payload)

    assert len(facts) == 1
    assert facts[0].available_at is not None
    assert facts[0].available_at.isoformat().startswith("2026-02-20")


def test_a_non_finite_line_is_refused() -> None:
    lines = dict(MSFT)
    payload = _payload(lines)
    cast(dict[str, Any], payload["facts"]["us-gaap"])["AccumulatedOtherComprehensiveIncomeLossNetOfTax"]["units"][
        "USD"
    ][0]["val"] = float("nan")

    assert _preferred("MSFT", payload) == ()


def test_a_dimensioned_or_duration_observation_is_not_a_line() -> None:
    payload = _payload(MSFT)
    us_gaap = cast(dict[str, Any], payload["facts"]["us-gaap"])
    duration = _observation(5.0)
    duration["start"] = "2025-01-01"
    us_gaap["RetainedEarningsAccumulatedDeficit"]["units"]["USD"].append(duration)

    assert len(_preferred("MSFT", payload)) == 1


def test_a_preferred_concept_still_blocks_a_sum_that_adds_up() -> None:
    payload = _payload(MSFT)
    cast(dict[str, Any], payload["facts"]["us-gaap"])["PreferredStockValue"] = {
        "units": {"USD": [_observation(1_000_000.0)]}
    }

    assert _preferred("MSFT", payload) == ()


def test_the_lines_do_not_prove_anything_for_an_ifrs_anchor() -> None:
    payload = _payload(MSFT)
    payload["facts"]["ifrs-full"] = {"Equity": {"units": {"USD": [_observation(1.0)]}}}

    result = _resolve_bvps("IFRS", {"facts": {"ifrs-full": payload["facts"]["ifrs-full"]}})

    assert result.status is not CalculationStatus.OK
