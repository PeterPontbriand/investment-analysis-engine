"""The Portfolio beta analyzer: the configuration, the evidence and the run.

The analyzer converts every amount of the portfolio into the return currency, asks an injected source for each
holding's monthly return pairs, and calculates the beta of the weighted portfolio over the months all holdings share.
``calculation`` holds the pure arithmetic and ``analysis.shared.beta_regression`` the statistics.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Final, Protocol, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.base_portfolio_analyzer import BasePortfolioAnalyzer
from investment_analysis_engine.analysis.portfolio_input import RETURN_CURRENCIES, PortfolioInput, PortfolioLine
from investment_analysis_engine.analysis.shared.beta_regression import BetaReturnPair, BetaStatistics
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.analysis.shared.quote_conversion import is_convertible, rate_for_day
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.exchange_rate import ExchangeRate, ExchangeRates, RateFailure
from investment_analysis_engine.strategies.portfolio_beta.calculation import (
    HoldingReturns,
    HoldingShare,
    LimitingHolding,
    PortfolioRegression,
    regress_portfolio,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    ANALYSIS_ID,
    MAX_LIMITING_HOLDINGS,
    MAX_PERIODS,
    METHOD_ID,
    METHOD_VERSION,
    MIN_MINIMUM_PERIODS,
    MIN_PERIODS,
    RESULT_SCHEMA_VERSION,
    AnalysisId,
    MethodId,
    PortfolioBetaReason,
)

_EASTERN: Final = ZoneInfo("America/New_York")
_CENT: Final = Decimal("0.01")
_WEIGHT_PLACES: Final = 12


class PortfolioAnalysisStopped(Exception):  # noqa: N818 - a signal, not a failure
    """The run was stopped before every holding was read; it has no result."""


class PortfolioBetaConfig(BaseModel):
    """The choices of one Portfolio beta run.

    Attributes:
        periods: The calendar months the window spans, ending with the last complete month.
        minimum_periods: The fewest common months a beta is calculated from.
        benchmark: The benchmark ticker, or ``None`` for the default of the return currency.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    periods: int = Field(ge=MIN_PERIODS, le=MAX_PERIODS)
    minimum_periods: int = Field(ge=MIN_MINIMUM_PERIODS, le=MAX_PERIODS)
    benchmark: str | None = None

    @model_validator(mode="after")
    def _validate(self) -> Self:
        """Require a minimum within the window and a normalized benchmark."""
        if self.minimum_periods > self.periods:
            raise ValueError(
                f"minimum_periods ({self.minimum_periods}) must not be larger than periods ({self.periods})."
            )
        if self.benchmark is not None and self.benchmark != normalize_ticker(self.benchmark):
            raise ValueError("benchmark must be a normalized ticker.")
        return self


@dataclass(frozen=True)
class DefaultBenchmarks:
    """The benchmark used for each return currency when the selection names none.

    Attributes:
        usd: The benchmark for returns in US dollars.
        cad: The benchmark for returns in Canadian dollars.
    """

    usd: str
    cad: str

    def for_currency(self, currency: str) -> str:
        """Return the default benchmark for ``currency``, ``USD`` or ``CAD``."""
        return self.usd if currency == "USD" else self.cad


@dataclass(frozen=True)
class ReturnsRequest:
    """What the source reads for each holding.

    Attributes:
        periods: The calendar months of the window.
        minimum_periods: The fewest month pairs a holding needs to be included.
        benchmark: The benchmark ticker.
        return_currency: The currency the returns are measured in.
    """

    periods: int
    minimum_periods: int
    benchmark: str
    return_currency: str


