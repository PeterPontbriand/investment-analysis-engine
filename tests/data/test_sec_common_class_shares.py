"""The common shares of a company whose filings state a count for each class only. Every figure is made up."""

from datetime import date
from typing import Any
from xml.etree.ElementTree import Element  # noqa: S405 - a type only; nothing is parsed here

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.financial.facts import (
    COVER_PAGE_BASIS,
    FinancialFactRequest,
    FinancialField,
    InstantSeriesRequest,
    ProviderFact,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind
from investment_analysis_engine.data.sec_edgar.common_class_shares_instance import (
    COVER_CONCEPT,
    YEAR_END_CONCEPT,
    read_class_shares_at,
    read_cover_class_shares,
)
from investment_analysis_engine.data.sec_edgar.filing_instance import parse_instance
from investment_analysis_engine.data.sec_edgar.financial_facts import (
    SEC_COVER_PAGE_CLASS_SHARES_FIELD,
    SEC_PROVIDER_ID,
    SecEdgarFinancialFactsAdapter,
)
from investment_analysis_engine.data.sec_edgar.instant_series import SEC_CLASS_COMMON_SHARES_FIELD
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputResolver
from tests._sec_instants import NOW
from tests._us_gaap_instance import CLASS_AXIS, UsGaapInstance, serve_us_gaap
from tests.data.test_instant_series import _NEW, _document, _fetcher, _row

DAY = date(2025, 12, 31)
A, B = "us-gaap:CommonClassAMember", "us-gaap:CommonClassBMember"
WHOLE = "us-gaap:CommonStockMember"
COVER_DAY = "2026-02-10"


def _root(*counts: tuple[str, float], cover: bool = False) -> Element:
    root = parse_instance(_instance(*counts, cover=cover).render())
    assert root is not None
    return root


def _instance(*counts: tuple[str, float], cover: bool = False) -> UsGaapInstance:
    instance = UsGaapInstance()
    for member, count in counts:
        if cover:
            instance.fact(COVER_CONCEPT, count, (CLASS_AXIS, member), unit="shares", instant=COVER_DAY, prefix="dei")
        else:
            instance.fact(YEAR_END_CONCEPT, count, (CLASS_AXIS, member), unit="shares")
    return instance


def test_the_counts_of_the_classes_are_added() -> None:
    found = read_class_shares_at(_root((A, 2_000), (B, 300), ("us-gaap:SeriesAPreferredStockMember", 9)), DAY)
    assert found is not None
    assert (found.day, int(found.total)) == (DAY, 2_300)
    assert dict(found.classes) == {"CommonClassAMember": 2_000, "CommonClassBMember": 300}


def test_common_stock_beside_one_other_class_is_a_class_of_its_own() -> None:
    found = read_class_shares_at(_root((WHOLE, 2_000), (B, 300)), DAY)
    assert found is not None
    assert found.total == 2_300


def test_common_stock_that_repeats_the_classes_is_not_added_again() -> None:
    found = read_class_shares_at(_root((WHOLE, 2_300), (A, 2_000), (B, 300)), DAY)
    assert found is not None
    assert found.total == 2_300


@pytest.mark.parametrize(
    "counts",
    [((A, 2_000),), ((A, 2_000), (B, 0)), ((A, 2_000), (A, 2_001), (B, 300)), ((A, -2_000), (B, 300))],
    ids=["one_class", "an_empty_class", "two_counts_for_one_class", "a_negative_count"],
)
def test_counts_that_are_not_certain_are_not_added(counts: tuple[tuple[str, float], ...]) -> None:
    assert read_class_shares_at(_root(*counts), DAY) is None


def test_a_count_for_the_whole_company_or_of_another_day_is_not_replaced() -> None:
    whole = _instance((A, 2_000), (B, 300)).fact(YEAR_END_CONCEPT, 2_300, unit="shares")
    root = parse_instance(whole.render())
    assert root is not None
    assert read_class_shares_at(root, DAY) is None
    assert read_class_shares_at(_root((A, 2_000), (B, 300)), date(2024, 12, 31)) is None


def test_cover_counts_are_added_only_when_they_share_one_date() -> None:
    found = read_cover_class_shares(_root((A, 2_010), (B, 290), cover=True))
    assert found is not None
    assert (found.day.isoformat(), int(found.total)) == (COVER_DAY, 2_300)

    split = _instance((A, 2_010), cover=True).fact(
        COVER_CONCEPT, 290, (CLASS_AXIS, B), unit="shares", instant="2026-02-11", prefix="dei"
    )
    root = parse_instance(split.render())
    assert root is not None
    assert read_cover_class_shares(root) is None


def _adapter(instance: UsGaapInstance, *, one_eps: bool = True) -> SecEdgarFinancialFactsAdapter:
    """Return the adapter of a company with no share count of its own and, when ``one_eps``, one diluted EPS."""
    equity = _row("2025-12-31", 75_000.0, _NEW)
    concepts: dict[str, Any] = {"StockholdersEquity": [("USD", [equity])], "CommonStockValue": [("USD", [equity])]}
    if one_eps:
        eps = _row("2025-12-31", 5.0, _NEW) | {"start": "2025-01-01"}
        concepts["EarningsPerShareDiluted"] = [("USD/shares", [eps])]
    facts, submissions = _document(concepts)
    recent = submissions["filings"]["recent"]
    recent["reportDate"] = [f"{int(item[11:13]) + 1999}-12-31" for item in recent["accessionNumber"]]
    return SecEdgarFinancialFactsAdapter(
        json_fetcher=_fetcher(facts, submissions),
        clock=lambda: NOW,
        user_agent="Synthetic test",
        instance_fetcher=serve_us_gaap(instance),
    )


def _count(adapter: SecEdgarFinancialFactsAdapter, basis: str = "fiscal_year_end") -> tuple[ProviderFact, ...]:
    return adapter.fetch_facts(
        FinancialFactRequest(
            FinancialSubjectKind.SECURITY,
            "SYN",
            FinancialField.COMMON_SHARES_OUTSTANDING,
            SEC_PROVIDER_ID,
            basis=basis,
        ),
        effective_as_of=NOW,
    )


def test_the_year_end_count_keeps_each_class_as_a_source() -> None:
    (fact,) = _count(_adapter(_instance((A, 2_000), (B, 300))))
    assert (fact.value, fact.provider_field) == (2_300, SEC_CLASS_COMMON_SHARES_FIELD)
    assert f"accession={_NEW}" in fact.notes
    assert [source.value for source in fact.source_facts] == [2_000, 300]
    assert fact.available_at is not None
    assert fact.available_at.date().isoformat() == "2026-02-20"


def test_the_classes_are_not_added_without_one_eps_for_the_company() -> None:
    assert _count(_adapter(_instance((A, 2_000), (B, 300)), one_eps=False)) == ()


def test_the_cover_count_of_the_classes_is_dated_the_day_of_the_cover() -> None:
    (fact,) = _count(_adapter(_instance((A, 2_010), (B, 290), cover=True)), COVER_PAGE_BASIS)
    assert (fact.value, fact.provider_field) == (2_300, SEC_COVER_PAGE_CLASS_SHARES_FIELD)
    assert fact.observation_period_end is not None
    assert fact.observation_period_end.date().isoformat() == COVER_DAY


def test_book_value_per_share_rests_on_the_classes_together() -> None:
    resolver = GrahamNumberInputResolver(provider=_adapter(_instance((A, 2_000), (B, 300))), clock=lambda: NOW)
    result = resolver.resolve_bvps(
        FinancialFactRequest(FinancialSubjectKind.SECURITY, "SYN", FinancialField.BVPS, SEC_PROVIDER_ID),
        use_cache=False,
    )
    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(75_000 / 2_300)


def test_the_share_series_of_past_year_ends_adds_the_classes() -> None:
    adapter = _adapter(_instance((A, 2_000), (B, 300)))
    with adapter.analysis_scope(subject_id="SYN", provider_id=SEC_PROVIDER_ID, as_of=None):
        result = adapter.fetch_instant_series(
            InstantSeriesRequest("SYN", FinancialField.COMMON_SHARES_OUTSTANDING, SEC_PROVIDER_ID, (DAY,)),
            effective_as_of=NOW,
        )
    assert [fact.value for fact in result.facts] == [2_300]
