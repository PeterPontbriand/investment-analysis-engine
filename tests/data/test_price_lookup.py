"""The shared price lookup with fake sources: current and as-of prices, outcomes, counts and shared requests.

Every price here is synthetic: a made-up number, not a value any data source served.
"""

import threading
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind, ProviderFailureRecord
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessPolicy, evaluate_quote_freshness
from investment_analysis_engine.data.financial.resolver import InputResolutionResult
from investment_analysis_engine.data.market_data import (
    SPLIT_ADJUSTED_PRICE,
    HistoricalDataResolution,
    MarketDataContext,
    SplitAdjustedHistory,
)
from investment_analysis_engine.data.price_lookup import (
    AS_OF_LOOKBACK_DAYS,
    PriceItem,
    PriceLookup,
    PriceLookupCounts,
    PriceReasonCode,
    SharedRequests,
)

NOW = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)
POLICY = QuoteFreshnessPolicy(timedelta(minutes=5))
SYNTHETIC_PRICE = 123.45
"""A made-up price."""
TODAY = NOW.date()


def _quote(source: SourceKind, retrieved_at: datetime) -> InputResolutionResult:
    held = ResolvedInput(
        field_name="current_price",
        value=SYNTHETIC_PRICE,
        source_kind=source,
        resolved_at=NOW,
        origin_source_kind=SourceKind.PROVIDER if source is SourceKind.CACHE else None,
        currency="USD",
        provider_id="yfinance",
        retrieved_at=retrieved_at,
        cache_schema_version=1 if source is SourceKind.CACHE else None,
    )
    return InputResolutionResult(
        status=CalculationStatus.OK,
        resolved_input=held,
        quote_freshness=evaluate_quote_freshness(held, now=NOW, policy=POLICY),
    )


class FakeQuotes:
    """Answers one prepared result for cache reads and another for provider reads, and records each call."""

    def __init__(self, cached: InputResolutionResult, fetched: InputResolutionResult | None = None) -> None:
        """Keep the two answers."""
        self.cached = cached
        self.fetched = fetched or _quote(SourceKind.PROVIDER, NOW)
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, ticker: str, *, cache_reads: bool) -> InputResolutionResult:
        self.calls.append((ticker, cache_reads))
        return self.cached if cache_reads else self.fetched


def _history(sessions: list[date], source: SourceKind = SourceKind.PROVIDER, adjusted: date = TODAY) -> object:
    frame = pd.DataFrame(
        {"Close": [SYNTHETIC_PRICE + index for index in range(len(sessions))]},
        index=pd.DatetimeIndex([pd.Timestamp(day) for day in sessions]),
    )
    return SplitAdjustedHistory(
        close=frame,
        events=(),
        context=MarketDataContext(provider_id="yfinance", currency="CAD", price_adjustment=SPLIT_ADJUSTED_PRICE),
        adjustment_date=adjusted,
        resolution=HistoricalDataResolution(
            source,
            NOW - timedelta(days=2),
            NOW - timedelta(days=2) if source is SourceKind.CACHE else None,
            NOW,
            1 if source is SourceKind.CACHE else None,
        ),
    )


class FakeHistory:
    """Answers one prepared history, or raises one failure, and records each call."""

    def __init__(self, answer: object) -> None:
        """Keep the answer: a history or an exception."""
        self.answer = answer
        self.calls: list[tuple[str, date, date]] = []

    def __call__(self, ticker: str, start: date, as_of: date) -> SplitAdjustedHistory:
        self.calls.append((ticker, start, as_of))
        if isinstance(self.answer, Exception):
            raise self.answer
        assert isinstance(self.answer, SplitAdjustedHistory)
        return self.answer


def _lookup(
    quotes: Callable[..., InputResolutionResult] | None = None,
    history: FakeHistory | None = None,
    counts: PriceLookupCounts | None = None,
    shared: SharedRequests | None = None,
) -> PriceLookup:
    return PriceLookup(
        provider_id="yfinance",
        current_quote=quotes or FakeQuotes(_quote(SourceKind.PROVIDER, NOW)),
        split_history=history or FakeHistory(_history([NOW.date()])),
        freshness_policy=POLICY,
        clock=lambda: NOW,
        counts=counts or PriceLookupCounts(),
        shared=shared or SharedRequests(),
    )


