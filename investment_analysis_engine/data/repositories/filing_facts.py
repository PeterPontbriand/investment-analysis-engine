"""Durable storage of the figures read from an annual report that SEC's Company Facts lacks.

One row per filing. A filing never changes, so a row stays until the reading itself changes version; a row stored under
another version counts as absent and is replaced.
"""

import json

from sqlalchemy import delete, insert, select

from investment_analysis_engine.data.repositories.schema import filing_facts
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.sec_edgar.filing_facts import FILING_FACTS_VERSION, FilingFacts


class SQLiteFilingFactsRepository:
    """Persist filing readings; every public method is one short transaction."""

    def __init__(self, database: SQLiteDatabase) -> None:
        """Retain a caller-owned, already-migrated database."""
        self._database = database

    def get(self, accession: str) -> FilingFacts | None:
        """Return the stored reading of a filing under the current version, or ``None``."""
        with self._database.read() as connection:
            text = connection.execute(
                select(filing_facts.c.facts_json).where(
                    filing_facts.c.accession == accession, filing_facts.c.reading_version == FILING_FACTS_VERSION
                )
            ).scalar_one_or_none()
        if text is None:
            return None
        facts: FilingFacts = json.loads(text)
        return facts

    def put(self, accession: str, cik: str, facts: FilingFacts) -> None:
        """Keep the reading of a filing, replacing any row it has."""
        row = {
            "accession": accession,
            "cik": cik,
            "reading_version": FILING_FACTS_VERSION,
            "facts_json": json.dumps(facts, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True),
        }
        with self._database.transaction() as connection:
            connection.execute(delete(filing_facts).where(filing_facts.c.accession == accession))
            connection.execute(insert(filing_facts).values(**row))


__all__ = ["SQLiteFilingFactsRepository"]
