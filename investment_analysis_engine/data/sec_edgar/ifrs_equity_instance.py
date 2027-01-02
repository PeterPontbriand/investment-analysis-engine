"""Read ordinary-share equity of an IFRS filer from the XBRL instance of its annual filing.

Company Facts drops the dimensions that say which share class an amount belongs to, so the instance the filing itself
carries is read instead. The reading is exact: the amounts of every class and component must reconcile to total equity
with no tolerance, and anything that does not reconcile is refused with a named reason, never guessed.

The rules are written in the "Book value per common share" section of ``docs/user/FINANCE_MATH.md``.
"""

import re
import xml.etree.ElementTree as ET  # noqa: S405 - only the element type; documents are parsed in filing_instance
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from investment_analysis_engine.data.sec_edgar.filing_instance import (
    InstanceFact,
    facts_at,
    local_name,
    namespace_of,
    parse_instance,
    unit_measures,
)
from investment_analysis_engine.data.sec_edgar.intangible_assets import IFRS_INTANGIBLES
from investment_analysis_engine.data.sec_edgar.reporting_currency import currency_of, reporting_currency

_IFRS_NAMESPACE_MARKER = "/ifrs-full"
_DEI_NAMESPACE_MARKER = "xbrl.sec.gov/dei"
_CLASSES_AXIS = "ClassesOfShareCapitalAxis"
_COMPONENTS_AXIS = "ComponentsOfEquityAxis"
_ORDINARY_CLASS = "OrdinarySharesMember"
# Classes that are the ordinary shares themselves, or a holding of them. Filers spell "depositary" both ways.
_ORDINARY_ONLY_CLASSES = frozenset(
    {_ORDINARY_CLASS, "AmericanDepositarySharesMember", "AmericanDepositorySharesMember"}
)
_PREFERRED_CONCEPT = re.compile(r"Preference|Preferred")
_SHARE_UNITS = frozenset({"shares", "xbrli:shares"})
_ISSUED = "IssuedCapitalMember"
_TREASURY = "TreasurySharesMember"
_OUTSTANDING = "OutstandingCapitalMember"
_OWNERS = "EquityAttributableToOwnersOfParentMember"
_NONCONTROLLING = "NoncontrollingInterestsMember"
_CAPITAL_COMPONENTS = frozenset({_ISSUED, _TREASURY, _OUTSTANDING})
_ISO_CURRENCY = re.compile(r"iso4217:([A-Z]{3})")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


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
        one_class: Whether the company has one share class, shown by its par value, and states no amount by class.
    """

    period_end: str
    currency: str
    owners_equity: Decimal
    non_ordinary_capital: Decimal
    ordinary_shares: Decimal
    lines: tuple[tuple[str, Decimal], ...]
    intangibles: tuple[tuple[str, Decimal], ...]
    one_class: bool = False


class _Refused(Exception):  # noqa: N818 - control flow inside this module only
    """Carry a refusal out of the reading."""

    def __init__(self, reason: IfrsEquityRefusal) -> None:
        super().__init__(reason.value)
        self.reason = reason


def _period_end(root: ET.Element) -> str:
    for element in root.iter():
        if local_name(element.tag) == "DocumentPeriodEndDate" and _DEI_NAMESPACE_MARKER in namespace_of(element.tag):
            text = (element.text or "").strip()
            if _DATE.fullmatch(text):
                return text
    raise _Refused(IfrsEquityRefusal.NO_PERIOD)


def _facts_at(root: ET.Element, period_end: str) -> list[InstanceFact]:
    """Return the numeric ifrs-full facts at the instant, refusing two values for one concept, dimensions and unit."""
    found: dict[tuple[str, tuple[tuple[str, str], ...], str], InstanceFact] = {}
    for fact in facts_at(root, instant=period_end, namespace_marker=_IFRS_NAMESPACE_MARKER):
        if "/" in fact.unit:  # an amount per share is not one of the lines read here
            continue
        if found.setdefault((fact.concept, fact.dimensions, fact.unit), fact).value != fact.value:
            raise _Refused(IfrsEquityRefusal.CONFLICTING)
    return _without_translations(root, list(found.values()))


def _without_translations(root: ET.Element, facts: list[InstanceFact]) -> list[InstanceFact]:
    """Leave out the amounts that translate a reporting-currency amount of the same fact."""
    main = reporting_currency(_stated_periods(root))
    own = {(fact.concept, fact.dimensions) for fact in facts if currency_of(fact.unit) == main}
    return [
        fact
        for fact in facts
        if main is None or currency_of(fact.unit) in {None, main} or (fact.concept, fact.dimensions) not in own
    ]


def _stated_periods(root: ET.Element) -> list[tuple[str, str]]:
    """Return one (currency, context) pair for each monetary ifrs-full amount of the instance."""
    units = unit_measures(root)
    return [
        (currency, element.get("contextRef", ""))
        for element in root
        if _IFRS_NAMESPACE_MARKER in namespace_of(element.tag)
        and (currency := currency_of(units.get(element.get("unitRef", ""), ""))) is not None
    ]


def _currency_amount(
    facts: list[InstanceFact], concept: str, dimensions: tuple[tuple[str, str], ...]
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


def _share_count(facts: list[InstanceFact], concept: str, dimensions: tuple[tuple[str, str], ...]) -> Decimal | None:
    counts = {
        fact.value
        for fact in facts
        if fact.concept == concept and fact.dimensions == dimensions and fact.unit in _SHARE_UNITS
    }
    if len(counts) > 1:
        raise _Refused(IfrsEquityRefusal.CONFLICTING)
    return next(iter(counts), None)


def _net_class_capitals(facts: list[InstanceFact], currency: str) -> dict[str, Decimal]:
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


def _stated_intangibles(facts: list[InstanceFact], currency: str) -> tuple[tuple[str, Decimal], ...]:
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


def _names_another_class(root: ET.Element, period_end: str) -> bool:
    """Return whether the instance names a share class besides ordinary shares, or states preferred shares."""
    members = (
        local_name((element.text or "").strip())
        for element in root.iter()
        if local_name(element.tag) == "explicitMember" and local_name(element.get("dimension", "")) == _CLASSES_AXIS
    )
    return any(member not in _ORDINARY_ONLY_CLASSES for member in members) or any(
        fact.value != 0 and _PREFERRED_CONCEPT.search(fact.concept)
        for fact in facts_at(root, instant=period_end, namespace_marker="")
    )


def _one_fact(facts: list[InstanceFact], concept: str, dimensions: tuple[tuple[str, str], ...]) -> InstanceFact | None:
    return next((fact for fact in facts if fact.concept == concept and fact.dimensions == dimensions), None)


def _par_value(root: ET.Element, period_end: str, currency: str) -> Decimal | None:
    """Return the one par value stated for the company or its ordinary shares, in the reading's currency."""
    values = {
        fact.value
        for fact in facts_at(root, instant=period_end, namespace_marker=_IFRS_NAMESPACE_MARKER)
        if fact.concept == "ParValuePerShare"
        and fact.dimensions in {(), ((_CLASSES_AXIS, _ORDINARY_CLASS),)}
        and currency_of(fact.unit) == currency
    }
    return values.pop() if len(values) == 1 else None


