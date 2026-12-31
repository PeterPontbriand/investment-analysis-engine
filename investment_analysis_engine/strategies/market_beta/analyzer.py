"""The Market beta strategy's configuration, result and analyzer.

The analyzer reads the daily price history of the instrument and of one benchmark, takes the close of each complete
calendar month, converts it into the return currency when its own currency differs, and regresses the instrument's
monthly simple returns on the benchmark's over the same calendar months. The shared capabilities do the reading
(``daily_closes``), the monthly returns (``monthly_returns``) and the conversion (``series_conversion``); this module
chooses the window, the benchmark and the return currency, and ``analysis.shared.beta_regression`` holds the statistics.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext, BaseAnalyzer
from investment_analysis_engine.analysis.shared.beta_regression import (
    BetaReturnPair,
    BetaStatistics,
    beta_statistics,
)
from investment_analysis_engine.analysis.shared.daily_closes import daily_closes, finished_through
from investment_analysis_engine.analysis.shared.metric_inputs import MetricInputsFailure
from investment_analysis_engine.analysis.shared.monthly_returns import (
    CalendarMonth,
    DailyClose,
    MissingReturn,
    MonthlyReturns,
    month_end_closes,
    monthly_returns,
    pair_monthly_returns,
)
from investment_analysis_engine.analysis.shared.quote_conversion import is_convertible
from investment_analysis_engine.analysis.shared.series_conversion import DatedClose, convert_series
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.failure_classification import provider_stopped_status_of_record
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureRecord
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.exchange_rate import ExchangeRate, ExchangeRates, RateFailure
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.data.market_data import HistoricalMarketData, MarketDataContext, MarketDataProvider
from investment_analysis_engine.data.provider_failure import failure_record
from investment_analysis_engine.data.quality import HistoricalDataQualityError
from investment_analysis_engine.reporting.provider_messages import changed_answer_message, is_no_data, no_data_message
from investment_analysis_engine.strategies.market_beta.vocabulary import (
    ANALYSIS_ID,
    MAX_PERIODS,
    METHOD_ID,
    METHOD_VERSION,
    MIN_MINIMUM_PERIODS,
    MIN_PERIODS,
    RESULT_SCHEMA_VERSION,
    RETURN_CURRENCIES,
    AnalysisId,
    MethodId,
)

INSTRUMENT_PRICES: Final = "instrument_prices"
"""The input name of the instrument's price history, as an input failure stores it."""

BENCHMARK_PRICES: Final = "benchmark_prices"
"""The input name of the benchmark's price history, as an input failure stores it."""

_PRICE_HISTORY: Final = "price history"
_PROVIDER_FAILURE_MESSAGE: Final = "The price history of {ticker} could not be retrieved from the market-data provider."


