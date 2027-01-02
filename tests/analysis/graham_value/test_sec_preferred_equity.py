"""Book value per common share of a company with preferred shares: equity less preferred equity.

JPMorgan Chase's figures are those of the 2026-12-05 capture of SEC Company Facts
(docs/project/milestones/v0.2/canadian-listings/CAN_EQUITY_LINES.md), in whole US dollars. Other figures are made up.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.cache import InMemoryResolvedInputCache
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialField
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind, ResolvedInput
from investment_analysis_engine.data.financial.resolution_trace import ResolutionOutcome
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID
from investment_analysis_engine.reporting.input_provenance import investor_input_lines
from tests._us_gaap_instance import UsGaapInstance
from tests.analysis.graham_value.test_sec_bvps_hardening import NOW, _adapter, _resolve_bvps
from tests.analysis.graham_value.test_sec_equity_lines_preferred import JPM, _observation, _payload

LIQUIDATION = "PreferredStockLiquidationPreferenceValue"
WITH_PAID_IN = "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount"
PLAIN = "PreferredStockValue"
ARREARS = "PreferredStockAmountOfPreferredDividendsInArrears"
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


def _with_arrears(*observations: dict[str, Any]) -> dict[str, Any]:
    payload = _payload({"StockholdersEquity": 10_000, LIQUIDATION: 1_200}, shares=100.0)
    payload["facts"]["us-gaap"][ARREARS] = {"units": {"USD": list(observations)}}
    return payload


@pytest.mark.parametrize("start", [None, "2024-10-01"])
def test_unpaid_preferred_dividends_are_subtracted_too(start: str | None) -> None:
    observation = _observation(300) if start is None else {**_observation(300), "start": start}

    result = _resolve_bvps("BANK", _with_arrears(observation))

    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((10_000 - 1_200 - 300) / 100)
    assert result.resolved_input.lineage is not None
    amount = result.resolved_input.lineage.components[1]
    assert amount.value == 1_500
    assert amount.provider_field == f"derived:us-gaap:{LIQUIDATION}+us-gaap:{ARREARS}"
    assert "preferred_dividends_in_arrears=300" in amount.notes
    text = "\n".join(investor_input_lines("Book value per share", result.resolved_input))
    assert "Preferred equity, liquidation preference and unpaid dividends (" in text


def test_the_largest_stated_amount_of_unpaid_dividends_is_used() -> None:
    result = _resolve_bvps("BANK", _with_arrears(_observation(100), {**_observation(300), "start": "2024-10-01"}))

    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((10_000 - 1_500) / 100)


@pytest.mark.parametrize("change", [{"accn": "0000000000-20-000001"}, {"end": "2001-12-31"}])
def test_unpaid_dividends_of_another_report_or_date_are_ignored(change: dict[str, str]) -> None:
    result = _resolve_bvps("BANK", _with_arrears({**_observation(300), **change}))

    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((10_000 - 1_200) / 100)


def test_a_negative_amount_of_unpaid_dividends_gives_no_book_value() -> None:
    result = _resolve_bvps("BANK", _with_arrears(_observation(-300)))

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.INCOMPATIBLE_SCOPE
    assert result.reason == NOT_ESTABLISHED


def test_a_cached_preferred_amount_from_before_the_unpaid_dividends_is_not_reused() -> None:
    cache = InMemoryResolvedInputCache(clock=lambda: NOW)
    resolver = InputResolver(_adapter("BANK", _with_arrears(_observation(300))), cache=cache, clock=lambda: NOW)
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="BANK",
        field_name=FinancialField.PREFERRED_EQUITY,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
    )
    current = resolver.resolve(request, use_cache=True).resolved_input
    assert current is not None
    earlier = replace(current, value=1_200.0, notes=(f"amount_used={LIQUIDATION}",))
    cache.put(resolver._build_cache_key(request), earlier)  # noqa: SLF001 - the entry an earlier version stored

    again = resolver.resolve(request, use_cache=True).resolved_input

    assert again is not None
    assert again.value == 1_500


# A filer that states its preferred shares for each class only, so Company Facts holds no amount and no count of them.
# The made-up lines add up to 9,900, which leaves 100 of the 10,000 for preferred stock.
BY_CLASS = {
    "StockholdersEquity": 10_000,
    "CommonStockValue": 1_000,
    "AdditionalPaidInCapital": 5_000,
    "RetainedEarningsAccumulatedDeficit": 3_900,
}
SERIES_A = "us-gaap:SeriesAPreferredStockMember"
SERIES_B = "us-gaap:SeriesBPreferredStockMember"


def _paying_dividends(payload: dict[str, Any]) -> dict[str, Any]:
    payload["facts"]["us-gaap"]["DividendsPreferredStock"] = {
        "units": {"USD": [{**_observation(60), "start": "2025-01-01"}]}
    }
    return payload


def _two_series() -> UsGaapInstance:
    instance = UsGaapInstance()
    for member, amount in ((SERIES_A, 900), (SERIES_B, 600)):
        instance.of_class(LIQUIDATION, amount, member)
    return instance


@pytest.mark.parametrize("dividends", [True, False])
def test_amounts_stated_for_each_class_are_read_from_the_filing(*, dividends: bool) -> None:
    payload = _payload(BY_CLASS, shares=100.0)

    result = _resolve_bvps("MAKER", _paying_dividends(payload) if dividends else payload, _two_series())

    assert result.status is CalculationStatus.OK, result.reason
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((10_000 - 1_500) / 100)
    assert result.resolved_input.lineage is not None
    amount = result.resolved_input.lineage.components[1]
    assert amount.value == 1_500
    assert amount.provider_field == f"us-gaap:{LIQUIDATION}"
    assert any("SeriesAPreferredStockMember=900; SeriesBPreferredStockMember=600" in note for note in amount.notes)


def test_total_equity_gives_the_year_end_when_stockholders_equity_is_not_stated() -> None:
    lines = {name: value for name, value in BY_CLASS.items() if name != "StockholdersEquity"}
    total = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    adapter = _adapter("MAKER", _paying_dividends(_payload({**lines, total: 10_000})), _two_series())

    (fact,) = adapter.fetch_facts(_preferred_equity_request(), effective_as_of=NOW)

    assert fact.value == 1_500


def _preferred_equity_request() -> FinancialFactRequest:
    return FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="MAKER",
        field_name=FinancialField.PREFERRED_EQUITY,
        provider_id=SEC_PROVIDER_ID,
        basis="fiscal_year_end",
    )


def test_dividends_without_any_amount_say_that_the_amount_is_not_established() -> None:
    result = _resolve_bvps("MAKER", _paying_dividends(_payload(BY_CLASS, shares=100.0)))

    assert result.reason == NOT_ESTABLISHED


def test_shares_redeemed_during_the_year_are_not_preferred_equity() -> None:
    instance = UsGaapInstance()
    instance.of_class("PreferredStockSharesOutstanding", 0, SERIES_A, unit="shares")
    adapter = _adapter("MAKER", _paying_dividends(_payload(BY_CLASS)), instance)

    assert adapter.fetch_facts(_preferred_equity_request(), effective_as_of=NOW) == ()


def test_the_filing_is_not_read_when_the_equity_lines_add_up_without_preferred_shares() -> None:
    requested: list[str] = []
    adapter = _adapter("MAKER", _payload({**BY_CLASS, "StockholdersEquity": 9_900}), requested=requested)

    assert adapter.fetch_facts(_preferred_equity_request(), effective_as_of=NOW) == ()
    assert requested == []


@pytest.mark.parametrize("by_class", [True, False])
def test_authorized_shares_alone_prove_zero_only_when_no_class_holds_shares(*, by_class: bool) -> None:
    payload = _with_shares(_payload(BY_CLASS, shares=100.0), "PreferredStockSharesAuthorized", 20)

    result = _resolve_bvps("MAKER", payload, _two_series() if by_class else None)

    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx((10_000 - (1_500 if by_class else 0)) / 100)


def test_a_cached_zero_from_before_the_share_classes_were_read_is_not_reused() -> None:
    payload = _with_shares(_payload(BY_CLASS, shares=100.0), "PreferredStockSharesAuthorized", 20)
    cache = InMemoryResolvedInputCache(clock=lambda: NOW)
    resolver = InputResolver(_adapter("MAKER", payload), cache=cache, clock=lambda: NOW)
    request = replace(_preferred_equity_request(), field_name=FinancialField.PREFERRED_SHARES_OUTSTANDING)
    current = resolver.resolve(request, use_cache=True).resolved_input
    assert current is not None
    unchecked = tuple(note for note in current.notes if not note.startswith("preferred_share_classes="))
    assert unchecked != current.notes
    cache.put(resolver._build_cache_key(request), replace(current, notes=unchecked))  # noqa: SLF001 - as stored before

    again = resolver.resolve(request, use_cache=True).resolved_input

    assert again is not None
    assert again.notes == current.notes
    assert again.source_kind is current.source_kind
