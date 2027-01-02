"""Read a company's own preferred shares from the XBRL instance of its annual filing.

Many companies state preferred shares for each class and give no amount for the company as a whole. Company Facts leaves
such amounts out, so they are read from the filing's own instance. An amount is used only when it is certain what it
covers; anything else is left out, never guessed.

The rules are written in the "Companies with preferred shares" section of ``docs/user/FINANCE_MATH.md``.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Final
from xml.etree.ElementTree import Element  # noqa: S405 - a type only; the parser of filing_instance reads the document

from investment_analysis_engine.data.sec_edgar.filing_instance import InstanceFact, facts_at, local_name, parse_instance

PREFERRED_LIQUIDATION_CONCEPT: Final = "PreferredStockLiquidationPreferenceValue"
PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT: Final = "PreferredStockLiquidationPreference"
"""The liquidation preference of one share. It names an amount that is this price times the shares of each series."""
PREFERRED_WITH_PAID_IN_CONCEPTS: Final = (
    "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount",
    "PreferredStockIncludingAdditionalPaidInCapital",
)
"""The amounts that include paid-in capital, the first one stated being the one read."""
PREFERRED_PLAIN_CONCEPT: Final = "PreferredStockValue"
PREFERRED_AMOUNT_CONCEPTS: Final = (
    PREFERRED_LIQUIDATION_CONCEPT,
    *PREFERRED_WITH_PAID_IN_CONCEPTS,
    PREFERRED_PLAIN_CONCEPT,
)
PREFERRED_SHARE_COUNT_CONCEPTS: Final = ("PreferredStockSharesOutstanding", "PreferredStockSharesIssued")
"""The share counts, the one that says how many shares are held now first."""

_AUTHORIZED_CONCEPT = "PreferredStockSharesAuthorized"
_PAR_CONCEPT = "PreferredStockParOrStatedValuePerShare"
_REDEMPTION_PRICE_CONCEPT = "PreferredStockRedemptionPricePerShare"
_PRICE_CONCEPTS = frozenset({PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT, _REDEMPTION_PRICE_CONCEPT})
# The part of its redemption price that a share with no par value brings in after the costs of the issue, at the least.
# Issue costs of preferred shares are a few percent. A token amount per share is far below this.
_LEAST_PAID_IN_PART = Decimal("0.9")
_US_GAAP_NAMESPACE_MARKER = "fasb.org/us-gaap/"
_SHARE_UNITS = frozenset({"shares", "xbrli:shares"})
# The axes that name a share class of the company itself. An amount with any other axis, such as a subsidiary, a
# pension plan or a scenario, is not the company's preferred stock as a whole.
_CLASS_AXES = frozenset({"StatementClassOfStockAxis", "StatementEquityComponentsAxis"})
_PREFERRED_COMPONENT = ("StatementEquityComponentsAxis", "PreferredStockMember")
_LEGAL_ENTITY_AXIS = "LegalEntityAxis"
# Members that name a kind of preferred stock and can hold several series, so they may repeat the series' amounts.
_KIND_MEMBERS = frozenset(
    {
        "PreferredStockMember",
        "ConvertiblePreferredStockMember",
        "CumulativePreferredStockMember",
        "NoncumulativePreferredStockMember",
        "NonredeemableConvertiblePreferredStockMember",
        "NonredeemablePreferredStockMember",
        "RedeemableConvertiblePreferredStockMember",
        "RedeemablePreferredStockMember",
    }
)
_WHOLE_COMPANY = ""
_ZERO = re.compile(r"-?0+(\.0+)?")


@dataclass(frozen=True)
class PreferredAmount:
    """One preferred equity amount of the company.

    Attributes:
        value: The amount in the currency of the company's equity, for every class together.
        classes: Each share class and its part, by member name; empty when the filing states the amount as one figure.
    """

    value: Decimal
    classes: tuple[tuple[str, Decimal], ...]


@dataclass(frozen=True)
class PreferredShareReading:
    """What an instance says about the company's own preferred shares at one date.

    Attributes:
        outstanding: Whether the company has preferred shares; ``None`` when the instance does not say.
        amounts: The amounts that can be relied on, by concept, each above zero.
        none_at_year_end: Whether the instance was read and gives no figure above zero about preferred shares for the
            balance-sheet date or for a period that ends then, for the company or any part of it. The authorized
            shares and the par value do not count, because a company states them with no share issued.
    """

    outstanding: bool | None = None
    amounts: Mapping[str, PreferredAmount] = field(default_factory=dict)
    none_at_year_end: bool = False


_Stated = dict[str, InstanceFact]


def _by_class(facts: list[InstanceFact], concept: str) -> tuple[_Stated, bool]:
    """Return the concept's largest value for each class and whether one class has two different values."""
    found: _Stated = {}
    conflicting = False
    for fact in facts:
        if fact.concept != concept:
            continue
        member = fact.dimensions[0][1] if fact.dimensions else _WHOLE_COMPANY
        earlier = found.get(member)
        conflicting = conflicting or (earlier is not None and earlier.value != fact.value)
        if earlier is None or fact.value > earlier.value:
            found[member] = fact
    return found, conflicting