class MarketBetaConfig(BaseModel):
    """The choices of one Market beta run.

    Attributes:
        periods: The calendar months the window spans, ending with the last complete month.
        minimum_periods: The fewest month pairs a beta is calculated from.
        benchmark: The benchmark ticker, or ``None`` for the default of the return currency.
        return_currency: ``USD`` or ``CAD``, or ``None`` for the instrument's quote currency.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    periods: int = Field(ge=MIN_PERIODS, le=MAX_PERIODS)
    minimum_periods: int = Field(ge=MIN_MINIMUM_PERIODS, le=MAX_PERIODS)
    benchmark: str | None = None
    return_currency: str | None = None

    @model_validator(mode="after")
    def _validate(self) -> Self:
        """Require a minimum within the window, a normalized benchmark and a supported return currency."""
        if self.minimum_periods > self.periods:
            raise ValueError(
                f"minimum_periods ({self.minimum_periods}) must not be larger than periods ({self.periods})."
            )
        if self.benchmark is not None and self.benchmark != normalize_ticker(self.benchmark):
            raise ValueError("benchmark must be a normalized ticker.")
        if self.return_currency is not None and self.return_currency not in RETURN_CURRENCIES:
            raise ValueError(f"return_currency must be one of {', '.join(RETURN_CURRENCIES)}.")
        return self


@dataclass(frozen=True)
class DefaultBenchmarks:
    """The benchmark used for each return currency when the selection names none (BT10).

    Attributes:
        usd: The benchmark for returns in US dollars.
        cad: The benchmark for returns in Canadian dollars.
    """

    usd: str
    cad: str

    def for_currency(self, currency: str) -> str | None:
        """Return the default benchmark for ``currency``, or ``None`` when there is none."""
        return {"USD": self.usd, "CAD": self.cad}.get(currency)


@dataclass(frozen=True)
class MonthEndPoint:
    """The close of one complete month's last trading day, and its value in the return currency.

    Attributes:
        month: The calendar month.
        day: The last trading day of the month in the series.
        close: The close of that day, in the series' own currency.
        converted_close: The close in the return currency; equal to ``close`` when no conversion was needed, ``None``
            when the conversion failed.
        rate: The Bank of Canada rate used; ``None`` when no conversion was needed or none could be made.
        failure: Why the conversion could not be made; ``None`` otherwise.
    """

    month: CalendarMonth
    day: date
    close: float
    converted_close: float | None
    rate: ExchangeRate | None
    failure: RateFailure | None


@dataclass(frozen=True)
class LegEvidence:
    """The price series of one side of the regression, the instrument or the benchmark.

    Attributes:
        ticker: The normalized ticker.
        market_data: What the provider said of the series: its identifier, the currency of its prices (``None`` when
            it did not say), the adjustment of its closes and the number of daily closes it returned.
        closes_through: The last day whose close the series may use: the day before the boundary's date, or the last
            day whose session had certainly ended when the history was read, whichever is earlier.
        converted: Whether the month-end closes were converted into the return currency.
        month_ends: The month-end closes of the window and of the month before it, in month order.
        missing: The months of the window with no return, in month order.
    """

    ticker: str
    market_data: MarketDataContext
    closes_through: date
    converted: bool
    month_ends: tuple[MonthEndPoint, ...]
    missing: tuple[MissingReturn, ...]


@dataclass(frozen=True, kw_only=True)
class MarketBetaResult:
    """The complete evidence of one Market beta run.

    A run that read both price histories holds both legs; a run that also met the minimum holds the statistics. A run
    that a provider failure stopped holds the failure in ``input_failure`` and no statistics.

    Attributes:
        ticker: The normalized ticker.
        requested_as_of: The requested point-in-time boundary, or ``None``.
        effective_as_of: The boundary the run applied.
        instrument_profile: The identity evidence the run was given.
        execution_status: ``ok`` for a beta; ``input_unavailable`` for too few month pairs, a currency that cannot be
            converted, a benchmark that does not vary, a price history that failed the data-quality check or a
            ``no_data`` provider failure; ``provider_error`` after any other provider failure.
        reason_code: Why the run is not ``ok``; ``None`` for ``ok`` and for a failed data-quality check.
        reason: A non-empty explanation exactly when the run is not ``ok``.
        periods: The calendar months of the window.
        minimum_periods: The fewest month pairs the run required.
        first_month: The first month of the window.
        last_month: The last month of the window, the last complete month before the boundary.
        return_currency: The currency the returns are measured in; ``None`` when it could not be decided.
        benchmark: The benchmark ticker; ``None`` when none could be chosen.
        benchmark_is_default: Whether the benchmark is the default of the return currency.
        instrument: The instrument's series; ``None`` when it was not read.
        benchmark_series: The benchmark's series; ``None`` when it was not read.
        pairs: The month pairs of the window, in month order.
        statistics: The regression statistics; ``None`` when the run had too few pairs or did not reach them.
        input_failure: The provider failure that stopped the run; ``None`` otherwise.
        warnings: Warnings about the run, in order.
        diagnostics: Notes on how the inputs were assembled, in order.
    """

    ticker: str
    requested_as_of: datetime | None
    effective_as_of: datetime
    instrument_profile: InstrumentProfile | None
    execution_status: CalculationStatus
    reason_code: ReasonCode | None
    reason: str | None
    periods: int
    minimum_periods: int
    first_month: CalendarMonth
    last_month: CalendarMonth
    return_currency: str | None
    benchmark: str | None
    benchmark_is_default: bool
    instrument: LegEvidence | None
    benchmark_series: LegEvidence | None
    pairs: tuple[BetaReturnPair, ...]
    statistics: BetaStatistics | None
    input_failure: MetricInputsFailure | None
    warnings: tuple[str, ...]
    diagnostics: tuple[str, ...]
    schema_version: int = field(init=False, default=RESULT_SCHEMA_VERSION)
    strategy_id: AnalysisId = field(init=False, default=ANALYSIS_ID)
    method_id: MethodId = field(init=False, default=METHOD_ID)
    method_version: int = field(init=False, default=METHOD_VERSION)

    def __post_init__(self) -> None:
        """Require the fields of each status to agree."""
        status = self.execution_status
        if (status is CalculationStatus.OK) != (self.reason is None):
            raise ValueError("A reason is set exactly when the run is not ok.")
        if status is CalculationStatus.OK and self.reason_code is not None:
            raise ValueError("An ok run has no reason code.")
        if self.reason_code is None and status not in (CalculationStatus.OK, CalculationStatus.INPUT_UNAVAILABLE):
            raise ValueError("Only an unavailable input, a failed data-quality check, has no reason code.")
        if status is CalculationStatus.OK and (
            self.statistics is None or self.statistics.beta.status is not MetricStatus.OK
        ):
            raise ValueError("An ok run holds a beta.")
        if self.input_failure is None:
            if status is CalculationStatus.PROVIDER_ERROR:
                raise ValueError("A provider failure is held exactly when the run is stopped by one.")
            return
        expected = provider_stopped_status_of_record(self.input_failure.provider_failure)
        code = (
            ReasonCode.PROVIDER_NO_DATA
            if expected is CalculationStatus.INPUT_UNAVAILABLE
            else ReasonCode.PROVIDER_ERROR
        )
        if self.statistics is not None or status is not expected or self.reason_code is not code:
            raise ValueError("A run a provider failure stopped holds no statistics and the status that failure gives.")

    @property
    def provider_failure(self) -> ProviderFailureRecord | None:
        """Return the record of the provider failure that stopped the run, when it was classified."""
        return None if self.input_failure is None else self.input_failure.provider_failure

    @property
    def beta(self) -> float | None:
        """Return the raw beta, or ``None`` when the run has none."""
        return None if self.statistics is None else self.statistics.beta.value

    @property
    def adjusted_beta(self) -> float | None:
        """Return the adjusted beta, or ``None`` when the run has none."""
        return None if self.statistics is None else self.statistics.adjusted_beta.value


@dataclass(frozen=True)
class _Window:
    """The months a run reads: the window's returns and the month before it, whose close starts the first return."""

    first: CalendarMonth
    last: CalendarMonth
    boundary_day: date

    @property
    def start(self) -> CalendarMonth:
        """The month whose close starts the first return."""
        return self.first.previous()

    def holds(self, month: CalendarMonth) -> bool:
        """Return whether ``month`` is a month of the window."""
        return self.first <= month <= self.last


