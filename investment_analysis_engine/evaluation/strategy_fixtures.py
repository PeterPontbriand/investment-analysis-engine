"""The evaluation tier: each strategy's fixture composition paired with its core bundle.

``EVALUATION_STRATEGIES`` is the closed, statically declared tuple of strategy fixture compositions. Each
entry is built by ``pair_evaluation``, which takes a strategy's typed ``StrategyBehavior`` and its
``EvalComposition`` and ties them by dependency type, so pairing one strategy's composition with another
strategy's bundle fails ``mypy --strict``. Nothing here discovers or registers a composition: the lookup
below is a pure function of the declared tuples, and a descriptor without an entry fails closed.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.core.strategy_errors import UndeclaredStrategyError, describe, undeclared
from investment_analysis_engine.evaluation.fixture_context import (
    CONTEXT_FIXTURE_IDS,
    FixtureCompositionError,
    FixtureContext,
    FixtureRequirement,
    build_fixture_context,
    validate_clock,
)
from investment_analysis_engine.evaluation.models import Case
from investment_analysis_engine.strategies.altman.evaluation import FIXTURE_IDS as ALTMAN_FIXTURE_IDS
from investment_analysis_engine.strategies.altman.evaluation import REQUIREMENT as ALTMAN_REQUIREMENT
from investment_analysis_engine.strategies.altman.evaluation import SAMPLE_SELECTION as ALTMAN_SAMPLE_SELECTION
from investment_analysis_engine.strategies.altman.evaluation import compose as compose_altman
from investment_analysis_engine.strategies.fcf_growth.evaluation import FIXTURE_IDS as FCF_GROWTH_FIXTURE_IDS
from investment_analysis_engine.strategies.fcf_growth.evaluation import REQUIREMENT as FCF_GROWTH_REQUIREMENT
from investment_analysis_engine.strategies.fcf_growth.evaluation import SAMPLE_SELECTION as FCF_GROWTH_SAMPLE_SELECTION
from investment_analysis_engine.strategies.fcf_growth.evaluation import compose as compose_fcf_growth
from investment_analysis_engine.strategies.graham_growth.evaluation import FIXTURE_IDS as GRAHAM_GROWTH_FIXTURE_IDS
from investment_analysis_engine.strategies.graham_growth.evaluation import REQUIREMENT as GRAHAM_GROWTH_REQUIREMENT
from investment_analysis_engine.strategies.graham_growth.evaluation import (
    SAMPLE_SELECTION as GRAHAM_GROWTH_SAMPLE_SELECTION,
)
from investment_analysis_engine.strategies.graham_growth.evaluation import compose as compose_graham_growth
from investment_analysis_engine.strategies.graham_number.evaluation import FIXTURE_IDS as GRAHAM_NUMBER_FIXTURE_IDS
from investment_analysis_engine.strategies.graham_number.evaluation import REQUIREMENT as GRAHAM_NUMBER_REQUIREMENT
from investment_analysis_engine.strategies.graham_number.evaluation import (
    SAMPLE_SELECTION as GRAHAM_NUMBER_SAMPLE_SELECTION,
)
from investment_analysis_engine.strategies.graham_number.evaluation import compose as compose_graham_number
from investment_analysis_engine.strategies.market_beta.evaluation import FIXTURE_IDS as MARKET_BETA_FIXTURE_IDS
from investment_analysis_engine.strategies.market_beta.evaluation import REQUIREMENT as MARKET_BETA_REQUIREMENT
from investment_analysis_engine.strategies.market_beta.evaluation import (
    SAMPLE_SELECTION as MARKET_BETA_SAMPLE_SELECTION,
)
from investment_analysis_engine.strategies.market_beta.evaluation import compose as compose_market_beta
from investment_analysis_engine.strategies.momentum.evaluation import FIXTURE_IDS as MOMENTUM_FIXTURE_IDS
from investment_analysis_engine.strategies.momentum.evaluation import REQUIREMENT as MOMENTUM_REQUIREMENT
from investment_analysis_engine.strategies.momentum.evaluation import SAMPLE_SELECTION as MOMENTUM_SAMPLE_SELECTION
from investment_analysis_engine.strategies.momentum.evaluation import compose as compose_momentum
from investment_analysis_engine.strategies.piotroski.evaluation import FIXTURE_IDS as PIOTROSKI_FIXTURE_IDS
from investment_analysis_engine.strategies.piotroski.evaluation import REQUIREMENT as PIOTROSKI_REQUIREMENT
from investment_analysis_engine.strategies.piotroski.evaluation import SAMPLE_SELECTION as PIOTROSKI_SAMPLE_SELECTION
from investment_analysis_engine.strategies.piotroski.evaluation import compose as compose_piotroski
from investment_analysis_engine.strategy_wiring import (
    ALTMAN_BEHAVIOR,
    FCF_GROWTH_BEHAVIOR,
    GRAHAM_GROWTH_BEHAVIOR,
    GRAHAM_NUMBER_BEHAVIOR,
    MARKET_BETA_BEHAVIOR,
    MOMENTUM_BEHAVIOR,
    PIOTROSKI_BEHAVIOR,
    StrategyBehavior,
    StrategyDescriptor,
)
from investment_analysis_engine.tool_dispatch.tool_names import ToolName
from investment_analysis_engine.workspace.strategy_types import NativeEvidence, SelectionMember


@dataclass(frozen=True)
class EvalComposition[SelT: SelectionMember, DepsT]:
    """One strategy's fixture requirement, sample selection and the function that builds its dependency class.

    Attributes:
        requirement: The fixture capability the strategy's tool needs before it can be dispatched.
        fixture_ids: Every identifier the strategy's composition understands, apart from the ones the context
            consumes itself.
        compose: Builds the strategy's own dependency class from the case-level fixture context.
        sample_selection: A valid persisted selection of exactly the strategy's own selection class, which the
            conformance round trip stores a real result under.
    """

    requirement: FixtureRequirement
    fixture_ids: frozenset[str]
    compose: Callable[[FixtureContext], DepsT]
    sample_selection: SelT


@dataclass(frozen=True)
class EvaluationStrategy:
    """A composition paired with the core bundle of the strategy it serves, with the dependency type erased.

    ``behavior`` is the very bundle object a descriptor holds, so identity finds the descriptor it serves.
    """

    behavior: object
    requirement: FixtureRequirement
    fixture_ids: frozenset[str]
    compose: Callable[[FixtureContext], object]
    sample_selection: SelectionMember


def pair_evaluation[SelT: SelectionMember, ResultT: NativeEvidence, DepsT](
    behavior: StrategyBehavior[SelT, ResultT, DepsT],
    composition: EvalComposition[SelT, DepsT],
) -> EvaluationStrategy:
    """Pair a strategy's core bundle with a composition for exactly its selection and dependency classes."""
    return EvaluationStrategy(
        behavior=behavior,
        requirement=composition.requirement,
        fixture_ids=composition.fixture_ids,
        compose=composition.compose,
        sample_selection=composition.sample_selection,
    )


