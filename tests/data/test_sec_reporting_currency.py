"""A filing's convenience translation is left out, and its reporting currency stays."""

from datetime import date
from typing import Any

import pytest

from investment_analysis_engine.analysis.shared.anchor_filing import (
    PER_ORDINARY_SHARE_WARNING,
    AnchorFilingEvidence,
    per_ordinary_share_warnings,
)
from investment_analysis_engine.data.sec_edgar.reporting_currency import (
    currency_of,
    drop_convenience_translations,
    reporting_currency,
)


def _item(accession: str, year: int, value: float) -> dict[str, Any]:
    return {"accn": accession, "start": f"{year}-01-01", "end": f"{year}-12-31", "val": value}


def _facts(**concepts: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {"cik": 1, "facts": {"ifrs-full": {name: {"units": units} for name, units in concepts.items()}}}


def _units(document: Any, concept: str) -> dict[str, list[float]]:  # noqa: ANN401
    return {
        unit: [item["val"] for item in items]
        for unit, items in document["facts"]["ifrs-full"][concept]["units"].items()
    }


def test_the_translated_latest_year_is_left_out() -> None:
    served = _facts(
        Eps={
            "TWD/shares": [_item("a", 2023, 32.85), _item("a", 2024, 44.67)],
            "USD/shares": [_item("a", 2024, 1.36)],
        },
        Assets={"TWD": [_item("a", 2024, 6000.0)], "USD": [_item("a", 2024, 200.0)]},
    )

    read = drop_convenience_translations(served)

    assert _units(read, "Eps") == {"TWD/shares": [32.85, 44.67], "USD/shares": []}
    assert _units(read, "Assets") == {"TWD": [6000.0], "USD": []}
    assert _units(served, "Eps")["USD/shares"] == [1.36]


def test_an_amount_stated_only_in_another_currency_stays() -> None:
    served = _facts(
        Eps={"TWD/shares": [_item("a", 2023, 1.0), _item("a", 2024, 2.0)]},
        Notes={"USD": [_item("a", 2024, 500.0)]},
    )

    assert drop_convenience_translations(served) is served


def test_two_currencies_that_cover_the_same_periods_both_stay() -> None:
    served = _facts(Eps={"TWD/shares": [_item("a", 2024, 44.67)], "USD/shares": [_item("a", 2024, 1.36)]})

    assert drop_convenience_translations(served) is served


def test_each_filing_has_its_own_reporting_currency() -> None:
    served = _facts(
        Eps={
            "USD/shares": [_item("b", 2021, 3.0), _item("b", 2022, 4.0)],
            "TWD/shares": [_item("a", 2023, 1.0), _item("a", 2024, 2.0), _item("b", 2022, 120.0)],
        }
    )

    read = drop_convenience_translations(served)

    assert _units(read, "Eps") == {"USD/shares": [3.0, 4.0], "TWD/shares": [1.0, 2.0]}


@pytest.mark.parametrize(
    ("unit", "expected"),
    [("TWD", "TWD"), ("TWD/shares", "TWD"), ("iso4217:CAD", "CAD"), ("shares", None), ("pure", None), ("", None)],
)
def test_only_a_currency_unit_has_a_currency(unit: str, expected: str | None) -> None:
    assert currency_of(unit) == expected


def test_no_currency_is_named_without_amounts() -> None:
    assert reporting_currency([]) is None


@pytest.mark.parametrize(("form", "warned"), [("20-F", True), ("20-F/A", True), ("40-F", False), ("10-K", False)])
def test_only_a_twenty_f_filer_is_told_the_figures_are_per_ordinary_share(form: str, warned: bool) -> None:
    evidence = AnchorFilingEvidence(
        year_end=date(2025, 12, 31),
        form=form,
        accession="a",
        filing_date=date(2026, 4, 1),
        next_report_due=date(2027, 5, 1),
        stale=False,
    )

    assert per_ordinary_share_warnings(evidence) == ((PER_ORDINARY_SHARE_WARNING,) if warned else ())
    assert per_ordinary_share_warnings(None) == ()