def test_a_cached_current_price_keeps_its_retrieval_time_and_is_counted_as_a_cache_hit() -> None:
    counts = PriceLookupCounts()
    quotes = FakeQuotes(_quote(SourceKind.CACHE, NOW - timedelta(seconds=90)))
    item = _lookup(quotes, counts=counts).current("KO", max_age_seconds=None)
    assert item.price == SYNTHETIC_PRICE
    assert item.source is SourceKind.CACHE
    assert item.retrieved_at == NOW - timedelta(seconds=90)
    assert item.price_date == NOW.date()
    assert item.quote_currency == "USD"
    assert item.freshness is not None
    assert item.freshness.status == "recent_retrieval"
    assert quotes.calls == [("KO", True)]
    assert counts.snapshot() == (0, 1, 0)


def test_a_cached_price_older_than_max_age_is_asked_of_the_provider_again() -> None:
    counts = PriceLookupCounts()
    quotes = FakeQuotes(_quote(SourceKind.CACHE, NOW - timedelta(seconds=90)))
    item = _lookup(quotes, counts=counts).current("KO", max_age_seconds=60)
    assert item.source is SourceKind.PROVIDER
    assert quotes.calls == [("KO", True), ("KO", False)]
    assert counts.snapshot() == (1, 0, 0)


def test_a_cached_price_within_max_age_is_reused() -> None:
    quotes = FakeQuotes(_quote(SourceKind.CACHE, NOW - timedelta(seconds=30)))
    item = _lookup(quotes).current("KO", max_age_seconds=60)
    assert item.source is SourceKind.CACHE
    assert quotes.calls == [("KO", True)]


@pytest.mark.parametrize(
    ("result", "code"),
    [
        (
            InputResolutionResult(
                status=CalculationStatus.PROVIDER_ERROR,
                reason="Provider error: rate limited.",
                provider_failure=ProviderFailureRecord(ProviderFailureKind.RATE_LIMITED, "yfinance"),
            ),
            PriceReasonCode.PROVIDER_RATE_LIMITED,
        ),
        (
            InputResolutionResult(status=CalculationStatus.PROVIDER_ERROR, reason="Provider error: unknown."),
            PriceReasonCode.PROVIDER_ERROR,
        ),
        (
            InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason="Yahoo Finance gave no current price for this company.",
                reason_code=ReasonCode.MISSING_FACT,
            ),
            PriceReasonCode.PROVIDER_NO_DATA,
        ),
        (
            InputResolutionResult(
                status=CalculationStatus.INPUT_UNAVAILABLE,
                reason="Quote response timing is unusable.",
                reason_code=ReasonCode.QUOTE_TIMING_UNUSABLE,
            ),
            PriceReasonCode.QUOTE_TIMING_UNUSABLE,
        ),
    ],
)
def test_a_current_price_that_cannot_be_found_is_unavailable_with_its_code(
    result: InputResolutionResult, code: PriceReasonCode
) -> None:
    counts = PriceLookupCounts()
    item = _lookup(FakeQuotes(result), counts=counts).current("NOPE", max_age_seconds=None)
    assert item.price is None
    assert item.reason_code is code
    assert item.reason
    assert counts.snapshot() == (1, 0, 0)


def test_an_as_of_price_is_the_close_on_the_requested_session() -> None:
    day = date(2026, 12, 16)
    history = FakeHistory(_history([date(2026, 12, 15), day, date(2026, 12, 17)]))
    item = _lookup(history=history).as_of("NTR.TO", day)
    assert item.price == SYNTHETIC_PRICE + 1
    assert item.price_date == day
    assert item.quote_currency == "CAD"
    assert item.reason_code is None
    assert item.source is SourceKind.PROVIDER
    assert history.calls == [("NTR.TO", day - timedelta(days=AS_OF_LOOKBACK_DAYS), day)]


