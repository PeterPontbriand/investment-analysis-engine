"""The beta regression: the least-squares slope of monthly returns on a benchmark's monthly returns.

The Market beta and Portfolio beta strategies share it. The calculation is pure.
It takes the month pairs (instrument return, benchmark return) and returns the statistics as metric results, never
NaN or infinity. ``docs/user/FINANCE_MATH.md`` ("Market beta") states each formula.

With ``x`` the benchmark's returns, ``y`` the instrument's, ``n`` the number of pairs and the sums of squared and cross
deviations from the means ``Sxx``, ``Syy`` and ``Sxy``:

- raw beta ``b = Sxy / Sxx``, the ordinary least-squares slope; it equals ``cov(x, y) / var(x)`` with sample statistics,
  because the ``n - 1`` divisors cancel;
- adjusted beta ``BLUME_WEIGHT * b + BLUME_PRIOR`` (Blume, 1971 and 1975);
- correlation ``r = Sxy / sqrt(Sxx * Syy)`` and R-squared ``r * r``;
- standard error of beta ``sqrt((Syy - b * Sxy) / (n - 2) / Sxx)``, the usual standard error of a regression slope.

The regression has an intercept, which centres both series on their means, but the intercept is not reported (BT8).
"""

import math
from dataclasses import dataclass
from typing import Final

from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode

BLUME_WEIGHT: Final = 0.67
"""The weight of the raw beta in the adjusted beta.

Blume (1971, 1975) found that betas measured in one period move toward 1 in the next. Data services publish the
adjustment as about two thirds of the raw beta plus one third of 1; the strategy uses the rounded constants 0.67 and
0.33, as Bloomberg shows them (BT8)."""

BLUME_PRIOR: Final = 0.33
"""The part of the adjusted beta that is the market's beta of 1, weighted by ``1 - BLUME_WEIGHT``."""

MIN_PAIRS_FOR_STATISTICS: Final = 3
"""The fewest pairs for which the standard error of a slope exists: it divides by ``n - 2``."""


@dataclass(frozen=True)
class BetaReturnPair:
    """The returns of the instrument and of the benchmark for one calendar month.

    Attributes:
        month: The calendar month the returns end in.
        instrument: The instrument's simple return for the month (0.05 is 5 percent), in the return currency.
        benchmark: The benchmark's simple return for the month, in the return currency.
    """

    month: CalendarMonth
    instrument: float
    benchmark: float

    def __post_init__(self) -> None:
        """Require finite returns."""
        if not (math.isfinite(self.instrument) and math.isfinite(self.benchmark)):
            raise ValueError("A month's returns must be finite numbers.")


@dataclass(frozen=True)
class BetaStatistics:
    """The statistics of one regression of the instrument's returns on the benchmark's.

    Attributes:
        beta: The raw beta, the least-squares slope.
        adjusted_beta: The Blume-adjusted beta; unavailable when the raw beta is.
        correlation: The correlation of the two series of returns.
        r_squared: The share of the instrument's variance that the benchmark explains, the square of the correlation.
        standard_error: The standard error of the raw beta.
        pair_count: The number of month pairs the statistics use.
    """

    beta: MetricResult
    adjusted_beta: MetricResult
    correlation: MetricResult
    r_squared: MetricResult
    standard_error: MetricResult
    pair_count: int


def _unavailable(code: ReasonCode, reason: str) -> MetricResult:
    return MetricResult.failure(MetricStatus.UNAVAILABLE, code, reason)


def _finite(value: float, label: str) -> MetricResult:
    """Return ``value`` as a metric, or unavailable when the arithmetic left the finite number range."""
    if math.isfinite(value):
        return MetricResult.ok(value)
    return _unavailable(ReasonCode.INVALID_REQUEST, f"The {label} does not fit the finite number range.")


def beta_statistics(pairs: tuple[BetaReturnPair, ...] | list[BetaReturnPair]) -> BetaStatistics:
    """Return the regression statistics of ``pairs``.

    The sums use ``math.fsum``, and deviations are taken from the means first (two passes), so the result does not
    depend on the order of the pairs beyond rounding and stays accurate when the returns are close to their means.

    Args:
        pairs: The month pairs, in any order; the caller checks that there are enough of them.

    Returns:
        The statistics. A benchmark whose returns do not vary has no beta (``nonpositive_denominator``); an instrument
        whose returns do not vary has a beta of 0 but no correlation; fewer than three pairs have no standard error.
    """
    count = len(pairs)
    if count < 2:  # noqa: PLR2004 - a slope needs two points
        reason = f"A beta needs at least 2 month pairs; {count} were available."
        missing = _unavailable(ReasonCode.INSUFFICIENT_HISTORY, reason)
        return BetaStatistics(missing, missing, missing, missing, missing, count)
    mean_x = math.fsum(pair.benchmark for pair in pairs) / count
    mean_y = math.fsum(pair.instrument for pair in pairs) / count
    dx = [pair.benchmark - mean_x for pair in pairs]
    dy = [pair.instrument - mean_y for pair in pairs]
    sxx = math.fsum(value * value for value in dx)
    syy = math.fsum(value * value for value in dy)
    sxy = math.fsum(a * b for a, b in zip(dx, dy, strict=True))
    if sxx <= 0.0:
        flat = _unavailable(
            ReasonCode.NONPOSITIVE_DENOMINATOR,
            "The benchmark's monthly returns do not vary, so no slope can be measured against them.",
        )
        return BetaStatistics(flat, flat, flat, flat, flat, count)
    raw = sxy / sxx
    beta = _finite(raw, "beta")
    adjusted = _finite(BLUME_WEIGHT * raw + BLUME_PRIOR, "adjusted beta") if beta.status is MetricStatus.OK else beta
    if syy <= 0.0:
        correlation = _unavailable(
            ReasonCode.NONPOSITIVE_DENOMINATOR,
            "The instrument's monthly returns do not vary, so they have no correlation with the benchmark.",
        )
        r_squared = correlation
    else:
        r = max(-1.0, min(1.0, sxy / math.sqrt(sxx * syy)))
        correlation = _finite(r, "correlation")
        r_squared = _finite(r * r, "R-squared")
    if count < MIN_PAIRS_FOR_STATISTICS:
        standard_error = _unavailable(
            ReasonCode.INSUFFICIENT_HISTORY,
            f"The standard error of beta needs at least {MIN_PAIRS_FOR_STATISTICS} month pairs; "
            f"{count} were available.",
        )
    else:
        residual = max(0.0, syy - raw * sxy)
        standard_error = _finite(math.sqrt(residual / (count - 2) / sxx), "standard error of beta")
    return BetaStatistics(beta, adjusted, correlation, r_squared, standard_error, count)
