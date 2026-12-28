"""The Market beta calculation, checked against hand-worked values and exact rational arithmetic.

Every return here is a synthetic number. The expected values are worked out by hand or with ``fractions.Fraction`` in
this file; the calculation never produces them.
"""

import math
import random
from fractions import Fraction

import pytest

from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.evaluation.fixtures.market_beta import BENCHMARK_RETURNS, NOISY_RETURNS
from investment_analysis_engine.strategies.market_beta.calculation import (
    BLUME_PRIOR,
    BLUME_WEIGHT,
    BetaReturnPair,
    beta_statistics,
)


def _pairs(
    instrument: list[float] | tuple[float, ...], benchmark: list[float] | tuple[float, ...]
) -> list[BetaReturnPair]:
    return [
        BetaReturnPair(CalendarMonth(2020 + index // 12, index % 12 + 1), y, x)
        for index, (y, x) in enumerate(zip(instrument, benchmark, strict=True))
    ]


def _value(metric: MetricResult) -> float:
    assert metric.status is MetricStatus.OK, metric
    assert metric.value is not None
    return metric.value


def test_three_pairs_worked_by_hand() -> None:
    # x = (1%, 2%, 3%), y = (2%, 1%, 6%): means 2% and 3%; Sxx = 0.0002, Syy = 0.0014, Sxy = 0.0004.
    statistics = beta_statistics(_pairs([0.02, 0.01, 0.06], [0.01, 0.02, 0.03]))
    assert _value(statistics.beta) == pytest.approx(2.0, abs=1e-12)
    assert _value(statistics.adjusted_beta) == pytest.approx(0.67 * 2.0 + 0.33, abs=1e-12)
    assert _value(statistics.correlation) == pytest.approx(0.0004 / math.sqrt(0.0002 * 0.0014), abs=1e-12)
    assert _value(statistics.r_squared) == pytest.approx(4 / 7, abs=1e-12)
    # (Syy - b * Sxy) / (n - 2) / Sxx = (0.0014 - 0.0008) / 1 / 0.0002 = 3.
    assert _value(statistics.standard_error) == pytest.approx(math.sqrt(3), abs=1e-12)
    assert statistics.pair_count == 3


def _exact(
    instrument: tuple[float, ...], benchmark: tuple[float, ...]
) -> tuple[Fraction, Fraction, Fraction, Fraction]:
    """Return Sxx, Syy, Sxy and n of the float inputs, each exact."""
    xs = [Fraction(value) for value in benchmark]
    ys = [Fraction(value) for value in instrument]
    n = Fraction(len(xs))
    mean_x, mean_y = sum(xs, Fraction(0)) / n, sum(ys, Fraction(0)) / n
    sxx = sum(((x - mean_x) ** 2 for x in xs), Fraction(0))
    syy = sum(((y - mean_y) ** 2 for y in ys), Fraction(0))
    sxy = sum(((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)), Fraction(0))
    return sxx, syy, sxy, n


def test_the_noisy_series_agrees_with_exact_rational_arithmetic() -> None:
    sxx, syy, sxy, n = _exact(NOISY_RETURNS, BENCHMARK_RETURNS)
    beta = sxy / sxx
    statistics = beta_statistics(_pairs(NOISY_RETURNS, BENCHMARK_RETURNS))
    assert _value(statistics.beta) == pytest.approx(float(beta), rel=1e-13)
    assert _value(statistics.adjusted_beta) == pytest.approx(
        float(Fraction("0.67") * beta + Fraction("0.33")), rel=1e-13
    )
    assert _value(statistics.r_squared) == pytest.approx(float(sxy * sxy / (sxx * syy)), rel=1e-13)
    assert _value(statistics.standard_error) == pytest.approx(
        math.sqrt(float((syy - beta * sxy) / (n - 2) / sxx)), rel=1e-12
    )
    assert statistics.pair_count == len(NOISY_RETURNS)


def test_the_order_of_the_months_does_not_change_the_beta() -> None:
    pairs = _pairs(NOISY_RETURNS, BENCHMARK_RETURNS)
    shuffled = list(pairs)
    random.Random(7).shuffle(shuffled)
    assert _value(beta_statistics(shuffled).beta) == pytest.approx(_value(beta_statistics(pairs).beta), rel=1e-15)


def test_an_exact_line_has_a_correlation_of_one_and_a_standard_error_near_zero() -> None:
    instrument = [1.5 * value + 0.002 for value in BENCHMARK_RETURNS]
    statistics = beta_statistics(_pairs(instrument, BENCHMARK_RETURNS))
    assert _value(statistics.beta) == pytest.approx(1.5, rel=1e-12)
    assert _value(statistics.correlation) == pytest.approx(1.0, abs=1e-12)
    assert _value(statistics.correlation) <= 1.0
    # The residual sum is rounding only, so its square root is of the order of 1e-8.
    assert _value(statistics.standard_error) == pytest.approx(0.0, abs=1e-7)


def test_a_negative_relationship_gives_a_negative_beta() -> None:
    statistics = beta_statistics(_pairs([-0.02, 0.0, -0.04, 0.01], [0.01, 0.0, 0.02, -0.01]))
    assert _value(statistics.beta) < 0
    assert _value(statistics.correlation) < 0
    assert _value(statistics.adjusted_beta) == pytest.approx(
        BLUME_WEIGHT * _value(statistics.beta) + BLUME_PRIOR, abs=1e-15
    )


def test_a_benchmark_that_never_moves_has_no_beta() -> None:
    statistics = beta_statistics(_pairs([0.01, 0.02, 0.03], [0.01, 0.01, 0.01]))
    for metric in (
        statistics.beta,
        statistics.adjusted_beta,
        statistics.correlation,
        statistics.r_squared,
        statistics.standard_error,
    ):
        assert metric.status is MetricStatus.UNAVAILABLE
        assert metric.reason_code is ReasonCode.NONPOSITIVE_DENOMINATOR


def test_an_instrument_that_never_moves_has_a_beta_of_zero_and_no_correlation() -> None:
    statistics = beta_statistics(_pairs([0.01, 0.01, 0.01], [0.01, 0.02, 0.03]))
    assert _value(statistics.beta) == 0.0
    assert _value(statistics.adjusted_beta) == pytest.approx(BLUME_PRIOR)
    assert statistics.correlation.reason_code is ReasonCode.NONPOSITIVE_DENOMINATOR
    assert statistics.r_squared.reason_code is ReasonCode.NONPOSITIVE_DENOMINATOR
    assert _value(statistics.standard_error) == 0.0


def test_two_pairs_have_a_beta_but_no_standard_error() -> None:
    statistics = beta_statistics(_pairs([0.02, 0.04], [0.01, 0.02]))
    assert _value(statistics.beta) == pytest.approx(2.0)
    assert statistics.standard_error.reason_code is ReasonCode.INSUFFICIENT_HISTORY


@pytest.mark.parametrize("count", [0, 1])
def test_fewer_than_two_pairs_have_no_statistics(count: int) -> None:
    statistics = beta_statistics(_pairs([0.01] * count, [0.02] * count))
    assert statistics.beta.reason_code is ReasonCode.INSUFFICIENT_HISTORY
    assert statistics.pair_count == count


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_a_return_must_be_finite(value: float) -> None:
    with pytest.raises(ValueError, match="finite"):
        BetaReturnPair(CalendarMonth(2024, 1), value, 0.01)
    with pytest.raises(ValueError, match="finite"):
        BetaReturnPair(CalendarMonth(2024, 1), 0.01, value)


def test_a_beta_outside_the_finite_range_is_unavailable() -> None:
    statistics = beta_statistics(_pairs([1e300, -1e300], [1e-160, -1e-160]))
    assert statistics.beta.reason_code is ReasonCode.INVALID_REQUEST
    assert statistics.adjusted_beta.reason_code is ReasonCode.INVALID_REQUEST
