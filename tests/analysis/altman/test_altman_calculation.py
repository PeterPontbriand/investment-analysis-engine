"""The Altman Z-Score calculation: both models, every zone cut-off and every unavailable case.

Expected values are written here as literals or exact ``Fraction`` arithmetic. The calculation never produces them.
Operands are whole numbers and total assets and total liabilities are 100, so each ratio is exact and a score can sit
exactly on a cut-off.
"""

from dataclasses import replace

import pytest

from investment_analysis_engine.analysis.shared.market_cap import MarketCapEvidence
from investment_analysis_engine.analysis.shared.metric_evidence import InputUnavailable, MetricEvidence, Operand
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.data.financial.provenance import ResolvedInput
from investment_analysis_engine.strategies.altman.calculation import AltmanInputs, AltmanScore, calculate_altman
from investment_analysis_engine.strategies.altman.vocabulary import AltmanModel, AltmanZone
from tests.analysis.shared._issuer_inputs import synthetic


def fact(name: str, value: float, *, currency: str | None = "USD") -> ResolvedInput:
    """Return a synthetic resolved input of ``value`` in ``currency``."""
    return replace(synthetic(name, float(value)), currency=currency)


def market_cap(value: float, *, currency: str = "USD") -> MarketCapEvidence:
    """Return ok market capitalization evidence of ``value``."""
    return MarketCapEvidence(MetricResult.ok(float(value)), filing_currency=currency)


def ebit(value: float) -> MetricEvidence:
    """Return ok EBIT evidence of ``value`` with one operand."""
    return MetricEvidence(MetricResult.ok(float(value)), operands=(Operand("ebit", fact("ebit", value)),))


def double_prime(  # noqa: PLR0913
    wc: float, re: float, ebit_value: float, equity: float, *, assets: float = 100, liabilities: float = 100
) -> AltmanInputs:
    """Return Z'' inputs whose working capital is ``wc`` (current assets ``wc``, current liabilities 0)."""
    return AltmanInputs(
        model=AltmanModel.Z_DOUBLE_PRIME,
        current_assets=fact("current_assets", wc),
        current_liabilities=fact("current_liabilities", 0),
        total_assets=fact("total_assets", assets),
        total_liabilities=fact("total_liabilities", liabilities),
        retained_earnings=fact("retained_earnings", re),
        ebit=ebit(ebit_value),
        total_equity=fact("total_equity", equity),
    )


def classic(wc: float, re: float, ebit_value: float, cap: float, sales: float) -> AltmanInputs:
    """Return classic Z inputs with total assets and total liabilities of 100."""
    return AltmanInputs(
        model=AltmanModel.Z,
        current_assets=fact("current_assets", wc),
        current_liabilities=fact("current_liabilities", 0),
        total_assets=fact("total_assets", 100),
        total_liabilities=fact("total_liabilities", 100),
        retained_earnings=fact("retained_earnings", re),
        ebit=ebit(ebit_value),
        sales=fact("sales", sales),
        market_capitalization=market_cap(cap),
    )


# Whole-number operands whose score is exactly the cut-off: 6.56 X1 + 3.26 X2 + 6.72 X3 + 1.05 X4 = 1.10 and 2.60.
DOUBLE_PRIME_AT_DISTRESS = (-5, 0, -5, 168)
DOUBLE_PRIME_AT_SAFE = (-5, 12, -1, 248)
# 1.2 X1 + 1.4 X2 + 3.3 X3 + 0.6 X4 + 0.999 X5 = 1.81 and 2.99.
CLASSIC_AT_DISTRESS = (-5, -4, -4, 10, 200)
CLASSIC_AT_SAFE = (-5, -5, -1, 26, 300)


def _zone(score: AltmanScore) -> AltmanZone | None:
    return score.zone


def test_double_prime_score_matches_the_hand_calculation() -> None:
    """Z'' of ratios 0.10, 0.20, 0.15 and 0.80 is 6.56*0.10 + 3.26*0.20 + 6.72*0.15 + 1.05*0.80 = 3.156."""
    score = calculate_altman(double_prime(10, 20, 15, 80))
    assert score.score.status is MetricStatus.OK
    assert score.score.value == pytest.approx(3.156)
    assert score.zone is AltmanZone.SAFE
    assert [item.name for item in score.variables] == ["x1", "x2", "x3", "x4"]
    assert [item.ratio.value for item in score.variables] == pytest.approx([0.10, 0.20, 0.15, 0.80])


