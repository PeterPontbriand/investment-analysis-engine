"""Putting a quote on the share basis of the annual report that the per-share figures come from.

Earnings and book value per share count the shares of the day the report was filed. A stock split after that day
changes the price and leaves the report as it is, so the two can be compared only on one basis. The quote is multiplied
by the split ratio, because the report's figures are the evidence and stay as filed.

The data source's split history holds splits and other adjustments alike, such as a spin-off. The rule of the market
capitalization applies: only a ratio that a stock split can have is a split. Any other adjustment changes what one share
owns, so the quote and the report are not compared.

The adjusted quote keeps the original quote and each split in its notes, so a saved run shows how its comparison was
made.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Final

from investment_analysis_engine.analysis.shared.metric_inputs import SPLIT_HISTORY_MARGIN_DAYS
from investment_analysis_engine.analysis.shared.split_adjustment import is_recognized_split_ratio
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.financial.provenance import ResolvedInput, SourceKind
from investment_analysis_engine.data.market_data import DatedSplitAdjustedHistoryProvider, SplitEvent

SPLIT_ORIGINAL_QUOTE_NOTE: Final = "split_original_quote"
SPLIT_EVENT_NOTE: Final = "split_applied"

SPLIT_HISTORY_UNAVAILABLE: Final = "split_history_unavailable"
"""The comparison reason when the split history could not be read for the day of the quote."""
SHARE_BASIS_CHANGED: Final = "share_basis_changed"
"""The comparison reason when an adjustment that is not a stock split falls between the report and the quote."""
SHARE_BASIS_MIXED: Final = "share_basis_mixed"
"""The comparison reason when a split falls between two inputs, or when one input is the user's own figure."""


@dataclass(frozen=True)
class QuoteSplitAdjustment:
    """The quote on the report's share basis, or why it could not be put there.

    ``price`` is the adjusted quote when a split was applied, otherwise the quote as it was. ``failure`` is a stable
    reason when the quote and the report cannot be compared.
    """

    price: ResolvedInput
    failure: str | None = None


def _leaves(inputs: Sequence[ResolvedInput]) -> list[ResolvedInput]:
    """Return the source inputs behind the per-share figures."""
    return [
        leaf for value in inputs for leaf in ([value] if value.lineage is None else _leaves(value.lineage.components))
    ]


def _day(moment: datetime) -> date:
    return moment.astimezone(UTC).date()


def adjust_quote_for_splits(
    price: ResolvedInput,
    per_share_inputs: Sequence[ResolvedInput],
    *,
    ticker: str,
    split_history: DatedSplitAdjustedHistoryProvider | None,
    use_cache: bool,
) -> QuoteSplitAdjustment:
    """Return the quote on the share basis of the filings behind ``per_share_inputs``.

    A filing restates its figures for a split that took effect before it was filed, so only later events count. Nothing
    is read when no source of split history is given, or when every per-share figure is the user's own.
    """
    leaves = _leaves(per_share_inputs)
    filed = [_day(leaf.available_at) for leaf in leaves if leaf.available_at is not None]
    if split_history is None or not filed:
        return QuoteSplitAdjustment(price)
    quote_day = _day(price.retrieved_at or price.resolved_at)
    start = min(filed) - timedelta(days=SPLIT_HISTORY_MARGIN_DAYS)
    try:
        response = split_history.fetch_split_adjusted_history(
            ticker, start.isoformat(), use_cache=use_cache, adjusted_on=quote_day, as_of=None
        )
    except DataFetchError:
        return QuoteSplitAdjustment(price, SPLIT_HISTORY_UNAVAILABLE)
    if response.adjustment_date != quote_day:
        return QuoteSplitAdjustment(price, SPLIT_HISTORY_UNAVAILABLE)
    events = [event for event in response.events if min(filed) < event.ex_date <= quote_day]
    user_figure = any(leaf.source_kind is SourceKind.OVERRIDE for leaf in leaves)
    failure = None
    if any(not is_recognized_split_ratio(event.ratio) for event in events):
        failure = SHARE_BASIS_CHANGED
    elif any(user_figure or event.ex_date <= max(filed) for event in events):
        failure = SHARE_BASIS_MIXED
    return QuoteSplitAdjustment(_apply(price, events) if events and failure is None else price, failure)


def _apply(price: ResolvedInput, events: Sequence[SplitEvent]) -> ResolvedInput:
    """Return the quote multiplied by every split ratio, with the evidence in its notes."""
    value = price.value
    for event in events:
        value *= event.ratio
    return replace(
        price,
        value=value,
        notes=(
            *price.notes,
            f"{SPLIT_ORIGINAL_QUOTE_NOTE}={price.value!r}",
            *(f"{SPLIT_EVENT_NOTE}={event.ex_date.isoformat()} {event.ratio!r}" for event in events),
        ),
    )


__all__ = [
    "SHARE_BASIS_CHANGED",
    "SHARE_BASIS_MIXED",
    "SPLIT_EVENT_NOTE",
    "SPLIT_HISTORY_UNAVAILABLE",
    "SPLIT_ORIGINAL_QUOTE_NOTE",
    "QuoteSplitAdjustment",
    "adjust_quote_for_splits",
]
