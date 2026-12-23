"""The dated closes of a daily price history, for the monthly-return capability.

A daily history from the market-data provider is a frame indexed by its bars. This module turns it into the dated closes
that ``monthly_returns`` reads, with the calendar day of each bar, and gives the last day whose bar is certainly the
close of a session that had ended when the data source gave the history.

A zoned daily index whose every bar is at local midnight is dated by its local calendar days, as Momentum reads it; any
other index is read in UTC. A close that is not a finite positive number is kept, so that ``monthly_returns`` can report
the month whose last close is unusable.
"""

from collections.abc import Hashable
from datetime import UTC, date, datetime

import pandas as pd

from investment_analysis_engine.analysis.shared.monthly_returns import DailyClose
from investment_analysis_engine.core.constants import DataColumns
from investment_analysis_engine.data.market_data import HistoricalMarketData, last_finished_session_day


def _bar_day(stamp: Hashable, local_midnight: bool) -> date:
    """Return the calendar day of one bar."""
    timestamp = pd.Timestamp(stamp)  # type: ignore[arg-type]
    if timestamp.tzinfo is not None and not local_midnight:
        timestamp = timestamp.tz_convert("UTC")
    return timestamp.date()


def daily_closes(data: HistoricalMarketData) -> tuple[DailyClose, ...]:
    """Return every bar of ``data`` as a dated close, in the order of the frame.

    Args:
        data: The daily history; its frame has a ``Close`` column.

    Returns:
        One dated close for each bar. A missing close is NaN, which ``monthly_returns`` rejects as unusable.
    """
    frame = data.frame
    index = frame.index
    local_midnight = (
        isinstance(index, pd.DatetimeIndex) and index.tz is not None and bool((index == index.normalize()).all())
    )
    closes = frame.loc[:, DataColumns.CLOSE]
    return tuple(
        DailyClose(_bar_day(stamp, local_midnight), float(value)) for stamp, value in zip(index, closes, strict=True)
    )


def finished_through(data: HistoricalMarketData, executed_at: datetime) -> date:
    """Return the last day whose close in ``data`` is certainly the close of a finished session.

    A bar dated on or after the UTC day on which the data source gave the history can hold the latest trade of a session
    that had not ended (``last_finished_session_day``). When the history does not say when it was given, the run's own
    execution day stands for it.

    Args:
        data: The daily history, with its resolution when it has one.
        executed_at: The run's single reading of the current time.
    """
    retrieved_at = None if data.resolution is None else data.resolution.retrieved_at
    return last_finished_session_day(retrieved_at, executed_at.astimezone(UTC).date())


__all__ = ["daily_closes", "finished_through"]
