"""The Market beta analyzer over synthetic price histories and synthetic rates: every outcome and the boundary rules.

Every price and rate here is a synthetic number from ``evaluation/fixtures/market_beta.py`` or from this file.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, date, datetime

import pandas as pd
import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth, MissingReturnReason
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.exchange_rate import ExchangeRates, RateFailure
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.market_data import HistoricalDataResolution, HistoricalMarketData
from investment_analysis_engine.data.quality import (
    HistoricalDataQualityError,
    QualityContext,
    QualityDecision,
    QualityOutcome,
)
from investment_analysis_engine.evaluation.fixtures.market_beta import (
    BETA_AS_OF,
    BETA_BENCHMARK,
    BETA_BROKEN_CHAIN_FIXTURE_ID,
    BETA_CAD_INSTRUMENT,
    BETA_CONVERTED_FIXTURE_ID,
    BETA_EXACT_FIXTURE_ID,
    BETA_INSTRUMENT,
    BETA_NOISY_FIXTURE_ID,
    BETA_SHORT_HISTORY_FIXTURE_ID,
    BETA_SHORT_INSTRUMENT,
    FixtureBetaMarketData,
    FixtureRateSource,
    fixture_frames,
    noisy_frame,
)
from investment_analysis_engine.reporting.explanations import DeclaredCase
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.market_beta.analyzer import (
    BENCHMARK_PRICES,
    INSTRUMENT_PRICES,
    DefaultBenchmarks,
    MarketBetaAnalyzer,
    MarketBetaConfig,
    MarketBetaResult,
)
from investment_analysis_engine.strategies.market_beta.codec import decode_market_beta, encode_market_beta
from investment_analysis_engine.strategies.market_beta.explanations import (
    EXPLANATIONS,
    FIT,
    STANDARD_ERROR,
    explanation_case,
)
from investment_analysis_engine.strategies.market_beta.presenter import render_market_beta
from investment_analysis_engine.strategies.portfolio_beta.application import outcome_of

CONFIG = MarketBetaConfig(periods=24, minimum_periods=12)
DEFAULTS = DefaultBenchmarks(usd=BETA_BENCHMARK, cad="XIC.TO")


class _Rates:
    """A rate source with no rates at all."""

    def fetch(self, series: str, start: date, end: date) -> list[tuple[date, float]]:
        del series, start, end
        return []


class _Market:
    """Serves the given histories, or raises the given failure for every request."""

    provider_id = "fixture_market"

    def __init__(
        self,
        frames: Mapping[str, tuple[pd.DataFrame, str]],
        *,
        failure: DataFetchError | None = None,
        retrieved_at: datetime | None = None,
    ) -> None:
        self._inner = FixtureBetaMarketData(frames)
        self._failure = failure
        self._retrieved_at = retrieved_at
        self.requests: list[tuple[str, str, str | None]] = []

    def fetch_historical_data(
        self, ticker: str, start_date: str, end_date: str | None = None, *, use_cache: bool = True
    ) -> HistoricalMarketData:
        self.requests.append((ticker, start_date, end_date))
        if self._failure is not None:
            raise self._failure
        data = self._inner.fetch_historical_data(ticker, start_date, end_date, use_cache=use_cache)
        if self._retrieved_at is None:
            return data
        resolution = HistoricalDataResolution(
            source_kind=SourceKind.PROVIDER,
            retrieved_at=self._retrieved_at,
            cached_at=None,
            resolved_at=self._retrieved_at,
        )
        return replace(data, resolution=resolution)


def _run(  # noqa: PLR0913 - each keyword is a separate boundary of the run
    ticker: str,
    market: _Market | FixtureBetaMarketData,
    *,
    config: MarketBetaConfig = CONFIG,
    as_of: datetime | None = BETA_AS_OF,
    executed_at: datetime = BETA_AS_OF,
    rates: ExchangeRates | None = None,
) -> MarketBetaResult:
    analyzer = MarketBetaAnalyzer(
        market_data_provider=market,
        exchange_rates=rates or ExchangeRates(FixtureRateSource(), clock=lambda: executed_at),
        default_benchmarks=DEFAULTS,
    )
    context = AnalysisContext(as_of=as_of, executed_at=executed_at, use_cache=True, instrument_profile=None)
    return analyzer.run_analysis(ticker, context, config)


def _fixture(fixture_id: str) -> FixtureBetaMarketData:
    return FixtureBetaMarketData(fixture_frames(fixture_id))


def _beta(result: MarketBetaResult) -> float:
    assert result.statistics is not None
    assert result.statistics.beta.status is MetricStatus.OK
    assert result.statistics.beta.value is not None
    return result.statistics.beta.value


def test_the_exact_series_gives_its_known_beta() -> None:
    result = _run(BETA_INSTRUMENT, _fixture(BETA_EXACT_FIXTURE_ID))
    assert result.execution_status is CalculationStatus.OK
    assert _beta(result) == pytest.approx(1.5, rel=1e-12)
    assert (result.first_month, result.last_month) == (CalendarMonth(2023, 1), CalendarMonth(2024, 12))
    assert len(result.pairs) == 24
    assert (result.benchmark, result.benchmark_is_default, result.return_currency) == ("SPY", True, "USD")
    assert result.warnings == ()


def test_the_noisy_series_matches_the_reviewed_value() -> None:
    result = _run(BETA_INSTRUMENT, _fixture(BETA_NOISY_FIXTURE_ID))
    assert _beta(result) == pytest.approx(20856 / 18575, rel=1e-12)


def test_a_converted_series_matches_the_same_series_in_its_own_currency() -> None:
    converted = _run(
        BETA_CAD_INSTRUMENT, _fixture(BETA_CONVERTED_FIXTURE_ID), config=replace_config(return_currency="USD")
    )
    assert converted.execution_status is CalculationStatus.OK
    assert _beta(converted) == pytest.approx(20856 / 18575, rel=1e-12)
    assert converted.instrument is not None
    assert converted.instrument.converted
    assert all(point.rate is not None for point in converted.instrument.month_ends)
    assert converted.benchmark_series is not None
    assert not converted.benchmark_series.converted


def test_a_cad_instrument_defaults_to_the_cad_benchmark() -> None:
    result = _run(BETA_CAD_INSTRUMENT, _fixture(BETA_CONVERTED_FIXTURE_ID))
    assert (result.return_currency, result.benchmark) == ("CAD", "XIC.TO")
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.input_failure is not None
    assert result.input_failure.input_name == BENCHMARK_PRICES


def test_a_named_benchmark_is_not_the_default() -> None:
    result = _run(BETA_INSTRUMENT, _fixture(BETA_NOISY_FIXTURE_ID), config=replace_config(benchmark="SPY"))
    assert (result.benchmark, result.benchmark_is_default) == ("SPY", False)


def test_a_broken_chain_loses_the_returns_into_and_out_of_the_month() -> None:
    result = _run(BETA_INSTRUMENT, _fixture(BETA_BROKEN_CHAIN_FIXTURE_ID))
    assert result.execution_status is CalculationStatus.OK
    assert len(result.pairs) == 22
    months = {pair.month for pair in result.pairs}
    assert CalendarMonth(2023, 10) not in months
    assert CalendarMonth(2023, 11) not in months
    assert result.instrument is not None
    reasons = {item.month: item.reason for item in result.instrument.missing}
    assert reasons[CalendarMonth(2023, 10)] is MissingReturnReason.NO_CLOSE
    assert reasons[CalendarMonth(2023, 11)] is MissingReturnReason.NO_PRIOR_MONTH_CLOSE
    assert any("22 of the 24 months" in warning for warning in result.warnings)


def test_too_few_months_are_insufficient_history() -> None:
    result = _run(BETA_SHORT_INSTRUMENT, _fixture(BETA_SHORT_HISTORY_FIXTURE_ID))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.INSUFFICIENT_HISTORY
    assert result.statistics is None
    assert len(result.pairs) == 9


def test_a_historical_run_uses_only_months_that_ended_before_the_boundary() -> None:
    boundary = datetime(2024, 7, 1, tzinfo=UTC)
    result = _run(BETA_INSTRUMENT, _fixture(BETA_NOISY_FIXTURE_ID), as_of=boundary, executed_at=BETA_AS_OF)
    assert result.last_month == CalendarMonth(2024, 6)
    assert max(pair.month for pair in result.pairs) == CalendarMonth(2024, 6)
    assert len(result.pairs) == 18


def test_a_boundary_on_a_month_end_leaves_that_month_out() -> None:
    boundary = datetime(2024, 6, 30, 23, 0, tzinfo=UTC)
    result = _run(BETA_INSTRUMENT, _fixture(BETA_NOISY_FIXTURE_ID), as_of=boundary, executed_at=BETA_AS_OF)
    assert result.last_month == CalendarMonth(2024, 5)
    assert max(pair.month for pair in result.pairs) == CalendarMonth(2024, 5)


def test_a_historical_run_asks_for_no_price_after_the_boundary() -> None:
    market = _Market(fixture_frames(BETA_NOISY_FIXTURE_ID))
    _run(BETA_INSTRUMENT, market, as_of=datetime(2024, 7, 1, tzinfo=UTC), executed_at=BETA_AS_OF)
    assert {request[2] for request in market.requests} == {"2024-07-02"}


def test_a_close_from_a_session_that_may_not_have_ended_is_not_used() -> None:
    # The history was given on the last trading day of December, so that day's bar may hold a live trade.
    market = _Market(fixture_frames(BETA_NOISY_FIXTURE_ID), retrieved_at=datetime(2024, 12, 31, 15, 0, tzinfo=UTC))
    result = _run(BETA_INSTRUMENT, market, as_of=None, executed_at=BETA_AS_OF)
    assert result.last_month == CalendarMonth(2024, 12)
    assert CalendarMonth(2024, 12) not in {pair.month for pair in result.pairs}
    assert len(result.pairs) == 23


def test_an_unknown_benchmark_is_a_provider_no_data_stop() -> None:
    result = _run(BETA_INSTRUMENT, _fixture(BETA_NOISY_FIXTURE_ID), config=replace_config(benchmark="NOPE"))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.PROVIDER_NO_DATA
    assert result.input_failure is not None
    assert result.input_failure.input_name == BENCHMARK_PRICES


def test_a_provider_failure_names_the_instrument_input() -> None:
    failure = DataFetchError("down", kind=ProviderFailureKind.UNREACHABLE, provider_id="fixture_market")
    result = _run(BETA_INSTRUMENT, _Market(fixture_frames(BETA_NOISY_FIXTURE_ID), failure=failure))
    assert result.execution_status is CalculationStatus.PROVIDER_ERROR
    assert result.reason_code is ReasonCode.PROVIDER_ERROR
    assert result.input_failure is not None
    assert result.input_failure.input_name == INSTRUMENT_PRICES
    assert result.statistics is None


def test_another_quote_currency_without_a_default_benchmark_is_incompatible() -> None:
    frames = {**fixture_frames(None), "EUROX": (noisy_frame(), "EUR")}
    result = _run("EUROX", FixtureBetaMarketData(frames))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert result.return_currency == "EUR"


def test_another_quote_currency_cannot_be_converted() -> None:
    frames = {**fixture_frames(None), "EUROX": (noisy_frame(), "EUR")}
    result = _run("EUROX", FixtureBetaMarketData(frames), config=replace_config(return_currency="USD"))
    assert result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert result.instrument is not None
    assert {point.failure for point in result.instrument.month_ends} == {RateFailure.UNAVAILABLE}


def test_a_benchmark_in_the_same_other_currency_needs_no_conversion() -> None:
    frames = {**fixture_frames(None), "EUROX": (noisy_frame(), "EUR"), "EUROB": (fixture_frames(None)["SPY"][0], "EUR")}
    result = _run("EUROX", FixtureBetaMarketData(frames), config=replace_config(benchmark="EUROB"))
    assert result.execution_status is CalculationStatus.OK
    assert _beta(result) == pytest.approx(20856 / 18575, rel=1e-12)


def test_no_rate_at_all_is_incompatible_currency() -> None:
    rates = ExchangeRates(_Rates(), clock=lambda: BETA_AS_OF)
    result = _run(
        BETA_CAD_INSTRUMENT,
        _fixture(BETA_CONVERTED_FIXTURE_ID),
        config=replace_config(return_currency="USD"),
        rates=rates,
    )
    assert result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert result.reason is not None
    assert "Bank of Canada" in result.reason


def test_a_rate_published_after_the_boundary_is_not_used() -> None:
    # The December 2024 close's rate is published on its own day and used from the next day, which is the boundary.
    result = _run(
        BETA_CAD_INSTRUMENT,
        _fixture(BETA_CONVERTED_FIXTURE_ID),
        config=replace_config(return_currency="USD"),
        as_of=datetime(2024, 12, 31, 12, 0, tzinfo=UTC),
        executed_at=BETA_AS_OF,
    )
    assert result.last_month == CalendarMonth(2024, 11)
    assert result.instrument is not None
    assert all(point.day < date(2024, 12, 1) for point in result.instrument.month_ends)


def test_the_result_survives_its_codec_and_every_presentation() -> None:
    for fixture_id, ticker, config in (
        (BETA_NOISY_FIXTURE_ID, BETA_INSTRUMENT, CONFIG),
        (BETA_CONVERTED_FIXTURE_ID, BETA_CAD_INSTRUMENT, replace_config(return_currency="USD")),
        (BETA_SHORT_HISTORY_FIXTURE_ID, BETA_SHORT_INSTRUMENT, CONFIG),
        (BETA_BROKEN_CHAIN_FIXTURE_ID, BETA_INSTRUMENT, CONFIG),
    ):
        result = _run(ticker, _fixture(fixture_id), config=config)
        assert decode_market_beta(encode_market_beta(result)) == result
        document = json.loads(render_market_beta(result, PresentationMode.JSON))
        assert document["analysis"] == "market_beta"
        for mode in (PresentationMode.CONCISE, PresentationMode.DETAILS, PresentationMode.DIAGNOSTICS):
            assert f"{ticker} — Market beta" in render_market_beta(result, mode)


def test_a_flat_instrument_keeps_its_beta_and_explains_the_statistics_it_has_not() -> None:
    frames = dict(fixture_frames(BETA_NOISY_FIXTURE_ID))
    frame, currency = frames[BETA_INSTRUMENT]
    flat = frame.copy()
    flat[:] = 50.0  # synthetic: a price that never moves
    frames[BETA_INSTRUMENT] = (flat, currency)

    result = _run(BETA_INSTRUMENT, FixtureBetaMarketData(frames))

    assert result.execution_status is CalculationStatus.OK
    assert _beta(result) == 0.0
    statistics = json.loads(render_market_beta(result, PresentationMode.JSON))["statistics"]
    for key in ("correlation", "r_squared"):
        assert statistics[key]["reason_code"] == "nonpositive_denominator"
        assert "did not vary" in statistics[key]["explanation"]["found"]
    assert statistics["standard_error"]["explanation"] is None
    concise = render_market_beta(result)
    assert concise.count("Why some statistics have no result") == 1
    assert "Correlation, R-squared" in concise


def test_every_statistic_that_can_be_unavailable_beside_a_beta_is_a_declared_case() -> None:
    for key, codes in (
        (FIT, (ReasonCode.NONPOSITIVE_DENOMINATOR, ReasonCode.INVALID_REQUEST)),
        (STANDARD_ERROR, (ReasonCode.INSUFFICIENT_HISTORY, ReasonCode.INVALID_REQUEST)),
    ):
        for code in codes:
            assert DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, code, key) in EXPLANATIONS.declared
            assert (key, None, code) in EXPLANATIONS.cases


def test_a_run_without_a_beta_explains_the_run_and_not_its_statistics() -> None:
    result = _run(BETA_SHORT_INSTRUMENT, _fixture(BETA_SHORT_HISTORY_FIXTURE_ID))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    document = json.loads(render_market_beta(result, PresentationMode.JSON))
    assert document["explanation"] is not None
    assert "Why some statistics have no result" not in render_market_beta(result)


def test_the_details_show_each_month_and_each_conversion() -> None:
    result = _run(
        BETA_CAD_INSTRUMENT, _fixture(BETA_CONVERTED_FIXTURE_ID), config=replace_config(return_currency="USD")
    )
    details = render_market_beta(result, PresentationMode.DETAILS)
    assert "Monthly returns (BETAC.TO / SPY)" in details
    assert "Month-end closes of BETAC.TO in CAD, converted into USD" in details
    assert "Bank of Canada" in details


def replace_config(**changes: object) -> MarketBetaConfig:
    """Return the test configuration with ``changes`` applied and validated again."""
    return MarketBetaConfig.model_validate(CONFIG.model_dump() | changes)


class _RejectingMarket(_Market):
    """Serves the fixture histories and fails the data-quality check for one ticker's."""

    def __init__(self, rejected: str) -> None:
        super().__init__(fixture_frames(BETA_NOISY_FIXTURE_ID))
        self._rejected = rejected

    def fetch_historical_data(
        self, ticker: str, start_date: str, end_date: str | None = None, *, use_cache: bool = True
    ) -> HistoricalMarketData:
        data = super().fetch_historical_data(ticker, start_date, end_date, use_cache=use_cache)
        if ticker != self._rejected:
            return data
        decision = QualityDecision(
            "numeric.finite",
            QualityOutcome.FAIL,
            "Historical observations must be numeric and finite.",
            QualityContext(f"{ticker}:historical_close", BETA_AS_OF),
        )
        raise HistoricalDataQualityError((decision,), data.frame)


