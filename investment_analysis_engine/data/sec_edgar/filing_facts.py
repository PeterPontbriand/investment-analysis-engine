"""Read an annual filing's whole-company figures from its XBRL instance, in the shape of SEC's Company Facts.

SEC's Company Facts lacks some annual reports for months, mostly those of companies that report under IFRS. The filing
itself carries the same figures. This module reads them and places them beside the Company Facts of the same company,
so that every later rule reads them exactly as it reads Company Facts. It takes only what Company Facts holds: the
``us-gaap`` and ``ifrs-full`` concepts, stated for the company as a whole (no segment or scenario).
"""

import re
import xml.etree.ElementTree as ET  # noqa: S405 - only the element type; documents are parsed in filing_instance
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final, Protocol

from investment_analysis_engine.data.sec_edgar.filing_instance import (
    local_name,
    namespace_of,
    parse_instance,
)

FILING_FACTS_VERSION: Final = 1
"""The version of the extracted shape and of the reading rules; a stored reading under another version is read again."""

FilingFacts = dict[str, dict[str, dict[str, list[dict[str, object]]]]]
"""Observations by taxonomy, concept and unit, each one shaped as a Company Facts observation."""

_TAXONOMIES: Final = {"us-gaap": "/us-gaap/", "ifrs-full": "/ifrs-full"}
_DEI_MARKER: Final = "xbrl.sec.gov/dei"
_NUMBER: Final = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_DECIMALS: Final = re.compile(r"-?[0-9]{1,2}")
_DATE: Final = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

_Period = tuple[str | None, str]
"""A context's start date (``None`` for an instant) and its end date or instant, as ISO dates."""


@dataclass(frozen=True)
class FilingReference:
    """The filing whose instance is read, as the company's submissions data names it."""

    cik: str
    accession: str
    form: str
    filed: date
    report_date: date


class FilingFactsStore(Protocol):
    """Keeps what was read from a filing, which never changes, so that it is downloaded once."""

    def get(self, accession: str) -> FilingFacts | None:
        """Return the stored reading of a filing under the current version, or ``None``."""
        ...

    def put(self, accession: str, cik: str, facts: FilingFacts) -> None:
        """Keep the reading of a filing."""
        ...


class InMemoryFilingFactsStore:
    """Keep readings for the life of the process, for a caller without a database."""

    def __init__(self) -> None:
        """Start empty."""
        self._readings: dict[str, FilingFacts] = {}

    def get(self, accession: str) -> FilingFacts | None:
        """Return the reading of a filing, or ``None``."""
        return self._readings.get(accession)

    def put(self, accession: str, cik: str, facts: FilingFacts) -> None:
        """Keep the reading of a filing."""
        del cik  # the in-memory store needs the accession only
        self._readings[accession] = facts


def _periods(root: ET.Element) -> dict[str, _Period]:
    """Return the period of each context that is about the company as a whole."""
    periods: dict[str, _Period] = {}
    for context in root.iter():
        if local_name(context.tag) != "context":
            continue
        dates: dict[str, str] = {}
        whole = True
        for node in context.iter():
            name = local_name(node.tag)
            if name in {"segment", "scenario"}:
                whole = False
            elif name in {"startDate", "endDate", "instant"}:
                text = (node.text or "").strip()
                if _DATE.fullmatch(text):
                    dates[name] = text
        if not whole:
            continue
        if "instant" in dates:
            periods[context.get("id", "")] = (None, dates["instant"])
        elif "startDate" in dates and "endDate" in dates:
            periods[context.get("id", "")] = (dates["startDate"], dates["endDate"])
    return periods


def _units(root: ET.Element) -> dict[str, str]:
    """Return each unit as Company Facts names it, such as ``CAD``, ``shares`` or ``CAD/shares``."""
    units: dict[str, str] = {}
    for unit in root.iter():
        if local_name(unit.tag) == "unit":
            measures = [
                local_name((node.text or "").strip()) for node in unit.iter() if local_name(node.tag) == "measure"
            ]
            if measures:
                units[unit.get("id", "")] = "/".join(measures)
    return units


def _taxonomy(tag: str) -> str | None:
    namespace = namespace_of(tag)
    return next((name for name, marker in _TAXONOMIES.items() if marker in namespace), None)