def _amount(stated: _Stated, *, conflicting: bool) -> PreferredAmount | None:
    """Return the amount of every class together, or ``None`` when it is zero, unstated or not certain."""
    if conflicting or any(fact.value < 0 for fact in stated.values()):
        return None
    whole = stated.get(_WHOLE_COMPANY)
    if whole is not None:
        return PreferredAmount(whole.value, ()) if whole.value > 0 else None
    positive = {member: fact.value for member, fact in stated.items() if fact.value > 0}
    kinds = {member: value for member, value in positive.items() if member in _KIND_MEMBERS}
    series = {member: value for member, value in positive.items() if member not in _KIND_MEMBERS}
    total = sum(series.values(), Decimal(0))
    if kinds:
        # A kind beside series must be their total. Two kinds can hold the same shares.
        if len(kinds) > 1 or (series and total != next(iter(kinds.values()))):
            return None
        series = series or kinds
        total = next(iter(kinds.values()))
    return PreferredAmount(total, tuple(sorted(series.items()))) if total > 0 else None


def _holds_more_than_par(plain: _Stated, counts: _Stated, authorized: _Stated, par: _Stated) -> bool:
    """Return whether every plain amount is above the par value of its shares, so it holds paid-in capital too."""
    for member, fact in plain.items():
        if fact.value <= 0:
            continue
        shares = counts.get(member) or counts.get(_WHOLE_COMPANY) or authorized.get(member)
        shares = shares or authorized.get(_WHOLE_COMPANY)
        par_value = par.get(member) or par.get(_WHOLE_COMPANY)
        if shares is None or par_value is None or par_value.value <= 0 or shares.value <= 0:
            return False
        # The filing may have rounded the amount up, so the difference must be more than its rounding.
        if fact.value - fact.rounding <= shares.value * par_value.value:
            return False
    return True


def _share_counts(facts: list[InstanceFact]) -> _Stated:
    """Return each class's shares outstanding, or the shares issued where the filing states only those."""
    outstanding, issued = (_by_class(facts, concept)[0] for concept in PREFERRED_SHARE_COUNT_CONCEPTS)
    return {**issued, **outstanding}


def _worked_out_liquidation(prices: _Stated, counts: _Stated, *, conflicting: bool) -> PreferredAmount | None:
    """Return the liquidation preference of each series times its shares, added up.

    Every series that has shares must state its price in the currency of the equity. A total of shares beside the series
    must equal their sum. Otherwise the amount would not be the whole of it, so there is none.
    """
    held = {member: fact.value for member, fact in counts.items() if fact.value > 0}
    whole = held.pop(_WHOLE_COMPANY, None)
    series = {member: shares for member, shares in held.items() if member not in _KIND_MEMBERS}
    if conflicting or any(fact.value < 0 for fact in counts.values()):
        return None
    if series and whole is not None and sum(series.values()) != whole:
        return None
    if not series:
        # One kind, or the company as a whole: the shares are one class for this purpose.
        if whole is not None:
            stated = [fact.value for fact in prices.values()]
            total = whole * stated[0] if len(stated) == 1 else Decimal(0)
            return PreferredAmount(total, ()) if total > 0 else None
        if len(held) != 1:
            return None
        series = held
    parts: list[tuple[str, Decimal]] = []
    for member, shares in sorted(series.items()):
        price = prices.get(member) or prices.get(_WHOLE_COMPANY)
        if price is None or price.value <= 0:
            return None
        parts.append((member, shares * price.value))
    return PreferredAmount(sum((value for _, value in parts), Decimal(0)), tuple(parts))


