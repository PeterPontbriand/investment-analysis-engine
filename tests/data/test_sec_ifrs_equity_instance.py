"""IFRS ordinary-share equity read from a filing instance, with the captured figures of TD, RY and Nutrien.

The figures come from ``CAN_IFRS_EQUITY.md`` (million Canadian dollars written out in full). Each instance is built
here from those figures, so no test reads a network or a file.
"""

from decimal import Decimal

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.sec_edgar.filing_document import FilingReaderPolicy
from investment_analysis_engine.data.sec_edgar.filing_instance import (
    fetch_instance_text,
    filing_folder_url,
    instance_file_name,
)
from investment_analysis_engine.data.sec_edgar.ifrs_equity_instance import (
    IfrsEquityEvidence,
    IfrsEquityRefusal,
    parse_ifrs_equity,
)
from tests import _ifrs_instance as ifrs_instance
from tests._ifrs_instance import Instance, nutrien, ry, td


def _evidence(instance: Instance) -> IfrsEquityEvidence:
    result = parse_ifrs_equity(instance.render())
    assert isinstance(result, IfrsEquityEvidence), result
    return result


def test_td_gives_ordinary_equity_with_the_combined_member_corroborating_the_deduction() -> None:
    result = _evidence(td())
    assert result.period_end == "2026-10-31"
    assert result.currency == "CAD"
    assert result.owners_equity == 125_173 * ifrs_instance._M
    assert result.non_ordinary_capital == 12_826 * ifrs_instance._M
    assert result.ordinary_shares == 1_623_650_000
    book_value = (result.owners_equity - result.non_ordinary_capital) / result.ordinary_shares
    assert round(book_value, 2) == Decimal("69.19")


def test_ry_gives_ordinary_equity_and_does_not_add_the_notes_inside_preference_capital_again() -> None:
    result = _evidence(ry())
    assert result.owners_equity == 146_012 * ifrs_instance._M
    assert result.non_ordinary_capital == 12_201 * ifrs_instance._M
    assert result.ordinary_shares == 1_376_206_000
    assert round((result.owners_equity - result.non_ordinary_capital) / result.ordinary_shares, 2) == Decimal("97.23")


def test_nutrien_is_refused_because_its_capital_is_not_stated_by_class() -> None:
    assert parse_ifrs_equity(nutrien().render()) is IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS


def test_a_filer_with_no_ordinary_class_amount_is_refused() -> None:
    instance = Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 600, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    instance.money(
        "Equity", 400, (ifrs_instance._CLS, ifrs_instance._PREF), (ifrs_instance._CMP, ifrs_instance._ISSUED)
    )
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.ORDINARY_NOT_STATED