def window_of(boundary: datetime, periods: int) -> _Window:
    """Return the window of ``periods`` months that ends with the last complete month before ``boundary``.

    A month is complete when its last calendar day is before the boundary's UTC date (BT15), so the last complete month
    is always the month before the boundary's month.
    """
    boundary_day = boundary.astimezone(UTC).date()
    last = CalendarMonth.of(boundary_day).previous()
    first = last
    for _ in range(periods - 1):
        first = first.previous()
    return _Window(first, last, boundary_day)


@dataclass(frozen=True)
class _Stop:
    """Why a run stopped before the statistics."""

    status: CalculationStatus
    reason_code: ReasonCode | None
    reason: str
    input_failure: MetricInputsFailure | None = None


class MarketBetaAnalyzer(BaseAnalyzer[MarketBetaResult, MarketBetaConfig]):
    """Run the Market beta calculation over injected price and rate sources."""

    def __init__(
        self,
        *,
        market_data_provider: MarketDataProvider,
        exchange_rates: ExchangeRates | None,
        default_benchmarks: DefaultBenchmarks,
    ) -> None:
        """Take the price history provider, the source of Bank of Canada rates and the default benchmarks.

        Args:
            market_data_provider: The provider of daily adjusted closes.
            exchange_rates: The source of rates; ``None`` when no conversion is available, which fails a run that needs
                one with ``incompatible_currency``.
            default_benchmarks: The benchmark of each return currency, from the strategy's settings.
        """
        self._provider: Final = market_data_provider
        self._rates: Final = exchange_rates
        self._defaults: Final = default_benchmarks

    def run_analysis(self, ticker: str, context: AnalysisContext, config: MarketBetaConfig) -> MarketBetaResult:
        """Return the evidence of one Market beta run for ``ticker``.

        A provider failure, a currency that cannot be converted, too few month pairs and a benchmark whose returns do
        not vary are returned as a run without a beta. Only a defect of the caller or the code raises.
        """
        normalized = normalize_ticker(ticker)
        window = window_of(context.effective_as_of, config.periods)
        builder = _ResultBuilder(normalized, context, config, window)

        instrument_data = self._fetch(normalized, window, context, INSTRUMENT_PRICES)
        if isinstance(instrument_data, _Stop):
            return builder.stopped(instrument_data)
        choice = self._choose(normalized, instrument_data, config, builder)
        if isinstance(choice, _Stop):
            return builder.stopped(choice)
        currency, benchmark = choice
        instrument, instrument_returns = self._leg(normalized, instrument_data, currency, window, context)
        builder.instrument = instrument
        stop = _conversion_stop(instrument, currency)
        if stop is not None:
            return builder.stopped(stop)
        benchmark_data = self._fetch(benchmark, window, context, BENCHMARK_PRICES)
        if isinstance(benchmark_data, _Stop):
            return builder.stopped(benchmark_data)
        benchmark_leg, benchmark_returns = self._leg(benchmark, benchmark_data, currency, window, context)
        builder.benchmark_series = benchmark_leg
        stop = _conversion_stop(benchmark_leg, currency)
        if stop is not None:
            return builder.stopped(stop)
        paired = pair_monthly_returns(instrument_returns, benchmark_returns)
        return builder.completed(
            tuple(
                BetaReturnPair(item.month, item.first, item.second) for item in paired.pairs if window.holds(item.month)
            )
        )

    def _choose(
        self, ticker: str, data: HistoricalMarketData, config: MarketBetaConfig, builder: _ResultBuilder
    ) -> tuple[str, str] | _Stop:
        """Return the return currency and the benchmark of a run (BT10, BT11), or why none can be chosen."""
        currency = config.return_currency or _currency_of(data)
        builder.return_currency = currency
        if currency is None:
            return _incompatible(f"The provider did not state the currency of {ticker}'s prices.")
        benchmark = config.benchmark or self._defaults.for_currency(currency)
        builder.benchmark = benchmark
        if benchmark is None:
            return _incompatible(
                f"No default benchmark is set for returns in {currency}; returns can be measured in "
                f"{' or '.join(RETURN_CURRENCIES)}, or a benchmark in {currency} can be chosen."
            )
        return currency, benchmark

    def _fetch(
        self, ticker: str, window: _Window, context: AnalysisContext, input_name: str
    ) -> HistoricalMarketData | _Stop:
        """Read the daily history of ``ticker`` from the first day of the window's starting month."""
        start = date(window.start.year, window.start.month, 1).isoformat()
        try:
            if context.as_of is None:
                return self._provider.fetch_historical_data(ticker, start, use_cache=context.use_cache)
            # Providers treat the end date as exclusive; the month-end rule then keeps complete months only.
            end = (window.boundary_day + timedelta(days=1)).isoformat()
            return self._provider.fetch_historical_data(ticker, start, end, use_cache=context.use_cache)
        except DataFetchError as error:
            record = failure_record(error)
            if record is not None and is_no_data(record):
                reason = no_data_message(record, what=_PRICE_HISTORY, ticker=ticker)
            else:
                reason = changed_answer_message(record) or _PROVIDER_FAILURE_MESSAGE.format(ticker=ticker)
            return _provider_stop(input_name, reason, None if record is None else record.for_input(input_name))
        except HistoricalDataQualityError as error:
            # The data source answered and the data was refused, so this is no provider failure and has no code.
            return _Stop(
                CalculationStatus.INPUT_UNAVAILABLE,
                None,
                f"The price history of {ticker} failed the data-quality check: {error}",
            )

    def _leg(
        self, ticker: str, data: HistoricalMarketData, currency: str, window: _Window, context: AnalysisContext
    ) -> tuple[LegEvidence, MonthlyReturns]:
        """Return one side's month-end closes in the return currency and its monthly returns in that currency."""
        through = finished_through(data, context.executed_at)
        complete_before = min(window.boundary_day, through + timedelta(days=1))
        ends = [
            item
            for item in month_end_closes(daily_closes(data), complete_before)
            if window.start <= item.month <= window.last
        ]
        source = _currency_of(data)
        conversion = convert_series(
            [DatedClose(item.day, item.close) for item in ends], source, currency, self._rates, context.effective_as_of
        )
        points = tuple(
            MonthEndPoint(
                month=item.month,
                day=item.day,
                close=item.close,
                converted_close=converted.value,
                rate=converted.rate,
                failure=converted.failure,
            )
            for item, converted in zip(ends, conversion.closes, strict=True)
        )
        returns = monthly_returns(
            [DailyClose(point.day, point.converted_close) for point in points if point.converted_close is not None],
            complete_before,
        )
        evidence = LegEvidence(
            ticker=ticker,
            market_data=replace(
                data.context,
                provider_id=data.context.provider_id or self._provider.provider_id,
                currency=source,
                observation_count=len(data.frame),
            ),
            closes_through=complete_before - timedelta(days=1),
            converted=source != currency,
            month_ends=points,
            missing=tuple(item for item in returns.missing if window.holds(item.month)),
        )
        return evidence, returns


