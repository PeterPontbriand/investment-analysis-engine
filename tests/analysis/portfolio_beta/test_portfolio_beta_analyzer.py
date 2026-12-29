"""The Portfolio beta analyzer over synthetic month pairs and synthetic rates.

Every return and rate here is a synthetic number made by this file. The expected values are worked from the formulas in
``docs/user/FINANCE_MATH.md``, not copied from a run.
"""

import json
import threading
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta

import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.shared.beta_regression import BLUME_PRIOR, BLUME_WEIGHT, BetaReturnPair
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress, HoldingRunner
from investment_analysis_engine.analysis.shared.monthly_returns import CalendarMonth
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricStatus
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.reporting.documents.strategy_document import strategy_document_json
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.portfolio_beta.analyzer import (
    CollectedReturns,
    DefaultBenchmarks,
    HoldingOutcome,
    PortfolioAnalysisStopped,
    PortfolioBetaAnalyzer,
    PortfolioBetaConfig,
    PortfolioBetaResult,
    ReturnsRequest,
    window_months,
)
from investment_analysis_engine.strategies.portfolio_beta.codec import decode_portfolio_beta, encode_portfolio_beta
from investment_analysis_engine.strategies.portfolio_beta.presenter import (
    build_portfolio_beta_document,
    render_portfolio_beta,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import PortfolioBetaReason

AS_OF = datetime(2026, 12, 15, 15, 0, tzinfo=UTC)
CONFIG = PortfolioBetaConfig(periods=24, minimum_periods=12)
FIRST, LAST = window_months(AS_OF, CONFIG.periods)
MONTHS = [FIRST]
while MONTHS[-1] < LAST:
    MONTHS.append(MONTHS[-1].next())
BENCHMARK_RETURNS = [0.02 * ((index * 7) % 11 - 5) / 5 for index in range(len(MONTHS))]
NOISE = [0.004 * ((index * 5) % 7 - 3) for index in range(len(MONTHS))]
RATE = 1.25


class _Source:
    """Returns the prepared outcome of each ticker and records what it was asked."""

    def __init__(self, outcomes: Mapping[str, HoldingOutcome], *, stopped: bool = False) -> None:
        self.outcomes = outcomes
        self.stopped = stopped
        self.asked: list[tuple[tuple[str, ...], ReturnsRequest]] = []

    def collect(self, tickers: Sequence[str], request: ReturnsRequest, context: AnalysisContext) -> CollectedReturns:
        del context
        self.asked.append((tuple(tickers), request))
        return CollectedReturns({ticker: self.outcomes[ticker] for ticker in tickers}, self.stopped)


class _RateSource:
    """Gives the same rate for every day, or fails when told to."""

    def __init__(self, *, available: bool = True) -> None:
        self.available = available

    def fetch(self, series: str, start: date, end: date) -> list[tuple[date, float]]:
        del series
        if not self.available:
            return []
        return [(start + timedelta(days=offset), RATE) for offset in range((end - start).days + 1)]


def _rates(*, available: bool = True) -> ExchangeRates:
    return ExchangeRates(_RateSource(available=available), clock=lambda: AS_OF)


def _outcome(
    ticker: str, beta: float, *, months: Sequence[CalendarMonth] | None = None, noise: float = 1.0
) -> HoldingOutcome:
    chosen = list(MONTHS if months is None else months)
    pairs = tuple(
        BetaReturnPair(
            month,
            beta * BENCHMARK_RETURNS[MONTHS.index(month)] + noise * NOISE[MONTHS.index(month)],
            BENCHMARK_RETURNS[MONTHS.index(month)],
        )
        for month in chosen
    )
    return HoldingOutcome(
        ticker=ticker, pairs=pairs, provider_id="fixture", price_currency="USD", price_adjustment="adjusted"
    )


def _failed(
    ticker: str, reason: PortfolioBetaReason, status: CalculationStatus, *, benchmark: bool = False
) -> HoldingOutcome:
    return HoldingOutcome(
        ticker=ticker, pairs=(), reason=reason, message=f"{ticker} failed.", status=status, benchmark_failed=benchmark
    )


def _portfolio(
    lines: list[dict[str, object]], cash: list[dict[str, str]] | None = None, currency: str = "USD"
) -> PortfolioInput:
    return PortfolioInput.model_validate({"return_currency": currency, "lines": lines, "cash": cash or []})


def _line(reference: str, ticker: str | None, value: str, currency: str = "USD", **extra: object) -> dict[str, object]:
    return {"reference": reference, "ticker": ticker, "value": value, "currency": currency, **extra}


def _run(
    portfolio: PortfolioInput,
    outcomes: Mapping[str, HoldingOutcome],
    *,
    config: PortfolioBetaConfig = CONFIG,
    rates: ExchangeRates | None = None,
    source: _Source | None = None,
) -> PortfolioBetaResult:
    analyzer = PortfolioBetaAnalyzer(
        returns=source or _Source(outcomes),
        exchange_rates=rates if rates is not None else _rates(),
        default_benchmarks=DefaultBenchmarks(usd="SPY", cad="XIC.TO"),
    )
    context = AnalysisContext(as_of=AS_OF, executed_at=AS_OF, use_cache=True)
    return analyzer.run_analysis(portfolio, context, config)


def test_window_ends_with_the_last_complete_month() -> None:
    assert (CalendarMonth(2024, 12), CalendarMonth(2026, 11)) == (FIRST, LAST)
    assert len(MONTHS) == 24


def test_beta_is_the_weighted_average_of_the_holding_betas_when_every_month_is_shared() -> None:
    portfolio = _portfolio([_line("a", "AAA", "6000"), _line("b", "BBB", "4000")])
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.5), "BBB": _outcome("BBB", 0.5, noise=-1.0)})
    assert result.execution_status is CalculationStatus.OK
    assert result.reason_code is None
    assert result.common_months == 24
    assert result.benchmark == "SPY"
    assert result.benchmark_is_default is True
    assert result.beta is not None
    expected = sum(holding.weight * (holding.common_beta or 0.0) for holding in result.holdings)
    assert result.beta == pytest.approx(expected, rel=1e-12)
    assert result.beta == pytest.approx(0.6 * 1.5 + 0.4 * 0.5, abs=0.1)
    assert [holding.weight for holding in result.holdings] == pytest.approx([0.6, 0.4])
    assert sum(holding.contribution or 0.0 for holding in result.holdings) == pytest.approx(result.beta)
    assert result.invested is not None
    assert result.invested.adjusted_beta.value == pytest.approx(BLUME_WEIGHT * result.beta + BLUME_PRIOR)
    assert result.coverage == 1.0
    assert result.limiting == ()


