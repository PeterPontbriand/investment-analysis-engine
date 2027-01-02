"""The ways an annual report says that the company has no preferred shares. Every figure is made up."""

from typing import Any

import pytest

from investment_analysis_engine.data.financial.facts import FinancialField, ProviderFact
from tests._us_gaap_instance import CLASS_AXIS, UsGaapInstance
from tests.analysis.graham_value.test_sec_bvps_hardening import (
    NOW,
    _adapter,
    _add_common_direct,
    _annual_observation,
    _base_payload,
    _component_request,
    _us_gaap,
)

_PREFERRED = "us-gaap:PreferredStockMember"


def _payload(**concepts: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    """Return a company whose equity lines prove nothing about preferred shares, with ``concepts`` added."""
    payload = _base_payload()
    _add_common_direct(payload, 100_000_000.0)
    for name, (unit, observation) in concepts.items():
        _us_gaap(payload)[name] = {"units": {unit: [observation]}}
    return payload


def _preferred(payload: dict[str, Any], instance: UsGaapInstance | None = None) -> tuple[ProviderFact, ...]:
    return _adapter("SYN", payload, instance).fetch_facts(
        _component_request("SYN", FinancialField.PREFERRED_SHARES_OUTSTANDING), effective_as_of=NOW
    )


def _for_the_year(value: float) -> dict[str, Any]:
    return _annual_observation(value) | {"start": "2025-01-01"}


def _older(value: float) -> dict[str, Any]:
    return _annual_observation(value) | {"end": "2012-12-31", "accn": "0000123456-13-000001", "filed": "2013-02-20"}


@pytest.mark.parametrize(
    ("concept", "unit"),
    [
        ("PreferredStockSharesIssued", "shares"),
        ("PreferredStockValue", "USD"),
        ("PreferredStockValueOutstanding", "USD"),
    ],
)
def test_zero_shares_issued_or_a_zero_amount_says_there_are_none(concept: str, unit: str) -> None:
    (fact,) = _preferred(_payload(**{concept: (unit, _annual_observation(0))}))
    assert fact.value == 0
    assert any(note == f"evidence_pattern=the filing states {concept} as zero" for note in fact.notes)


def test_a_stated_zero_is_not_used_when_another_line_contradicts_it() -> None:
    zero = ("shares", _annual_observation(0))
    dividends = ("USD", _for_the_year(5_000_000))
    assert _preferred(_payload(PreferredStockSharesIssued=zero, DividendsPreferredStockCash=dividends)) == ()
    amount = ("USD", _annual_observation(9_000_000))
    assert _preferred(_payload(PreferredStockSharesIssued=zero, PreferredStockValue=amount)) == ()
    held = UsGaapInstance().fact("PreferredStockSharesOutstanding", 7, (CLASS_AXIS, _PREFERRED), unit="shares")
    assert _preferred(_payload(PreferredStockSharesIssued=zero), held) == ()


def test_a_count_of_an_older_report_is_never_the_count_of_the_newest() -> None:
    payload = _payload(PreferredStockSharesOutstanding=("shares", _older(5_944_250)))
    assert _preferred(payload) == ()
    (fact,) = _preferred(payload, UsGaapInstance().fact("Assets", 900))
    assert fact.value == 0


def test_a_filing_with_no_figure_about_preferred_shares_has_none() -> None:
    (fact,) = _preferred(_payload(), UsGaapInstance().fact("Assets", 900))
    assert fact.value == 0
    assert any("states no preferred share, amount or dividend for the year" in note for note in fact.notes)


def test_a_repurchase_of_nothing_does_not_point_to_preferred_shares() -> None:
    name = "PaymentsForRepurchaseOfPreferredStockAndPreferenceStock"
    silent = UsGaapInstance().fact("Assets", 900)
    assert [fact.value for fact in _preferred(_payload(**{name: ("USD", _for_the_year(0))}), silent)] == [0]
    assert _preferred(_payload(**{name: ("USD", _for_the_year(5_000_000))}), silent) == ()
