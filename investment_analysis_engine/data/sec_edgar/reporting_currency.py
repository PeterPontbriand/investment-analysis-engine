"""Tell a filing's reporting currency from a convenience translation of it.

A company that reports in its own currency may also state the latest year in US dollars, at one exchange rate. Both
amounts carry the same concept and period, so a reader would see two different values for one fact. The reporting
currency of a filing is the one it states for more periods; the translation covers the latest year only. An amount in
another currency is left out only where the filing states the same fact in its reporting currency. When no currency
covers more periods than every other, nothing is left out.
"""

from collections.abc import Iterable, Mapping
from typing import Final

_TAXONOMIES: Final = ("us-gaap", "ifrs-full")


def currency_of(unit: str) -> str | None:
    """Return the ISO 4217 code of a unit such as ``TWD``, ``TWD/shares`` or ``iso4217:TWD``, or ``None``."""
    code = unit.split("/", 1)[0].rsplit(":", 1)[-1]
    return code if len(code) == 3 and code.isascii() and code.isalpha() and code.isupper() else None


def reporting_currency(periods: Iterable[tuple[str, object]]) -> str | None:
    """Return the currency stated for more periods than any other, or ``None`` when there is no such one.

    Args:
        periods: One (currency, period) pair for each amount a filing states.
    """
    covered: dict[str, set[object]] = {}
    for currency, period in periods:
        covered.setdefault(currency, set()).add(period)
    ranked = sorted(covered, key=lambda currency: len(covered[currency]), reverse=True)
    if not ranked or (len(ranked) > 1 and len(covered[ranked[0]]) == len(covered[ranked[1]])):
        return None
    return ranked[0]


def _rows(company_facts: Mapping[object, object]) -> Iterable[tuple[str, str, str, Mapping[object, object]]]:
    """Yield each monetary observation as (taxonomy, concept, unit, observation)."""
    facts = company_facts.get("facts")
    if not isinstance(facts, Mapping):
        return
    for taxonomy in _TAXONOMIES:
        concepts = facts.get(taxonomy)
        for concept, entry in concepts.items() if isinstance(concepts, Mapping) else ():
            units = entry.get("units") if isinstance(entry, Mapping) else None
            for unit, observations in units.items() if isinstance(units, Mapping) else ():
                if currency_of(str(unit)) is None or not isinstance(observations, (list, tuple)):
                    continue
                for observation in observations:
                    if isinstance(observation, Mapping):
                        yield taxonomy, str(concept), str(unit), observation


def _fact_key(taxonomy: str, concept: str, unit: str, item: Mapping[object, object]) -> tuple[object, ...]:
    """Identify one fact of one filing, whatever currency it is stated in."""
    return (taxonomy, concept, unit[3:], item.get("accn"), item.get("start"), item.get("end"))


def drop_convenience_translations(company_facts: object) -> object:
    """Return Company Facts without the amounts that translate a filing's own reporting-currency amounts.

    The input is not changed; it is returned itself when it holds no translation.

    Args:
        company_facts: A Company Facts document.
    """
    if not isinstance(company_facts, Mapping):
        return company_facts
    rows = list(_rows(company_facts))
    stated: dict[object, list[tuple[str, object]]] = {}
    for _, _, unit, item in rows:
        stated.setdefault(item.get("accn"), []).append((unit[:3], (item.get("start"), item.get("end"))))
    main = {accession: reporting_currency(periods) for accession, periods in stated.items()}
    own = {
        _fact_key(taxonomy, concept, unit, item)
        for taxonomy, concept, unit, item in rows
        if unit[:3] == main[item.get("accn")]
    }
    dropped: dict[tuple[str, str, str], set[int]] = {}
    for taxonomy, concept, unit, item in rows:
        currency = main[item.get("accn")]
        if currency is not None and unit[:3] != currency and _fact_key(taxonomy, concept, unit, item) in own:
            dropped.setdefault((taxonomy, concept, unit), set()).add(id(item))
    if not dropped:
        return company_facts
    facts = company_facts["facts"]
    assert isinstance(facts, Mapping)
    result = dict(facts)
    for (taxonomy, concept, unit), unwanted in dropped.items():
        group = dict(result[taxonomy])
        entry = dict(group[concept])
        units = dict(entry["units"])
        units[unit] = [item for item in units[unit] if id(item) not in unwanted]
        entry["units"] = units
        group[concept] = entry
        result[taxonomy] = group
    return {**company_facts, "facts": result}
