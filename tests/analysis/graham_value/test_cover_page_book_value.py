"""Book value per share of a company whose report states no share count at its year-end, as Walmart's does.

Every figure is made up.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.data.financial.facts import (
    COVER_PAGE_BASIS,
    FinancialFactRequest,
    FinancialField,
    FinancialUnit,
    ProviderFact,
)
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind, PeriodKind
from investment_analysis_engine.data.financial.resolver import InputResolutionResult
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputResolver

NOW = datetime(2026, 8, 23, 16, tzinfo=UTC)
YEAR_END = datetime(2025, 12, 31, 23, 59, 59, 999999, tzinfo=UTC)


class _Filing:
    """A report with equity, zero preferred shares and no intangible assets, and the counts it is given."""

    def __init__(self, *, year_end: tuple[float, datetime] | None, cover: tuple[float, datetime] | None) -> None:
        self._counts = {"fiscal_year_end": year_end, COVER_PAGE_BASIS: cover}
        self.count_bases: list[str | None] = []

    def fetch_facts(self, request: FinancialFactRequest, *, effective_as_of: datetime) -> tuple[ProviderFact, ...]:  # noqa: ARG002
        """Answer from the made-up report."""
        name = request.field_name
        if name is FinancialField.COMMON_SHARES_OUTSTANDING:
            self.count_bases.append(request.basis)
            count = self._counts[request.basis or ""]
            return () if count is None else (_fact(request, *count, FinancialUnit.SHARES),)
        if name is FinancialField.PREFERRED_SHARES_OUTSTANDING:
            return (_fact(request, 0.0, YEAR_END, FinancialUnit.SHARES),)
        if name in {FinancialField.STOCKHOLDERS_EQUITY, FinancialField.INTANGIBLE_ASSETS}:
            value = 900.0 if name is FinancialField.STOCKHOLDERS_EQUITY else 0.0
            return (_fact(request, value, YEAR_END, FinancialUnit.CURRENCY, currency="USD"),)
        return ()


def _fact(
    request: FinancialFactRequest, value: float, day: datetime, units: FinancialUnit, **more: Any
) -> ProviderFact:
    return ProviderFact(
        FinancialSubjectKind.SECURITY,
        "SYN",
        request.field_name,
        value,
        units,
        SEC_PROVIDER_ID,
        "us-gaap:Synthetic",
        NOW,
        basis=request.basis,
        observation_period_end=day,
        available_at=datetime(2026, 2, 20, tzinfo=UTC),
        period_kind=PeriodKind.INSTANT,
        notes=("accession=0000000001-26-000001",),
        **more,
    )


def _bvps(filing: _Filing) -> InputResolutionResult:
    request = FinancialFactRequest(FinancialSubjectKind.SECURITY, "SYN", FinancialField.BVPS, SEC_PROVIDER_ID)
    return GrahamNumberInputResolver(provider=filing, clock=lambda: NOW).resolve_bvps(request, use_cache=False)


def test_the_cover_count_stands_in_and_the_result_gives_its_date() -> None:
    result = _bvps(_Filing(year_end=None, cover=(300.0, YEAR_END + timedelta(days=50))))
    assert result.status is CalculationStatus.OK
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(3.0)
    assert any("2026-02-19" in note for note in result.resolved_input.notes)


def test_a_year_end_count_is_used_without_reading_the_cover() -> None:
    filing = _Filing(year_end=(450.0, YEAR_END), cover=(300.0, YEAR_END + timedelta(days=50)))
    result = _bvps(filing)
    assert result.resolved_input is not None
    assert result.resolved_input.value == pytest.approx(2.0)
    assert filing.count_bases == ["fiscal_year_end"]


@pytest.mark.parametrize("days", [-10, 400], ids=["before_the_year_end", "more_than_half_a_year_later"])
def test_a_cover_count_far_from_the_year_end_is_not_used(days: int) -> None:
    result = _bvps(_Filing(year_end=None, cover=(300.0, YEAR_END + timedelta(days=days))))
    assert result.status is CalculationStatus.INPUT_UNAVAILABLE
