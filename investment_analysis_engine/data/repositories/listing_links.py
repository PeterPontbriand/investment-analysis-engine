"""Durable storage of the link from each Canadian ticker to the US listing of its share class.

One current row per ticker, kept as long as it is fresh. A refresh that finds the same answer only moves the time the
row was resolved; one that finds a different answer supersedes the row, which is kept, and inserts the new one. A row
stored under another schema version counts as absent.
"""

from datetime import UTC, datetime

from sqlalchemy import insert, select, update
from sqlalchemy.engine import Connection

from investment_analysis_engine.data.listing_link import (
    LISTING_LINK_SCHEMA_VERSION,
    ListingLinkOutcome,
    ListingLinkRecord,
)
from investment_analysis_engine.data.repositories.schema import listing_links
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.security_identity import _normalized_required


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant without guessing a missing timezone."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _current(connection: Connection, ticker: str) -> ListingLinkRecord | None:
    """Return the current row of ``ticker`` under the current schema version, or ``None``."""
    row = (
        connection.execute(
            select(listing_links).where(
                listing_links.c.ticker == ticker,
                listing_links.c.superseded_at.is_(None),
                listing_links.c.schema_version == LISTING_LINK_SCHEMA_VERSION,
            )
        )
        .mappings()
        .one_or_none()
    )
    if row is None:
        return None
    return ListingLinkRecord(
        ticker=row["ticker"],
        outcome=ListingLinkOutcome(row["outcome"]),
        resolved_at=datetime.fromisoformat(row["resolved_at"]),
        cik=row["cik"],
        share_class_figi=row["share_class_figi"],
        us_ticker=row["us_ticker"],
    )


def _same_answer(a: ListingLinkRecord, b: ListingLinkRecord) -> bool:
    """Return whether two records say the same thing, whatever the time each was resolved."""
    return (a.outcome, a.cik, a.share_class_figi, a.us_ticker) == (b.outcome, b.cik, b.share_class_figi, b.us_ticker)


class SQLiteListingLinkRepository:
    """Persist listing links; every public method is one short transaction."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned, already-migrated database."""
        self._database = database

    def current(self, ticker: str) -> ListingLinkRecord | None:
        """Return the current record of ``ticker``, or ``None`` when none is stored under the current version."""
        normalized = _normalized_required(ticker, "ticker", uppercase=True)
        with self._database.read() as connection:
            return _current(connection, normalized)

    def put(self, record: ListingLinkRecord) -> None:
        """Keep ``record`` as the current row of its ticker.

        The same answer only moves the time the row was resolved; a different one supersedes the row, which is kept.
        A row stored under another schema version is superseded the same way. The transaction takes the write lock
        before it reads, so two writers settle one after the other and never leave two current rows.

        Raises:
            ValueError: If the ticker is blank.
        """
        normalized = _normalized_required(record.ticker, "ticker", uppercase=True)
        with self._database.transaction() as connection:
            connection.execute(
                update(listing_links).where(listing_links.c.ticker == normalized).values(ticker=normalized)
            )
            self._settle(connection, normalized, record)

    @staticmethod
    def _settle(connection: Connection, ticker: str, record: ListingLinkRecord) -> None:
        """Move, or supersede and insert, in the caller's transaction."""
        stamp = _utc(record.resolved_at)
        current = _current(connection, ticker)
        if current is not None and _same_answer(current, record):
            connection.execute(
                update(listing_links)
                .where(listing_links.c.ticker == ticker, listing_links.c.superseded_at.is_(None))
                .values(resolved_at=stamp)
            )
            return
        connection.execute(
            update(listing_links)
            .where(listing_links.c.ticker == ticker, listing_links.c.superseded_at.is_(None))
            .values(superseded_at=stamp)
        )
        connection.execute(
            insert(listing_links).values(
                ticker=ticker,
                outcome=record.outcome.value,
                cik=record.cik,
                share_class_figi=record.share_class_figi,
                us_ticker=record.us_ticker,
                resolved_at=stamp,
                superseded_at=None,
                schema_version=LISTING_LINK_SCHEMA_VERSION,
            )
        )


__all__ = ["SQLiteListingLinkRepository"]