def test_a_filer_whose_ordinary_class_holds_all_share_capital_has_no_deduction() -> None:
    instance = Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 400, (ifrs_instance._CLS, ifrs_instance._ORD), (ifrs_instance._CMP, ifrs_instance._ISSUED))
    instance.money("Equity", 600, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares(
        "NumberOfSharesOutstanding",
        10,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    result = _evidence(instance)
    assert result.non_ordinary_capital == 0
    assert result.owners_equity == 1_000


def test_a_missing_component_leaves_non_ordinary_capital_that_no_class_corroborates() -> None:
    instance = Instance()
    instance.money("Equity", 125_173 * ifrs_instance._M)
    instance.money(
        "Equity",
        23_957 * ifrs_instance._M,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    instance.money(
        "Equity",
        -76 * ifrs_instance._M,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._TREASURY),
    )
    instance.money(
        "Equity",
        12_875 * ifrs_instance._M,
        (ifrs_instance._CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    instance.money(
        "Equity",
        -49 * ifrs_instance._M,
        (ifrs_instance._CLS, "td:PreferredSharesAndOtherEquityInstrumentsMember"),
        (ifrs_instance._CMP, ifrs_instance._TREASURY),
    )
    instance.money("Equity", 78_595 * ifrs_instance._M, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares(
        "NumberOfSharesOutstanding",
        1_623_650_000,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.NOT_CORROBORATED


def test_ordinary_capital_above_all_share_capital_is_refused() -> None:
    instance = Instance()
    instance.money("Equity", 1_000)
    instance.money(
        "Equity", 1_200, (ifrs_instance._CLS, ifrs_instance._ORD), (ifrs_instance._CMP, ifrs_instance._ISSUED)
    )
    instance.money("Equity", 100, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares(
        "NumberOfSharesOutstanding",
        10,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CAPITAL_EXCEEDS_TOTAL


def test_two_classes_equal_to_the_deduction_are_ambiguous() -> None:
    instance = Instance()
    instance.money("Equity", 1_000)
    instance.money("Equity", 400, (ifrs_instance._CLS, ifrs_instance._ORD), (ifrs_instance._CMP, ifrs_instance._ISSUED))
    instance.money(
        "Equity", 100, (ifrs_instance._CLS, ifrs_instance._PREF), (ifrs_instance._CMP, ifrs_instance._ISSUED)
    )
    instance.money(
        "Equity", 100, (ifrs_instance._CLS, "x:OtherClassMember"), (ifrs_instance._CMP, ifrs_instance._ISSUED)
    )
    instance.money("Equity", 500, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    instance.shares(
        "NumberOfSharesOutstanding",
        10,
        (ifrs_instance._CLS, ifrs_instance._ORD),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
    )
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.NOT_CORROBORATED


def test_a_positive_treasury_amount_is_refused() -> None:
    instance = ry()
    for component, amount in ((ifrs_instance._ISSUED, 100), (ifrs_instance._TREASURY, 5)):
        instance.money(
            "Equity",
            amount,
            (ifrs_instance._CLS, "ifrs-full:OtherEquitySecuritiesMember"),
            (ifrs_instance._CMP, component),
        )
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CONFLICTING


def test_two_values_for_one_fact_are_refused() -> None:
    instance = ry()
    instance.money("Equity", 146_071 * ifrs_instance._M)
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CONFLICTING


def test_owners_equity_that_disagrees_with_total_less_non_controlling_is_refused() -> None:
    instance = ry()
    instance.money("EquityAttributableToOwnersOfParent", 146_013 * ifrs_instance._M, ("ifrs-full:SomeAxis", "x:M"))
    # A fact with an extra dimension is not the owners' total, so the stated total still reconciles.
    assert isinstance(parse_ifrs_equity(instance.render()), IfrsEquityEvidence)
    wrong = Instance()
    wrong.money("Equity", 1_000)
    wrong.money("EquityAttributableToOwnersOfParent", 999)
    assert parse_ifrs_equity(wrong.render()) is IfrsEquityRefusal.OWNERS_MISMATCH


def test_capital_stated_without_a_class_is_refused() -> None:
    instance = ry()
    instance.money("Equity", 1, (ifrs_instance._CMP, ifrs_instance._ISSUED))
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS


def test_only_the_ordinary_class_count_is_used_never_an_undimensioned_count() -> None:
    instance = td()
    result = _evidence(instance)
    assert result.ordinary_shares == 1_623_650_000
    bare = Instance()
    bare.money("Equity", 1_000)
    bare.money("Equity", 400, (ifrs_instance._CLS, ifrs_instance._ORD), (ifrs_instance._CMP, ifrs_instance._ISSUED))
    bare.money("Equity", 600, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    bare.shares("NumberOfSharesOutstanding", 10)
    assert parse_ifrs_equity(bare.render()) is IfrsEquityRefusal.NO_ORDINARY_COUNT


def test_a_second_currency_fact_is_not_used() -> None:
    instance = ry()
    instance.money(
        "Equity",
        1_000_000_000,
        (ifrs_instance._CLS, ifrs_instance._PREF),
        (ifrs_instance._CMP, ifrs_instance._ISSUED),
        unit="usd",
    )
    result = _evidence(instance)
    assert result.non_ordinary_capital == 12_201 * ifrs_instance._M


def test_a_context_with_a_typed_member_is_ignored() -> None:
    instance = ry()
    typed = (
        '<context id="t"><entity><identifier scheme="s">1</identifier><segment>'
        '<xbrldi:typedMember dimension="x:Axis"><v xmlns="urn:x">1</v></xbrldi:typedMember>'
        "</segment></entity><period><instant>2026-10-31</instant></period></context>"
    )
    instance.raw(typed)
    instance.raw('<ifrs-full:Equity contextRef="t" unitRef="cad">999</ifrs-full:Equity>')
    assert isinstance(parse_ifrs_equity(instance.render()), IfrsEquityEvidence)


def test_a_document_with_a_doctype_or_entity_is_refused() -> None:
    bomb = td().render(prefix='<!DOCTYPE x [<!ENTITY a "aaaa">]>')
    assert parse_ifrs_equity(bomb) is IfrsEquityRefusal.UNREADABLE
    assert parse_ifrs_equity(b"<not-xml") is IfrsEquityRefusal.UNREADABLE


def test_no_period_end_is_refused() -> None:
    assert parse_ifrs_equity(td().render(with_doc_end=False)) is IfrsEquityRefusal.NO_PERIOD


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


def test_instance_read_uses_the_larger_instance_limits_and_the_index_the_document_limits() -> None:
    seen: list[tuple[str, float, int]] = []

    def fake_read(url: str, *, timeout_seconds: float, max_bytes: int, **_ignored: object) -> str:
        seen.append((url, timeout_seconds, max_bytes))
        return ""

    policy = FilingReaderPolicy()
    base = "https://www.sec.gov/Archives/edgar/data/1/000000000000000001/"
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("investment_analysis_engine.data.sec_edgar.filing_instance.read_bounded", fake_read)
        fetch_instance_text(
            base + "index.json", headers={}, policy=policy, not_found=ProviderFailureKind.NO_DATA, provider_id="p"
        )
        fetch_instance_text(
            base + "a_htm.xml", headers={}, policy=policy, not_found=ProviderFailureKind.NO_DATA, provider_id="p"
        )
    assert seen[0][1:] == (policy.timeout_seconds, policy.max_index_bytes)
    assert seen[1][1:] == (policy.instance_timeout_seconds, policy.max_instance_bytes)
    assert policy.max_instance_bytes > policy.max_index_bytes


def test_a_share_unit_written_without_a_prefix_is_read() -> None:
    document = td().render().replace(b"<measure>xbrli:shares</measure>", b"<measure>shares</measure>")
    result = parse_ifrs_equity(document)
    assert isinstance(result, IfrsEquityEvidence)
    assert result.ordinary_shares == 1_623_650_000


def test_a_positive_treasury_amount_is_not_used_when_the_class_states_its_outstanding_capital() -> None:
    document = ry().render().replace(b">-53000000<", b">53000000<")
    assert b">53000000<" in document
    result = parse_ifrs_equity(document)
    assert isinstance(result, IfrsEquityEvidence)
    assert result.non_ordinary_capital == 12_201 * ifrs_instance._M


def test_a_convenience_translation_of_total_equity_is_left_out() -> None:
    instance = td()
    instance.raw('<ifrs-full:Revenue contextRef="d" unitRef="cad">1</ifrs-full:Revenue>')
    instance.money("Equity", 90_000 * ifrs_instance._M, unit="usd")

    result = _evidence(instance)

    assert result.currency == "CAD"
    assert result.owners_equity == 125_173 * ifrs_instance._M


def _one_class_filer(
    *, par: str | None = "10", issued: int = 25_932_500_000, extra: tuple[str, str] | None = None
) -> Instance:
    """A company with one share class that states its capital without a class (synthetic round figures)."""
    instance = Instance()
    instance.money("Equity", 5_400_000_000_000)
    instance.money("EquityAttributableToOwnersOfParent", 5_360_000_000_000)
    instance.money("Equity", 40_000_000_000, (ifrs_instance._CMP, "ifrs-full:NoncontrollingInterestsMember"))
    instance.money("Equity", 259_325_300_000, (ifrs_instance._CMP, ifrs_instance._ISSUED))
    instance.money("Equity", 0, (ifrs_instance._CMP, ifrs_instance._TREASURY))
    instance.money("Equity", 5_000_000_000_000, (ifrs_instance._CMP, "ifrs-full:RetainedEarningsMember"))
    ref = instance._context(())
    instance.raw(
        f'<ifrs-full:IssuedCapital contextRef="{ref}" unitRef="cad" decimals="-5">259325300000'
        "</ifrs-full:IssuedCapital>"
        f'<ifrs-full:NumberOfSharesIssuedAndFullyPaid contextRef="{ref}" unitRef="shares" decimals="-5">{issued}'
        "</ifrs-full:NumberOfSharesIssuedAndFullyPaid>"
    )
    if par is not None:
        instance.raw(
            '<unit id="cadps"><divide><unitNumerator><measure>iso4217:CAD</measure></unitNumerator>'
            "<unitDenominator><measure>xbrli:shares</measure></unitDenominator></divide></unit>"
            f'<ifrs-full:ParValuePerShare contextRef="{ref}" unitRef="cadps">{par}</ifrs-full:ParValuePerShare>'
        )
    instance.shares("NumberOfSharesOutstanding", issued, (ifrs_instance._CMP, ifrs_instance._ISSUED))
    instance.shares(
        "NumberOfSharesOutstanding", 5_313_600_000, (ifrs_instance._CLS, "ifrs-full:AmericanDepositorySharesMember")
    )
    instance.shares(
        "NumberOfSharesOutstanding", 1_062_700_000, (ifrs_instance._CLS, "tsm:AmericanDepositarySharesMember")
    )
    if extra is not None:
        concept, member = extra
        instance.money(concept, 1_000, *([(ifrs_instance._CLS, member)] if member else []))
    return instance


def test_a_company_with_one_share_class_gives_owners_equity_over_its_shares() -> None:
    result = _evidence(_one_class_filer())

    assert result.one_class
    assert result.owners_equity == 5_360_000_000_000
    assert result.non_ordinary_capital == 0
    assert result.ordinary_shares == 25_932_500_000
    assert ("ParValuePerShare", Decimal(10)) in result.lines


@pytest.mark.parametrize(
    "instance",
    [
        pytest.param(_one_class_filer(par=None), id="no par value"),
        pytest.param(_one_class_filer(par="5"), id="par value times shares is not the share capital"),
        pytest.param(_one_class_filer(extra=("Equity", ifrs_instance._PREF)), id="a preference class is named"),
        pytest.param(_one_class_filer(extra=("PreferenceShares", "")), id="preferred shares are stated"),
    ],
)
def test_capital_without_a_class_stays_unreadable_without_proof_of_one_class(instance: Instance) -> None:
    assert parse_ifrs_equity(instance.render()) is IfrsEquityRefusal.CAPITAL_NOT_BY_CLASS