def _currency_of(data: HistoricalMarketData) -> str | None:
    """Return the currency the provider quotes a series in, or ``None`` when it did not say."""
    currency = data.context.currency
    return currency.strip() if currency and currency.strip() else None


def _incompatible(reason: str) -> _Stop:
    return _Stop(CalculationStatus.INPUT_UNAVAILABLE, ReasonCode.INCOMPATIBLE_CURRENCY, reason)


def _provider_stop(input_name: str, reason: str, record: ProviderFailureRecord | None) -> _Stop:
    status = provider_stopped_status_of_record(record)
    code = ReasonCode.PROVIDER_NO_DATA if status is CalculationStatus.INPUT_UNAVAILABLE else ReasonCode.PROVIDER_ERROR
    return _Stop(status, code, reason, MetricInputsFailure(input_name, reason, record))


def _conversion_stop(leg: LegEvidence, currency: str) -> _Stop | None:
    """Return the stop of a leg that needed a conversion and could convert none of its closes, else ``None``.

    A pair other than Canadian and US dollars, or a series whose currency is unknown, is refused with
    ``incompatible_currency``, and each close records ``exchange_rate_unavailable`` (BT11, as CAN.2 does for a price). A
    leg whose closes could be converted for some months only goes on: the months without a rate have no pair.
    """
    if not leg.converted or not leg.month_ends:
        return None
    if any(point.converted_close is not None for point in leg.month_ends):
        return None
    source = leg.market_data.currency
    if not is_convertible(source, currency):
        reason = (
            f"{leg.ticker}'s prices in {source or 'an unknown currency'} cannot be converted into {currency}: "
            "only US and Canadian dollars are converted."
        )
    else:
        reason = f"No Bank of Canada exchange rate could be read to convert {leg.ticker}'s prices into {currency}."
    return _incompatible(reason)