def test_whole_portfolio_scales_by_the_invested_share_and_cash_has_beta_zero() -> None:
    portfolio = _portfolio([_line("a", "AAA", "6000")], cash=[{"currency": "USD", "amount": "2000"}])
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.2)})
    assert result.invested is not None
    assert result.whole is not None
    share = 6000 / 8000
    assert result.whole.cash_share == pytest.approx(0.25)
    assert result.whole.beta.value == pytest.approx(share * (result.beta or 0.0))
    assert result.whole.adjusted_beta.value == pytest.approx(share * (result.invested.adjusted_beta.value or 0.0))
    assert result.whole.standard_error.value == pytest.approx(share * (result.invested.standard_error.value or 0.0))
    assert result.holdings[0].weight == 1.0
    assert result.holdings[0].weight_with_cash == pytest.approx(0.75)
    assert str(result.cash_value) == "2000.00"


def test_without_cash_the_whole_block_equals_the_invested_block() -> None:
    result = _run(_portfolio([_line("a", "AAA", "10")]), {"AAA": _outcome("AAA", 1.0)})
    assert result.whole is not None
    assert result.whole.cash_share == 0.0
    assert result.whole.beta.value == result.beta


def test_amounts_in_the_other_currency_are_converted_with_the_bank_of_canada_rate() -> None:
    portfolio = _portfolio(
        [_line("us", "AAA", "1000", "USD"), _line("ca", "BBB.TO", "1250", "CAD")],
        cash=[{"currency": "CAD", "amount": "125"}],
        currency="USD",
    )
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.0), "BBB.TO": _outcome("BBB.TO", 1.0)})
    assert result.conversion is not None
    assert result.conversion.value == RATE
    by_reference = {holding.reference: holding for holding in result.holdings}
    assert str(by_reference["ca"].converted_value) == "1000.00"
    assert str(result.cash_value) == "100.00"
    assert by_reference["us"].weight == pytest.approx(0.5)
    cad = _run(
        _portfolio([_line("us", "AAA", "1000", "USD")], currency="CAD"),
        {"AAA": _outcome("AAA", 1.0)},
    )
    assert str(cad.holdings[0].converted_value) == "1250.00"
    assert cad.benchmark == "XIC.TO"