EVALUATION_STRATEGIES: Final = (
    pair_evaluation(
        MOMENTUM_BEHAVIOR,
        EvalComposition(
            requirement=MOMENTUM_REQUIREMENT,
            fixture_ids=MOMENTUM_FIXTURE_IDS,
            compose=compose_momentum,
            sample_selection=MOMENTUM_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        GRAHAM_NUMBER_BEHAVIOR,
        EvalComposition(
            requirement=GRAHAM_NUMBER_REQUIREMENT,
            fixture_ids=GRAHAM_NUMBER_FIXTURE_IDS,
            compose=compose_graham_number,
            sample_selection=GRAHAM_NUMBER_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        GRAHAM_GROWTH_BEHAVIOR,
        EvalComposition(
            requirement=GRAHAM_GROWTH_REQUIREMENT,
            fixture_ids=GRAHAM_GROWTH_FIXTURE_IDS,
            compose=compose_graham_growth,
            sample_selection=GRAHAM_GROWTH_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        FCF_GROWTH_BEHAVIOR,
        EvalComposition(
            requirement=FCF_GROWTH_REQUIREMENT,
            fixture_ids=FCF_GROWTH_FIXTURE_IDS,
            compose=compose_fcf_growth,
            sample_selection=FCF_GROWTH_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        PIOTROSKI_BEHAVIOR,
        EvalComposition(
            requirement=PIOTROSKI_REQUIREMENT,
            fixture_ids=PIOTROSKI_FIXTURE_IDS,
            compose=compose_piotroski,
            sample_selection=PIOTROSKI_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        ALTMAN_BEHAVIOR,
        EvalComposition(
            requirement=ALTMAN_REQUIREMENT,
            fixture_ids=ALTMAN_FIXTURE_IDS,
            compose=compose_altman,
            sample_selection=ALTMAN_SAMPLE_SELECTION,
        ),
    ),
    pair_evaluation(
        MARKET_BETA_BEHAVIOR,
        EvalComposition(
            requirement=MARKET_BETA_REQUIREMENT,
            fixture_ids=MARKET_BETA_FIXTURE_IDS,
            compose=compose_market_beta,
            sample_selection=MARKET_BETA_SAMPLE_SELECTION,
        ),
    ),
)


def evaluation_by_tool(
    descriptors: tuple[StrategyDescriptor, ...],
    tier: tuple[EvaluationStrategy, ...] = EVALUATION_STRATEGIES,
) -> Mapping[ToolName, EvaluationStrategy]:
    """Map each descriptor's tool to its evaluation-tier entry, in declaration order.

    An entry belongs to the descriptor whose core bundle it was paired with.

    Args:
        descriptors: The declared strategies; each must have exactly one entry.
        tier: The evaluation tier; the declared one unless a caller supplies another.

    Returns:
        A read-only mapping from tool to entry.

    Raises:
        UndeclaredStrategyError: If a descriptor has no entry, naming its tool, or an entry was paired with
            a bundle that belongs to no descriptor.
        ValueError: If two entries serve one descriptor.
    """
    tool_of_behavior = {id(descriptor.behavior): descriptor.tool for descriptor in descriptors}
    entries: dict[ToolName, EvaluationStrategy] = {}
    for entry in tier:
        tool = tool_of_behavior.get(id(entry.behavior))
        if tool is None:
            raise undeclared("evaluation tier entry for bundle", entry.behavior)
        if tool in entries:
            raise ValueError(f"Duplicate evaluation tier entry for tool {tool.value!r}.")
        entries[tool] = entry
    for descriptor in descriptors:
        if descriptor.tool not in entries:
            listed = ", ".join(sorted(describe(entry_tool) for entry_tool in entries))
            raise UndeclaredStrategyError(
                f"The evaluation tier has no entry for tool {describe(descriptor.tool)}; it has entries for: {listed}."
            )
    return MappingProxyType({descriptor.tool: entries[descriptor.tool] for descriptor in descriptors})


def supported_fixture_ids(
    descriptors: tuple[StrategyDescriptor, ...],
    tier: tuple[EvaluationStrategy, ...] = EVALUATION_STRATEGIES,
) -> frozenset[str]:
    """Return every fixture identifier a case may select: the context's own and those the tier declares.

    Only entries that serve a descriptor count, so removing a strategy from the descriptors or its entry from
    the tier removes the identifiers only that strategy declared.
    """
    declared = [entry.fixture_ids for entry in evaluation_by_tool(descriptors, tier).values()]
    return CONTEXT_FIXTURE_IDS.union(*declared)


def build_case_context(
    case: Case,
    *,
    clock_at: datetime,
    descriptors: tuple[StrategyDescriptor, ...],
    tier: tuple[EvaluationStrategy, ...] = EVALUATION_STRATEGIES,
) -> FixtureContext:
    """Check the clock and the case's identifiers against the tier, then build the cross-strategy context.

    The checks run in a fixed order: the clock, the identifiers no entry declares, then conflicting shared
    evidence.

    Raises:
        FixtureCompositionError: If the clock is naive, an identifier is declared by no entry or by the
            context, or the case selects conflicting foreign-private-issuer evidence.
        UndeclaredStrategyError: If a descriptor has no entry or an entry serves no descriptor.
    """
    validate_clock(clock_at)
    unknown_ids = frozenset(case.fixture_ids) - supported_fixture_ids(descriptors, tier)
    if unknown_ids:
        joined = ", ".join(sorted(unknown_ids))
        raise FixtureCompositionError(f"Unsupported fixture IDs: {joined}.")
    return build_fixture_context(case, clock_at=clock_at)