@dataclass(frozen=True)
class HoldingOutcome:
    """What the source found for one holding.

    A holding either has month pairs or a reason it has none.

    Attributes:
        ticker: The holding's ticker.
        pairs: The holding's month pairs in the window, in month order; empty when it has none.
        reason: Why the holding has no usable pairs; ``None`` when it has them.
        message: The explanation of ``reason``, in words for an investor.
        benchmark_failed: Whether the failure is the benchmark's, so it would fail every holding.
        status: The status the failure stops a run with, ``input_unavailable`` or ``provider_error``; ``None`` when the
            holding has pairs.
        provider_id: The provider of the holding's prices, when it said.
        price_currency: The currency the provider quotes the holding in, when it said.
        price_adjustment: How the provider adjusted the closes, when it said.
        converted: Whether the holding's closes were converted into the return currency.
    """

    ticker: str
    pairs: tuple[BetaReturnPair, ...]
    reason: PortfolioBetaReason | None = None
    message: str | None = None
    benchmark_failed: bool = False
    status: CalculationStatus | None = None
    provider_id: str | None = None
    price_currency: str | None = None
    price_adjustment: str | None = None
    converted: bool = False

    def __post_init__(self) -> None:
        """Require a reason, a message and a status exactly when the holding has no usable pairs."""
        failed = self.reason is not None
        if failed != (self.message is not None) or failed != (self.status is not None):
            raise ValueError("A reason, its message and a stop status are set together.")
        if failed and self.pairs:
            raise ValueError("A holding with a reason holds no pairs.")


@dataclass(frozen=True)
class CollectedReturns:
    """The outcomes the source collected.

    Attributes:
        outcomes: The outcome of each ticker that was read, by ticker.
        stopped_early: Whether cancellation stopped the reading before every ticker was read.
    """

    outcomes: Mapping[str, HoldingOutcome]
    stopped_early: bool


class HoldingReturnsSource(Protocol):
    """The injected reader of the holdings' month pairs, normally a holding runner over Market beta."""

    def collect(self, tickers: Sequence[str], request: ReturnsRequest, context: AnalysisContext) -> CollectedReturns:
        """Return each ticker's month pairs or the reason it has none."""
        ...


@dataclass(frozen=True)
class IncludedHolding:
    """A holding the beta includes.

    Attributes:
        reference: The client's key for the line.
        label: The line's label, outside text; ``None`` when none was given.
        ticker: The holding's ticker.
        currency: The currency of ``value``.
        value: The line's value in ``currency``.
        converted_value: The value in the return currency, to the cent.
        weight: The share of the invested value, 0 to 1.
        weight_with_cash: The share of the invested value plus cash, 0 to 1.
        own_pair_count: The holding's month pairs in the window.
        common_beta: The holding's raw beta on the common months; ``None`` when none exists.
        contribution: ``weight * common_beta``; ``None`` when ``common_beta`` is ``None``.
        pairs: The holding's month pairs in the window, in month order.
        provider_id: The provider of the holding's prices, when it said.
        price_currency: The currency the provider quotes the holding in, when it said.
        price_adjustment: How the provider adjusted the closes, when it said.
        converted: Whether the holding's closes were converted into the return currency.
    """

    reference: str
    label: str | None
    ticker: str
    currency: str
    value: Decimal
    converted_value: Decimal
    weight: float
    weight_with_cash: float
    own_pair_count: int
    common_beta: float | None
    contribution: float | None
    pairs: tuple[BetaReturnPair, ...]
    provider_id: str | None
    price_currency: str | None
    price_adjustment: str | None
    converted: bool


@dataclass(frozen=True)
class LeftOutHolding:
    """A holding the beta leaves out, and why.

    Attributes:
        reference: The client's key for the line.
        label: The line's label, outside text; ``None`` when none was given.
        ticker: The holding's ticker; ``None`` for a holding with none.
        currency: The currency of ``value``.
        value: The line's value in ``currency``.
        converted_value: The value in the return currency, to the cent; ``None`` when it could not be converted.
        reason: Why the holding is left out.
        message: The explanation of ``reason``, in words for an investor.
    """

    reference: str
    label: str | None
    ticker: str | None
    currency: str
    value: Decimal
    converted_value: Decimal | None
    reason: PortfolioBetaReason
    message: str