def _one_class_count(
    root: ET.Element, period_end: str, facts: list[InstanceFact], currency: str, components: dict[str, Decimal]
) -> tuple[Decimal, Decimal, Decimal]:
    """Return the share count, share capital and par value of a company that has one share class.

    A company with one class states its capital without a class. All of these must hold, or the capital stays
    unreadable: no other class and no preferred shares are named; the stated share capital equals the capital
    component; no treasury shares are held; the shares outstanding equal the shares issued and paid; and the share
    capital equals the par value times the shares, within the rounding the filing states. The last one shows that no
    second class is part of the share capital.
    """
    capital = _one_fact(facts, "IssuedCapital", ())
    component = components.get(_ISSUED)
    issued = _one_fact(facts, "NumberOfSharesIssuedAndFullyPaid", ())
    count = _share_count(facts, "NumberOfSharesOutstanding", ((_COMPONENTS_AXIS, _ISSUED),))
    par = _par_value(root, period_end, currency)
    if (
        _names_another_class(root, period_end)
        or capital is None
        or capital.unit != f"iso4217:{currency}"
        or capital.value != component
        or components.get(_TREASURY, Decimal(0)) != 0
        or _OUTSTANDING in components
        or issued is None
        or count is None
        or par is None
        or issued.unit not in _SHARE_UNITS
        or count != issued.value
        or count <= 0
        or count != count.to_integral_value()
        or abs(par * count - capital.value) > (par * issued.rounding + capital.rounding) / 2
    ):
        raise _Refused(IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS)
    return count, capital.value, par


def _read(instance: bytes) -> IfrsEquityEvidence:  # noqa: PLR0912
    root = parse_instance(instance)
    if root is None:
        raise _Refused(IfrsEquityRefusal.UNREADABLE)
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
        components[member] = fact.value
    unclassed = bool(components.keys() & _CAPITAL_COMPONENTS)  # share capital stated without its class
    noncontrolling = components.get(_NONCONTROLLING, Decimal(0))
    owners_equity = total_equity - noncontrolling
    stated_owners = _currency_amount(facts, "EquityAttributableToOwnersOfParent", ())
    owners_component = _currency_amount(facts, "Equity", ((_COMPONENTS_AXIS, _OWNERS),))
    for stated in (stated_owners, owners_component):
        if stated is not None and (stated[0] != currency or stated[1] != owners_equity):
            raise _Refused(IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS if unclassed else IfrsEquityRefusal.OWNERS_MISMATCH)

    classes = _net_class_capitals(facts, currency)
    if unclassed:
        if classes:
            raise _Refused(IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS)
        held, capital, par = _one_class_count(root, period_end, facts, currency, components)
        return IfrsEquityEvidence(
            period_end,
            currency,
            owners_equity,
            Decimal(0),
            held,
            (
                ("Equity", total_equity),
                (f"Equity[{_NONCONTROLLING}]", noncontrolling),
                ("IssuedCapital", capital),
                ("ParValuePerShare", par),
            ),
            _stated_intangibles(facts, currency),
            one_class=True,
        )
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
