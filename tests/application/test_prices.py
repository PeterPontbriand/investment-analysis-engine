"""The price lookup operation over a real migrated database, with a fake Yahoo client and a fake clock.

The operation is called twice in several tests: each call opens and closes its own connections, as a restarted service
or a second command would, so a reuse shows that the caches last across processes. Every price here is synthetic: a
made-up number, not a value any data source served.
"""

from datetime import UTC, date, datetime, timedelta

import pandas as pd
import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.prices import look_up_prices
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.market_data import (
    SPLIT_ADJUSTED_PRICE,
    HistoricalDataResolution,
    MarketDataContext,
    SplitAdjustedHistory,
)
from investment_analysis_engine.data.price_lookup import PriceKind, PriceReasonCode
from investment_analysis_engine.data.yfinance.client import YFinanceQuote
from investment_analysis_engine.reporting.documents.prices import (
    PriceOutcome,
    build_prices_document,
    render_prices_text,
)

START = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)
SYNTHETIC_PRICE = 123.45
"""A made-up price."""


class Clock:
    """A clock a test moves."""

    def __init__(self) -> None:
        """Start at the first moment."""
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class FakeYahoo:
    """Stands in for the Yahoo client: answers synthetic quotes and histories, and counts its calls."""

    def __init__(self, clock: Clock) -> None:
        """Answer quotes and histories stamped by ``clock``."""
        self.clock = clock
        self.quote_calls: list[str] = []
        self.history_calls: list[tuple[str, str]] = []
        self.unknown: set[str] = set()

    @property
    def provider_id(self) -> str:
        return "yfinance"

    def fetch_current_quote(self, ticker: str) -> YFinanceQuote:
        self.quote_calls.append(ticker)
        if ticker in self.unknown:
            raise DataFetchError("Unknown ticker.", kind=ProviderFailureKind.NO_DATA, provider_id="yfinance")
        return YFinanceQuote(price=SYNTHETIC_PRICE, currency="USD")

    def fetch_split_adjusted_history(
        self,
        ticker: str,
        start_date: str,
        *,
        use_cache: bool,  # noqa: ARG002 - the fake has no cache of its own
    ) -> SplitAdjustedHistory:
        self.history_calls.append((ticker, start_date))
        start = date.fromisoformat(start_date)
        today = self.clock().date()
        sessions = [
            start + timedelta(days=offset)
            for offset in range((today - start).days + 1)
            if (start + timedelta(days=offset)).weekday() < 5  # noqa: PLR2004 - Monday to Friday
        ]
        frame = pd.DataFrame(
            {"Close": [SYNTHETIC_PRICE + index for index in range(len(sessions))]},
            index=pd.DatetimeIndex([pd.Timestamp(day) for day in sessions]),
        )
        retrieved = self.clock()
        return SplitAdjustedHistory(
            close=frame,
            events=(),
            context=MarketDataContext(
                provider_id="yfinance",
                observation_interval="1d",
                data_as_of=sessions[-1],
                currency="CAD",
                observation_count=len(sessions),
                price_adjustment=SPLIT_ADJUSTED_PRICE,
            ),
            adjustment_date=today,
            resolution=HistoricalDataResolution(SourceKind.PROVIDER, retrieved, None, retrieved),
        )


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def yahoo(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> FakeYahoo:
    fake = FakeYahoo(clock)
    monkeypatch.setattr(
        "investment_analysis_engine.application.prices.build_yfinance_client", lambda *_args, **_kwargs: fake
    )
    return fake


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    return ApplicationContext(settings=isolated_cli_settings)


def test_a_current_price_is_fetched_once_and_then_reused_from_the_cache(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    first = look_up_prices(context, [" ko ", "msft"], clock=clock)
    assert first.kind is PriceKind.CURRENT
    assert [item.item.ticker for item in first.items] == ["KO", "MSFT"]
    assert [item.item.source for item in first.items] == [SourceKind.PROVIDER, SourceKind.PROVIDER]
    clock.now = START + timedelta(seconds=60)
    second = look_up_prices(context, ["KO"], clock=clock)
    assert second.items[0].item.source is SourceKind.CACHE
    assert second.items[0].item.retrieved_at == START
    assert sorted(yahoo.quote_calls) == ["KO", "MSFT"]


def test_a_current_price_older_than_the_freshness_limit_is_fetched_again(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    look_up_prices(context, ["KO"], clock=clock)
    clock.now = START + timedelta(seconds=context.settings.quote_cache_ttl_seconds + 1)
    again = look_up_prices(context, ["KO"], clock=clock)
    assert again.items[0].item.source is SourceKind.PROVIDER
    assert yahoo.quote_calls == ["KO", "KO"]


def test_max_age_seconds_narrows_the_reuse_of_a_current_price(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    look_up_prices(context, ["KO"], clock=clock)
    clock.now = START + timedelta(seconds=30)
    result = look_up_prices(context, ["KO"], max_age_seconds=10, clock=clock)
    assert result.items[0].item.source is SourceKind.PROVIDER
    assert result.max_retrieval_age == timedelta(seconds=10)
    assert yahoo.quote_calls == ["KO", "KO"]


def test_an_unknown_ticker_is_an_unavailable_item_and_the_others_still_answer(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    yahoo.unknown.add("NOPE")
    result = look_up_prices(context, ["KO", "NOPE"], clock=clock)
    document = build_prices_document(result)
    assert [item.outcome for item in document.items] == [PriceOutcome.OK, PriceOutcome.UNAVAILABLE]
    assert document.items[1].reason_code is PriceReasonCode.PROVIDER_NO_DATA
    assert document.items[1].price is None
    assert document.items[0].license_classes.parts["price"] == ("personal_use_only",)
    assert "NOPE: unavailable (provider_no_data)" in render_prices_text(document)


def test_an_as_of_price_for_a_finished_day_is_reused_after_the_cache_ttl(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    friday = date(2026, 12, 11)
    first = look_up_prices(context, ["NTR.TO"], as_of=friday, clock=clock)
    item = first.items[0].item
    assert item.price_date == friday
    assert item.quote_currency == "CAD"
    assert item.source is SourceKind.PROVIDER
    clock.now = START + timedelta(days=30)
    second = look_up_prices(context, ["NTR.TO"], as_of=friday, clock=clock)
    assert second.items[0].item.source is SourceKind.CACHE
    assert second.items[0].item.price == item.price
    assert len(yahoo.history_calls) == 1


def test_an_as_of_price_for_today_follows_the_cache_ttl(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The historical cache stamps an entry with the wall clock; the test's clock stands in for it.
    monkeypatch.setattr("investment_analysis_engine.data.repositories.market_data.utc_now", clock)
    look_up_prices(context, ["KO"], as_of=START.date(), clock=clock)
    clock.now = START + timedelta(seconds=(context.settings.historical_cache_ttl_seconds or 0) + 1)
    look_up_prices(context, ["KO"], as_of=START.date(), clock=clock)
    assert len(yahoo.history_calls) == 2  # noqa: PLR2004 - the first read and the read after the TTL


@pytest.mark.usefixtures("yahoo")
def test_an_as_of_price_on_a_weekend_is_the_friday_close(context: ApplicationContext, clock: Clock) -> None:
    result = look_up_prices(context, ["KO"], as_of=date(2026, 12, 13), clock=clock)
    document = build_prices_document(result)
    item = document.items[0]
    assert item.price_date == date(2026, 12, 11)
    assert item.reason_code is PriceReasonCode.EARLIER_SESSION
    assert item.quote_freshness == "historical"
    assert document.as_of == date(2026, 12, 13)


@pytest.mark.parametrize(
    ("tickers", "as_of", "max_age", "parameter"),
    [
        ([], None, None, "tickers"),
        (["KO", " "], None, None, "tickers"),
        (["KO", "ko"], None, None, "tickers"),
        ([f"T{index}" for index in range(51)], None, None, "tickers"),
        (["KO"], date(2026, 12, 19), None, "as_of"),
        (["KO"], date(2026, 12, 1), 10, "max_age_seconds"),
        (["KO"], None, -1, "max_age_seconds"),
    ],
)
def test_a_request_that_breaks_a_rule_is_refused_before_any_provider_call(  # noqa: PLR0913, PLR0917
    context: ApplicationContext,
    yahoo: FakeYahoo,
    clock: Clock,
    tickers: list[str],
    as_of: date | None,
    max_age: int | None,
    parameter: str,
) -> None:
    with pytest.raises(InvalidParameterError) as error:
        look_up_prices(context, tickers, as_of=as_of, max_age_seconds=max_age, clock=clock)
    assert error.value.parameters == (parameter,)
    assert yahoo.quote_calls == []
    assert yahoo.history_calls == []