@dataclass(frozen=True)
class CashHolding:
    """Cash in one currency.

    Attributes:
        currency: The currency of ``amount``.
        amount: The cash in ``currency``.
        converted_amount: The cash in the return currency, to the cent.
    """

    currency: str
    amount: Decimal
    converted_amount: Decimal


@dataclass(frozen=True)
class WholePortfolioStatistics:
    """The beta of the whole portfolio, cash included, which has a beta of 0.

    Attributes:
        cash_share: The share of the invested value plus cash that is cash, 0 to 1.
        beta: The raw beta of the invested part scaled by the invested share.
        adjusted_beta: The adjusted beta of the invested part scaled by the invested share.
        standard_error: The standard error of the invested part scaled by the invested share.
    """

    cash_share: float
    beta: MetricResult
    adjusted_beta: MetricResult
    standard_error: MetricResult


@dataclass(frozen=True, kw_only=True)
class PortfolioBetaResult:
    """The complete evidence of one Portfolio beta run.

    Attributes:
        requested_as_of: The requested point-in-time boundary, or ``None``.
        effective_as_of: The boundary the run applied.
        execution_status: ``ok`` for a beta; ``input_unavailable`` for too few common months, no included holding, a
            benchmark that does not vary, an amount that cannot be converted or a ``no_data`` benchmark failure;
            ``provider_error`` after any other benchmark failure.
        reason_code: Why the run is not ``ok``; ``None`` for ``ok``.
        reason: A non-empty explanation exactly when ``reason_code`` is set.
        return_currency: The currency amounts and returns are measured in.
        benchmark: The benchmark ticker.
        benchmark_is_default: Whether the benchmark is the default of the return currency.
        periods: The calendar months of the window.
        minimum_periods: The fewest common months the run required.
        first_month: The first month of the window.
        last_month: The last month of the window, the last complete month before the boundary.
        conversion: The rate that converted the amounts; ``None`` when none was needed or none could be read.
        invested_value: The sum of the included holdings' values in the return currency.
        left_out_value: The sum of the left-out holdings' values that could be converted.
        cash_value: The sum of the cash in the return currency.
        coverage: The invested value as a share of the invested plus left-out value, 0 to 1.
        holdings: The included holdings, the largest absolute contribution first.
        left_out: The left-out holdings, in the order of the request.
        cash: The cash entries, in the order of the request.
        common_months: The months in which every included holding has a pair.
        pairs: The portfolio's month pairs, in month order.
        invested: The statistics of the invested part; ``None`` without enough common months.
        whole: The statistics of the whole portfolio with cash; ``None`` when ``invested`` is.
        limiting: The holdings that shorten the window, the most blocking first.
        warnings: Warnings about the run, in order.
    """

    requested_as_of: datetime | None
    effective_as_of: datetime
    execution_status: CalculationStatus
    reason_code: PortfolioBetaReason | None
    reason: str | None
    return_currency: str
    benchmark: str
    benchmark_is_default: bool
    periods: int
    minimum_periods: int
    first_month: CalendarMonth
    last_month: CalendarMonth
    conversion: ExchangeRate | None
    invested_value: Decimal
    left_out_value: Decimal
    cash_value: Decimal
    coverage: float | None
    holdings: tuple[IncludedHolding, ...]
    left_out: tuple[LeftOutHolding, ...]
    cash: tuple[CashHolding, ...]
    common_months: int
    pairs: tuple[BetaReturnPair, ...]
    invested: BetaStatistics | None
    whole: WholePortfolioStatistics | None
    limiting: tuple[LimitingHolding, ...]
    warnings: tuple[str, ...]
    schema_version: int = field(init=False, default=RESULT_SCHEMA_VERSION)
    strategy_id: AnalysisId = field(init=False, default=ANALYSIS_ID)
    method_id: MethodId = field(init=False, default=METHOD_ID)
    method_version: int = field(init=False, default=METHOD_VERSION)

    def __post_init__(self) -> None:
        """Require the fields of each status to agree."""
        if (self.execution_status is CalculationStatus.OK) != (self.reason_code is None):
            raise ValueError("A reason code is set exactly when the run is not ok.")
        if (self.reason_code is None) != (self.reason is None):
            raise ValueError("A reason is set exactly when there is a reason code.")
        if self.execution_status is CalculationStatus.OK and (
            self.invested is None or self.whole is None or self.invested.beta.status is not MetricStatus.OK
        ):
            raise ValueError("An ok run holds a beta.")

    @property
    def beta(self) -> float | None:
        """Return the raw beta of the invested part, or ``None`` when the run has none."""
        return None if self.invested is None else self.invested.beta.value


