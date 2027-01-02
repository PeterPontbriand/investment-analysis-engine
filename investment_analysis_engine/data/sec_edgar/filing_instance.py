"""Read the XBRL instance that an annual filing carries: its transport and its numeric facts.

Company Facts leaves out every amount that a filing states for a part of the company, such as one share class. The
instance holds those amounts with the dimensions that say which part each belongs to. This module only reads them; what
they mean is decided by the module that asks.
"""

import json
import re
import xml.etree.ElementTree as ET  # noqa: S405 - documents with a DOCTYPE or ENTITY are refused before parsing
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy, read_bounded

_DOCTYPE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_DECIMALS = re.compile(r"-?[0-9]{1,2}")
_INSTANCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*_htm\.xml")
_INDEX_URL = re.compile(r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]{18}/index\.json")
_INSTANCE_URL = re.compile(
    r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]{18}/[A-Za-z0-9][A-Za-z0-9_.-]*_htm\.xml"
)


@dataclass(frozen=True)
class InstanceFact:
    """One numeric fact of an instance at one date.

    Attributes:
        concept: The concept's local name.
        dimensions: Each axis and member by local name, sorted; empty for the company as a whole.
        unit: The unit's measure, such as ``iso4217:USD``.
        value: The stated value.
        rounding: The size of the last digit the filing says is exact; zero when the value is exact or this is unstated.
    """

    concept: str
    dimensions: tuple[tuple[str, str], ...]
    unit: str
    value: Decimal
    rounding: Decimal = Decimal(0)


def local_name(name: str) -> str:
    """Return a tag or qualified name without its namespace."""
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def namespace_of(tag: str) -> str:
    """Return the namespace of an element's tag, empty when it has none."""
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else ""


def parse_instance(instance: bytes) -> ET.Element | None:
    """Return the root of an instance, or ``None`` when it is not XML or declares a DOCTYPE or an entity."""
    if _DOCTYPE.search(instance) is not None:
        return None
    try:
        return ET.fromstring(instance)  # noqa: S314 - no DOCTYPE or ENTITY, size capped by the reader
    except ET.ParseError:
        return None


def _contexts(root: ET.Element) -> dict[str, tuple[str | None, tuple[tuple[str, str], ...]] | None]:
    """Return each context's instant and dimensions; a context with a typed member or a duration has no instant."""
    result: dict[str, tuple[str | None, tuple[tuple[str, str], ...]] | None] = {}
    for context in root.iter():
        if local_name(context.tag) != "context":
            continue
        instant: str | None = None
        dimensions: list[tuple[str, str]] = []
        typed = False
        for node in context.iter():
            name = local_name(node.tag)
            if name == "instant" and node.text:
                instant = node.text.strip()
            elif name == "explicitMember":
                dimensions.append((local_name(node.get("dimension", "")), local_name((node.text or "").strip())))
            elif name == "typedMember":
                typed = True
        result[context.get("id", "")] = None if typed else (instant, tuple(sorted(dimensions)))
    return result


def unit_measures(root: ET.Element) -> dict[str, str]:
    """Return each unit's measure; a unit of several measures, such as dollars per share, joins them with a slash."""
    result: dict[str, str] = {}
    for unit in root.iter():
        if local_name(unit.tag) == "unit":
            measures = [(node.text or "").strip() for node in unit.iter() if local_name(node.tag) == "measure"]
            if measures:
                result[unit.get("id", "")] = "/".join(measures)
    return result


def _rounding(decimals: str | None) -> Decimal:
    text = (decimals or "").strip()
    return Decimal(1).scaleb(-int(text)) if _DECIMALS.fullmatch(text) else Decimal(0)


def facts_at(root: ET.Element, *, instant: str, namespace_marker: str) -> list[InstanceFact]:
    """Return every numeric fact stated at one date, repeated ones included.

    Args:
        root: The parsed instance.
        instant: The ISO date.
        namespace_marker: Text that the namespace of a wanted concept holds.
    """
    contexts = _contexts(root)
    units = unit_measures(root)
    found: list[InstanceFact] = []
    for element in root.iter():
        context_id = element.get("contextRef")
        text = (element.text or "").strip()
        if context_id is None or namespace_marker not in namespace_of(element.tag) or not _NUMBER.fullmatch(text):
            continue
        context = contexts.get(context_id)
        unit = units.get(element.get("unitRef", ""))
        if context is None or unit is None or context[0] != instant:
            continue
        found.append(
            InstanceFact(local_name(element.tag), context[1], unit, Decimal(text), _rounding(element.get("decimals")))
        )
    return found


def fact_instants(root: ET.Element, *, concept: str, namespace_marker: str) -> frozenset[str]:
    """Return every date at which the instance states ``concept``, for the whole company or a part of it."""
    contexts = _contexts(root)
    found: set[str] = set()
    for element in root.iter():
        if local_name(element.tag) != concept or namespace_marker not in namespace_of(element.tag):
            continue
        context = contexts.get(element.get("contextRef", ""))
        if context is not None and context[0] is not None:
            found.add(context[0])
    return frozenset(found)


class InstanceFetcher(Protocol):
    """Inject an SEC archive transport without a live dependency in tests."""

    def __call__(
        self,
        url: str,
        *,
        headers: Mapping[str, str],
        policy: FilingReaderPolicy,
        not_found: ProviderFailureKind,
        provider_id: str,
    ) -> str:
        """Return the bounded UTF-8 text of one filing index or instance."""
        ...


def fetch_instance_text(
    url: str,
    *,
    headers: Mapping[str, str],
    policy: FilingReaderPolicy,
    not_found: ProviderFailureKind,
    provider_id: str,
) -> str:
    """Read one filing index or XBRL instance: no redirect, no retry, bounded size, UTF-8 only.

    Raises:
        ValueError: The URL is not an index or instance of a filing folder; a defect of the caller.
        FinancialProviderError: A transport fault, a 404, a document over the size limit or one that is not UTF-8.
    """
    index = _INDEX_URL.fullmatch(url) is not None
    return read_bounded(
        url,
        pattern=_INDEX_URL if index else _INSTANCE_URL,
        noun="filing index" if index else "filing instance",
        accept="application/json" if index else "application/xml",
        headers=headers,
        timeout_seconds=policy.timeout_seconds if index else policy.instance_timeout_seconds,
        max_bytes=policy.max_index_bytes if index else policy.max_instance_bytes,
        not_found=not_found,
        provider_id=provider_id,
    )


def instance_file_name(index_text: str) -> str | None:
    """Return the one inline-extracted instance named by a filing's ``index.json``, or ``None`` if none or several."""
    try:
        items = json.loads(index_text)["directory"]["item"]
        names = [
            item["name"] for item in items if isinstance(item["name"], str) and _INSTANCE_NAME.fullmatch(item["name"])
        ]
    except (ValueError, KeyError, TypeError):
        return None
    return names[0] if len(names) == 1 else None


def filing_folder_url(cik: str, accession: str) -> str:
    """Construct the archive folder URL of a filing solely from validated identifiers."""
    if not re.fullmatch(r"[0-9]{1,10}", cik) or int(cik) == 0:
        raise ValueError("Invalid filing CIK.")
    if not re.fullmatch(r"[0-9]{10}-[0-9]{2}-[0-9]{6}", accession):
        raise ValueError("Invalid filing accession.")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