def _has_no_par_value(plain: _Stated, counts: _Stated, par: _Stated, prices: list[Decimal]) -> bool:
    """Return whether the one plain amount of the company is what investors paid, because the shares have no par value.

    The filing states no par value and a price per share at which the company redeems or repays the shares. The amount
    must come close to the lowest such price for every share, so a token amount is never taken for the whole.
    """
    amount = plain.get(_WHOLE_COMPANY)
    if amount is None or par or not prices:
        return False
    whole = counts.get(_WHOLE_COMPANY)
    shares = whole.value if whole is not None else Decimal(0)
    if whole is None:
        shares = sum((fact.value for member, fact in counts.items() if member not in _KIND_MEMBERS), Decimal(0))
    return shares > 0 and amount.value >= _LEAST_PAID_IN_PART * min(prices) * shares


def _covers(amount: PreferredAmount, holders: set[str]) -> bool:
    """Return whether an amount stated by series has a part for every series known to have shares."""
    members = {member for member, _ in amount.classes}
    return not members or bool(members & _KIND_MEMBERS) or holders <= members


def names_preferred_shares(name: str) -> bool:
    """Return whether the name of a concept or of a member is about preferred or preference shares."""
    lower = name.lower()
    return "preferred" in lower or "preference" in lower


def _preferred_figures_at(root: Element, period_end: date) -> bool:
    """Return whether the instance gives a figure above zero about preferred shares for ``period_end``."""
    day = period_end.isoformat()
    contexts: dict[str, bool] = {}
    for context in root.iter():
        if local_name(context.tag) != "context":
            continue
        nodes = [(local_name(node.tag), (node.text or "").strip()) for node in context.iter()]
        if ("instant", day) in nodes or ("endDate", day) in nodes:
            contexts[context.get("id", "")] = any(
                tag == "explicitMember" and names_preferred_shares(local_name(text)) for tag, text in nodes
            )
    for element in root.iter():
        of_preferred = contexts.get(element.get("contextRef", ""))
        name = local_name(element.tag)
        if of_preferred is None or name in {_AUTHORIZED_CONCEPT, _PAR_CONCEPT}:
            continue
        if (of_preferred or names_preferred_shares(name)) and not _is_zero(element.text):
            return True
    return False


def _is_zero(text: str | None) -> bool:
    """Return whether an element's text is empty or the number zero."""
    stated = (text or "").strip()
    return not stated or _ZERO.fullmatch(stated) is not None


def _usable_facts(root: Element, period_end: date, currency: str) -> tuple[list[InstanceFact], bool]:
    """Return the facts about the company's own preferred shares, and whether a subsidiary states some.

    An amount or a price counts only in ``currency``.
    """
    wanted = {
        *PREFERRED_AMOUNT_CONCEPTS,
        *PREFERRED_SHARE_COUNT_CONCEPTS,
        _AUTHORIZED_CONCEPT,
        _PAR_CONCEPT,
        *_PRICE_CONCEPTS,
    }
    per_share = {_PAR_CONCEPT, *_PRICE_CONCEPTS}
    usable = []
    of_a_subsidiary = False
    for fact in facts_at(root, instant=period_end.isoformat(), namespace_marker=_US_GAAP_NAMESPACE_MARKER):
        if fact.concept not in wanted:
            continue
        unit = fact.unit
        if fact.concept in per_share:
            unit = unit.split("/", 1)[0]
        if unit not in (
            {f"iso4217:{currency}"} if fact.concept in {*PREFERRED_AMOUNT_CONCEPTS, *per_share} else _SHARE_UNITS
        ):
            continue
        # A series inside the preferred stock column of the equity statement is that series.
        dimensions = fact.dimensions
        if len(dimensions) > 1:
            dimensions = tuple(item for item in dimensions if item != _PREFERRED_COMPONENT)
        axes = [axis for axis, _ in dimensions]
        if not axes or (len(axes) == 1 and axes[0] in _CLASS_AXES):
            usable.append(replace(fact, dimensions=dimensions))
        elif _LEGAL_ENTITY_AXIS in axes:
            of_a_subsidiary = True
    return usable, of_a_subsidiary


