"""The total-equity field: its concept in each taxonomy and its place among the balance-sheet fields."""

from investment_analysis_engine.data.financial.facts import INSTANT_SERIES_FIELDS, FinancialField
from investment_analysis_engine.data.sec_edgar.instant_series import IFRS_CONCEPTS, US_GAAP_CONCEPTS


def test_total_equity_is_an_instant_field_with_one_concept_in_each_taxonomy() -> None:
    """Total equity includes the noncontrolling interest, so it is the concept that states that sum."""
    assert FinancialField.TOTAL_EQUITY in INSTANT_SERIES_FIELDS
    assert US_GAAP_CONCEPTS[FinancialField.TOTAL_EQUITY] == (
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
    )
    assert IFRS_CONCEPTS[FinancialField.TOTAL_EQUITY] == ("Equity",)