def window_months(boundary: datetime, periods: int) -> tuple[CalendarMonth, CalendarMonth]:
    """Return the first and the last month of the window that ends with the last complete month before ``boundary``."""
    last = CalendarMonth.of(boundary.astimezone(ZoneInfo("UTC")).date()).previous()
    first = last
    for _ in range(periods - 1):
        first = first.previous()
    return first, last


def _month_text(month: CalendarMonth) -> str:
    return f"{month.year:04d}-{month.month:02d}"


def _money(value: Decimal) -> Decimal:
    """Return ``value`` rounded to the cent."""
    return value.quantize(_CENT, rounding=ROUND_HALF_EVEN)


class _Rates:
    """The one rate of a run, read on first need."""

    def __init__(self, rates: ExchangeRates | None, context: AnalysisContext, return_currency: str) -> None:
        self._rates = rates
        self._day = context.effective_as_of.astimezone(_EASTERN).date()
        self._target = return_currency
        self._read = False
        self._rate: ExchangeRate | None = None

    @property
    def rate(self) -> ExchangeRate | None:
        """The rate in use, or ``None`` when none was needed or none could be read."""
        return self._rate

    def convert(self, amount: Decimal, currency: str) -> Decimal | None:
        """Return ``amount`` in the return currency, or ``None`` when the conversion cannot be made."""
        if currency == self._target:
            return _money(amount)
        if not is_convertible(currency, self._target) or self._rates is None:
            return None
        if not self._read:
            self._read = True
            found = rate_for_day(self._day, self._rates)
            self._rate = None if isinstance(found, RateFailure) else found
        if self._rate is None:
            return None
        multiplier = Decimal(repr(self._rate.value))
        return _money(amount / multiplier if currency == "CAD" else amount * multiplier)


class PortfolioBetaAnalyzer(BasePortfolioAnalyzer[PortfolioBetaResult, PortfolioBetaConfig]):
    """Run the Portfolio beta calculation over an injected source of holding returns and rates."""

    def __init__(
        self,
        *,
        returns: HoldingReturnsSource,
        exchange_rates: ExchangeRates | None,
        default_benchmarks: DefaultBenchmarks,
    ) -> None:
        """Take the source of the holdings' month pairs, the source of rates and the default benchmarks.

        Args:
            returns: Reads each holding's month pairs in the return currency against the benchmark.
            exchange_rates: The source of Bank of Canada rates; ``None`` when no conversion is available, which leaves
                out every amount that needs one.
            default_benchmarks: The benchmark of each return currency, from Market beta's settings.
        """
        self._returns: Final = returns
        self._rates: Final = exchange_rates
        self._defaults: Final = default_benchmarks

    def run_analysis(
        self, portfolio: PortfolioInput, context: AnalysisContext, config: PortfolioBetaConfig
    ) -> PortfolioBetaResult:
        """Return the evidence of one Portfolio beta run.

        Too few common months, no included holding, a benchmark that cannot be read and an amount that cannot be
        converted are returned as a run without a beta. Only a defect of the caller or the code raises.

        Raises:
            PortfolioAnalysisStopped: Cancellation stopped the reading of the holdings.
        """
        currency = portfolio.return_currency
        if currency not in RETURN_CURRENCIES:
            raise ValueError(f"Unsupported return currency {currency}.")
        benchmark = config.benchmark or self._defaults.for_currency(currency)
        first, last = window_months(context.effective_as_of, config.periods)
        rates = _Rates(self._rates, context, currency)
        build = _Build(
            portfolio=portfolio,
            context=context,
            config=config,
            benchmark=benchmark,
            first=first,
            last=last,
            rates=rates,
        )

        cash_stop = build.convert_cash()
        if cash_stop is not None:
            return build.stopped(cash_stop[0], cash_stop[1], cash_stop[2])
        wanted = build.sort_lines()
        if not wanted:
            return build.stopped(
                CalculationStatus.INPUT_UNAVAILABLE,
                PortfolioBetaReason.NO_INCLUDED_HOLDINGS,
                "No holding of the portfolio can be included in the beta.",
            )
        request = ReturnsRequest(config.periods, config.minimum_periods, benchmark, currency)
        collected = self._returns.collect([line.ticker for line, _ in wanted], request, context)
        if collected.stopped_early:
            raise PortfolioAnalysisStopped
        return build.completed(wanted, collected.outcomes)