@pytest.mark.parametrize(
    ("rejected", "input_name"), [(BETA_INSTRUMENT, INSTRUMENT_PRICES), (BETA_BENCHMARK, BENCHMARK_PRICES)]
)
def test_a_rejected_price_history_is_unavailable_and_not_a_provider_failure(rejected: str, input_name: str) -> None:
    result = _run(BETA_INSTRUMENT, _RejectingMarket(rejected))

    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is None
    assert result.input_failure is None
    assert result.reason is not None
    assert f"The price history of {rejected} failed the data-quality check" in result.reason
    assert decode_market_beta(encode_market_beta(result)) == result
    case = explanation_case(result)
    assert case is not None
    assert case.input == input_name
    assert DeclaredCase(CalculationStatus.INPUT_UNAVAILABLE, None, input_name) in EXPLANATIONS.declared
    document = json.loads(render_market_beta(result, PresentationMode.JSON))
    assert document["status"] == "input_unavailable"
    assert "data-quality checks" in document["explanation"]["found"]
    for mode in (PresentationMode.CONCISE, PresentationMode.DETAILS, PresentationMode.DIAGNOSTICS):
        assert f"{BETA_INSTRUMENT} — Market beta" in render_market_beta(result, mode)

    outcome = outcome_of(BETA_INSTRUMENT, result)
    assert outcome.status is CalculationStatus.INPUT_UNAVAILABLE
    assert outcome.benchmark_failed is (rejected == BETA_BENCHMARK)
    assert outcome.message == result.reason
