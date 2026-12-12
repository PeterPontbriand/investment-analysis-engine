"""The reviewed Altman Z-Score Golden-Suite cases and their production arguments.

The expected values were computed independently of the calculation, from the captured Company Facts of each issuer.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.evaluation.fixtures.sec_edgar_statements import (
    STATEMENTS_DUKE_FIXTURE_ID,
    STATEMENTS_PROLOGIS_FIXTURE_ID,
    STATEMENTS_SAP_FIXTURE_ID,
)
from investment_analysis_engine.evaluation.models import (
    Case,
    DomainOutcomeExpectation,
    Expectation,
    NumericalExpectation,
)
from investment_analysis_engine.strategies.altman.tool import AltmanToolArguments
from investment_analysis_engine.tool_dispatch.tool_names import ToolName

ALTMAN_AS_OF: Final = datetime(2026, 4, 1, tzinfo=UTC)
"""A boundary after the fiscal 2025 annual reports of all three issuers were filed (by 2026-02-27)."""

ALT_01: Final = Case(
    case_id="ALT-01",
    description=(
        "Proves a Z'' score in the distress zone from Duke Energy's captured statements: a utility is not a "
        "manufacturer, so the non-manufacturer model applies, and its total liabilities are the balance-sheet total "
        "less total equity because the filing tags no liabilities total."
    ),
    task="Analyze Duke Energy's Altman Z-Score for fiscal 2025.",
    tool=ToolName.ANALYZE_ALTMAN,
    fixture_ids=(STATEMENTS_DUKE_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(
            NumericalExpectation(field_path="altman.score.value", expected_value=0.4543, absolute_tolerance=0.001),
        ),
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),
            DomainOutcomeExpectation(field_path="altman.model", expected_value="z_double_prime"),
            DomainOutcomeExpectation(field_path="altman.zone", expected_value="distress"),
            DomainOutcomeExpectation(field_path="anchor.accession", expected_value="0001326160-26-000014"),
        ),
    ),
    tags=("altman", "z_double_prime", "distress", "sec_edgar"),
)

ALT_02: Final = Case(
    case_id="ALT-02",
    description=(
        "Proves a Z'' score in the safe zone from SAP's captured IFRS statements: the filer reports in euros, and "
        "its total equity comes from the IFRS equity concept."
    ),
    task="Analyze SAP's Altman Z-Score for fiscal 2025.",
    tool=ToolName.ANALYZE_ALTMAN,
    fixture_ids=(STATEMENTS_SAP_FIXTURE_ID,),
    expectation=Expectation(
        numerical_expectations=(
            NumericalExpectation(field_path="altman.score.value", expected_value=5.2483, absolute_tolerance=0.001),
        ),
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="ok"),
            DomainOutcomeExpectation(field_path="altman.model", expected_value="z_double_prime"),
            DomainOutcomeExpectation(field_path="altman.zone", expected_value="safe"),
            DomainOutcomeExpectation(field_path="anchor.accession", expected_value="0001104659-26-020058"),
        ),
    ),
    tags=("altman", "z_double_prime", "ifrs", "sec_edgar"),
)

ALT_03: Final = Case(
    case_id="ALT-03",
    description=(
        "Proves that the Altman Z-Score refuses a financial issuer: Prologis has an industry class of financial, "
        "so the result is not applicable and holds no score."
    ),
    task="Analyze Prologis's Altman Z-Score for fiscal 2025.",
    tool=ToolName.ANALYZE_ALTMAN,
    fixture_ids=(STATEMENTS_PROLOGIS_FIXTURE_ID,),
    expectation=Expectation(
        domain_outcome_expectations=(
            DomainOutcomeExpectation(field_path="execution_status", expected_value="not_applicable"),
            DomainOutcomeExpectation(field_path="industry_class", expected_value="financial"),
        ),
    ),
    tags=("altman", "not_applicable", "sec_edgar"),
)

ALTMAN_CASES: Final[tuple[Case, ...]] = (ALT_01, ALT_02, ALT_03)

ALTMAN_ARGUMENTS: Final[Mapping[str, AltmanToolArguments]] = MappingProxyType(
    {
        "ALT-01": AltmanToolArguments(ticker="DUK", as_of=ALTMAN_AS_OF),
        "ALT-02": AltmanToolArguments(ticker="SAP", as_of=ALTMAN_AS_OF),
        "ALT-03": AltmanToolArguments(ticker="PLD", as_of=ALTMAN_AS_OF),
    }
)
"""The reviewed production arguments of each Altman Z-Score case, keyed by case id."""

__all__ = ["ALTMAN_ARGUMENTS", "ALTMAN_CASES", "ALT_01", "ALT_02", "ALT_03"]
