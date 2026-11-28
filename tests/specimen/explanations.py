"""The specimen's explanations: a deterministic calculation with no provider never has an unavailable result."""

from types import MappingProxyType
from typing import Final

from investment_analysis_engine.reporting.explanations import ExplanationCase, StrategyExplanations
from tests.specimen.analyzer import SpecimenResult

EXPLANATIONS: Final = StrategyExplanations(
    inputs=MappingProxyType({}),
    general_needs="The specimen scales a value by a multiplier.",
    cases=MappingProxyType({}),
    declared=frozenset(),
)


def explanation_case(result: SpecimenResult) -> ExplanationCase | None:
    """Return ``None``: every specimen run has a number."""
    del result
    return None
