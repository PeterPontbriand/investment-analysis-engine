"""IFRS ordinary-share equity read from a filing instance, with the captured figures of TD, RY and Nutrien.

The figures come from ``CAN_IFRS_EQUITY.md`` (million Canadian dollars written out in full). Each instance is built
here from those figures, so no test reads a network or a file.
"""

from decimal import Decimal

import pytest

from investment_analysis_engine.data.sec_edgar.ifrs_equity_instance import (
    IfrsEquityEvidence,
    IfrsEquityRefusal,
    filing_folder_url,
    instance_file_name,
    parse_ifrs_equity,
)

_M = 1_000_000
_ORD = "ifrs-full:OrdinarySharesMember"
_PREF = "ifrs-full:PreferenceSharesMember"
_ISSUED = "ifrs-full:IssuedCapitalMember"
_TREASURY = "ifrs-full:TreasurySharesMember"
_OUTSTANDING = "ry:OutstandingCapitalMember"
_CLS = "ifrs-full:ClassesOfShareCapitalAxis"
_CMP = "ifrs-full:ComponentsOfEquityAxis"
_DOC_END = "2026-10-31"


class _Instance:
    """Collect contexts and facts, then render one XBRL instance."""

    def __init__(self, period_end: str = _DOC_END) -> None:
        self.period_end = period_end
        self._contexts: dict[tuple[tuple[str, str], ...], str] = {}
        self._body: list[str] = []

    def _context(self, dims: tuple[tuple[str, str], ...], *, instant: str | None = None) -> str:
        key = (*dims, ("instant", instant or self.period_end))
        if key not in self._contexts:
            self._contexts[key] = f"c{len(self._contexts)}"
        return self._contexts[key]

    def money(self, concept: str, value: int, *dims: tuple[str, str], unit: str = "cad") -> "_Instance":
        ref = self._context(tuple(dims))
        self._body.append(f'<ifrs-full:{concept} contextRef="{ref}" unitRef="{unit}">{value}</ifrs-full:{concept}>')
        return self

    def shares(self, concept: str, value: int, *dims: tuple[str, str]) -> "_Instance":
        ref = self._context(tuple(dims))
        self._body.append(f'<ifrs-full:{concept} contextRef="{ref}" unitRef="shares">{value}</ifrs-full:{concept}>')
        return self

    def raw(self, text: str) -> "_Instance":
        self._body.append(text)
        return self

    def render(self, *, with_doc_end: bool = True, prefix: str = "") -> bytes:
        contexts = []
        for key, ref in self._contexts.items():
            *dims, (_, instant) = key
            members = "".join(
                f'<xbrldi:explicitMember dimension="{axis}">{member}</xbrldi:explicitMember>' for axis, member in dims
            )
            segment = f"<segment>{members}</segment>" if members else ""
            contexts.append(
                f'<context id="{ref}"><entity><identifier scheme="s">1</identifier>{segment}</entity>'
                f"<period><instant>{instant}</instant></period></context>"
            )
        doc_end = (
            f'<dei:DocumentPeriodEndDate contextRef="d">{self.period_end}</dei:DocumentPeriodEndDate>'
            if with_doc_end
            else ""
        )
        text = (
            f'{prefix}<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" '
            'xmlns="http://www.xbrl.org/2003/instance" '
            'xmlns:ifrs-full="https://xbrl.ifrs.org/taxonomy/2025-03-27/ifrs-full" '
            'xmlns:dei="http://xbrl.sec.gov/dei/2025" xmlns:xbrldi="http://xbrl.org/2006/xbrldi">'
            '<context id="d"><entity><identifier scheme="s">1</identifier></entity>'
            "<period><startDate>2025-11-01</startDate><endDate>2026-10-31</endDate></period></context>"
            f"{''.join(contexts)}"
            '<unit id="cad"><measure>iso4217:CAD</measure></unit><unit id="usd"><measure>iso4217:USD</measure></unit>'
            '<unit id="shares"><measure>xbrli:shares</measure></unit>'
            f"{doc_end}{''.join(self._body)}</xbrli:xbrl>"
        )
        return text.encode("utf-8")