def test_a_line_that_cannot_be_converted_is_left_out_with_a_reason() -> None:
    portfolio = _portfolio(
        [_line("a", "AAA", "1000"), _line("g", "GBP.L", "500", "GBP"), _line("c", "BBB.TO", "10", "CAD")]
    )
    result = _run(
        portfolio, {"AAA": _outcome("AAA", 1.0), "BBB.TO": _outcome("BBB.TO", 1.0)}, rates=_rates(available=False)
    )
    reasons = {item.reference: item.reason for item in result.left_out}
    assert reasons == {
        "g": PortfolioBetaReason.INCOMPATIBLE_CURRENCY,
        "c": PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE,
    }
    assert [holding.reference for holding in result.holdings] == ["a"]
    assert result.execution_status is CalculationStatus.OK


def test_cash_that_cannot_be_converted_stops_the_run() -> None:
    portfolio = _portfolio([_line("a", "AAA", "1000")], cash=[{"currency": "CAD", "amount": "5"}])
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.0)}, rates=_rates(available=False))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE
    assert result.holdings == ()


def test_lines_without_a_ticker_or_left_out_by_request_are_listed_not_calculated() -> None:
    portfolio = _portfolio(
        [
            _line("a", "AAA", "700"),
            _line("gic", None, "200"),
            _line("x", "XXX", "100", left_out=True),
        ]
    )
    source = _Source({"AAA": _outcome("AAA", 1.0)})
    result = _run(portfolio, {}, source=source)
    assert source.asked[0][0] == ("AAA",)
    assert {item.reference: item.reason for item in result.left_out} == {
        "gic": PortfolioBetaReason.NO_TICKER,
        "x": PortfolioBetaReason.LEFT_OUT_BY_REQUEST,
    }
    assert result.coverage == pytest.approx(0.7)
    assert str(result.left_out_value) == "300.00"
    assert any("left out" in warning for warning in result.warnings)


def test_a_holding_without_history_is_left_out_with_the_reason_of_its_own_analysis() -> None:
    portfolio = _portfolio([_line("a", "AAA", "900"), _line("n", "NEW", "100")])
    result = _run(
        portfolio,
        {
            "AAA": _outcome("AAA", 1.0),
            "NEW": _failed("NEW", PortfolioBetaReason.INSUFFICIENT_HISTORY, CalculationStatus.INPUT_UNAVAILABLE),
        },
    )
    assert [(item.reference, item.reason) for item in result.left_out] == [
        ("n", PortfolioBetaReason.INSUFFICIENT_HISTORY)
    ]
    assert result.coverage == pytest.approx(0.9)


def test_a_holding_with_a_short_history_shortens_the_window_and_is_named() -> None:
    portfolio = _portfolio([_line("a", "AAA", "500"), _line("n", "NEW", "500"), _line("c", "CCC", "500")])
    result = _run(
        portfolio,
        {
            "AAA": _outcome("AAA", 1.0),
            "NEW": _outcome("NEW", 1.0, months=MONTHS[8:]),
            "CCC": _outcome("CCC", 1.0, months=MONTHS[2:]),
        },
    )
    assert result.execution_status is CalculationStatus.OK
    assert result.common_months == 16
    assert result.pairs[0].month == MONTHS[8]
    assert [(item.reference, item.blocking_months) for item in result.limiting] == [("n", 6)]
    limiting = {item.reference: item for item in result.limiting}
    assert limiting["n"].common_pair_count_without == 22
    assert limiting["n"].own_pair_count == 16
    assert limiting["n"].first_month == MONTHS[8]
    assert any("Only 16 of the 24" in warning for warning in result.warnings)


def test_too_few_common_months_gives_no_beta_but_keeps_every_list() -> None:
    portfolio = _portfolio([_line("a", "AAA", "500"), _line("n", "NEW", "500")])
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.0), "NEW": _outcome("NEW", 1.0, months=MONTHS[20:])})
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is PortfolioBetaReason.INSUFFICIENT_COMMON_MONTHS
    assert result.invested is None
    assert result.whole is None
    assert result.beta is None
    assert result.common_months == 4
    assert len(result.holdings) == 2
    assert [item.reference for item in result.limiting] == ["n"]
    assert result.limiting[0].common_pair_count_without == 24


