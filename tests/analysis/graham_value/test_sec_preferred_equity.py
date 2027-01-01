"""Book value per common share of a company with preferred shares: equity less preferred equity.

JPMorgan Chase's figures are those of the 2026-12-05 capture of SEC Company Facts
(docs/project/milestones/v0.2/canadian-listings/CAN_EQUITY_LINES.md), in whole US dollars. Other figures are made up.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.facts import FinancialField
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.data.financial.resolution_trace import ResolutionOutcome
from investment_analysis_engine.reporting.input_provenance import investor_input_lines
from tests.analysis.graham_value.test_sec_bvps_hardening import _resolve_bvps
from tests.analysis.graham_value.test_sec_equity_lines_preferred import JPM, _observation, _payload

LIQUIDATION = "PreferredStockLiquidationPreferenceValue"
WITH_PAID_IN = "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount"
PLAIN = "PreferredStockValue"
WITH_PAID_IN_GROSS = "PreferredStockIncludingAdditionalPaidInCapital"
NOT_ESTABLISHED = (
    "The company has preferred shares, and the amount of preferred equity could not be established from the annual "
    "report."
)
SHARES = 2_696_200_000.0
# Lines that add up exactly, with 1,000 of preferred stock at its plain amount: 100 + 5,000 + 3,900 + 1,000 = 10,000.
PLAIN_LINES = {
    "StockholdersEquity": 10_000,
    "CommonStocksIncludingAdditionalPaidInCapital": 5_100,
    "RetainedEarningsAccumulatedDeficit": 3_900,
    PLAIN: 1_000,
}


def _with_shares(payload: dict[str, Any], name: str, value: float) -> dict[str, Any]:
    payload["facts"]["us-gaap"][name] = {"units": {"shares": [_observation(value)]}}
    return payload


def _amount_component(lines: Mapping[str, float], *, count: float | None = 40.0) -> ResolvedInput:
    payload = _payload(lines, shares=100.0)
    if count is not None:
        _with_shares(payload, "PreferredStockSharesOutstanding", count)
    result = _resolve_bvps("BANK", payload)
    assert result.status is CalculationStatus.OK, result.reason
    assert result.resolved_input is not None
    assert result.resolved_input.lineage is not None
    equity, amount, intangibles, shares = result.resolved_input.lineage.components
    assert amount.field_name == FinancialField.PREFERRED_EQUITY.value
    assert intangibles.value == 0
    assert result.resolved_input.value == pytest.approx((equity.value - amount.value) / shares.value)
    return amount


def test_jpmorgan_subtracts_the_liquidation_preference_without_a_preferred_share_count() -> None:
    payload = _payload({**JPM, WITH_PAID_IN: 20_045_000_000, LIQUIDATION: 20_100_000_000}, shares=SHARES)
    _with_shares(payload, "PreferredStockSharesIssued", 2_005_375)

    result = _resolve_bvps("JPM", payload)

    assert result.status is CalculationStatus.OK, result.reason
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((362_438_000_000 - 20_100_000_000) / SHARES)
    assert result.resolved_input.value == pytest.approx(126.97, abs=0.005)
    assert result.resolved_input.lineage is not None
    amount = result.resolved_input.lineage.components[1]
    assert amount.value == 20_100_000_000
    assert amount.provider_field == f"us-gaap:{LIQUIDATION}"
    assert f"amount_used={LIQUIDATION}" in amount.notes
    assert any(note.startswith("accession=") for note in amount.notes)
    assert any(WITH_PAID_IN in note and "20045000000" in note for note in amount.notes)


@pytest.mark.parametrize(
    ("amounts", "used", "value"),
    [
        ({WITH_PAID_IN: 1_000}, WITH_PAID_IN, 1_000),
        ({WITH_PAID_IN_GROSS: 1_000}, WITH_PAID_IN_GROSS, 1_000),
        ({WITH_PAID_IN: 1_000, WITH_PAID_IN_GROSS: 1_100}, WITH_PAID_IN, 1_000),
        ({LIQUIDATION: 1_200}, LIQUIDATION, 1_200),
        ({WITH_PAID_IN: 1_300, LIQUIDATION: 1_200}, WITH_PAID_IN, 1_300),
        ({WITH_PAID_IN: 1_200, LIQUIDATION: 1_200}, LIQUIDATION, 1_200),
    ],
)
def test_the_larger_stated_amount_is_subtracted(amounts: Mapping[str, float], used: str, value: float) -> None:
    amount = _amount_component({"StockholdersEquity": 10_000, **amounts})

    assert amount.provider_field == f"us-gaap:{used}"
    assert amount.value == value


def test_the_plain_amount_is_subtracted_when_the_equity_lines_prove_it_is_whole() -> None:
    amount = _amount_component(PLAIN_LINES)

    assert amount.provider_field == f"us-gaap:{PLAIN}"
    assert amount.value == 1_000


def test_a_liquidation_preference_is_used_when_the_plain_amount_is_not_proven() -> None:
    amount = _amount_component({"StockholdersEquity": 10_000, PLAIN: 5, LIQUIDATION: 900})

    assert amount.provider_field == f"us-gaap:{LIQUIDATION}"


@pytest.mark.parametrize(
    "lines",
    [
        pytest.param({"StockholdersEquity": 10_000}, id="share count only"),
        pytest.param({"StockholdersEquity": 10_000, PLAIN: 1_000}, id="plain amount without equity lines"),
        pytest.param({**PLAIN_LINES, "StockholdersEquity": 10_001}, id="lines do not add up"),
        pytest.param(
            {
                "StockholdersEquity": 10_000,
                "CommonStockValue": 100,
                "AdditionalPaidInCapital": 5_000,
                "RetainedEarningsAccumulatedDeficit": 3_900,
                PLAIN: 1_000,
            },
            id="paid-in capital may belong to preferred shares",
        ),
        pytest.param({"StockholdersEquity": 10_000, LIQUIDATION: 0}, id="zero amount"),
    ],
)
def test_no_book_value_when_no_amount_can_be_trusted(lines: Mapping[str, float]) -> None:
    payload = _with_shares(_payload(lines, shares=100.0), "PreferredStockSharesOutstanding", 40.0)

    result = _resolve_bvps("BANK", payload)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason == NOT_ESTABLISHED
    assert result.reason_code is ReasonCode.INCOMPATIBLE_SCOPE
    # The explanation of a run without a result blames the last input that did not succeed.
    assert [
        event.field_name
        for event in result.resolution_trace.events
        if event.field_name != FinancialField.BVPS.value and event.outcome is not ResolutionOutcome.SUCCESS
    ][-1] == FinancialField.PREFERRED_EQUITY.value


def test_two_disagreeing_amounts_of_one_line_give_no_book_value() -> None:
    payload = _payload({"StockholdersEquity": 10_000, LIQUIDATION: 1_000}, shares=100.0)
    payload["facts"]["us-gaap"][LIQUIDATION]["units"]["USD"].append(_observation(1_100))

    result = _resolve_bvps("BANK", payload)

    assert result.reason == NOT_ESTABLISHED


def test_without_a_count_or_an_amount_the_missing_count_stays_the_finding() -> None:
    payload = _payload(JPM, shares=SHARES)

    result = _resolve_bvps("JPM", payload)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.MISSING_FACT
    assert result.reason is not None
    assert result.reason.startswith("The preferred share count could not be resolved")


def test_the_evidence_names_which_amount_was_subtracted() -> None:
    result = _resolve_bvps("BANK", _payload({"StockholdersEquity": 10_000, LIQUIDATION: 1_200}, shares=100.0))

    assert result.resolved_input is not None
    text = "\n".join(investor_input_lines("Book value per share", result.resolved_input))
    assert "Preferred equity, liquidation preference (" in text