def read_preferred_shares(instance: bytes, *, period_end: date, currency: str = "USD") -> PreferredShareReading:
    """Return what an instance says about the company's own preferred shares at its balance-sheet date.

    Args:
        instance: The bytes of the filing's XBRL instance document.
        period_end: The balance-sheet date.
        currency: The currency of the company's equity, in which the amounts are read.
    """
    root = parse_instance(instance)
    if root is None:
        return PreferredShareReading()
    usable, of_a_subsidiary = _usable_facts(root, period_end, currency)
    stated = {concept: _by_class(usable, concept) for concept in PREFERRED_AMOUNT_CONCEPTS}
    counts = _share_counts(usable)
    shown = any(fact.value > 0 for by_class, _ in stated.values() for fact in by_class.values()) or any(
        fact.value > 0 for fact in counts.values()
    )
    if not shown:
        nothing_stated = not counts and not any(by_class for by_class, _ in stated.values())
        none_held = bool(counts) or (of_a_subsidiary and nothing_stated)
        return PreferredShareReading(
            outstanding=False if none_held else None, none_at_year_end=not _preferred_figures_at(root, period_end)
        )

    found = {concept: _amount(by_class, conflicting=conflict) for concept, (by_class, conflict) in stated.items()}
    plain = stated[PREFERRED_PLAIN_CONCEPT][0]
    holders = {
        member
        for by_class in (counts, *(stated[concept][0] for concept in PREFERRED_AMOUNT_CONCEPTS[1:]))
        for member, fact in by_class.items()
        if fact.value > 0 and member != _WHOLE_COMPANY and member not in _KIND_MEMBERS
    }
    liquidation = found[PREFERRED_LIQUIDATION_CONCEPT]
    balance_concept = next((name for name in PREFERRED_WITH_PAID_IN_CONCEPTS if stated[name][0]), None)
    if balance_concept is None:
        balance_concept = PREFERRED_PLAIN_CONCEPT
        par = _by_class(usable, _PAR_CONCEPT)[0]
        prices = [fact.value for fact in usable if fact.concept in _PRICE_CONCEPTS and fact.value > 0]
        if not _holds_more_than_par(
            plain, counts, _by_class(usable, _AUTHORIZED_CONCEPT)[0], par
        ) and not _has_no_par_value(plain, counts, par, prices):
            found[PREFERRED_PLAIN_CONCEPT] = None
    balance = found[balance_concept]
    if balance is not None and not _covers(balance, holders):
        balance = None
    if liquidation is not None and (
        not _covers(liquidation, holders)
        or (balance is None and sum((fact.value for fact in plain.values()), Decimal(0)) > liquidation.value)
    ):
        # Some shares have no liquidation preference stated, so the amount is not the whole of it.
        liquidation = None
    amounts = {PREFERRED_LIQUIDATION_CONCEPT: liquidation, balance_concept: balance}
    if not stated[PREFERRED_LIQUIDATION_CONCEPT][0]:
        per_share_prices, two_prices = _by_class(usable, PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT)
        worked_out = _worked_out_liquidation(per_share_prices, counts, conflicting=two_prices)
        if worked_out is not None and _covers(worked_out, holders):
            amounts[PREFERRED_LIQUIDATION_PER_SHARE_CONCEPT] = worked_out
    return PreferredShareReading(
        outstanding=True, amounts={name: amount for name, amount in amounts.items() if amount is not None}
    )