def test_no_included_holding_gives_no_included_holdings() -> None:
    result = _run(_portfolio([_line("gic", None, "500")]), {})
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is PortfolioBetaReason.NO_INCLUDED_HOLDINGS
    assert result.coverage is None
    assert [item.reference for item in result.left_out] == ["gic"]


def test_an_unreadable_benchmark_stops_the_run_with_its_own_status() -> None:
    portfolio = _portfolio([_line("a", "AAA", "500"), _line("b", "BBB", "500")])
    failure = {
        ticker: _failed(ticker, PortfolioBetaReason.PROVIDER_ERROR, CalculationStatus.PROVIDER_ERROR, benchmark=True)
        for ticker in ("AAA", "BBB")
    }
    result = _run(portfolio, failure)
    assert result.execution_status is CalculationStatus.PROVIDER_ERROR
    assert result.reason_code is PortfolioBetaReason.PROVIDER_ERROR
    assert result.left_out == ()


def test_a_benchmark_that_does_not_vary_gives_no_beta() -> None:
    flat = tuple(BetaReturnPair(month, 0.01 * (index % 3), 0.0) for index, month in enumerate(MONTHS))
    outcome = HoldingOutcome(ticker="AAA", pairs=flat)
    result = _run(_portfolio([_line("a", "AAA", "5")]), {"AAA": outcome})
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is PortfolioBetaReason.NONPOSITIVE_DENOMINATOR
    assert result.invested is not None
    assert result.invested.beta.status is MetricStatus.UNAVAILABLE


def test_the_chosen_benchmark_is_passed_on_and_marked_not_default() -> None:
    source = _Source({"AAA": _outcome("AAA", 1.0)})
    config = PortfolioBetaConfig(periods=24, minimum_periods=12, benchmark="QQQ")
    result = _run(_portfolio([_line("a", "AAA", "5")]), {}, config=config, source=source)
    assert result.benchmark == "QQQ"
    assert result.benchmark_is_default is False
    assert source.asked[0][1] == ReturnsRequest(24, 12, "QQQ", "USD")


def test_a_stopped_read_raises_the_stop_signal() -> None:
    source = _Source({"AAA": _outcome("AAA", 1.0)}, stopped=True)
    with pytest.raises(PortfolioAnalysisStopped):
        _run(_portfolio([_line("a", "AAA", "5")]), {}, source=source)


def test_the_portfolio_beta_matches_a_hand_worked_regression() -> None:
    months = MONTHS[:12]
    pairs_a = tuple(BetaReturnPair(m, 2.0 * BENCHMARK_RETURNS[i], BENCHMARK_RETURNS[i]) for i, m in enumerate(months))
    pairs_b = tuple(BetaReturnPair(m, 0.0, BENCHMARK_RETURNS[i]) for i, m in enumerate(months))
    config = PortfolioBetaConfig(periods=24, minimum_periods=12)
    result = _run(
        _portfolio([_line("a", "AAA", "300"), _line("b", "BBB", "700")]),
        {"AAA": HoldingOutcome("AAA", pairs_a), "BBB": HoldingOutcome("BBB", pairs_b)},
        config=config,
    )
    assert result.beta == pytest.approx(0.3 * 2.0 + 0.7 * 0.0)
    assert result.invested is not None
    assert result.invested.correlation.value == pytest.approx(1.0)


def test_a_holding_outcome_requires_its_reason_message_and_status_together() -> None:
    with pytest.raises(ValueError, match="set together"):
        HoldingOutcome("AAA", (), reason=PortfolioBetaReason.PROVIDER_ERROR)


def test_the_holding_runner_reports_progress_and_stops_admitting_after_cancellation() -> None:
    cancellation = threading.Event()
    seen: list[HoldingProgress] = []

    def analyze(ticker: str) -> str:
        return ticker.lower()

    def on_progress(progress: HoldingProgress) -> None:
        seen.append(progress)
        if progress.finished == 2:
            cancellation.set()

    runner = HoldingRunner(analyze, workers=1)
    run = runner.run(["A", "B", "C", "D"], cancellation, on_progress)
    assert run.stopped_early is True
    assert sorted(run.results) == [0, 1]
    assert [item.finished for item in seen] == [1, 2]
    assert all(item.total == 4 for item in seen)
    complete = HoldingRunner(analyze, workers=2).run(["A", "B", "C"])
    assert complete.stopped_early is False
    assert [complete.results[position] for position in range(3)] == ["a", "b", "c"]


