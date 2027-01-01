"""Read ordinary-share equity of an IFRS filer from the XBRL instance of its annual filing.

Company Facts drops the dimensions that say which share class an amount belongs to, so the instance the filing itself
carries is read instead. The reading is exact: the amounts of every class and component must reconcile to total equity
with no tolerance, and anything that does not reconcile is refused with a named reason, never guessed.

The rules are written in the "Book value per common share" section of ``docs/user/FINANCE_MATH.md``.
"""

import json
import re
import xml.etree.ElementTree as ET  # noqa: S405 - documents with a DOCTYPE or ENTITY are refused before parsing
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Protocol

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy, read_bounded
from investment_analysis_engine.data.sec_edgar.intangible_assets import IFRS_INTANGIBLES

_IFRS_NAMESPACE_MARKER = "/ifrs-full"
_DEI_NAMESPACE_MARKER = "xbrl.sec.gov/dei"
_CLASSES_AXIS = "ClassesOfShareCapitalAxis"
_COMPONENTS_AXIS = "ComponentsOfEquityAxis"
_ORDINARY_CLASS = "OrdinarySharesMember"
_SHARE_UNITS = frozenset({"shares", "xbrli:shares"})
_ISSUED = "IssuedCapitalMember"
_TREASURY = "TreasurySharesMember"
_OUTSTANDING = "OutstandingCapitalMember"
_OWNERS = "EquityAttributableToOwnersOfParentMember"
_NONCONTROLLING = "NoncontrollingInterestsMember"
_CAPITAL_COMPONENTS = frozenset({_ISSUED, _TREASURY, _OUTSTANDING})
_DOCTYPE = re.compile(rb"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)
_ISO_CURRENCY = re.compile(r"iso4217:([A-Z]{3})")
_NUMBER = re.compile(r"-?[0-9]+(\.[0-9]+)?")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_INSTANCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*_htm\.xml")
_INDEX_URL = re.compile(r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]{18}/index\.json")
_INSTANCE_URL = re.compile(
    r"https://www\.sec\.gov/Archives/edgar/data/[0-9]+/[0-9]{18}/[A-Za-z0-9][A-Za-z0-9_.-]*_htm\.xml"
)


class IfrsEquityRefusal(StrEnum):
    """Why an instance does not give ordinary-share equity; each is a closed reason, never a guess."""

    UNREADABLE = "the filing's data could not be read"
    NO_PERIOD = "the filing states no period end"
    NO_TOTAL_EQUITY = "total equity is not stated in one currency"
    CONFLICTING = "the filing states two different values for one fact"
    CAPITAL_NOT_BY_CLASS = "share capital is stated without its class"
    OWNERS_MISMATCH = "owners' equity does not equal total equity less non-controlling interests"
    ORDINARY_NOT_STATED = "ordinary share capital is not stated"
    CAPITAL_EXCEEDS_TOTAL = "ordinary share capital exceeds all share capital"
    NOT_CORROBORATED = "the non-ordinary share capital is not corroborated by one stated class"
    NO_ORDINARY_COUNT = "the ordinary share count is not stated"


@dataclass(frozen=True)
class IfrsEquityEvidence:
    """Ordinary-share equity of one IFRS filer at its balance-sheet date, with the lines it rests on.

    Attributes:
        period_end: The balance-sheet date as an ISO date.
        currency: The ISO 4217 code of every amount.
        owners_equity: Total equity less non-controlling interests.
        non_ordinary_capital: Share capital of every class except ordinary, net of treasury shares.
        ordinary_shares: Ordinary shares outstanding at the balance-sheet date.
        lines: The named lines the reading used, in order, for provenance.
        intangibles: The amounts stated for goodwill and other intangible assets, by concept; empty when none is.
    """

    period_end: str
    currency: str
    owners_equity: Decimal
    non_ordinary_capital: Decimal
    ordinary_shares: Decimal
    lines: tuple[tuple[str, Decimal], ...]
    intangibles: tuple[tuple[str, Decimal], ...]


class _Refused(Exception):  # noqa: N818 - control flow inside this module only
    """Carry a refusal out of the reading."""

    def __init__(self, reason: IfrsEquityRefusal) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(frozen=True)
class _Fact:
    concept: str
    dimensions: tuple[tuple[str, str], ...]
    unit: str
    value: Decimal


def _local(name: str) -> str:
    return name.rsplit("}", 1)[-1].rsplit(":", 1)[-1]


def _namespace(tag: str) -> str:
    return tag[1:].split("}", 1)[0] if tag.startswith("{") else ""


def _contexts(root: ET.Element) -> dict[str, tuple[str | None, tuple[tuple[str, str], ...]] | None]:
    """Return each context's instant and dimensions; a context with a typed member or a duration has no instant."""
    result: dict[str, tuple[str | None, tuple[tuple[str, str], ...]] | None] = {}
    for context in root.iter():
        if _local(context.tag) != "context":
            continue
        instant: str | None = None
        dimensions: list[tuple[str, str]] = []
        typed = False
        for node in context.iter():
            name = _local(node.tag)
            if name == "instant" and node.text:
                instant = node.text.strip()
            elif name == "explicitMember":
                dimensions.append((_local(node.get("dimension", "")), _local((node.text or "").strip())))
            elif name == "typedMember":
                typed = True
        result[context.get("id", "")] = None if typed else (instant, tuple(sorted(dimensions)))
    return result


def _units(root: ET.Element) -> dict[str, str]:
    result: dict[str, str] = {}
    for unit in root.iter():
        if _local(unit.tag) == "unit":
            measures = [(node.text or "").strip() for node in unit.iter() if _local(node.tag) == "measure"]
            if len(measures) == 1:
                result[unit.get("id", "")] = measures[0]
    return result


def _period_end(root: ET.Element) -> str:
    for element in root.iter():
        if _local(element.tag) == "DocumentPeriodEndDate" and _DEI_NAMESPACE_MARKER in _namespace(element.tag):
            text = (element.text or "").strip()
            if _DATE.fullmatch(text):
                return text
    raise _Refused(IfrsEquityRefusal.NO_PERIOD)


def _facts_at(root: ET.Element, period_end: str) -> list[_Fact]:
    """Return the numeric ifrs-full facts at the instant, refusing two values for one concept, dimensions and unit."""
    contexts = _contexts(root)
    units = _units(root)
    found: dict[tuple[str, tuple[tuple[str, str], ...], str], Decimal] = {}
    for element in root.iter():
        context_id = element.get("contextRef")
        text = (element.text or "").strip()
        if context_id is None or _IFRS_NAMESPACE_MARKER not in _namespace(element.tag) or not _NUMBER.fullmatch(text):
            continue
        context = contexts.get(context_id)
        unit = units.get(element.get("unitRef", ""))
        if context is None or unit is None or context[0] != period_end:
            continue
        try:
            value = Decimal(text)
        except InvalidOperation:
            continue
        key = (_local(element.tag), context[1], unit)
        if key in found and found[key] != value:
            raise _Refused(IfrsEquityRefusal.CONFLICTING)
        found[key] = value
    return [_Fact(concept, dimensions, unit, value) for (concept, dimensions, unit), value in found.items()]


def _currency_amount(
    facts: list[_Fact], concept: str, dimensions: tuple[tuple[str, str], ...]
) -> tuple[str, Decimal] | None:
    amounts = {
        (match.group(1), fact.value)
        for fact in facts
        if fact.concept == concept
        and fact.dimensions == dimensions
        and (match := _ISO_CURRENCY.fullmatch(fact.unit)) is not None
    }
    if len(amounts) > 1:
        raise _Refused(IfrsEquityRefusal.CONFLICTING)
    return next(iter(amounts), None)


def _share_count(facts: list[_Fact], concept: str, dimensions: tuple[tuple[str, str], ...]) -> Decimal | None:
    counts = {
        fact.value
        for fact in facts
        if fact.concept == concept and fact.dimensions == dimensions and fact.unit in _SHARE_UNITS
    }
    if len(counts) > 1:
        raise _Refused(IfrsEquityRefusal.CONFLICTING)
    return next(iter(counts), None)


def _net_class_capitals(facts: list[_Fact], currency: str) -> dict[str, Decimal]:
    """Return each class member's capital net of treasury shares, from facts with only the class and component axes."""
    by_class: dict[str, dict[str, Decimal]] = {}
    for fact in facts:
        if fact.concept != "Equity" or fact.unit != f"iso4217:{currency}" or len(fact.dimensions) != 2:
            continue
        axes = dict(fact.dimensions)
        component = axes.get(_COMPONENTS_AXIS)
        member = axes.get(_CLASSES_AXIS)
        if member is not None and component in _CAPITAL_COMPONENTS:
            by_class.setdefault(member, {})[component] = fact.value
    result: dict[str, Decimal] = {}
    for member, parts in by_class.items():
        treasury = parts.get(_TREASURY, Decimal(0))
        if _OUTSTANDING in parts:
            result[member] = parts[_OUTSTANDING]
        elif _ISSUED in parts:
            if treasury > 0:
                raise _Refused(IfrsEquityRefusal.CONFLICTING)
            result[member] = parts[_ISSUED] + treasury
    return result


def _stated_intangibles(facts: list[_Fact], currency: str) -> tuple[tuple[str, Decimal], ...]:
    """Return the undimensioned amounts stated for goodwill and other intangible assets, by concept."""
    found: list[tuple[str, Decimal]] = []
    for concept in IFRS_INTANGIBLES.names:
        amount = _currency_amount(facts, concept, ())
        if amount is None:
            continue
        if amount[0] != currency:
            raise _Refused(IfrsEquityRefusal.CONFLICTING)
        found.append((concept, amount[1]))
    return tuple(found)


def _read(instance: bytes) -> IfrsEquityEvidence:  # noqa: PLR0912
    if _DOCTYPE.search(instance) is not None:
        raise _Refused(IfrsEquityRefusal.UNREADABLE)
    try:
        root = ET.fromstring(instance)  # noqa: S314 - no DOCTYPE or ENTITY, size capped by the reader
    except ET.ParseError as error:
        raise _Refused(IfrsEquityRefusal.UNREADABLE) from error
    period_end = _period_end(root)
    facts = _facts_at(root, period_end)

    total = _currency_amount(facts, "Equity", ())
    if total is None:
        raise _Refused(IfrsEquityRefusal.NO_TOTAL_EQUITY)
    currency, total_equity = total

    components: dict[str, Decimal] = {}
    for fact in facts:
        if fact.concept != "Equity" or fact.unit != f"iso4217:{currency}" or len(fact.dimensions) != 1:
            continue
        axis, member = fact.dimensions[0]
        if axis != _COMPONENTS_AXIS or member == _OWNERS:
            continue
        if member in {_ISSUED, _TREASURY, _OUTSTANDING}:
            raise _Refused(IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS)
        components[member] = fact.value
    noncontrolling = components.get(_NONCONTROLLING, Decimal(0))
    owners_equity = total_equity - noncontrolling
    stated_owners = _currency_amount(facts, "EquityAttributableToOwnersOfParent", ())
    owners_component = _currency_amount(facts, "Equity", ((_COMPONENTS_AXIS, _OWNERS),))
    for stated in (stated_owners, owners_component):
        if stated is not None and (stated[0] != currency or stated[1] != owners_equity):
            raise _Refused(IfrsEquityRefusal.OWNERS_MISMATCH)

    classes = _net_class_capitals(facts, currency)
    ordinary = classes.get(_ORDINARY_CLASS)
    if ordinary is None:
        raise _Refused(IfrsEquityRefusal.ORDINARY_NOT_STATED)
    other_components = sum(components.values(), Decimal(0))
    non_ordinary = total_equity - other_components - ordinary
    if non_ordinary < 0:
        raise _Refused(IfrsEquityRefusal.CAPITAL_EXCEEDS_TOTAL)
    matched = [member for member, net in classes.items() if member != _ORDINARY_CLASS and net == non_ordinary]
    if non_ordinary > 0 and len(matched) != 1:
        raise _Refused(IfrsEquityRefusal.NOT_CORROBORATED)

    ordinary_key = (_CLASSES_AXIS, _ORDINARY_CLASS)
    count = _share_count(facts, "NumberOfSharesOutstanding", tuple(sorted((ordinary_key, (_COMPONENTS_AXIS, _ISSUED)))))
    if count is None:
        count = _share_count(
            facts, "NumberOfSharesIssued", tuple(sorted((ordinary_key, (_COMPONENTS_AXIS, _OUTSTANDING))))
        )
    if count is None or count <= 0 or count != count.to_integral_value():
        raise _Refused(IfrsEquityRefusal.NO_ORDINARY_COUNT)

    lines: list[tuple[str, Decimal]] = [("Equity", total_equity)]
    lines += [(f"Equity[{member}]", amount) for member, amount in sorted(components.items())]
    lines.append(("OrdinaryShareCapital", ordinary))
    if matched:
        lines.append((f"NonOrdinaryShareCapital[{matched[0]}]", non_ordinary))
    return IfrsEquityEvidence(
        period_end, currency, owners_equity, non_ordinary, count, tuple(lines), _stated_intangibles(facts, currency)
    )


def parse_ifrs_equity(instance: bytes) -> IfrsEquityEvidence | IfrsEquityRefusal:
    """Return the ordinary-share equity an IFRS instance reconciles to, or the reason it does not.

    Args:
        instance: The bytes of the filing's XBRL instance document.
    """
    try:
        return _read(instance)
    except _Refused as refusal:
        return refusal.reason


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
        max_bytes=policy.max_document_bytes if index else policy.max_instance_bytes,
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