def test_classic_score_matches_the_hand_calculation() -> None:
    """Z of ratios 0.10, 0.20, 0.15, 0.50 and 1.00 is 0.12 + 0.28 + 0.495 + 0.30 + 0.999 = 2.194."""
    score = calculate_altman(classic(10, 20, 15, 50, 100))
    assert score.score.value == pytest.approx(2.194)
    assert score.zone is AltmanZone.GREY
    assert [item.name for item in score.variables] == ["x1", "x2", "x3", "x4", "x5"]


@pytest.mark.parametrize(
    ("operands", "zone"),
    [
        (DOUBLE_PRIME_AT_DISTRESS, AltmanZone.GREY),
        (DOUBLE_PRIME_AT_SAFE, AltmanZone.GREY),
    ],
)
def test_double_prime_cut_offs_are_grey(operands: tuple[int, int, int, int], zone: AltmanZone) -> None:
    """A Z'' score exactly on either cut-off is in the grey zone."""
    assert calculate_altman(double_prime(*operands)).zone is zone


def test_double_prime_either_side_of_each_cut_off() -> None:
    """One more or one less EBIT unit moves a score on a cut-off into the next zone."""
    wc, re, eb, eq = DOUBLE_PRIME_AT_DISTRESS
    assert calculate_altman(double_prime(wc, re, eb - 1, eq)).zone is AltmanZone.DISTRESS
    assert calculate_altman(double_prime(wc, re, eb + 1, eq)).zone is AltmanZone.GREY
    wc, re, eb, eq = DOUBLE_PRIME_AT_SAFE
    assert calculate_altman(double_prime(wc, re, eb - 1, eq)).zone is AltmanZone.GREY
    assert calculate_altman(double_prime(wc, re, eb + 1, eq)).zone is AltmanZone.SAFE


def test_classic_cut_offs_are_grey_and_either_side_changes_the_zone() -> None:
    """A classic Z score exactly on either cut-off is grey; one EBIT unit either way changes the zone."""
    wc, re, eb, cap, sales = CLASSIC_AT_DISTRESS
    assert calculate_altman(classic(wc, re, eb, cap, sales)).zone is AltmanZone.GREY
    assert calculate_altman(classic(wc, re, eb - 1, cap, sales)).zone is AltmanZone.DISTRESS
    wc, re, eb, cap, sales = CLASSIC_AT_SAFE
    assert calculate_altman(classic(wc, re, eb, cap, sales)).zone is AltmanZone.GREY
    assert calculate_altman(classic(wc, re, eb + 1, cap, sales)).zone is AltmanZone.SAFE


def test_negative_retained_earnings_equity_and_working_capital_are_valid() -> None:
    """Negative operands are numbers, not failures: Z'' of -0.5, -0.5, -0.1 and -0.2 is below zero."""
    score = calculate_altman(double_prime(-50, -50, -10, -20))
    assert score.score.status is MetricStatus.OK
    assert score.score.value == pytest.approx(-6.56 * 0.5 - 3.26 * 0.5 - 6.72 * 0.1 - 1.05 * 0.2)
    assert score.zone is AltmanZone.DISTRESS


@pytest.mark.parametrize(("assets", "liabilities"), [(0, 100), (-1, 100), (100, 0), (100, -1)])
def test_a_nonpositive_denominator_makes_the_score_unavailable(assets: float, liabilities: float) -> None:
    """Total assets and total liabilities must be positive wherever they divide."""
    score = calculate_altman(double_prime(10, 10, 10, 10, assets=assets, liabilities=liabilities))
    assert score.score.status is MetricStatus.UNAVAILABLE
    assert score.score.reason_code is ReasonCode.NONPOSITIVE_DENOMINATOR
    assert score.zone is None


def test_a_missing_operand_makes_the_score_unavailable_with_its_reason() -> None:
    """No partial score: one unavailable operand makes the whole score unavailable with that operand's reason."""
    inputs = replace(
        double_prime(10, 10, 10, 10),
        retained_earnings=InputUnavailable(ReasonCode.MISSING_FACT, "The filings report no retained earnings."),
    )
    score = calculate_altman(inputs)
    assert score.score.status is MetricStatus.UNAVAILABLE
    assert score.score.reason_code is ReasonCode.MISSING_FACT
    assert score.zone is None
    assert [item.ratio.status for item in score.variables] == [
        MetricStatus.OK,
        MetricStatus.UNAVAILABLE,
        MetricStatus.OK,
        MetricStatus.OK,
    ]


def test_unavailable_market_capitalization_makes_the_classic_z_unavailable() -> None:
    """The classic Z does not fall back to Z'': it is unavailable with the market capitalization's reason."""
    inputs = replace(
        classic(10, 10, 10, 50, 100),
        market_capitalization=InputUnavailable(ReasonCode.MARKET_CAP_UNAVAILABLE, "The quote is unavailable."),
    )
    score = calculate_altman(inputs)
    assert score.model is AltmanModel.Z
    assert score.score.reason_code is ReasonCode.MARKET_CAP_UNAVAILABLE
    assert score.zone is None


