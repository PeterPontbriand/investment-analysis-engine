"""Book value per common share subtracts goodwill and other intangible assets. Every figure here is made up."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.financial.cache import InMemoryResolvedInputCache
from investment_analysis_engine.data.financial.facts import (
    UNESTABLISHED_INTANGIBLE_AMOUNT_MESSAGE,
    FinancialFactRequest,
    FinancialField,
)
from investment_analysis_engine.data.financial.provenance import (
    ComponentLineage,
    FinancialSubjectKind,
    ResolvedInput,
    SourceKind,
)
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID
from investment_analysis_engine.data.sec_edgar.intangible_assets import US_GAAP_INTANGIBLES, intangible_parts
from investment_analysis_engine.reporting.input_provenance import investor_input_lines
from tests.analysis.graham_value.test_sec_bvps_hardening import NOW, _adapter, _resolve_bvps
from tests.analysis.graham_value.test_sec_equity_lines_preferred import _observation, _payload

GOODWILL = "Goodwill"
OTHERS = "IntangibleAssetsNetExcludingGoodwill"
WITH_GOODWILL = "IntangibleAssetsNetIncludingGoodwill"
AMORTIZED = "FiniteLivedIntangibleAssetsNet"
NOT_AMORTIZED = "IndefiniteLivedIntangibleAssetsExcludingGoodwill"
TRADEMARKS = "IndefiniteLivedTrademarks"
OTHER_LINE = "OtherIntangibleAssetsNet"
# 1,000 of common stock and 9,000 of retained earnings add up to the equity, which proves zero preferred shares.
EQUITY = {"StockholdersEquity": 10_000, "CommonStockValue": 1_000, "RetainedEarningsAccumulatedDeficit": 9_000}


def _bvps(lines: Mapping[str, float]) -> ResolvedInput:
    result = _resolve_bvps("CORP", _payload({**EQUITY, **lines}, shares=100.0))
    assert result.status is CalculationStatus.OK, result.reason
    assert result.resolved_input is not None
    return result.resolved_input


@pytest.mark.parametrize(
    ("stated", "used"),
    [
        pytest.param({}, (), id="nothing stated"),
        pytest.param({GOODWILL: 50}, (GOODWILL,), id="goodwill alone"),
        pytest.param({OTHERS: 20}, (OTHERS,), id="others alone"),
        pytest.param({GOODWILL: 50, OTHERS: 20}, (GOODWILL, OTHERS), id="both"),
        pytest.param({GOODWILL: 50, OTHERS: 20, WITH_GOODWILL: 75}, (GOODWILL, OTHERS), id="complete parts win"),
        pytest.param({GOODWILL: 50, AMORTIZED: 15, NOT_AMORTIZED: 5}, (GOODWILL, AMORTIZED, NOT_AMORTIZED), id="life"),
        pytest.param({GOODWILL: 50, AMORTIZED: 15, TRADEMARKS: 5}, (GOODWILL, AMORTIZED, TRADEMARKS), id="trademarks"),
        pytest.param({GOODWILL: 50, OTHERS: 20, AMORTIZED: 20}, (GOODWILL, OTHERS), id="amortized is not added again"),
        pytest.param(
            {GOODWILL: 50, OTHERS: 15, AMORTIZED: 15, NOT_AMORTIZED: 5},
            (GOODWILL, AMORTIZED, NOT_AMORTIZED),
            id="the larger of two complete amounts",
        ),
        pytest.param({GOODWILL: 50, AMORTIZED: 15, WITH_GOODWILL: 75}, (WITH_GOODWILL,), id="incomplete parts lose"),
        pytest.param({GOODWILL: 50, WITH_GOODWILL: 50}, (WITH_GOODWILL,), id="equal"),
        pytest.param({GOODWILL: 50, OTHER_LINE: 8, AMORTIZED: 9}, (GOODWILL, AMORTIZED), id="overlapping other lines"),
        pytest.param({GOODWILL: 50, OTHER_LINE: 8}, (GOODWILL, OTHER_LINE), id="other line"),
        pytest.param({GOODWILL: 0}, (GOODWILL,), id="a stated zero stays stated"),
    ],
)
def test_each_asset_is_counted_once(stated: Mapping[str, int], used: tuple[str, ...]) -> None:
    amounts = {name: Decimal(amount) for name, amount in stated.items()}

    assert intangible_parts(amounts, US_GAAP_INTANGIBLES) == tuple((name, amounts[name]) for name in used)


def test_goodwill_and_other_intangible_assets_are_subtracted_from_equity() -> None:
    bvps = _bvps({GOODWILL: 3_000, OTHERS: 1_000})

    assert bvps.value == pytest.approx((10_000 - 4_000) / 100)
    assert bvps.lineage is not None
    intangibles = bvps.lineage.components[2]
    assert intangibles.field_name == FinancialField.INTANGIBLE_ASSETS.value
    assert intangibles.value == 4_000
    assert intangibles.provider_field == f"derived:us-gaap:{GOODWILL}+us-gaap:{OTHERS}"
    assert intangibles.lineage is not None
    assert [(part.provider_field, part.value) for part in intangibles.lineage.components] == [
        (f"us-gaap:{GOODWILL}", 3_000),
        (f"us-gaap:{OTHERS}", 1_000),
    ]
    text = "\n".join(investor_input_lines("Book value per common share", bvps))
    assert "Goodwill and other intangible assets (2025-12-31): 4,000 USD" in text
    assert "Other intangible assets (2025-12-31): 1,000 USD" in text


def test_they_are_subtracted_beside_preferred_equity() -> None:
    bvps = _bvps({GOODWILL: 3_000, "PreferredStockLiquidationPreferenceValue": 2_000})

    assert bvps.value == pytest.approx((10_000 - 2_000 - 3_000) / 100)


def test_book_value_can_become_negative() -> None:
    assert _bvps({GOODWILL: 12_000}).value == pytest.approx(-20.0)


def test_a_report_that_states_none_subtracts_nothing_and_says_so() -> None:
    bvps = _bvps({})

    assert bvps.value == pytest.approx(100.0)
    assert bvps.lineage is not None
    intangibles = bvps.lineage.components[2]
    assert intangibles.value == 0
    assert (intangibles.provider_field or "").startswith("inferred:")
    assert any("not an explicit zero" in note for note in intangibles.notes)
    assert "states no goodwill or other intangible assets" in "\n".join(investor_input_lines("Book value", bvps))


def test_an_amount_of_another_filing_or_date_is_not_read() -> None:
    payload = _payload(EQUITY, shares=100.0)
    payload["facts"]["us-gaap"][GOODWILL] = {
        "units": {"USD": [_observation(3_000, accession="0009-26"), {**_observation(4_000), "end": "2024-12-31"}]}
    }

    result = _resolve_bvps("CORP", payload)

    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(100.0)


@pytest.mark.parametrize("amounts", [(3_000, 3_100), (-5,)], ids=["two values", "negative"])
def test_an_amount_that_cannot_be_used_gives_no_book_value(amounts: tuple[int, ...]) -> None:
    payload = _payload(EQUITY, shares=100.0)
    payload["facts"]["us-gaap"][GOODWILL] = {"units": {"USD": [_observation(amount) for amount in amounts]}}

    result = _resolve_bvps("CORP", payload)

    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.INCOMPATIBLE_SCOPE
    assert UNESTABLISHED_INTANGIBLE_AMOUNT_MESSAGE in (result.reason or "")


def test_a_cached_book_value_from_before_the_subtraction_is_not_reused() -> None:
    cache = InMemoryResolvedInputCache(clock=lambda: NOW)
    request = FinancialFactRequest(
        subject_kind=FinancialSubjectKind.SECURITY,
        subject_id="CORP",
        field_name=FinancialField.BVPS,
        provider_id=SEC_PROVIDER_ID,
    )
    adapter = _adapter("CORP", _payload({**EQUITY, GOODWILL: 3_000}, shares=100.0))
    resolver = InputResolver(adapter, cache=cache, clock=lambda: NOW)
    current = resolver.resolve_bvps(request, use_cache=True).resolved_input
    assert current is not None
    assert current.lineage is not None
    reused = resolver.resolve_bvps(request, use_cache=True).resolved_input
    assert reused is not None
    assert reused.source_kind is SourceKind.CACHE

    equity, preferred, _, shares = current.lineage.components
    lineage = ComponentLineage(transformation="equity / shares", components=(equity, preferred, shares))
    earlier = replace(current, value=100.0, lineage=lineage)
    cache.put(resolver._build_cache_key(request), earlier)  # noqa: SLF001 - the entry an earlier version stored
    again = resolver.resolve_bvps(request, use_cache=True).resolved_input

    assert again is not None
    assert again.source_kind is SourceKind.DERIVED
    assert again.value == pytest.approx(70.0)