def test_the_holding_runner_raises_a_defect_after_the_started_holdings_finish() -> None:
    def analyze(ticker: str) -> str:
        if ticker == "B":
            raise RuntimeError("defect")
        return ticker

    with pytest.raises(RuntimeError, match="defect"):
        HoldingRunner(analyze, workers=2).run(["A", "B", "C", "D"])
    with pytest.raises(ValueError, match="workers"):
        HoldingRunner(analyze, workers=0)


def test_the_evidence_round_trips_through_the_codec_without_recalculation() -> None:
    portfolio = _portfolio(
        [_line("a", "AAA", "1000"), _line("c", "BBB.TO", "1250", "CAD"), _line("g", None, "3")],
        cash=[{"currency": "CAD", "amount": "12.5"}],
    )
    result = _run(portfolio, {"AAA": _outcome("AAA", 1.0), "BBB.TO": _outcome("BBB.TO", 0.7)})
    stored = encode_portfolio_beta(result)
    assert decode_portfolio_beta(stored) == result
    stopped = _run(_portfolio([_line("gic", None, "500")]), {})
    assert decode_portfolio_beta(encode_portfolio_beta(stopped)) == stopped


def test_the_codec_refuses_evidence_of_another_method_or_version() -> None:
    result = _run(_portfolio([_line("a", "AAA", "5")]), {"AAA": _outcome("AAA", 1.0)})
    stored = encode_portfolio_beta(result)
    inner = stored["result"]
    assert isinstance(inner, dict)
    for key, value in (("method_id", "other"), ("method_version", 2), ("schema_version", 9)):
        with pytest.raises(ValueError, match="do not match"):
            decode_portfolio_beta({**stored, "result": {**inner, key: value}})


def _sample_result() -> PortfolioBetaResult:
    portfolio = _portfolio(
        [_line("a", "AAA", "1000", label="First"), _line("n", "NEW", "500"), _line("g", None, "3")],
        cash=[{"currency": "CAD", "amount": "125"}],
    )
    return _run(portfolio, {"AAA": _outcome("AAA", 1.0), "NEW": _outcome("NEW", 0.5, months=MONTHS[4:])})


def test_the_document_carries_every_part_and_marks_the_license_as_a_whole() -> None:
    result = _sample_result()
    document = build_portfolio_beta_document(result, "job-1")
    text = json.loads(strategy_document_json(document))
    assert text["portfolio_analysis_id"] == "job-1"
    assert text["status"] == "ok"
    assert text["return_currency"] == "USD"
    assert text["first_month"] == "2024-12"
    assert text["invested_value"] == "1500.00"
    assert text["left_out"][0]["reason_code"] == "no_ticker"
    assert text["left_out"][0]["share_of_invested"] == pytest.approx(3 / 1500)
    assert text["conversion"]["source"] == "bank_of_canada"
    assert [item["reference"] for item in text["limiting_holdings"]] == ["n"]
    assert text["limiting_holdings"][0]["ticker"] == "NEW"
    assert {len(item["pairs"]) for item in text["holdings"]} == {24, 20}
    assert text["license_classes"]["parts"] == {}
    assert text["license_classes"]["document"]


def test_the_text_modes_show_the_headline_the_coverage_and_what_is_left_out() -> None:
    result = _sample_result()
    concise = render_portfolio_beta(result, PresentationMode.CONCISE)
    assert "Beta of the whole portfolio, cash included" in concise
    assert "Coverage:" in concise
    assert "Left out: g (no_ticker)" in concise
    assert "Shortens the window: n" in concise
    details = render_portfolio_beta(result, PresentationMode.DETAILS)
    assert "Holdings in the beta" in details
    assert "Exchange rate: 1.25" in details
    assert "fixed weights" in details
    diagnostics = render_portfolio_beta(result, PresentationMode.DIAGNOSTICS)
    assert "Common months" in diagnostics
    assert json.loads(render_portfolio_beta(result, PresentationMode.JSON))["analysis"] == "portfolio_beta"


def test_a_run_without_a_beta_says_why() -> None:
    stopped = _run(_portfolio([_line("gic", None, "500")]), {})
    assert "No beta: No holding of the portfolio can be included" in render_portfolio_beta(stopped)
    document = build_portfolio_beta_document(stopped)
    assert document.invested is None
    assert document.whole is None
    assert document.reason_code is PortfolioBetaReason.NO_INCLUDED_HOLDINGS
