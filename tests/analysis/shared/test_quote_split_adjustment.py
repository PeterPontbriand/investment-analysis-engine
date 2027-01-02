"""The quote is compared with an annual report only on one share basis."""

from datetime import UTC, date, datetime

import pandas as pd
import pytest

from investment_analysis_engine.analysis.shared.quote_split_adjustment import (
    SHARE_BASIS_CHANGED,
    SHARE_BASIS_MIXED,
    SPLIT_HISTORY_UNAVAILABLE,
    adjust_quote_for_splits,
)
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.market_data import (
    SPLIT_ADJUSTED_PRICE,
    MarketDataContext,
    SplitAdjustedHistory,
    SplitEvent,
)

NOW = datetime(2026, 9, 9, 15, tzinfo=UTC)
TODAY = NOW.date()
FILED = datetime(2026, 2, 20, 14, tzinfo=UTC)


class Splits:
    """Give one fixed split history and keep what was asked."""

    def __init__(self, *events: SplitEvent, adjusted: date = TODAY, fail: bool = False) -> None:
        """Hold the events, the day they are adjusted to, and whether the read fails."""
        self.events = events
        self.adjusted = adjusted
        self.fail = fail
        self.requests: list[tuple[str, str, date | None, bool]] = []

    def fetch_split_adjusted_history(
        self,
        ticker: str,
        start_date: str,
        *,
        use_cache: bool,
        adjusted_on: date | None = None,
        as_of: date | None = None,
    ) -> SplitAdjustedHistory:
        assert as_of is None
        self.requests.append((ticker, start_date, adjusted_on, use_cache))
        if self.fail:
            raise DataFetchError("synthetic failure")
        return SplitAdjustedHistory(
            close=pd.DataFrame({"Close": [7.0]}, index=pd.DatetimeIndex([pd.Timestamp(self.adjusted)])),
            events=self.events,
            context=MarketDataContext(price_adjustment=SPLIT_ADJUSTED_PRICE),
            adjustment_date=self.adjusted,
        )


def _quote() -> ResolvedInput:
    return ResolvedInput(
        field_name="current_price",
        value=12.0,
        source_kind=SourceKind.PROVIDER,
        resolved_at=NOW,
        provider_id="yfinance",
        currency="USD",
        retrieved_at=NOW,
        notes=("kept",),
    )


def _fact(filed: datetime | None = FILED) -> ResolvedInput:
    return ResolvedInput(
        field_name="eps",
        value=4.0,
        source_kind=SourceKind.OVERRIDE if filed is None else SourceKind.PROVIDER,
        resolved_at=NOW,
        provider_id=None if filed is None else "sec_edgar",
        currency="USD",
        available_at=filed,
    )


def test_a_split_after_the_filing_multiplies_the_quote_and_is_recorded() -> None:
    splits = Splits(SplitEvent(date(2026, 2, 20), 3.0), SplitEvent(date(2026, 6, 1), 10.0))
    adjusted = adjust_quote_for_splits(_quote(), (_fact(),), ticker="KO", split_history=splits, use_cache=False)
    assert adjusted.failure is None
    assert adjusted.price.value == 120.0
    assert adjusted.price.notes == ("kept", "split_original_quote=12.0", "split_applied=2026-06-01 10.0")
    assert splits.requests == [("KO", "2026-02-10", NOW.date(), False)]


@pytest.mark.parametrize("events", [(), (SplitEvent(date(2026, 1, 5), 10.0),), (SplitEvent(date(2026, 2, 20), 6.665),)])
def test_the_filing_already_counts_what_happened_up_to_its_day(events: tuple[SplitEvent, ...]) -> None:
    quote = _quote()
    adjusted = adjust_quote_for_splits(quote, (_fact(),), ticker="KO", split_history=Splits(*events), use_cache=True)
    assert adjusted.price is quote
    assert adjusted.failure is None


@pytest.mark.parametrize(
    ("splits", "inputs", "failure"),
    [
        (Splits(SplitEvent(date(2026, 6, 1), 6.665)), (_fact(),), SHARE_BASIS_CHANGED),
        (
            Splits(SplitEvent(date(2026, 6, 1), 2.0), SplitEvent(date(2026, 7, 1), 1.05)),
            (_fact(),),
            SHARE_BASIS_CHANGED,
        ),
        (
            Splits(SplitEvent(date(2026, 2, 1), 2.0)),
            (_fact(datetime(2026, 1, 10, tzinfo=UTC)), _fact()),
            SHARE_BASIS_MIXED,
        ),
        (Splits(SplitEvent(date(2026, 6, 1), 2.0)), (_fact(), _fact(None)), SHARE_BASIS_MIXED),
        (Splits(fail=True), (_fact(),), SPLIT_HISTORY_UNAVAILABLE),
        (Splits(adjusted=date(2026, 9, 8)), (_fact(),), SPLIT_HISTORY_UNAVAILABLE),
    ],
)
def test_what_cannot_be_put_on_one_basis_is_refused(
    splits: Splits, inputs: tuple[ResolvedInput, ...], failure: str
) -> None:
    quote = _quote()
    adjusted = adjust_quote_for_splits(quote, inputs, ticker="KO", split_history=splits, use_cache=True)
    assert adjusted.failure == failure
    assert adjusted.price is quote


def test_figures_entered_by_hand_read_no_split_history() -> None:
    splits = Splits(SplitEvent(date(2026, 6, 1), 2.0))
    quote = _quote()
    assert (
        adjust_quote_for_splits(quote, (_fact(None),), ticker="KO", split_history=splits, use_cache=True).price is quote
    )
    assert splits.requests == []
