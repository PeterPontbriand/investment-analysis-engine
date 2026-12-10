"""Durable storage of the current company details of a ticker: one row per ticker, replaced whole by each lookup.

The details are not evidence and no analysis reads them. A row stored under another schema version counts as absent,
as a stored instrument profile does, and is overwritten by the next lookup.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from investment_analysis_engine.data.company_about import (
    COMPANY_ABOUT_SCHEMA_VERSION,
    CompanyAbout,
    company_about_from_payload,
    company_about_payload,
)
from investment_analysis_engine.data.repositories.personal_use_mark import mark_personal_use_data
from investment_analysis_engine.data.repositories.schema import company_about
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.security_identity import _normalized_required


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant without guessing a missing timezone."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


@dataclass(frozen=True)
class CompanyAboutRecord:
    """One stored row: the details of a ticker, when they were checked and which provider gave them."""

    ticker: str
    refreshed_at: datetime
    provider_id: str
    about: CompanyAbout


class SQLiteCompanyAboutRepository:
    """Persist the company details of tickers; every public method is one short transaction."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned, already-migrated database."""
        self._database = database

    def get(self, ticker: str) -> CompanyAboutRecord | None:
        """Return the stored details of ``ticker``, or ``None`` when none are stored under the current version."""
        normalized = _normalized_required(ticker, "ticker", uppercase=True)
        with self._database.read() as connection:
            row = (
                connection.execute(
                    select(company_about).where(
                        company_about.c.ticker == normalized,
                        company_about.c.schema_version == COMPANY_ABOUT_SCHEMA_VERSION,
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        return CompanyAboutRecord(
            ticker=row["ticker"],
            refreshed_at=datetime.fromisoformat(row["refreshed_at"]),
            provider_id=row["provider_id"],
            about=company_about_from_payload(json.loads(row["details_json"])),
        )

    def put(self, ticker: str, *, provider_id: str, about: CompanyAbout, refreshed_at: datetime) -> CompanyAboutRecord:
        """Store ``about`` for ``ticker``, replacing any row of the ticker whole, whatever its schema version.

        Raises:
            ValueError: If ``ticker`` or ``provider_id`` is blank, or ``refreshed_at`` is not timezone-aware.
        """
        normalized = _normalized_required(ticker, "ticker", uppercase=True)
        provider = _normalized_required(provider_id, "provider_id")
        payload = json.dumps(
            company_about_payload(about), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        values = {
            "refreshed_at": _utc(refreshed_at),
            "provider_id": provider,
            "schema_version": COMPANY_ABOUT_SCHEMA_VERSION,
            "details_json": payload,
        }
        statement = sqlite_insert(company_about).values(ticker=normalized, **values)
        with self._database.transaction() as connection:
            connection.execute(statement.on_conflict_do_update(index_elements=["ticker"], set_=values))
            mark_personal_use_data(connection, (provider,))
        return CompanyAboutRecord(normalized, datetime.fromisoformat(_utc(refreshed_at)), provider, about)


__all__ = ["CompanyAboutRecord", "SQLiteCompanyAboutRepository"]