def _cover_value(root: ET.Element, name: str) -> str:
    """Return the text of one cover-page element, or an empty string."""
    for element in root.iter():
        if local_name(element.tag) == name and _DEI_MARKER in namespace_of(element.tag):
            return (element.text or "").strip()
    return ""


def _agreed(stated: list[tuple[Decimal, Decimal]]) -> Decimal | None:
    """Return the most precise of the values stated for one fact, or ``None`` when two of them disagree.

    Each entry is a value and the size of the last digit the filing says is exact. A report states one figure in
    several places with different rounding, which is agreement; anything further apart is not.
    """
    best_value, best_rounding = min(stated, key=lambda item: item[1])
    for value, rounding in stated:
        if abs(value - best_value) > max(rounding, best_rounding) / 2:
            return None
    return best_value


def read_filing_facts(instance: bytes, filing: FilingReference) -> FilingFacts | None:
    """Return a filing's whole-company figures, or ``None`` when its instance does not give the financial statements.

    The instance is refused when it cannot be parsed, names another company or another period end than the
    submissions data, or states no total assets at the period end (an amendment without statements, for example).
    A fact stated twice with disagreeing values is left out.

    Args:
        instance: The bytes of the filing's XBRL instance document.
        filing: The filing as the submissions data names it.
    """
    root = parse_instance(instance)
    if root is None:
        return None
    period_end = _cover_value(root, "DocumentPeriodEndDate")
    central_key = _cover_value(root, "EntityCentralIndexKey")
    if period_end != filing.report_date.isoformat() or (central_key and central_key.zfill(10) != filing.cik.zfill(10)):
        return None
    focus = _cover_value(root, "DocumentFiscalYearFocus")
    fiscal_year = int(focus) if focus.isdigit() else filing.report_date.year

    periods = _periods(root)
    units = _units(root)
    stated: dict[tuple[str, str, str, _Period], list[tuple[Decimal, Decimal]]] = {}
    for element in root:
        taxonomy = _taxonomy(element.tag)
        period = periods.get(element.get("contextRef", ""))
        unit = units.get(element.get("unitRef", ""))
        text = (element.text or "").strip()
        if taxonomy is None or period is None or unit is None or not _NUMBER.fullmatch(text):
            continue
        decimals = (element.get("decimals") or "").strip()
        rounding = Decimal(1).scaleb(-int(decimals)) if _DECIMALS.fullmatch(decimals) else Decimal(0)
        stated.setdefault((taxonomy, local_name(element.tag), unit, period), []).append((Decimal(text), rounding))

    facts: FilingFacts = {}
    has_statements = False
    for (taxonomy, concept, unit, (start, end)), values in stated.items():
        value = _agreed(values)
        if value is None:
            continue
        observation: dict[str, object] = {
            "end": end,
            "val": int(value) if value == value.to_integral_value() else float(value),
            "accn": filing.accession,
            "fy": fiscal_year,
            "fp": "FY",
            "form": filing.form,
            "filed": filing.filed.isoformat(),
        }
        if start is not None:
            observation["start"] = start
        facts.setdefault(taxonomy, {}).setdefault(concept, {}).setdefault(unit, []).append(observation)
        has_statements = has_statements or (concept == "Assets" and start is None and end == period_end)
    return facts if has_statements else None


def add_filing_facts(company_facts: object, filing_facts: FilingFacts, *, cik: str) -> object:
    """Return a copy of a company's Company Facts that also holds a filing's figures; the input is not changed.

    Args:
        company_facts: The Company Facts document as SEC served it.
        filing_facts: The reading of one filing that the document lacks.
        cik: The company's CIK, used when the document does not state one.
    """
    document = dict(company_facts) if isinstance(company_facts, Mapping) else {}
    document.setdefault("cik", int(cik))
    held = document.get("facts")
    facts = dict(held) if isinstance(held, Mapping) else {}
    for taxonomy, concepts in filing_facts.items():
        group = dict(facts[taxonomy]) if isinstance(facts.get(taxonomy), Mapping) else {}
        for concept, units in concepts.items():
            entry = dict(group[concept]) if isinstance(group.get(concept), Mapping) else {}
            by_unit = dict(entry["units"]) if isinstance(entry.get("units"), Mapping) else {}
            for unit, observations in units.items():
                by_unit[unit] = [*by_unit.get(unit, ()), *observations]
            entry["units"] = by_unit
            group[concept] = entry
        facts[taxonomy] = group
    document["facts"] = facts
    return document