def _components(instance: _Instance, **amounts: int) -> _Instance:
    for member, value in amounts.items():
        instance.money("Equity", value, (_CMP, f"ifrs-full:{member}"))
    return instance


def _td() -> _Instance:
    """Toronto-Dominion Bank at 2026-10-31."""
    instance = _Instance()
    instance.money("Equity", 125_173 * _M)
    instance.money("Equity", 23_957 * _M, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", -76 * _M, (_CLS, _ORD), (_CMP, _TREASURY))
    instance.money("Equity", 2_850 * _M, (_CLS, _PREF), (_CMP, _ISSUED))
    instance.money("Equity", 10_025 * _M, (_CLS, "ifrs-full:OtherEquitySecuritiesMember"), (_CMP, _ISSUED))
    instance.money("Equity", 12_875 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _ISSUED))
    instance.money("Equity", -49 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _TREASURY))
    instance.money("Equity", 78_595 * _M, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money("Equity", 450 * _M, (_CMP, "td:ContributedSurplusMember"))
    instance.money("Equity", 9_421 * _M, (_CMP, "ifrs-full:AccumulatedOtherComprehensiveIncomeMember"))
    instance.money(
        "Equity",
        750 * _M,
        (_CLS, "ifrs-full:OtherEquitySecuritiesMember"),
        (_CMP, _ISSUED),
        ("td:SharesIssuedOrPurchasedByTypeAxis", "td:LimitedRecourseCapitalNotesSeriesFiveMember"),
    )
    instance.shares("NumberOfSharesOutstanding", 1_623_650_000, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.shares("NumberOfSharesOutstanding", 1_623_000_000)
    return instance


def _ry() -> _Instance:
    """Royal Bank of Canada at 2026-10-31."""
    instance = _Instance()
    instance.money("Equity", 146_070 * _M)
    instance.money("EquityAttributableToOwnersOfParent", 146_012 * _M)
    instance.money("Equity", 146_012 * _M, (_CMP, "ifrs-full:EquityAttributableToOwnersOfParentMember"))
    instance.money("Equity", 58 * _M, (_CMP, "ifrs-full:NoncontrollingInterestsMember"))
    instance.money("Equity", 104_469 * _M, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money("Equity", 8_736 * _M, (_CMP, "ifrs-full:OtherReservesMember"))
    instance.money("Equity", 20_638 * _M, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", -32 * _M, (_CLS, _ORD), (_CMP, _TREASURY))
    instance.money("Equity", 20_606 * _M, (_CLS, _ORD), (_CMP, _OUTSTANDING))
    instance.money("Equity", 12_254 * _M, (_CLS, _PREF), (_CMP, _ISSUED))
    instance.money("Equity", -53 * _M, (_CLS, _PREF), (_CMP, _TREASURY))
    instance.money("Equity", 12_201 * _M, (_CLS, _PREF), (_CMP, _OUTSTANDING))
    for series, amount in (
        ("Eight", 1_361),
        ("Five", 1_396),
        ("Four", 1_370),
        ("Nine", 1_100),
        ("Seven", 1_869),
        ("Six", 1_708),
        ("Three", 1_000),
    ):
        instance.money(
            "Equity", amount * _M, (_CLS, f"ry:LimitedRecourseCapitalNotesSeries{series}Member"), (_CMP, _ISSUED)
        )
    instance.shares("NumberOfSharesIssued", 1_376_206_000, (_CLS, _ORD), (_CMP, _OUTSTANDING))
    return instance


def _nutrien() -> _Instance:
    """Nutrien at 2025-12-31: capital is not stated by class."""
    instance = _Instance("2025-12-31")
    instance.money("Equity", 25_365 * _M, unit="usd")
    instance.money("EquityAttributableToOwnersOfParent", 25_323 * _M, unit="usd")
    instance.money("Equity", 13_519 * _M, (_CMP, _ISSUED), unit="usd")
    instance.shares("NumberOfSharesOutstanding", 481_962_233, (_CMP, "ifrs-full:OrdinarySharesMember"))
    return instance


def _evidence(instance: _Instance) -> IfrsEquityEvidence:
    result = parse_ifrs_equity(instance.render())
    assert isinstance(result, IfrsEquityEvidence), result
    return result


def test_td_gives_ordinary_equity_with_the_combined_member_corroborating_the_deduction() -> None:
    result = _evidence(_td())
    assert result.period_end == "2026-10-31"
    assert result.currency == "CAD"
    assert result.owners_equity == 125_173 * _M
    assert result.non_ordinary_capital == 12_826 * _M
    assert result.ordinary_shares == 1_623_650_000
    book_value = (result.owners_equity - result.non_ordinary_capital) / result.ordinary_shares
    assert round(book_value, 2) == Decimal("69.19")


def test_ry_gives_ordinary_equity_and_does_not_add_the_notes_inside_preference_capital_again() -> None:
    result = _evidence(_ry())
    assert result.owners_equity == 146_012 * _M
    assert result.non_ordinary_capital == 12_201 * _M
    assert result.ordinary_shares == 1_376_206_000
    assert round((result.owners_equity - result.non_ordinary_capital) / result.ordinary_shares, 2) == Decimal("97.23")


def test_nutrien_is_refused_because_its_capital_is_not_stated_by_class() -> None:
    assert parse_ifrs_equity(_nutrien().render()) is IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS


def test_a_filer_with_no_ordinary_class_amount_is_refused() -> None:
    instance = _Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 600, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money("Equity", 400, (_CLS, _PREF), (_CMP, _ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.ORDINARY_NOT_STATED


def test_a_filer_whose_ordinary_class_holds_all_share_capital_has_no_deduction() -> None:
    instance = _Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 400, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", 600, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares("NumberOfSharesOutstanding", 10, (_CLS, _ORD), (_CMP, _ISSUED))
    result = _evidence(instance)
    assert result.non_ordinary_capital == 0
    assert result.owners_equity == 1_000


def test_a_missing_component_leaves_non_ordinary_capital_that_no_class_corroborates() -> None:
    instance = _Instance()
    instance.money("Equity", 125_173 * _M)
    instance.money("Equity", 23_957 * _M, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", -76 * _M, (_CLS, _ORD), (_CMP, _TREASURY))
    instance.money("Equity", 12_875 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _ISSUED))
    instance.money("Equity", -49 * _M, (_CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"), (_CMP, _TREASURY))
    instance.money("Equity", 78_595 * _M, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares("NumberOfSharesOutstanding", 1_623_650_000, (_CLS, _ORD), (_CMP, _ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.NOT_CORROBORATED


def test_ordinary_capital_above_all_share_capital_is_refused() -> None:
    instance = _Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 1_200, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", 100, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares("NumberOfSharesOutstanding", 10, (_CLS, _ORD), (_CMP, _ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CAPITAL_EXCEEDS_TOTAL


def test_two_classes_equal_to_the_deduction_are_ambiguous() -> None:
    instance = _Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 400, (_CLS, _ORD), (_CMP, _ISSUED))
    instance.money("Equity", 100, (_CLS, _PREF), (_CMP, _ISSUED))
    instance.money("Equity", 100, (_CLS, "x:OtherClassMember"), (_CMP, _ISSUED))
    instance.money("Equity", 500, (_CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares("NumberOfSharesOutstanding", 10, (_CLS, _ORD), (_CMP, _ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.NOT_CORROBORATED


def test_a_positive_treasury_amount_is_refused() -> None:
    instance = _ry()
    instance.money("Equity", 5, (_CLS, "ifrs-full:OtherEquitySecuritiesMember"), (_CMP, _TREASURY))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CONFLICTING


def test_two_values_for_one_fact_are_refused() -> None:
    instance = _ry()
    instance.money("Equity", 146_071 * _M)
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CONFLICTING


def test_owners_equity_that_disagrees_with_total_less_non_controlling_is_refused() -> None:
    instance = _ry()
    instance.money("EquityAttributableToOwnersOfParent", 146_013 * _M, ("ifrs-full:SomeAxis", "x:M"))
    # A fact with an extra dimension is not the owners' total, so the stated total still reconciles.
    assert isinstance(parse_ifrs_equity(instance.render()), IfrsEquityEvidence)
    wrong = _Instance()
    wrong.money("Equity", 1_000)
    wrong.money("EquityAttributableToOwnersOfParent", 999)
    assert parse_ifrs_equity(wrong.render()) is IfrsEquityRefusal.OWNERS_MISMATCH


def test_capital_stated_without_a_class_is_refused() -> None:
    instance = _ry()
    instance.money("Equity", 1, (_CMP, _ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS


def test_only_the_ordinary_class_count_is_used_never_an_undimensioned_count() -> None:
    instance = _td()
    result = _evidence(instance)
    assert result.ordinary_shares == 1_623_650_000
    bare = _Instance()
    bare.money("Equity", 1_000)
    bare.money("Equity", 400, (_CLS, _ORD), (_CMP, _ISSUED))
    bare.money("Equity", 600, (_CMP, "ifrs-full:RetainedEarningsMember"))
    bare.shares("NumberOfSharesOutstanding", 10)
    assert parse_ifrs_equity(bare.render()) is IfrsEquityRefusal.NO_ORDINARY_COUNT


def test_a_second_currency_fact_is_not_used() -> None:
    instance = _ry()
    instance.money("Equity", 1_000_000_000, (_CLS, _PREF), (_CMP, _ISSUED), unit="usd")
    result = _evidence(instance)
    assert result.non_ordinary_capital == 12_201 * _M


def test_a_context_with_a_typed_member_is_ignored() -> None:
    instance = _ry()
    typed = (
        '<context id="t"><entity><identifier scheme="s">1</identifier><segment>'
        '<xbrldi:typedMember dimension="x:Axis"><v xmlns="urn:x">1</v></xbrldi:typedMember>'
        "</segment></entity><period><instant>2026-10-31</instant></period></context>"
    )
    instance.raw(typed)
    instance.raw('<ifrs-full:Equity contextRef="t" unitRef="cad">999</ifrs-full:Equity>')
    assert isinstance(parse_ifrs_equity(instance.render()), IfrsEquityEvidence)


def test_a_document_with_a_doctype_or_entity_is_refused() -> None:
    bomb = _td().render(prefix='<!DOCTYPE x [<!ENTITY a "aaaa">]>')
    assert parse_ifrs_equity(bomb) is IfrsEquityRefusal.UNREADABLE
    assert parse_ifrs_equity(b"<not-xml") is IfrsEquityRefusal.UNREADABLE


def test_no_period_end_is_refused() -> None:
    assert parse_ifrs_equity(_td().render(with_doc_end=False)) is IfrsEquityRefusal.NO_PERIOD


def test_filing_folder_url_is_built_only_from_valid_identifiers() -> None:
    assert filing_folder_url("0000947263", "0000947263-26-000100") == (
        "https://www.sec.gov/Archives/edgar/data/947263/000094726326000100"
    )
    with pytest.raises(ValueError, match="accession"):
        filing_folder_url("947263", "../x")
    with pytest.raises(ValueError, match="CIK"):
        filing_folder_url("0", "0000947263-26-000100")


def test_the_instance_is_the_single_inline_extracted_file_of_the_index() -> None:
    index = '{"directory": {"item": [{"name": "a_htm.xml"}, {"name": "a.xsd"}, {"name": "a_cal.xml"}]}}'
    assert instance_file_name(index) == "a_htm.xml"
    two = '{"directory": {"item": [{"name": "a_htm.xml"}, {"name": "b_htm.xml"}]}}'
    assert instance_file_name(two) is None
    assert instance_file_name("{}") is None
    assert instance_file_name("not json") is None