def test_a_refused_market_capitalization_result_keeps_its_reason_code() -> None:
    """A shared market-capitalization refusal passes its reason code to the score."""
    refused = MarketCapEvidence(
        MetricResult.failure(MetricStatus.UNAVAILABLE, ReasonCode.MISSING_FACT, "No share count."),
        filing_currency="USD",
    )
    score = calculate_altman(replace(classic(10, 10, 10, 50, 100), market_capitalization=refused))
    assert score.score.reason_code is ReasonCode.MISSING_FACT


def test_a_quote_in_another_currency_makes_the_classic_z_unavailable() -> None:
    """The market capitalization in euros over liabilities in dollars is refused; the strategy converts nothing."""
    inputs = replace(classic(10, 10, 10, 50, 100), market_capitalization=market_cap(50, currency="EUR"))
    score = calculate_altman(inputs)
    assert score.score.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY


def test_operands_in_mixed_currencies_make_the_ratio_unavailable() -> None:
    """Retained earnings in euros over total assets in dollars makes X2 and the score unavailable."""
    inputs = replace(double_prime(10, 10, 10, 10), retained_earnings=fact("retained_earnings", 10, currency="EUR"))
    score = calculate_altman(inputs)
    assert score.score.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY


def test_an_operand_without_a_currency_makes_the_ratio_unavailable() -> None:
    """A monetary operand that states no currency cannot be compared."""
    inputs = replace(double_prime(10, 10, 10, 10), total_equity=fact("total_equity", 10, currency=None))
    assert calculate_altman(inputs).score.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY


def test_a_score_beyond_the_finite_range_is_unavailable() -> None:
    """A ratio that does not fit a double never becomes infinity."""
    score = calculate_altman(double_prime(1e308, 0, 0, 0, assets=1e-300))
    assert score.score.status is MetricStatus.UNAVAILABLE
    assert score.zone is None


def test_inputs_hold_exactly_the_operands_of_the_model() -> None:
    """Z'' without equity, or with sales, and classic Z without sales are refused at construction."""
    with pytest.raises(ValueError, match="exactly the operands"):
        replace(double_prime(1, 1, 1, 1), total_equity=None)
    with pytest.raises(ValueError, match="exactly the operands"):
        replace(double_prime(1, 1, 1, 1), sales=fact("sales", 1))
    with pytest.raises(ValueError, match="exactly the operands"):
        replace(classic(1, 1, 1, 1, 1), sales=None)


def _classic_x4(preferred: ResolvedInput | InputUnavailable | None, *, currency: str = "USD") -> AltmanScore:
    """Score a manufacturer with a market capitalization of 60 and total liabilities of 100."""
    inputs = classic(10, 20, 15, 60, 50)
    return calculate_altman(
        replace(inputs, market_capitalization=market_cap(60, currency=currency), preferred_equity=preferred)
    )


def test_preferred_shares_are_part_of_the_market_value_of_equity() -> None:
    """X4 is (60 + 15) / 100, and both amounts are its operands."""
    x4 = _classic_x4(fact("preferred_equity", 15)).variables[3]
    assert x4.ratio.value == pytest.approx(0.75)
    assert "preferred_equity" in [operand.name for operand in x4.operands]


def test_without_preferred_shares_x4_is_the_market_capitalization_to_total_liabilities() -> None:
    x4 = _classic_x4(None).variables[3]
    assert x4.ratio.value == pytest.approx(0.60)
    assert x4.diagnostics == ()


def test_a_preferred_amount_that_cannot_be_relied_on_is_left_out_and_noted() -> None:
    score = _classic_x4(InputUnavailable(ReasonCode.INCOMPATIBLE_SCOPE, "No amount."))
    x4 = score.variables[3]
    assert x4.ratio.value == pytest.approx(0.60)
    assert score.score.status is MetricStatus.OK
    assert x4.diagnostics == ("Preferred shares are not included in X4.",)


def test_a_preferred_amount_in_another_currency_is_never_added() -> None:
    score = _classic_x4(fact("preferred_equity", 15, currency="EUR"))
    assert score.variables[3].ratio.status is not MetricStatus.OK
    assert score.score.status is not MetricStatus.OK


def test_double_prime_takes_no_preferred_amount() -> None:
    with pytest.raises(ValueError, match="selected model"):
        replace(double_prime(10, 20, 15, 80), preferred_equity=fact("preferred_equity", 15))
