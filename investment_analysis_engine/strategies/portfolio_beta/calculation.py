"""The Portfolio beta calculation: the beta of a fixed-weight portfolio over the months all holdings share.

The calculation is pure. It takes each included holding's value and monthly return pairs (the holding's return and the
benchmark's, both in the return currency) and returns the common months, the portfolio's return pairs, each holding's
own beta on those months and the holdings that shorten the window. ``docs/user/FINANCE_MATH.md`` ("Portfolio beta")
states each formula.

With weights ``w`` that sum to 1 over the included holdings, the portfolio's return in a common month is the weighted
sum of the holdings' returns, and its beta is the least-squares slope of that series on the benchmark's returns. By
linearity it equals the weighted sum of the holdings' betas on the same months, so each holding's ``contribution`` is
its weight times its own beta on the common months.
"""

import math
from dataclasses import dataclass

from investment_analysis_engine.analysis.shared.beta_regression import (
    BetaReturnPair,
    BetaStatistics,
    beta_statistics,
)
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.metric_result import MetricStatus


@dataclass(frozen=True)
class HoldingReturns:
    """One included holding's value and month pairs.

    Attributes:
        reference: The client's key for the line.
        ticker: The holding's ticker.
        value: The holding's value in the return currency; greater than zero.
        pairs: The holding's month pairs in the window, in month order.
    """

    reference: str
    ticker: str
    value: float
    pairs: tuple[BetaReturnPair, ...]

    def __post_init__(self) -> None:
        """Require a finite positive value."""
        if not (math.isfinite(self.value) and self.value > 0.0):
            raise ValueError("A holding's value must be a finite number greater than zero.")

    @property
    def months(self) -> frozenset[CalendarMonth]:
        """The months in which the holding has a return pair."""
        return frozenset(pair.month for pair in self.pairs)


@dataclass(frozen=True)
class HoldingShare:
    """One included holding's weight and beta on the common months.

    Attributes:
        reference: The client's key for the line.
        weight: The holding's share of the invested value, 0 to 1.
        beta: The holding's raw beta on the common months; ``None`` when none exists.
        contribution: ``weight * beta``; ``None`` when ``beta`` is ``None``.
    """

    reference: str
    weight: float
    beta: float | None
    contribution: float | None


@dataclass(frozen=True)
class LimitingHolding:
    """An included holding that lacks a month all the other included holdings share.

    Attributes:
        reference: The client's key for the line.
        own_pair_count: The holding's own month pairs in the window.
        first_month: The holding's first month with a pair.
        last_month: The holding's last month with a pair.
        blocking_months: How many of the other holdings' common months the holding lacks.
        common_pair_count_without: The common months if only this holding were left out.
    """

    reference: str
    own_pair_count: int
    first_month: CalendarMonth
    last_month: CalendarMonth
    blocking_months: int
    common_pair_count_without: int


@dataclass(frozen=True)
class PortfolioRegression:
    """The calculation's output for the included holdings.

    Attributes:
        months: The common months, in month order.
        pairs: The portfolio's month pairs: its return and the benchmark's, in month order.
        statistics: The regression statistics of the invested part; ``None`` when there are no common months.
        shares: Each holding's weight and beta, in the order the holdings were given.
        limiting: The holdings that shorten the window, the most blocking first.
    """

    months: tuple[CalendarMonth, ...]
    pairs: tuple[BetaReturnPair, ...]
    statistics: BetaStatistics | None
    shares: tuple[HoldingShare, ...]
    limiting: tuple[LimitingHolding, ...]


def common_months(holdings: tuple[HoldingReturns, ...]) -> tuple[CalendarMonth, ...]:
    """Return the months in which every holding has a pair, in month order; none when there are no holdings."""
    if not holdings:
        return ()
    shared = set(holdings[0].months)
    for holding in holdings[1:]:
        shared &= holding.months
    return tuple(sorted(shared))


def limiting_holdings(holdings: tuple[HoldingReturns, ...], limit: int) -> tuple[LimitingHolding, ...]:
    """Return the holdings that lack a month all the others share, the most blocking first, at most ``limit``.

    A holding blocks a month when every other holding has it and the holding does not. Holdings that block no month are
    not listed. With one holding there is nothing to block.
    """
    if len(holdings) < 2:  # noqa: PLR2004 - one holding has no others to be blocked by
        return ()
    found: list[LimitingHolding] = []
    for index, holding in enumerate(holdings):
        others = [other for position, other in enumerate(holdings) if position != index]
        shared = set(others[0].months)
        for other in others[1:]:
            shared &= other.months
        blocking = len(shared - holding.months)
        if blocking == 0 or not holding.pairs:
            continue
        found.append(
            LimitingHolding(
                reference=holding.reference,
                own_pair_count=len(holding.pairs),
                first_month=min(holding.months),
                last_month=max(holding.months),
                blocking_months=blocking,
                common_pair_count_without=len(shared),
            )
        )
    found.sort(key=lambda item: (-item.blocking_months, item.reference))
    return tuple(found[:limit])


def regress_portfolio(holdings: tuple[HoldingReturns, ...], limit: int) -> PortfolioRegression:
    """Return the portfolio regression of ``holdings`` on the benchmark over their common months.

    Args:
        holdings: The included holdings, each with a positive value.
        limit: The most limiting holdings to name.

    Returns:
        The common months, the portfolio's pairs and statistics, each holding's share and the limiting holdings. With no
        common month the statistics are ``None``.
    """
    invested = math.fsum(holding.value for holding in holdings)
    months = common_months(holdings)
    limiting = limiting_holdings(holdings, limit)
    by_month = [{pair.month: pair for pair in holding.pairs} for holding in holdings]
    pairs: list[BetaReturnPair] = []
    for month in months:
        portfolio_return = math.fsum(
            holding.value / invested * lookup[month].instrument
            for holding, lookup in zip(holdings, by_month, strict=True)
        )
        pairs.append(BetaReturnPair(month, portfolio_return, by_month[0][month].benchmark))
    shares: list[HoldingShare] = []
    for holding, lookup in zip(holdings, by_month, strict=True):
        weight = holding.value / invested
        own = beta_statistics([BetaReturnPair(m, lookup[m].instrument, lookup[m].benchmark) for m in months])
        beta = own.beta.value if own.beta.status is MetricStatus.OK else None
        shares.append(HoldingShare(holding.reference, weight, beta, None if beta is None else weight * beta))
    statistics = beta_statistics(pairs) if months else None
    return PortfolioRegression(months, tuple(pairs), statistics, tuple(shares), limiting)
