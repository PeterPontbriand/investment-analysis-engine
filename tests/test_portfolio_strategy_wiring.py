"""Every portfolio strategy descriptor has every piece the family requires.

The checks mirror the instrument strategies' conformance tests for the closed tuple ``PORTFOLIO_STRATEGIES``: unique
identifiers, a glossary term for the strategy and each of its cells and codes, a published schema, a shipped settings
file, a user guide, a registered command and an analyzer that declares its result and configuration types.
"""

from __future__ import annotations

import pytest
import typer
from pydantic import BaseModel

from investment_analysis_engine.analysis.base_portfolio_analyzer import portfolio_analyzer_types
from investment_analysis_engine.cli import app
from investment_analysis_engine.core.package_root import PACKAGE_ROOT
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaAnalyzer, PortfolioBetaResult
from investment_analysis_engine.strategy_wiring import (
    PORTFOLIO_BETA,
    PORTFOLIO_STRATEGIES,
    STRATEGIES,
    PortfolioStrategyDescriptor,
)
from scripts import strategy_conformance as conformance
from scripts.generate_schemas import SCHEMA_DIRECTORY, schema_text
from scripts.repository_root import REPOSITORY_ROOT

_ANALYZERS = {PORTFOLIO_BETA.method_id: PortfolioBetaAnalyzer}


def test_the_tuple_is_a_closed_literal_of_module_constants() -> None:
    assert conformance.closed_tuple_gaps(PACKAGE_ROOT / "strategy_wiring.py", ["PORTFOLIO_STRATEGIES"]) == []
    assert PORTFOLIO_STRATEGIES == (PORTFOLIO_BETA,)


def test_identifiers_do_not_collide_with_each_other_or_with_an_instrument_strategy() -> None:
    portfolio = [*PORTFOLIO_STRATEGIES]
    instrument = list(STRATEGIES)
    for field in ("analysis_id", "method_id", "alias"):
        values = [getattr(item, field) for item in (*portfolio, *instrument)]
        assert len(set(values)) == len(values), field


@pytest.mark.parametrize("descriptor", PORTFOLIO_STRATEGIES, ids=lambda item: item.alias)
def test_the_descriptor_names_served_terms_a_schema_a_guide_and_a_command(
    descriptor: PortfolioStrategyDescriptor,
) -> None:
    known = conformance.served_term_ids(REPOSITORY_ROOT)
    assert descriptor.term in known
    assert set(descriptor.headline_terms.values()) <= known
    assert {term for table in descriptor.code_terms.values() for term in table.values()} <= known
    schema = SCHEMA_DIRECTORY / f"{descriptor.alias}.schema.json"
    assert schema.read_bytes() == schema_text(descriptor.json_envelope).encode("utf-8")
    guide = REPOSITORY_ROOT / "docs" / "user" / "strategies" / f"{descriptor.alias.upper().replace('-', '_')}.md"
    assert conformance.design_decision_gaps(guide.read_text(encoding="utf-8")) == []
    glossary = (REPOSITORY_ROOT / "docs" / "user" / "GLOSSARY.md").read_text(encoding="utf-8")
    assert f"strategies/{guide.name}#design-decisions" in glossary
    commands = typer.main.get_command(app).commands  # type: ignore[attr-defined]
    assert descriptor.alias in commands


@pytest.mark.parametrize("descriptor", PORTFOLIO_STRATEGIES, ids=lambda item: item.alias)
def test_the_models_are_frozen_and_the_analyzer_declares_its_types(descriptor: PortfolioStrategyDescriptor) -> None:
    for model in (descriptor.settings_type, descriptor.behavior.selection_type):
        assert issubclass(model, BaseModel)
        assert model.model_config.get("frozen") is True
        assert model.model_config.get("extra") == "forbid"
    assert descriptor.behavior.result_type is PortfolioBetaResult
    types = portfolio_analyzer_types(_ANALYZERS[descriptor.method_id])
    assert types is not None
    assert types[0] is descriptor.behavior.result_type
