"""Current descriptive details of a company, as one data source writes them, and the cleaning of its metadata.

These details are not evidence: no analysis, run, strategy or filter reads them. They describe the company as it is
when they are looked up, and are stored per ticker and replaced whole by each lookup.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final
from urllib.parse import urlsplit

COMPANY_ABOUT_SCHEMA_VERSION: Final = 1
"""The version of the stored company-details record and its JSON payload; bumped when the payload's shape changes."""

_CHIEF_EXECUTIVE_PATTERN = re.compile(r"chief executive|\bCEO\b", re.IGNORECASE)
_NOT_CHIEF_EXECUTIVE_PATTERN = re.compile(r"\b(?:vice president|VP|deputy|assistant)\b", re.IGNORECASE)
_PAYLOAD_KEYS: Final = ("description", "website", "country", "employees", "chief_executive", "industry")


@dataclass(frozen=True)
class ChiefExecutive:
    """The company's chief executive: the name and, when the source gives one, the title, both as written."""

    name: str
    title: str | None


@dataclass(frozen=True)
class CompanyAbout:
    """The six current details of a company; each is ``None`` when the source gave none."""

    description: str | None
    website: str | None
    country: str | None
    employees: int | None
    chief_executive: ChiefExecutive | None
    industry: str | None

    @property
    def is_empty(self) -> bool:
        """Return whether the source gave none of the six details."""
        return (
            self.description is None
            and self.website is None
            and self.country is None
            and self.employees is None
            and self.chief_executive is None
            and self.industry is None
        )


@dataclass(frozen=True)
class CompanyAboutReading:
    """The details one lookup read and the time the source's metadata was retrieved."""

    about: CompanyAbout
    resolved_at: datetime


def clean_text(value: object) -> str | None:
    """Return ``value`` with whitespace normalised, or ``None`` when it is not text or is blank.

    Line breaks are kept, runs of spaces and tabs within a line collapse to one space, and the ends are trimmed.
    """
    if not isinstance(value, str):
        return None
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    text = "\n".join(" ".join(line.split()) for line in lines).strip()
    return text or None


def _clean_website(value: object) -> str | None:
    """Return the address when it is an ``http`` or ``https`` URL with a host, else ``None``."""
    text = clean_text(value)
    if text is None or "\n" in text or " " in text:
        return None
    try:
        parts = urlsplit(text)
        host = parts.hostname
    except ValueError:
        return None
    return text if parts.scheme in ("http", "https") and host else None


def _clean_employees(value: object) -> int | None:
    """Return the count when it is a positive whole number, else ``None``."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _clean_chief_executive(value: object) -> ChiefExecutive | None:
    """Return the first officer with a name whose title names a chief executive, else ``None``.

    The title must contain "chief executive" or the word "CEO" and must not also contain the word "vice president",
    "VP", "deputy" or "assistant"; the name and title are kept as written once cleaned.
    """
    if not isinstance(value, list):
        return None
    for officer in value:
        if not isinstance(officer, Mapping):
            continue
        name = clean_text(officer.get("name"))
        title = clean_text(officer.get("title"))
        if name is None or title is None:
            continue
        if _CHIEF_EXECUTIVE_PATTERN.search(title) and not _NOT_CHIEF_EXECUTIVE_PATTERN.search(title):
            return ChiefExecutive(name=name, title=title)
    return None


def clean_company_about(metadata: Mapping[object, object]) -> CompanyAbout:
    """Return the six details read from one Yahoo metadata mapping, each cleaned or ``None``.

    The keys read are ``longBusinessSummary``, ``website``, ``country``, ``fullTimeEmployees``, ``companyOfficers``
    and ``industry``; a key that is missing or holds an unusable value gives ``None``.
    """
    return CompanyAbout(
        description=clean_text(metadata.get("longBusinessSummary")),
        website=_clean_website(metadata.get("website")),
        country=clean_text(metadata.get("country")),
        employees=_clean_employees(metadata.get("fullTimeEmployees")),
        chief_executive=_clean_chief_executive(metadata.get("companyOfficers")),
        industry=clean_text(metadata.get("industry")),
    )


def company_about_payload(about: CompanyAbout) -> dict[str, Any]:
    """Return the stored JSON payload of ``about``: all six keys, always present."""
    chief = about.chief_executive
    return {
        "description": about.description,
        "website": about.website,
        "country": about.country,
        "employees": about.employees,
        "chief_executive": None if chief is None else {"name": chief.name, "title": chief.title},
        "industry": about.industry,
    }


def company_about_from_payload(payload: Mapping[str, Any]) -> CompanyAbout:
    """Return the details stored in ``payload``.

    Raises:
        ValueError: If a key of the payload is missing.
    """
    missing = [key for key in _PAYLOAD_KEYS if key not in payload]
    if missing:
        raise ValueError(f"Stored company details lack {', '.join(missing)}.")
    chief = payload["chief_executive"]
    return CompanyAbout(
        description=payload["description"],
        website=payload["website"],
        country=payload["country"],
        employees=payload["employees"],
        chief_executive=None if chief is None else ChiefExecutive(name=chief["name"], title=chief["title"]),
        industry=payload["industry"],
    )


__all__ = [
    "COMPANY_ABOUT_SCHEMA_VERSION",
    "ChiefExecutive",
    "CompanyAbout",
    "CompanyAboutReading",
    "clean_company_about",
    "clean_text",
    "company_about_from_payload",
    "company_about_payload",
]
