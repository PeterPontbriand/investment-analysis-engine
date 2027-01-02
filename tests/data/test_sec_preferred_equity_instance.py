"""The company's own preferred shares, read from the instance of a filing. Every amount is made up."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal

import pytest

from investment_analysis_engine.data.sec_edgar.preferred_equity_instance import (
    PreferredShareReading,
    read_preferred_shares,
)
from tests._us_gaap_instance import CLASS_AXIS, UsGaapInstance

LIQUIDATION = "PreferredStockLiquidationPreferenceValue"
PLAIN = "PreferredStockValue"
WITH_PAID_IN = "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount"
OUTSTANDING = "PreferredStockSharesOutstanding"
ISSUED = "PreferredStockSharesIssued"
AUTHORIZED = "PreferredStockSharesAuthorized"
PAR = "PreferredStockParOrStatedValuePerShare"
A = "us-gaap:SeriesAPreferredStockMember"
B = "us-gaap:SeriesBPreferredStockMember"
CONVERTIBLE = "us-gaap:ConvertiblePreferredStockMember"
PREFERRED = "us-gaap:PreferredStockMember"


def _read(build: Callable[[UsGaapInstance], object]) -> PreferredShareReading:
    instance = UsGaapInstance()
    build(instance)
    return read_preferred_shares(instance.render(), period_end=date(2025, 12, 31))


def _values(reading: PreferredShareReading) -> dict[str, Decimal]:
    return {name: amount.value for name, amount in reading.amounts.items()}


def test_one_class_gives_its_liquidation_preference_and_not_its_rounded_par_value() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(LIQUIDATION, 4_750_000_000, CONVERTIBLE, decimals="-6")
        # 4,750,000 shares of 1.00 rounded up to the million: above par, but by less than the rounding.
        instance.of_class(PLAIN, 5_000_000, CONVERTIBLE, decimals="-6")
        instance.of_class(OUTSTANDING, 4_750_000, CONVERTIBLE, unit="shares")
        instance.of_class(PAR, "1.00", CONVERTIBLE, unit="pershare")

    reading = _read(build)

    assert reading.outstanding is True
    assert _values(reading) == {LIQUIDATION: 4_750_000_000}
    assert reading.amounts[LIQUIDATION].classes == (("ConvertiblePreferredStockMember", Decimal(4_750_000_000)),)


def test_a_plain_amount_above_the_par_value_of_the_authorized_shares_is_whole() -> None:
    def build(instance: UsGaapInstance) -> None:
        for member, value, shares in ((A, 800_000_000, 600_000_000), (B, 0, 200_000_000)):
            instance.of_class(PLAIN, value, member, decimals="-6")
            instance.of_class(AUTHORIZED, shares, member, unit="shares")
            instance.of_class(PAR, 1, member, unit="pershare")
        # A price per share for a plan that holds the shares is not an amount of the company.
        instance.fact(
            "PreferredStockLiquidationPreference",
            "6.50",
            (CLASS_AXIS, A),
            ("us-gaap:RetirementPlanTypeAxis", "us-gaap:PensionPlansDefinedBenefitMember"),
            unit="pershare",
        )

    assert _values(_read(build)) == {PLAIN: 800_000_000}


@pytest.mark.parametrize("left_out", [PAR, OUTSTANDING])
def test_a_plain_amount_that_may_be_the_par_value_is_not_used(left_out: str) -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(PLAIN, 9_000, A)
        if left_out != PAR:
            instance.of_class(PAR, "0.01", A, unit="pershare")
        if left_out != OUTSTANDING:
            instance.of_class(OUTSTANDING, 500, A, unit="shares")

    reading = _read(build)

    assert reading.outstanding is True
    assert reading.amounts == {}


def test_series_are_added_and_a_kind_that_repeats_them_is_not_counted_twice() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(LIQUIDATION, 300, A)
        instance.of_class(LIQUIDATION, 200, B)
        instance.of_class(LIQUIDATION, 500, PREFERRED)

    reading = _read(build)

    assert _values(reading) == {LIQUIDATION: 500}
    assert [member for member, _ in reading.amounts[LIQUIDATION].classes] == [
        "SeriesAPreferredStockMember",
        "SeriesBPreferredStockMember",
    ]


@pytest.mark.parametrize(
    "amounts",
    [
        pytest.param(((A, 300), (B, 200), (PREFERRED, 400)), id="a kind that is not the total of its series"),
        pytest.param(((CONVERTIBLE, 300), (PREFERRED, 300)), id="two kinds that may be the same shares"),
        pytest.param(((A, 300), (A, 310)), id="two values for one class"),
        pytest.param(((A, 300), (B, -5)), id="a negative amount"),
    ],
)
def test_amounts_that_are_not_certain_are_not_used(amounts: tuple[tuple[str, int], ...]) -> None:
    def build(instance: UsGaapInstance) -> None:
        for member, value in amounts:
            instance.of_class(LIQUIDATION, value, member)

    reading = _read(build)

    assert reading.outstanding is True
    assert reading.amounts == {}


def test_a_liquidation_preference_that_leaves_out_a_series_with_shares_is_not_used() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(LIQUIDATION, 300, A)
        instance.of_class(OUTSTANDING, 3, A, unit="shares")
        instance.of_class(OUTSTANDING, 9, B, unit="shares")

    assert _read(build).amounts == {}


def test_a_liquidation_preference_below_the_balance_sheet_total_is_not_used() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(LIQUIDATION, 300, A)
        instance.fact(PLAIN, 900)

    assert _read(build).amounts == {}


def test_the_amount_with_paid_in_capital_is_read_beside_the_liquidation_preference() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(LIQUIDATION, 300, A)
        instance.of_class(WITH_PAID_IN, 290, A)

    assert _values(_read(build)) == {LIQUIDATION: 300, WITH_PAID_IN: 290}


def test_preferred_shares_of_a_subsidiary_are_not_the_companys() -> None:
    def build(instance: UsGaapInstance) -> None:
        entity = ("dei:LegalEntityAxis", "x:SubsidiaryMember")
        instance.fact(PLAIN, 169, (CLASS_AXIS, "x:FirstSeriesMember"), entity)
        instance.fact(ISSUED, 2, (CLASS_AXIS, "x:FirstSeriesMember"), entity, unit="shares")

    assert _read(build) == PreferredShareReading(outstanding=False)


def test_shares_issued_but_no_longer_outstanding_are_not_held() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.of_class(ISSUED, 7, A, unit="shares")
        instance.of_class(OUTSTANDING, 0, A, unit="shares")

    assert _read(build).outstanding is False


def test_other_dates_and_currencies_are_not_read() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.fact(LIQUIDATION, 300, (CLASS_AXIS, A), instant="2024-12-31")
        instance.fact(LIQUIDATION, 300, (CLASS_AXIS, A), unit="cad")

    assert _read(build) == PreferredShareReading()


def test_a_document_that_cannot_be_read_says_nothing() -> None:
    assert read_preferred_shares(b"<html", period_end=date(2025, 12, 31)) == PreferredShareReading()


def test_amounts_are_read_in_the_currency_of_the_companys_equity() -> None:
    instance = UsGaapInstance()
    instance.fact(LIQUIDATION, 300, (CLASS_AXIS, A), unit="cad")
    reading = read_preferred_shares(instance.render(), period_end=date(2025, 12, 31), currency="CAD")
    assert _values(reading) == {LIQUIDATION: 300}


def test_shares_that_are_only_authorized_are_no_preferred_shares() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.fact("Assets", 900)
        instance.of_class(AUTHORIZED, 50, PREFERRED, unit="shares")
        instance.of_class(PAR, 1, PREFERRED, unit="pershare")
        instance.fact("PaymentsForRepurchaseOfPreferredStockAndPreferenceStock", 0, start="2025-01-01")
        instance.fact(OUTSTANDING, 70, unit="shares", instant="2024-12-31")

    assert _read(build).none_at_year_end is True


def test_any_figure_about_preferred_shares_for_the_year_keeps_the_question_open() -> None:
    def dividends(instance: UsGaapInstance) -> None:
        instance.fact("DividendsPreferredStockCash", 12, start="2025-01-01")

    def equity_of_a_class(instance: UsGaapInstance) -> None:
        instance.of_class("StockholdersEquity", 500, PREFERRED)

    assert _read(dividends).none_at_year_end is False
    assert _read(equity_of_a_class).none_at_year_end is False


PRICE = "PreferredStockLiquidationPreference"
REDEMPTION = "PreferredStockRedemptionPricePerShare"
COMPONENT = ("us-gaap:StatementEquityComponentsAxis", "us-gaap:PreferredStockMember")


def _two_series(instance: UsGaapInstance, *, shares_of_b: int = 0) -> None:
    """A filing that rounds its preferred stock to zero and states what each share is owed."""
    for member, shares in ((A, 40_000), (B, shares_of_b)):
        instance.of_class(OUTSTANDING, shares, member, unit="shares")
        instance.of_class(PLAIN, 0, member, decimals="-6")
    instance.fact(PAR, 1, unit="pershare")
    instance.of_class(PRICE, 20_000, A, unit="pershare")


def test_a_liquidation_preference_per_share_is_multiplied_by_the_shares_of_each_series() -> None:
    def build(instance: UsGaapInstance) -> None:
        _two_series(instance, shares_of_b=10_000)
        instance.of_class(PRICE, 25_000, B, unit="pershare")

    reading = _read(build)

    assert _values(reading) == {PRICE: 1_050_000_000}
    assert reading.amounts[PRICE].classes == (
        ("SeriesAPreferredStockMember", Decimal(800_000_000)),
        ("SeriesBPreferredStockMember", Decimal(250_000_000)),
    )


def test_a_series_with_no_share_left_needs_no_price() -> None:
    assert _values(_read(_two_series)) == {PRICE: 800_000_000}


def test_a_series_with_shares_and_no_price_in_the_currency_gives_no_amount() -> None:
    def build(instance: UsGaapInstance) -> None:
        _two_series(instance, shares_of_b=10_000)
        instance.of_class(PRICE, 100_000, B, unit="cadpershare")

    reading = _read(build)

    assert reading.outstanding is True
    assert reading.amounts == {}


def test_a_total_of_shares_that_differs_from_the_series_gives_no_amount() -> None:
    def build(instance: UsGaapInstance) -> None:
        _two_series(instance)
        instance.fact(OUTSTANDING, 50_000, unit="shares")

    assert _read(build).amounts == {}


def test_two_prices_for_one_series_give_no_amount() -> None:
    def build(instance: UsGaapInstance) -> None:
        _two_series(instance)
        instance.of_class(PRICE, 21_000, A, unit="pershare")

    assert _read(build).amounts == {}


def test_one_price_covers_the_shares_of_the_company() -> None:
    def build(instance: UsGaapInstance) -> None:
        instance.fact(OUTSTANDING, 3_000, unit="shares").fact(PRICE, 50, unit="pershare")

    assert _values(_read(build)) == {PRICE: 150_000}


def _no_par(instance: UsGaapInstance, amount: int) -> None:
    """Two series in the preferred stock column of the equity statement, one of them redeemed in another currency."""
    instance.fact(PLAIN, amount)
    for member, unit in ((A, "pershare"), (B, "cadpershare")):
        instance.fact(OUTSTANDING, 1_000, (CLASS_AXIS, member), COMPONENT, unit="shares")
        instance.fact(REDEMPTION, 25, (CLASS_AXIS, member), COMPONENT, unit=unit)


def test_the_balance_sheet_amount_of_shares_with_no_par_value_is_whole() -> None:
    assert _values(_read(lambda instance: _no_par(instance, 49_000))) == {PLAIN: 49_000}


def test_a_token_amount_is_not_used_when_the_filing_states_no_par_value() -> None:
    assert _read(lambda instance: _no_par(instance, 2_000)).amounts == {}


def test_a_stated_par_value_keeps_the_par_value_rule() -> None:
    def build(instance: UsGaapInstance) -> None:
        _no_par(instance, 49_000)
        instance.fact(PAR, 25, unit="pershare")

    assert _read(build).amounts == {}
