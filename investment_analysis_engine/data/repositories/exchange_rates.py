"""Durable storage of the daily exchange rates a currency conversion has read.

One row for each series and rate date. A published rate never changes, so a row that exists is kept as it is and a
later read of the same date adds nothing. A row stored under another schema version counts as absent.

A second table keeps the spans of days whose rates have been read, so a day with no rate can be told from a day never
read. Each series holds joined spans only.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime

from sqlalchemy import Connection, delete, select
from sqlalchemy.dialects.sqlite import insert

from investment_analysis_engine.data.exchange_rate import (
    EXCHANGE_RATE_SCHEMA_VERSION,
    EXCHANGE_RATE_SPAN_SCHEMA_VERSION,
    ExchangeRate,
    RateSpan,
    merge_spans,
)
from investment_analysis_engine.data.repositories.schema import exchange_rate_spans, exchange_rates
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant without guessing a missing timezone."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


class SQLiteExchangeRateRepository:
    """Persist exchange rates; every public method is one short transaction."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned, already-migrated database."""
        self._database = database

    def latest_before(self, series: str, day: date) -> ExchangeRate | None:
        """Return the newest stored rate of ``series`` dated strictly before ``day``, or ``None``."""
        with self._database.read() as connection:
            row = (
                connection.execute(
                    select(exchange_rates)
                    .where(
                        exchange_rates.c.series == series,
                        exchange_rates.c.rate_date < day.isoformat(),
                        exchange_rates.c.schema_version == EXCHANGE_RATE_SCHEMA_VERSION,
                    )
                    .order_by(exchange_rates.c.rate_date.desc())
                    .limit(1)
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        return ExchangeRate(
            series=row["series"],
            rate_date=date.fromisoformat(row["rate_date"]),
            value=row["value"],
            fetched_at=datetime.fromisoformat(row["fetched_at"]),
        )

    def put_many(self, rates: Sequence[ExchangeRate]) -> None:
        """Store each rate unless a row exists for its series and date."""
        if not rates:
            return
        with self._database.transaction() as connection:
            for rate in rates:
                connection.execute(
                    insert(exchange_rates)
                    .values(
                        series=rate.series,
                        rate_date=rate.rate_date.isoformat(),
                        value=rate.value,
                        fetched_at=_utc(rate.fetched_at),
                        schema_version=EXCHANGE_RATE_SCHEMA_VERSION,
                    )
                    .on_conflict_do_nothing(index_elements=["series", "rate_date"])
                )

    def between(self, series: str, start: date, end: date) -> Sequence[ExchangeRate]:
        """Return the stored rates of ``series`` dated from ``start`` to ``end`` inclusive, oldest first."""
        with self._database.read() as connection:
            rows = (
                connection.execute(
                    select(exchange_rates)
                    .where(
                        exchange_rates.c.series == series,
                        exchange_rates.c.rate_date >= start.isoformat(),
                        exchange_rates.c.rate_date <= end.isoformat(),
                        exchange_rates.c.schema_version == EXCHANGE_RATE_SCHEMA_VERSION,
                    )
                    .order_by(exchange_rates.c.rate_date)
                )
                .mappings()
                .all()
            )
        return [
            ExchangeRate(
                series=row["series"],
                rate_date=date.fromisoformat(row["rate_date"]),
                value=row["value"],
                fetched_at=datetime.fromisoformat(row["fetched_at"]),
            )
            for row in rows
        ]

    def spans(self, series: str) -> Sequence[RateSpan]:
        """Return the stored spans of ``series``, oldest first."""
        with self._database.read() as connection:
            return self._spans(connection, series)

    def record_span(self, span: RateSpan) -> None:
        """Store ``span``, joined with every stored span of its series that it overlaps or touches."""
        with self._database.transaction() as connection:
            held = self._spans(connection, span.series)
            joined = merge_spans([*held, span])
            if joined == held:
                return
            connection.execute(delete(exchange_rate_spans).where(exchange_rate_spans.c.series == span.series))
            connection.execute(
                insert(exchange_rate_spans),
                [
                    {
                        "series": item.series,
                        "first_date": item.first.isoformat(),
                        "last_date": item.last.isoformat(),
                        "fetched_at": _utc(item.fetched_at),
                        "schema_version": EXCHANGE_RATE_SPAN_SCHEMA_VERSION,
                    }
                    for item in joined
                ],
            )

    @staticmethod
    def _spans(connection: Connection, series: str) -> list[RateSpan]:
        """Read the spans of ``series`` that this version of the application understands."""
        rows = (
            connection.execute(
                select(exchange_rate_spans)
                .where(
                    exchange_rate_spans.c.series == series,
                    exchange_rate_spans.c.schema_version == EXCHANGE_RATE_SPAN_SCHEMA_VERSION,
                )
                .order_by(exchange_rate_spans.c.first_date)
            )
            .mappings()
            .all()
        )
        return [
            RateSpan(
                series=row["series"],
                first=date.fromisoformat(row["first_date"]),
                last=date.fromisoformat(row["last_date"]),
                fetched_at=datetime.fromisoformat(row["fetched_at"]),
            )
            for row in rows
        ]