class _Build:
    """Collects what a run found and builds its result."""

    def __init__(  # noqa: PLR0913
        self,
        *,
        portfolio: PortfolioInput,
        context: AnalysisContext,
        config: PortfolioBetaConfig,
        benchmark: str,
        first: CalendarMonth,
        last: CalendarMonth,
        rates: _Rates,
    ) -> None:
        self._portfolio = portfolio
        self._context = context
        self._config = config
        self._benchmark = benchmark
        self._first = first
        self._last = last
        self._rates = rates
        self.cash: list[CashHolding] = []
        self.left_out: list[LeftOutHolding] = []
        self.left_out_value = Decimal(0)

    def convert_cash(self) -> tuple[CalculationStatus, PortfolioBetaReason, str] | None:
        """Convert the cash; return a stop when an entry cannot be converted."""
        for entry in self._portfolio.cash:
            converted = self._rates.convert(entry.amount, entry.currency)
            if converted is None:
                return (
                    CalculationStatus.INPUT_UNAVAILABLE,
                    PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE,
                    f"No Bank of Canada exchange rate could be read to convert the {entry.currency} cash into "
                    f"{self._portfolio.return_currency}, and cash cannot be left out without changing the answer.",
                )
            self.cash.append(CashHolding(entry.currency, entry.amount, converted))
        return None

    def sort_lines(self) -> list[tuple[_Wanted, Decimal]]:
        """Return the lines to read with their converted value, and record each line that is left out."""
        wanted: list[tuple[_Wanted, Decimal]] = []
        for line in self._portfolio.lines:
            converted = self._rates.convert(line.value, line.currency)
            if line.left_out:
                self._leave_out(line, converted, PortfolioBetaReason.LEFT_OUT_BY_REQUEST, "You asked to leave it out.")
            elif line.ticker is None:
                self._leave_out(line, converted, PortfolioBetaReason.NO_TICKER, "The holding has no ticker.")
            elif converted is None:
                reason = (
                    PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE
                    if is_convertible(line.currency, self._portfolio.return_currency)
                    else PortfolioBetaReason.INCOMPATIBLE_CURRENCY
                )
                message = (
                    f"No Bank of Canada exchange rate could be read to convert {line.currency} into "
                    f"{self._portfolio.return_currency}."
                    if reason is PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE
                    else f"Amounts in {line.currency} cannot be converted: only US and Canadian dollars are."
                )
                self._leave_out(line, None, reason, message)
            else:
                assert line.ticker is not None  # a line with no ticker was left out above
                wanted.append((_Wanted(line, line.ticker), converted))
        return wanted

    def _leave_out(self, line: PortfolioLine, converted: Decimal | None, reason: PortfolioBetaReason, why: str) -> None:
        self.left_out.append(
            LeftOutHolding(line.reference, line.label, line.ticker, line.currency, line.value, converted, reason, why)
        )
        if converted is not None:
            self.left_out_value += converted

    def stopped(self, status: CalculationStatus, reason: PortfolioBetaReason, message: str) -> PortfolioBetaResult:
        """Return a run that stopped before any statistics."""
        return self._result(status, reason, message, holdings=(), regression=None, warnings=())

    def completed(
        self, wanted: list[tuple[_Wanted, Decimal]], outcomes: Mapping[str, HoldingOutcome]
    ) -> PortfolioBetaResult:
        """Return the result of a run that read every holding: a beta, or why there is none."""
        usable: list[tuple[_Wanted, Decimal, HoldingOutcome]] = []
        for item, converted in wanted:
            outcome = outcomes[item.ticker]
            if outcome.reason is None and outcome.pairs:
                usable.append((item, converted, outcome))
                continue
            reason = outcome.reason or PortfolioBetaReason.INSUFFICIENT_HISTORY
            message = outcome.message or f"{item.ticker} has no month with a return in the window."
            self._leave_out(item.line, converted, reason, message)
        benchmark_stop = next(
            (outcomes[item.ticker] for item, _ in wanted if outcomes[item.ticker].benchmark_failed), None
        )
        if benchmark_stop is not None and not usable:
            assert benchmark_stop.reason is not None  # a failed outcome has a reason
            assert benchmark_stop.status is not None
            self.left_out.clear()
            self.left_out_value = Decimal(0)
            return self._result(
                benchmark_stop.status,
                benchmark_stop.reason,
                benchmark_stop.message or "The benchmark's prices could not be read.",
                holdings=(),
                regression=None,
                warnings=(),
            )
        if not usable:
            return self.stopped(
                CalculationStatus.INPUT_UNAVAILABLE,
                PortfolioBetaReason.NO_INCLUDED_HOLDINGS,
                "No holding of the portfolio has a monthly return in the window.",
            )
        holdings = tuple(
            HoldingReturns(item.line.reference, item.ticker, float(converted), outcome.pairs)
            for item, converted, outcome in usable
        )
        regression = regress_portfolio(holdings, MAX_LIMITING_HOLDINGS)
        return self._with_statistics(usable, regression)

    def _with_statistics(
        self, usable: list[tuple[_Wanted, Decimal, HoldingOutcome]], regression: PortfolioRegression
    ) -> PortfolioBetaResult:
        warnings = self._warnings(regression)
        count = len(regression.months)
        if count < self._config.minimum_periods:
            return self._result(
                CalculationStatus.INPUT_UNAVAILABLE,
                PortfolioBetaReason.INSUFFICIENT_COMMON_MONTHS,
                (
                    f"Portfolio beta needs at least {self._config.minimum_periods} months in which every included "
                    f"holding and {self._benchmark} have a monthly return; {count} of the {self._config.periods} "
                    f"months from {_month_text(self._first)} to {_month_text(self._last)} have one."
                ),
                holdings=self._included(usable, regression),
                regression=regression,
                warnings=warnings,
                keep_statistics=False,
            )
        statistics = regression.statistics
        assert statistics is not None  # at least minimum_periods common months were found
        if statistics.beta.status is not MetricStatus.OK:
            return self._result(
                CalculationStatus.INPUT_UNAVAILABLE,
                PortfolioBetaReason.NONPOSITIVE_DENOMINATOR,
                statistics.beta.reason or "The benchmark's monthly returns do not vary.",
                holdings=self._included(usable, regression),
                regression=regression,
                warnings=warnings,
            )
        return self._result(
            CalculationStatus.OK,
            None,
            None,
            holdings=self._included(usable, regression),
            regression=regression,
            warnings=warnings,
        )

    def _warnings(self, regression: PortfolioRegression) -> tuple[str, ...]:
        warnings: list[str] = []
        count = len(regression.months)
        if 0 < count < self._config.periods:
            warnings.append(
                f"Only {count} of the {self._config.periods} months in the window have a return for every included "
                f"holding; the beta uses those months."
            )
        if self.left_out:
            warnings.append(f"{len(self.left_out)} holding(s) are left out of the beta; see the left-out list.")
        return tuple(warnings)

    def _included(
        self, usable: list[tuple[_Wanted, Decimal, HoldingOutcome]], regression: PortfolioRegression
    ) -> tuple[IncludedHolding, ...]:
        invested = math.fsum(float(converted) for _, converted, _ in usable)
        cash = math.fsum(float(entry.converted_amount) for entry in self.cash)
        shares = {share.reference: share for share in regression.shares}
        included: list[IncludedHolding] = []
        for item, converted, outcome in usable:
            share: HoldingShare = shares[item.line.reference]
            included.append(
                IncludedHolding(
                    reference=item.line.reference,
                    label=item.line.label,
                    ticker=item.ticker,
                    currency=item.line.currency,
                    value=item.line.value,
                    converted_value=converted,
                    weight=round(share.weight, _WEIGHT_PLACES),
                    weight_with_cash=round(float(converted) / (invested + cash), _WEIGHT_PLACES),
                    own_pair_count=len(outcome.pairs),
                    common_beta=share.beta,
                    contribution=share.contribution,
                    pairs=outcome.pairs,
                    provider_id=outcome.provider_id,
                    price_currency=outcome.price_currency,
                    price_adjustment=outcome.price_adjustment,
                    converted=outcome.converted,
                )
            )
        included.sort(key=lambda holding: (-abs(holding.contribution or 0.0), holding.reference))
        return tuple(included)

    def _result(  # noqa: PLR0913
        self,
        status: CalculationStatus,
        reason: PortfolioBetaReason | None,
        message: str | None,
        *,
        holdings: tuple[IncludedHolding, ...],
        regression: PortfolioRegression | None,
        warnings: tuple[str, ...],
        keep_statistics: bool = True,
    ) -> PortfolioBetaResult:
        invested_value = sum((holding.converted_value for holding in holdings), Decimal(0))
        cash_value = sum((entry.converted_amount for entry in self.cash), Decimal(0))
        total = invested_value + self.left_out_value
        coverage = float(invested_value / total) if holdings and total > 0 else None
        statistics = regression.statistics if regression is not None and keep_statistics else None
        whole = None
        if statistics is not None:
            share = float(invested_value / (invested_value + cash_value))
            whole = WholePortfolioStatistics(
                cash_share=round(1.0 - share, _WEIGHT_PLACES),
                beta=_scaled(statistics.beta, share),
                adjusted_beta=_scaled(statistics.adjusted_beta, share),
                standard_error=_scaled(statistics.standard_error, share),
            )
        return PortfolioBetaResult(
            requested_as_of=self._context.as_of,
            effective_as_of=self._context.effective_as_of,
            execution_status=status,
            reason_code=reason,
            reason=message,
            return_currency=self._portfolio.return_currency,
            benchmark=self._benchmark,
            benchmark_is_default=self._config.benchmark is None,
            periods=self._config.periods,
            minimum_periods=self._config.minimum_periods,
            first_month=self._first,
            last_month=self._last,
            conversion=self._rates.rate,
            invested_value=invested_value,
            left_out_value=self.left_out_value,
            cash_value=cash_value,
            coverage=coverage,
            holdings=holdings,
            left_out=tuple(self.left_out),
            cash=tuple(self.cash),
            common_months=0 if regression is None else len(regression.months),
            pairs=() if regression is None else regression.pairs,
            invested=statistics,
            whole=whole,
            limiting=() if regression is None else regression.limiting,
            warnings=warnings,
        )


def _scaled(metric: MetricResult, share: float) -> MetricResult:
    """Return ``metric`` scaled by the invested share, or the metric itself when it is not a number."""
    if metric.status is not MetricStatus.OK or metric.value is None:
        return metric
    return MetricResult.ok(metric.value * share)


@dataclass(frozen=True)
class _Wanted:
    """A line to read and its ticker."""

    line: PortfolioLine
    ticker: str