def test_an_as_of_price_on_a_day_without_a_session_is_the_earlier_close_and_says_so() -> None:
    saturday = date(2026, 12, 12)
    history = FakeHistory(_history([date(2026, 12, 10), date(2026, 12, 11), date(2026, 12, 14)]))
    item = _lookup(history=history).as_of("KO", saturday)
    assert item.price == SYNTHETIC_PRICE + 1
    assert item.price_date == date(2026, 12, 11)
    assert item.reason_code is PriceReasonCode.EARLIER_SESSION
    assert "2026-12-11" in (item.reason or "")


def test_an_as_of_price_with_no_session_in_the_lookback_is_unavailable() -> None:
    history = FakeHistory(_history([date(2026, 12, 17)]))
    item = _lookup(history=history).as_of("KO", date(2026, 12, 1))
    assert item.price is None
    assert item.reason_code is PriceReasonCode.NOT_AVAILABLE_AS_OF


def test_an_as_of_price_from_the_cache_is_counted_as_a_cache_hit() -> None:
    counts = PriceLookupCounts()
    history = FakeHistory(_history([date(2026, 12, 16)], source=SourceKind.CACHE))
    item = _lookup(history=history, counts=counts).as_of("KO", date(2026, 12, 16))
    assert item.source is SourceKind.CACHE
    assert counts.snapshot() == (0, 1, 0)


def test_a_failed_history_is_unavailable_with_the_provider_code() -> None:
    failure = DataFetchError("No market data.", kind=ProviderFailureKind.NO_DATA, provider_id="yfinance")
    item = _lookup(history=FakeHistory(failure)).as_of("NOPE", date(2026, 12, 16))
    assert item.reason_code is PriceReasonCode.PROVIDER_NO_DATA
    assert item.price is None


def test_an_unavailable_item_needs_a_reason() -> None:
    with pytest.raises(ValueError, match="reason"):
        PriceItem(ticker="KO", provider_id="yfinance")


class AlreadyRunning(SharedRequests):
    """Answers every lookup as if the same price were already being looked up."""

    def run(
        self,
        key: tuple[object, ...],  # noqa: ARG002 - every key is running
        lookup: Callable[[], PriceItem],  # noqa: ARG002 - never runs
    ) -> tuple[PriceItem, bool]:
        return PriceItem(ticker="KO", provider_id="yfinance", price=SYNTHETIC_PRICE), True


def test_a_request_that_shares_a_running_lookup_is_counted_as_shared_and_calls_nothing() -> None:
    counts = PriceLookupCounts()
    quotes = FakeQuotes(_quote(SourceKind.PROVIDER, NOW))
    item = _lookup(quotes, counts=counts, shared=AlreadyRunning()).current("KO", max_age_seconds=None)
    assert item.price == SYNTHETIC_PRICE
    assert quotes.calls == []
    assert counts.snapshot() == (0, 0, 1)


def test_a_shared_lookup_hands_its_answer_to_a_request_that_waits_for_it() -> None:
    shared = SharedRequests()
    entered = threading.Event()
    release = threading.Event()
    item = PriceItem(ticker="KO", provider_id="yfinance", price=SYNTHETIC_PRICE)

    def lookup() -> PriceItem:
        entered.set()
        release.wait(5)
        return item

    answers: list[tuple[PriceItem, bool]] = []
    first = threading.Thread(target=lambda: answers.append(shared.run(("KO",), lookup)))
    first.start()
    assert entered.wait(5)
    waiting = threading.Thread(target=lambda: answers.append(shared.run(("KO",), lambda: pytest.fail("ran twice"))))
    waiting.start()
    release.set()
    first.join(5)
    waiting.join(5)
    assert sorted(shared_flag for _item, shared_flag in answers) == [False, True]
    assert all(answer is item for answer, _flag in answers)


def test_a_shared_lookup_that_fails_passes_its_failure_on_and_forgets_the_key() -> None:
    shared = SharedRequests()

    def broken() -> PriceItem:
        raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        shared.run(("KO",), broken)
    item = PriceItem(ticker="KO", provider_id="yfinance", price=SYNTHETIC_PRICE)
    assert shared.run(("KO",), lambda: item) == (item, False)