class _ResultBuilder:
    """Collects what a run found so far and builds its result, stopped or completed."""

    def __init__(self, ticker: str, context: AnalysisContext, config: MarketBetaConfig, window: _Window) -> None:
        """Start a run of ``config`` for ``ticker`` over ``window``."""
        self._ticker = ticker
        self._context = context
        self._config = config
        self._window = window
        self.return_currency: str | None = None
        self.benchmark: str | None = None
        self.benchmark_is_default = config.benchmark is None
        self.instrument: LegEvidence | None = None
        self.benchmark_series: LegEvidence | None = None

    def _result(  # noqa: PLR0913
        self,
        *,
        status: CalculationStatus,
        reason_code: ReasonCode | None,
        reason: str | None,
        pairs: tuple[BetaReturnPair, ...],
        statistics: BetaStatistics | None,
        input_failure: MetricInputsFailure | None,
        warnings: tuple[str, ...],
    ) -> MarketBetaResult:
        return MarketBetaResult(
            ticker=self._ticker,
            requested_as_of=self._context.as_of,
            effective_as_of=self._context.effective_as_of,
            instrument_profile=self._context.instrument_profile,
            execution_status=status,
            reason_code=reason_code,
            reason=reason,
            periods=self._config.periods,
            minimum_periods=self._config.minimum_periods,
            first_month=self._window.first,
            last_month=self._window.last,
            return_currency=self.return_currency,
            benchmark=self.benchmark,
            benchmark_is_default=self.benchmark_is_default,
            instrument=self.instrument,
            benchmark_series=self.benchmark_series,
            pairs=pairs,
            statistics=statistics,
            input_failure=input_failure,
            warnings=warnings,
            diagnostics=self._diagnostics(),
        )

    def _diagnostics(self) -> tuple[str, ...]:
        notes = [
            f"Window: {self._config.periods} calendar months from {_month_text(self._window.first)} to "
            f"{_month_text(self._window.last)}, the last month that ended before {self._window.boundary_day}."
        ]
        for leg in (self.instrument, self.benchmark_series):
            if leg is None:
                continue
            market = leg.market_data
            provider = market.provider_id or "an unnamed provider"
            notes.append(
                f"{leg.ticker}: {market.observation_count} daily closes from {provider} "
                f"({market.price_adjustment or 'adjustment not stated'}), usable through {leg.closes_through}; "
                f"{len(leg.month_ends)} month-end closes"
                + (f" converted from {market.currency or 'an unknown currency'}." if leg.converted else ".")
            )
        return tuple(notes)

    def stopped(self, stop: _Stop) -> MarketBetaResult:
        """Return the result of a run that stopped before its statistics."""
        return self._result(
            status=stop.status,
            reason_code=stop.reason_code,
            reason=stop.reason,
            pairs=(),
            statistics=None,
            input_failure=stop.input_failure,
            warnings=(),
        )

    def completed(self, pairs: tuple[BetaReturnPair, ...]) -> MarketBetaResult:
        """Return the result of a run that paired its months: a beta, or why the pairs give none."""
        warnings = self._warnings(pairs)
        if len(pairs) < self._config.minimum_periods:
            return self._result(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason_code=ReasonCode.INSUFFICIENT_HISTORY,
                reason=(
                    f"Market beta needs at least {self._config.minimum_periods} months in which both {self._ticker} "
                    f"and {self.benchmark} have a monthly return; {len(pairs)} of the {self._config.periods} months "
                    f"from {_month_text(self._window.first)} to {_month_text(self._window.last)} have one."
                ),
                pairs=pairs,
                statistics=None,
                input_failure=None,
                warnings=warnings,
            )
        statistics = beta_statistics(pairs)
        beta = statistics.beta
        if beta.status is not MetricStatus.OK:
            assert beta.reason_code is not None  # an unavailable metric has a reason
            return self._result(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason_code=beta.reason_code,
                reason=beta.reason,
                pairs=pairs,
                statistics=statistics,
                input_failure=None,
                warnings=warnings,
            )
        return self._result(
            status=CalculationStatus.OK,
            reason_code=None,
            reason=None,
            pairs=pairs,
            statistics=statistics,
            input_failure=None,
            warnings=warnings,
        )

    def _warnings(self, pairs: tuple[BetaReturnPair, ...]) -> tuple[str, ...]:
        """Return the warning of a window that has months without a pair, and of months without a rate."""
        warnings: list[str] = []
        if 0 < len(pairs) < self._config.periods:
            warnings.append(
                f"Only {len(pairs)} of the {self._config.periods} months in the window have a return for both "
                f"{self._ticker} and {self.benchmark}; the beta uses those months."
            )
        for leg in (self.instrument, self.benchmark_series):
            failed = [] if leg is None else [point for point in leg.month_ends if point.failure is not None]
            if leg is not None and failed:
                warnings.append(
                    f"{len(failed)} month-end closes of {leg.ticker} could not be converted into "
                    f"{self.return_currency}, so those months have no return."
                )
        return tuple(warnings)


def _month_text(month: CalendarMonth) -> str:
    """Return a month as ``YYYY-MM``."""
    return f"{month.year:04d}-{month.month:02d}"
