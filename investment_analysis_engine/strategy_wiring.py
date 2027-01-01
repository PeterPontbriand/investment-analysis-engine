"""Composition root: the closed declaration of the supported analysis strategies.

``STRATEGIES`` is the one authoritative, statically declared tuple of strategy descriptors. Each
descriptor holds a strategy's identity, its analysis-tool binding and one typed ``StrategyBehavior``
bundle that pairs every strategy-owned function mentioning the strategy's result type with that type.
Nothing here discovers, registers or constructs a strategy: the indexes below are pure functions of the
tuple, and the layers that need them receive them as parameters or import this module only where the
layering rule permits.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from types import MappingProxyType
from typing import Final, Protocol

from pydantic import BaseModel

from investment_analysis_engine.analysis.run_models import StrictJsonMapping
from investment_analysis_engine.analysis.selection_base import FrozenSelection
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.strategy_errors import require, undeclared
from investment_analysis_engine.reporting.headline import Headline
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.reporting.replay_inputs import (
    ReplayDocumentProjector,
    ReplayInputs,
    ReplayOptions,
    ReplayProjector,
)
from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.codec import (
    altman_native_status,
    altman_ticker,
    decode_altman,
    encode_altman,
)
from investment_analysis_engine.strategies.altman.envelope import AltmanDocument
from investment_analysis_engine.strategies.altman.replay import headline_altman, project_altman, project_altman_document
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.altman.selection import reads_sec_edgar as altman_reads_sec_edgar
from investment_analysis_engine.strategies.altman.tool import (
    AltmanToolArguments,
    AltmanToolDependencies,
    AltmanToolHandler,
)
from investment_analysis_engine.strategies.altman.vocabulary import ANALYSIS_ID as ALTMAN_ANALYSIS_ID
from investment_analysis_engine.strategies.altman.vocabulary import CODE_TERMS as ALTMAN_CODE_TERMS
from investment_analysis_engine.strategies.altman.vocabulary import (
    CONFIG_SCHEMA_VERSION as ALTMAN_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.altman.vocabulary import HEADLINE_TERMS as ALTMAN_HEADLINE_TERMS
from investment_analysis_engine.strategies.altman.vocabulary import METHOD_ID as ALTMAN_METHOD_ID
from investment_analysis_engine.strategies.fcf_growth.codec import (
    decode_fcf_growth,
    encode_fcf_growth,
    fcf_growth_native_status,
    fcf_growth_ticker,
)
from investment_analysis_engine.strategies.fcf_growth.envelope import FCFDocument
from investment_analysis_engine.strategies.fcf_growth.models import METHOD_VERSION as FCF_GROWTH_METHOD_VERSION
from investment_analysis_engine.strategies.fcf_growth.models import SCHEMA_VERSION as FCF_GROWTH_RESULT_SCHEMA_VERSION
from investment_analysis_engine.strategies.fcf_growth.models import FCFEarningsGrowthResult
from investment_analysis_engine.strategies.fcf_growth.replay import (
    headline_fcf_growth,
    project_fcf_growth,
    project_fcf_growth_document,
)
from investment_analysis_engine.strategies.fcf_growth.selection import FCFGrowthSelection
from investment_analysis_engine.strategies.fcf_growth.selection import reads_sec_edgar as fcf_growth_reads_sec_edgar
from investment_analysis_engine.strategies.fcf_growth.tool import (
    FCFEarningsGrowthToolArguments,
    FCFEarningsGrowthToolDependencies,
    FCFEarningsGrowthToolHandler,
)
from investment_analysis_engine.strategies.fcf_growth.vocabulary import ANALYSIS_ID as FCF_GROWTH_ANALYSIS_ID
from investment_analysis_engine.strategies.fcf_growth.vocabulary import CODE_TERMS as FCF_GROWTH_CODE_TERMS
from investment_analysis_engine.strategies.fcf_growth.vocabulary import (
    CONFIG_SCHEMA_VERSION as FCF_GROWTH_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.fcf_growth.vocabulary import HEADLINE_TERMS as FCF_GROWTH_HEADLINE_TERMS
from investment_analysis_engine.strategies.fcf_growth.vocabulary import METHOD_ID as FCF_GROWTH_METHOD_ID
from investment_analysis_engine.strategies.graham_growth.codec import (
    decode_graham_growth,
    encode_graham_growth,
    graham_growth_native_status,
    graham_growth_ticker,
)
from investment_analysis_engine.strategies.graham_growth.envelope import GrahamGrowthDocument
from investment_analysis_engine.strategies.graham_growth.replay import (
    headline_graham_growth,
    project_graham_growth,
    project_graham_growth_document,
)
from investment_analysis_engine.strategies.graham_growth.selection import GrahamGrowthSelection
from investment_analysis_engine.strategies.graham_growth.selection import (
    reads_sec_edgar as graham_growth_reads_sec_edgar,
)
from investment_analysis_engine.strategies.graham_growth.service import GrahamGrowthAnalysis
from investment_analysis_engine.strategies.graham_growth.settings import GrahamGrowthSettings
from investment_analysis_engine.strategies.graham_growth.tool import (
    GrahamGrowthToolDependencies,
    GrahamGrowthToolHandler,
    GrahamGrowthValueToolArguments,
)
from investment_analysis_engine.strategies.graham_growth.vocabulary import ANALYSIS_ID as GRAHAM_GROWTH_ANALYSIS_ID
from investment_analysis_engine.strategies.graham_growth.vocabulary import CODE_TERMS as GRAHAM_GROWTH_CODE_TERMS
from investment_analysis_engine.strategies.graham_growth.vocabulary import (
    CONFIG_SCHEMA_VERSION as GRAHAM_GROWTH_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.graham_growth.vocabulary import (
    HEADLINE_TERMS as GRAHAM_GROWTH_HEADLINE_TERMS,
)
from investment_analysis_engine.strategies.graham_growth.vocabulary import METHOD_ID as GRAHAM_GROWTH_METHOD_ID
from investment_analysis_engine.strategies.graham_number.codec import (
    decode_graham_number,
    encode_graham_number,
    graham_number_native_status,
    graham_number_ticker,
)
from investment_analysis_engine.strategies.graham_number.envelope import GrahamNumberDocument
from investment_analysis_engine.strategies.graham_number.replay import (
    headline_graham_number,
    project_graham_number,
    project_graham_number_document,
)
from investment_analysis_engine.strategies.graham_number.selection import GrahamNumberSelection
from investment_analysis_engine.strategies.graham_number.selection import (
    reads_sec_edgar as graham_number_reads_sec_edgar,
)
from investment_analysis_engine.strategies.graham_number.service import GrahamNumberAnalysis
from investment_analysis_engine.strategies.graham_number.tool import (
    GrahamNumberToolArguments,
    GrahamNumberToolDependencies,
    GrahamNumberToolHandler,
)
from investment_analysis_engine.strategies.graham_number.vocabulary import ANALYSIS_ID as GRAHAM_NUMBER_ANALYSIS_ID
from investment_analysis_engine.strategies.graham_number.vocabulary import CODE_TERMS as GRAHAM_NUMBER_CODE_TERMS
from investment_analysis_engine.strategies.graham_number.vocabulary import (
    CONFIG_SCHEMA_VERSION as GRAHAM_NUMBER_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.graham_number.vocabulary import (
    HEADLINE_TERMS as GRAHAM_NUMBER_HEADLINE_TERMS,
)
from investment_analysis_engine.strategies.graham_number.vocabulary import METHOD_ID as GRAHAM_NUMBER_METHOD_ID
from investment_analysis_engine.strategies.market_beta.analyzer import MarketBetaResult
from investment_analysis_engine.strategies.market_beta.codec import (
    decode_market_beta,
    encode_market_beta,
    market_beta_native_status,
    market_beta_ticker,
)
from investment_analysis_engine.strategies.market_beta.envelope import MarketBetaDocument
from investment_analysis_engine.strategies.market_beta.replay import (
    headline_market_beta,
    project_market_beta,
    project_market_beta_document,
)
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.market_beta.selection import reads_sec_edgar as market_beta_reads_sec_edgar
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings
from investment_analysis_engine.strategies.market_beta.tool import (
    MarketBetaToolArguments,
    MarketBetaToolDependencies,
    MarketBetaToolHandler,
)
from investment_analysis_engine.strategies.market_beta.vocabulary import ANALYSIS_ID as MARKET_BETA_ANALYSIS_ID
from investment_analysis_engine.strategies.market_beta.vocabulary import CODE_TERMS as MARKET_BETA_CODE_TERMS
from investment_analysis_engine.strategies.market_beta.vocabulary import (
    CONFIG_SCHEMA_VERSION as MARKET_BETA_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.market_beta.vocabulary import HEADLINE_TERMS as MARKET_BETA_HEADLINE_TERMS
from investment_analysis_engine.strategies.market_beta.vocabulary import METHOD_ID as MARKET_BETA_METHOD_ID
from investment_analysis_engine.strategies.momentum.analyzer import MomentumRun
from investment_analysis_engine.strategies.momentum.codec import (
    decode_momentum,
    encode_momentum,
    momentum_native_status,
    momentum_ticker,
)
from investment_analysis_engine.strategies.momentum.envelope import MomentumDocument
from investment_analysis_engine.strategies.momentum.replay import (
    headline_momentum,
    project_momentum,
    project_momentum_document,
)
from investment_analysis_engine.strategies.momentum.selection import MomentumSelection
from investment_analysis_engine.strategies.momentum.selection import reads_sec_edgar as momentum_reads_sec_edgar
from investment_analysis_engine.strategies.momentum.settings import MomentumSettings
from investment_analysis_engine.strategies.momentum.tool import (
    MomentumToolArguments,
    MomentumToolDependencies,
    MomentumToolHandler,
)
from investment_analysis_engine.strategies.momentum.vocabulary import ANALYSIS_ID as MOMENTUM_ANALYSIS_ID
from investment_analysis_engine.strategies.momentum.vocabulary import CODE_TERMS as MOMENTUM_CODE_TERMS
from investment_analysis_engine.strategies.momentum.vocabulary import (
    CONFIG_SCHEMA_VERSION as MOMENTUM_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.momentum.vocabulary import HEADLINE_TERMS as MOMENTUM_HEADLINE_TERMS
from investment_analysis_engine.strategies.momentum.vocabulary import METHOD_ID as MOMENTUM_METHOD_ID
from investment_analysis_engine.strategies.piotroski.analyzer import PiotroskiResult
from investment_analysis_engine.strategies.piotroski.codec import (
    decode_piotroski,
    encode_piotroski,
    piotroski_native_status,
    piotroski_ticker,
)
from investment_analysis_engine.strategies.piotroski.envelope import PiotroskiDocument
from investment_analysis_engine.strategies.piotroski.replay import (
    headline_piotroski,
    project_piotroski,
    project_piotroski_document,
)
from investment_analysis_engine.strategies.piotroski.selection import PiotroskiSelection
from investment_analysis_engine.strategies.piotroski.selection import reads_sec_edgar as piotroski_reads_sec_edgar
from investment_analysis_engine.strategies.piotroski.tool import (
    PiotroskiToolArguments,
    PiotroskiToolDependencies,
    PiotroskiToolHandler,
)
from investment_analysis_engine.strategies.piotroski.vocabulary import ANALYSIS_ID as PIOTROSKI_ANALYSIS_ID
from investment_analysis_engine.strategies.piotroski.vocabulary import CODE_TERMS as PIOTROSKI_CODE_TERMS
from investment_analysis_engine.strategies.piotroski.vocabulary import (
    CONFIG_SCHEMA_VERSION as PIOTROSKI_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.piotroski.vocabulary import HEADLINE_TERMS as PIOTROSKI_HEADLINE_TERMS
from investment_analysis_engine.strategies.piotroski.vocabulary import METHOD_ID as PIOTROSKI_METHOD_ID
from investment_analysis_engine.strategies.portfolio_beta.analyzer import PortfolioBetaResult
from investment_analysis_engine.strategies.portfolio_beta.codec import (
    decode_portfolio_beta,
    encode_portfolio_beta,
    portfolio_beta_native_status,
)
from investment_analysis_engine.strategies.portfolio_beta.envelope import PortfolioBetaDocument
from investment_analysis_engine.strategies.portfolio_beta.presenter import (
    build_portfolio_beta_document,
    render_portfolio_beta,
)
from investment_analysis_engine.strategies.portfolio_beta.selection import PortfolioBetaSelection
from investment_analysis_engine.strategies.portfolio_beta.settings import PortfolioBetaSettings
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import ANALYSIS_ID as PORTFOLIO_BETA_ANALYSIS_ID
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import CODE_TERMS as PORTFOLIO_BETA_CODE_TERMS
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    CONFIG_SCHEMA_VERSION as PORTFOLIO_BETA_CONFIG_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    HEADLINE_TERMS as PORTFOLIO_BETA_HEADLINE_TERMS,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import METHOD_ID as PORTFOLIO_BETA_METHOD_ID
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    METHOD_VERSION as PORTFOLIO_BETA_METHOD_VERSION,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    RESULT_SCHEMA_VERSION as PORTFOLIO_BETA_RESULT_SCHEMA_VERSION,
)
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import SETTINGS_ALIAS as PORTFOLIO_BETA_ALIAS
from investment_analysis_engine.tool_dispatch.analysis_tool_arguments import AnalysisToolArguments
from investment_analysis_engine.tool_dispatch.tool_names import ToolName
from investment_analysis_engine.tool_dispatch.tool_runtime import AnalysisToolHandler, ToolHandlerBinder, ToolRuntime
from investment_analysis_engine.workspace.codecs import EvidenceCodec, encode_with
from investment_analysis_engine.workspace.execution import RunSpec
from investment_analysis_engine.workspace.strategy_types import NativeEvidence, SelectionMember


class BehaviorView(Protocol):
    """The erased view of a ``StrategyBehavior`` that generic consumers use.

    Every method guards with an exact-type check, so a bundle given another strategy's object raises
    ``UndeclaredStrategyError`` instead of routing it.
    """

    @property
    def selection_type(self) -> type[FrozenSelection]:
        """Return the strategy's selection class."""
        ...

    @property
    def result_type(self) -> type[NativeEvidence]:
        """Return the strategy's native result type."""
        ...

    def encode_object(self, evidence: object, /) -> StrictJsonMapping:
        """Encode ``evidence``, which must be exactly this strategy's result type."""
        ...

    def decode_for(self, payload: StrictJsonMapping, ticker: str, /) -> NativeEvidence:
        """Decode a stored payload and require its evidence to be about ``ticker``."""
        ...

    def native_status_of(self, result: object, /) -> CalculationStatus:
        """Return the result-level status the strategy reports."""
        ...

    def headline_for(self, result: object, /) -> Headline:
        """Return the side-by-side table cells of ``result``, which must be exactly this strategy's result type."""
        ...

    def bind_handler(self, dependencies: object, runtime: ToolRuntime, /) -> AnalysisToolHandler[NativeEvidence]:
        """Bind the strategy's handler to its own dependency class and the shared runtime."""
        ...

    def project_for(self, inputs: ReplayInputs, evidence: object, selection: object, options: ReplayOptions, /) -> str:
        """Render a stored run's decoded ``evidence`` and ``selection``, which must be exactly this strategy's types."""
        ...

    def document_for(self, inputs: ReplayInputs, evidence: object, selection: object, /) -> BaseModel:
        """Return a stored run's typed document; ``evidence`` and ``selection`` must be this strategy's exact types."""
        ...

    def reads_sec_edgar_for(self, selection: object, /) -> bool:
        """Return whether ``selection``, which must be exactly this strategy's selection type, reads SEC EDGAR."""
        ...


@dataclass(frozen=True)
class StrategyBehavior[SelT: SelectionMember, ResultT: NativeEvidence, DepsT]:
    """Strategy-owned functions paired with the selection, result and dependency types they mention.

    Pairing one strategy's function with another strategy's type is a type error.
    """

    selection_type: type[SelT]
    result_type: type[ResultT]
    deps_type: type[DepsT]
    encode: Callable[[ResultT], StrictJsonMapping]
    decode: Callable[[StrictJsonMapping], ResultT]
    ticker_of: Callable[[ResultT], str]
    handler: ToolHandlerBinder[DepsT, ResultT]
    native_status: Callable[[ResultT], CalculationStatus]
    headline: Callable[[ResultT], Headline]
    project: Callable[[ReplayInputs, ResultT, SelT, ReplayOptions], str]
    document: Callable[[ReplayInputs, ResultT, SelT], BaseModel]
    reads_sec_edgar: Callable[[SelT], bool]

    def encode_object(self, evidence: object, /) -> StrictJsonMapping:
        """Encode ``evidence``, which must be exactly this strategy's result type."""
        if not isinstance(evidence, self.result_type) or type(evidence) is not self.result_type:
            raise undeclared("result type", type(evidence))
        return self.encode(evidence)

    def decode_for(self, payload: StrictJsonMapping, ticker: str, /) -> ResultT:
        """Decode ``payload`` into this strategy's result and require it to be about ``ticker``."""
        result = self.decode(payload)
        if type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        if self.ticker_of(result) != ticker:
            raise ValueError("Ticker mismatch.")
        return result

    def native_status_of(self, result: object, /) -> CalculationStatus:
        """Return the result-level status of ``result``, which must be exactly this strategy's result type."""
        if not isinstance(result, self.result_type) or type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        return self.native_status(result)

    def headline_for(self, result: object, /) -> Headline:
        """Return the headline of ``result``, which must be exactly this strategy's result type."""
        if not isinstance(result, self.result_type) or type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        return self.headline(result)

    def bind_handler(self, dependencies: object, runtime: ToolRuntime, /) -> AnalysisToolHandler[ResultT]:
        """Bind the handler to ``dependencies``, which must be exactly this strategy's dependency class."""
        if not isinstance(dependencies, self.deps_type) or type(dependencies) is not self.deps_type:
            raise undeclared("handler dependencies", type(dependencies))
        return self.handler(dependencies, runtime)

    def project_for(self, inputs: ReplayInputs, evidence: object, selection: object, options: ReplayOptions, /) -> str:
        """Project ``evidence`` and ``selection``, which must be exactly this strategy's result and selection types."""
        if not isinstance(evidence, self.result_type) or type(evidence) is not self.result_type:
            raise undeclared("result type", type(evidence))
        if not isinstance(selection, self.selection_type) or type(selection) is not self.selection_type:
            raise undeclared("selection type", type(selection))
        return self.project(inputs, evidence, selection, options)

    def document_for(self, inputs: ReplayInputs, evidence: object, selection: object, /) -> BaseModel:
        """Return the document of ``evidence`` and ``selection``, which must be exactly this strategy's types."""
        if not isinstance(evidence, self.result_type) or type(evidence) is not self.result_type:
            raise undeclared("result type", type(evidence))
        if not isinstance(selection, self.selection_type) or type(selection) is not self.selection_type:
            raise undeclared("selection type", type(selection))
        return self.document(inputs, evidence, selection)

    def reads_sec_edgar_for(self, selection: object, /) -> bool:
        """Return whether ``selection``, which must be exactly this strategy's selection type, reads SEC EDGAR."""
        if not isinstance(selection, self.selection_type) or type(selection) is not self.selection_type:
            raise undeclared("selection type", type(selection))
        return self.reads_sec_edgar(selection)


@dataclass(frozen=True)
class StrategyDescriptor:
    """One strategy's identity, analysis-tool binding and typed behavior.

    ``term`` is the glossary id of the strategy's own entry. ``headline_terms`` maps each headline cell key to the
    term that explains its label, and ``code_terms`` maps the name of each OpenAPI component the strategy defines to
    the term of each of its values; the strategy declares both beside its vocabulary. Both mappings are left out
    of the descriptor's hash, which keeps a descriptor usable as a dictionary key.
    """

    analysis_id: str
    method_id: str
    alias: str
    label: str
    term: str
    tool: ToolName
    tool_arguments: type[AnalysisToolArguments]
    behavior: BehaviorView
    config_schema_version: int
    method_version: int
    result_schema_version: int
    evidence_codec_version: int
    json_envelope: type[BaseModel]
    settings_type: type[BaseModel] | None
    selection_settings_fields: tuple[str, ...]
    headline_terms: Mapping[str, str] = field(hash=False)
    code_terms: Mapping[str, Mapping[str, str]] = field(hash=False)
    older_method_versions: tuple[int, ...] = ()


MOMENTUM_BEHAVIOR: Final = StrategyBehavior[MomentumSelection, MomentumRun, MomentumToolDependencies](
    selection_type=MomentumSelection,
    result_type=MomentumRun,
    deps_type=MomentumToolDependencies,
    encode=encode_momentum,
    decode=decode_momentum,
    ticker_of=momentum_ticker,
    handler=MomentumToolHandler,
    native_status=momentum_native_status,
    headline=headline_momentum,
    project=project_momentum,
    document=project_momentum_document,
    reads_sec_edgar=momentum_reads_sec_edgar,
)
GRAHAM_NUMBER_BEHAVIOR: Final = StrategyBehavior[
    GrahamNumberSelection, GrahamNumberAnalysis, GrahamNumberToolDependencies
](
    selection_type=GrahamNumberSelection,
    result_type=GrahamNumberAnalysis,
    deps_type=GrahamNumberToolDependencies,
    encode=encode_graham_number,
    decode=decode_graham_number,
    ticker_of=graham_number_ticker,
    handler=GrahamNumberToolHandler,
    native_status=graham_number_native_status,
    headline=headline_graham_number,
    project=project_graham_number,
    document=project_graham_number_document,
    reads_sec_edgar=graham_number_reads_sec_edgar,
)
GRAHAM_GROWTH_BEHAVIOR: Final = StrategyBehavior[
    GrahamGrowthSelection, GrahamGrowthAnalysis, GrahamGrowthToolDependencies
](
    selection_type=GrahamGrowthSelection,
    result_type=GrahamGrowthAnalysis,
    deps_type=GrahamGrowthToolDependencies,
    encode=encode_graham_growth,
    decode=decode_graham_growth,
    ticker_of=graham_growth_ticker,
    handler=GrahamGrowthToolHandler,
    native_status=graham_growth_native_status,
    headline=headline_graham_growth,
    project=project_graham_growth,
    document=project_graham_growth_document,
    reads_sec_edgar=graham_growth_reads_sec_edgar,
)
FCF_GROWTH_BEHAVIOR: Final = StrategyBehavior[
    FCFGrowthSelection, FCFEarningsGrowthResult, FCFEarningsGrowthToolDependencies
](
    selection_type=FCFGrowthSelection,
    result_type=FCFEarningsGrowthResult,
    deps_type=FCFEarningsGrowthToolDependencies,
    encode=encode_fcf_growth,
    decode=decode_fcf_growth,
    ticker_of=fcf_growth_ticker,
    handler=FCFEarningsGrowthToolHandler,
    native_status=fcf_growth_native_status,
    headline=headline_fcf_growth,
    project=project_fcf_growth,
    document=project_fcf_growth_document,
    reads_sec_edgar=fcf_growth_reads_sec_edgar,
)

MOMENTUM: Final = StrategyDescriptor(
    analysis_id=MOMENTUM_ANALYSIS_ID,
    method_id=MOMENTUM_METHOD_ID,
    alias="momentum",
    label="Momentum",
    term="momentum-strategy",
    tool=ToolName.ANALYZE_MOMENTUM,
    tool_arguments=MomentumToolArguments,
    behavior=MOMENTUM_BEHAVIOR,
    config_schema_version=MOMENTUM_CONFIG_SCHEMA_VERSION,
    method_version=2,
    older_method_versions=(1,),
    result_schema_version=6,
    evidence_codec_version=4,
    json_envelope=MomentumDocument,
    settings_type=MomentumSettings,
    selection_settings_fields=("short_window", "long_window", "rsi_period"),
    headline_terms=MOMENTUM_HEADLINE_TERMS,
    code_terms=MOMENTUM_CODE_TERMS,
)
GRAHAM_NUMBER: Final = StrategyDescriptor(
    analysis_id=GRAHAM_NUMBER_ANALYSIS_ID,
    method_id=GRAHAM_NUMBER_METHOD_ID,
    alias="graham-number",
    label="Graham Number",
    term="graham-number-strategy",
    tool=ToolName.ANALYZE_GRAHAM_NUMBER,
    tool_arguments=GrahamNumberToolArguments,
    behavior=GRAHAM_NUMBER_BEHAVIOR,
    config_schema_version=GRAHAM_NUMBER_CONFIG_SCHEMA_VERSION,
    method_version=3,
    older_method_versions=(2,),
    result_schema_version=5,
    evidence_codec_version=6,
    json_envelope=GrahamNumberDocument,
    settings_type=None,
    selection_settings_fields=(),
    headline_terms=GRAHAM_NUMBER_HEADLINE_TERMS,
    code_terms=GRAHAM_NUMBER_CODE_TERMS,
)
GRAHAM_GROWTH: Final = StrategyDescriptor(
    analysis_id=GRAHAM_GROWTH_ANALYSIS_ID,
    method_id=GRAHAM_GROWTH_METHOD_ID,
    alias="graham-growth",
    label="Graham Growth",
    term="graham-growth-value-strategy",
    tool=ToolName.ANALYZE_GRAHAM_GROWTH_VALUE,
    tool_arguments=GrahamGrowthValueToolArguments,
    behavior=GRAHAM_GROWTH_BEHAVIOR,
    config_schema_version=GRAHAM_GROWTH_CONFIG_SCHEMA_VERSION,
    method_version=2,
    result_schema_version=5,
    evidence_codec_version=6,
    json_envelope=GrahamGrowthDocument,
    settings_type=GrahamGrowthSettings,
    selection_settings_fields=(),
    headline_terms=GRAHAM_GROWTH_HEADLINE_TERMS,
    code_terms=GRAHAM_GROWTH_CODE_TERMS,
)
FCF_GROWTH: Final = StrategyDescriptor(
    analysis_id=FCF_GROWTH_ANALYSIS_ID,
    method_id=FCF_GROWTH_METHOD_ID,
    alias="fcf-growth",
    label="FCF Growth",
    term="fcf-growth-strategy",
    tool=ToolName.ANALYZE_FCF_EARNINGS_GROWTH,
    tool_arguments=FCFEarningsGrowthToolArguments,
    behavior=FCF_GROWTH_BEHAVIOR,
    config_schema_version=FCF_GROWTH_CONFIG_SCHEMA_VERSION,
    method_version=FCF_GROWTH_METHOD_VERSION,
    result_schema_version=FCF_GROWTH_RESULT_SCHEMA_VERSION,
    evidence_codec_version=4,
    json_envelope=FCFDocument,
    settings_type=None,
    selection_settings_fields=(),
    headline_terms=FCF_GROWTH_HEADLINE_TERMS,
    code_terms=FCF_GROWTH_CODE_TERMS,
)

PIOTROSKI_BEHAVIOR: Final = StrategyBehavior[PiotroskiSelection, PiotroskiResult, PiotroskiToolDependencies](
    selection_type=PiotroskiSelection,
    result_type=PiotroskiResult,
    deps_type=PiotroskiToolDependencies,
    encode=encode_piotroski,
    decode=decode_piotroski,
    ticker_of=piotroski_ticker,
    handler=PiotroskiToolHandler,
    native_status=piotroski_native_status,
    headline=headline_piotroski,
    project=project_piotroski,
    document=project_piotroski_document,
    reads_sec_edgar=piotroski_reads_sec_edgar,
)
PIOTROSKI: Final = StrategyDescriptor(
    analysis_id=PIOTROSKI_ANALYSIS_ID,
    method_id=PIOTROSKI_METHOD_ID,
    alias="piotroski",
    label="Piotroski F-Score",
    term="piotroski-strategy",
    tool=ToolName.ANALYZE_PIOTROSKI,
    tool_arguments=PiotroskiToolArguments,
    behavior=PIOTROSKI_BEHAVIOR,
    config_schema_version=PIOTROSKI_CONFIG_SCHEMA_VERSION,
    method_version=2,
    result_schema_version=3,
    evidence_codec_version=1,
    json_envelope=PiotroskiDocument,
    settings_type=None,
    selection_settings_fields=(),
    headline_terms=PIOTROSKI_HEADLINE_TERMS,
    code_terms=PIOTROSKI_CODE_TERMS,
)

ALTMAN_BEHAVIOR: Final = StrategyBehavior[AltmanSelection, AltmanResult, AltmanToolDependencies](
    selection_type=AltmanSelection,
    result_type=AltmanResult,
    deps_type=AltmanToolDependencies,
    encode=encode_altman,
    decode=decode_altman,
    ticker_of=altman_ticker,
    handler=AltmanToolHandler,
    native_status=altman_native_status,
    headline=headline_altman,
    project=project_altman,
    document=project_altman_document,
    reads_sec_edgar=altman_reads_sec_edgar,
)
ALTMAN: Final = StrategyDescriptor(
    analysis_id=ALTMAN_ANALYSIS_ID,
    method_id=ALTMAN_METHOD_ID,
    alias="altman",
    label="Altman Z-Score",
    term="altman-strategy",
    tool=ToolName.ANALYZE_ALTMAN,
    tool_arguments=AltmanToolArguments,
    behavior=ALTMAN_BEHAVIOR,
    config_schema_version=ALTMAN_CONFIG_SCHEMA_VERSION,
    method_version=2,
    older_method_versions=(1,),
    result_schema_version=2,
    evidence_codec_version=1,
    json_envelope=AltmanDocument,
    settings_type=None,
    selection_settings_fields=(),
    headline_terms=ALTMAN_HEADLINE_TERMS,
    code_terms=ALTMAN_CODE_TERMS,
)

MARKET_BETA_BEHAVIOR: Final = StrategyBehavior[MarketBetaSelection, MarketBetaResult, MarketBetaToolDependencies](
    selection_type=MarketBetaSelection,
    result_type=MarketBetaResult,
    deps_type=MarketBetaToolDependencies,
    encode=encode_market_beta,
    decode=decode_market_beta,
    ticker_of=market_beta_ticker,
    handler=MarketBetaToolHandler,
    native_status=market_beta_native_status,
    headline=headline_market_beta,
    project=project_market_beta,
    document=project_market_beta_document,
    reads_sec_edgar=market_beta_reads_sec_edgar,
)
MARKET_BETA: Final = StrategyDescriptor(
    analysis_id=MARKET_BETA_ANALYSIS_ID,
    method_id=MARKET_BETA_METHOD_ID,
    alias="beta",
    label="Market beta",
    term="beta-strategy",
    tool=ToolName.ANALYZE_MARKET_BETA,
    tool_arguments=MarketBetaToolArguments,
    behavior=MARKET_BETA_BEHAVIOR,
    config_schema_version=MARKET_BETA_CONFIG_SCHEMA_VERSION,
    method_version=1,
    result_schema_version=1,
    evidence_codec_version=1,
    json_envelope=MarketBetaDocument,
    settings_type=MarketBetaSettings,
    selection_settings_fields=("periods", "minimum_periods"),
    headline_terms=MARKET_BETA_HEADLINE_TERMS,
    code_terms=MARKET_BETA_CODE_TERMS,
)

STRATEGIES: Final = (MOMENTUM, GRAHAM_NUMBER, GRAHAM_GROWTH, FCF_GROWTH, PIOTROSKI, ALTMAN, MARKET_BETA)


@dataclass(frozen=True)
class PortfolioStrategyBehavior[SelT: FrozenSelection, ResultT]:
    """The strategy-owned functions of one portfolio strategy, paired with the types they mention.

    A portfolio strategy shares one invocation envelope, ``BasePortfolioAnalyzer``, and nothing else by contract: its
    result type, its metrics and its presentation are its own. This bundle holds only wiring.

    Attributes:
        selection_type: The strategy's selection class.
        result_type: The strategy's native result type.
        encode: Encodes a result as strict JSON.
        decode: Decodes stored evidence without calculation.
        native_status: Returns the status the result reports.
        document: Builds the strategy's typed document from a result and the identifier of the analysis, or ``None``.
        render: Renders a result as text in a presentation mode.
    """

    selection_type: type[SelT]
    result_type: type[ResultT]
    encode: Callable[[ResultT], StrictJsonMapping]
    decode: Callable[[StrictJsonMapping], ResultT]
    native_status: Callable[[ResultT], CalculationStatus]
    document: Callable[[ResultT, str | None], BaseModel]
    render: Callable[[ResultT, PresentationMode, str | None], str]

    def encode_object(self, evidence: object, /) -> StrictJsonMapping:
        """Encode ``evidence``, which must be exactly this strategy's result type."""
        if not isinstance(evidence, self.result_type) or type(evidence) is not self.result_type:
            raise undeclared("result type", type(evidence))
        return self.encode(evidence)

    def native_status_of(self, result: object, /) -> CalculationStatus:
        """Return the status of ``result``, which must be exactly this strategy's result type."""
        if not isinstance(result, self.result_type) or type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        return self.native_status(result)

    def document_of(self, result: object, analysis_id: str | None, /) -> BaseModel:
        """Return the document of ``result``, which must be exactly this strategy's result type."""
        if not isinstance(result, self.result_type) or type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        return self.document(result, analysis_id)

    def render_of(self, result: object, mode: PresentationMode, analysis_id: str | None, /) -> str:
        """Render ``result``, which must be exactly this strategy's result type, in ``mode``."""
        if not isinstance(result, self.result_type) or type(result) is not self.result_type:
            raise undeclared("result type", type(result))
        return self.render(result, mode, analysis_id)


@dataclass(frozen=True)
class PortfolioStrategyDescriptor:
    """One portfolio strategy's identity, versions and behavior.

    A descriptor declares wiring only: identifiers, versions, types and references to the strategy's own functions.
    ``term`` is the glossary id of the strategy's own entry; ``headline_terms`` and ``code_terms`` are declared beside
    the strategy's vocabulary, as for an instrument strategy.
    """

    analysis_id: str
    method_id: str
    alias: str
    label: str
    term: str
    behavior: PortfolioStrategyBehavior[PortfolioBetaSelection, PortfolioBetaResult]
    config_schema_version: int
    method_version: int
    result_schema_version: int
    evidence_codec_version: int
    json_envelope: type[BaseModel]
    settings_type: type[BaseModel]
    selection_settings_fields: tuple[str, ...]
    headline_terms: Mapping[str, str] = field(hash=False)
    code_terms: Mapping[str, Mapping[str, str]] = field(hash=False)


PORTFOLIO_BETA_BEHAVIOR: Final = PortfolioStrategyBehavior[PortfolioBetaSelection, PortfolioBetaResult](
    selection_type=PortfolioBetaSelection,
    result_type=PortfolioBetaResult,
    encode=encode_portfolio_beta,
    decode=decode_portfolio_beta,
    native_status=portfolio_beta_native_status,
    document=build_portfolio_beta_document,
    render=render_portfolio_beta,
)
PORTFOLIO_BETA: Final = PortfolioStrategyDescriptor(
    analysis_id=PORTFOLIO_BETA_ANALYSIS_ID,
    method_id=PORTFOLIO_BETA_METHOD_ID,
    alias=PORTFOLIO_BETA_ALIAS,
    label="Portfolio beta",
    term="portfolio-beta-strategy",
    behavior=PORTFOLIO_BETA_BEHAVIOR,
    config_schema_version=PORTFOLIO_BETA_CONFIG_SCHEMA_VERSION,
    method_version=PORTFOLIO_BETA_METHOD_VERSION,
    result_schema_version=PORTFOLIO_BETA_RESULT_SCHEMA_VERSION,
    evidence_codec_version=1,
    json_envelope=PortfolioBetaDocument,
    settings_type=PortfolioBetaSettings,
    selection_settings_fields=("periods", "minimum_periods"),
    headline_terms=PORTFOLIO_BETA_HEADLINE_TERMS,
    code_terms=PORTFOLIO_BETA_CODE_TERMS,
)

PORTFOLIO_STRATEGIES: Final = (PORTFOLIO_BETA,)
"""The closed, statically declared tuple of portfolio strategies, beside ``STRATEGIES``; nothing registers into it."""


@dataclass(frozen=True)
class StrategyIndexes:
    """Read-only lookups over one tuple of descriptors, each unique by its key."""

    by_key: Mapping[tuple[str, str], StrategyDescriptor]
    by_method_id: Mapping[str, StrategyDescriptor]
    by_alias: Mapping[str, StrategyDescriptor]
    by_tool: Mapping[ToolName, StrategyDescriptor]
    by_arguments: Mapping[type[AnalysisToolArguments], StrategyDescriptor]
    by_result_type: Mapping[type, StrategyDescriptor]
    by_envelope: Mapping[type[BaseModel], StrategyDescriptor]


def _label(descriptor: StrategyDescriptor) -> str:
    """Name a descriptor by its identity for diagnostics."""
    return f"({descriptor.analysis_id!r}, {descriptor.method_id!r})"


def _unique_index[K](
    descriptors: tuple[StrategyDescriptor, ...],
    rule: str,
    key_of: Callable[[StrategyDescriptor], K],
) -> Mapping[K, StrategyDescriptor]:
    """Index ``descriptors`` by ``key_of``, raising on a repeated key and naming both descriptors."""
    index: dict[K, StrategyDescriptor] = {}
    for descriptor in descriptors:
        key = key_of(descriptor)
        if key in index:
            raise ValueError(f"Duplicate {rule} {key!r}: declared by {_label(index[key])} and {_label(descriptor)}.")
        index[key] = descriptor
    return MappingProxyType(index)


def build_indexes(descriptors: tuple[StrategyDescriptor, ...]) -> StrategyIndexes:
    """Build every lookup from ``descriptors``, in declaration order.

    This is a pure function of its argument, so tests call it on a modified copy; it raises ``ValueError``
    naming the rule and both descriptors when a key repeats.
    """
    return StrategyIndexes(
        by_key=_unique_index(descriptors, "analysis_id+method_id", lambda item: (item.analysis_id, item.method_id)),
        by_method_id=_unique_index(descriptors, "method_id", lambda item: item.method_id),
        by_alias=_unique_index(descriptors, "alias", lambda item: item.alias),
        by_tool=_unique_index(descriptors, "tool", lambda item: item.tool),
        by_arguments=_unique_index(descriptors, "tool_arguments", lambda item: item.tool_arguments),
        by_result_type=_unique_index(descriptors, "result_type", lambda item: item.behavior.result_type),
        by_envelope=_unique_index(descriptors, "json_envelope", lambda item: item.json_envelope),
    )


_INDEXES: Final = build_indexes(STRATEGIES)
BY_METHOD_ID: Final = _INDEXES.by_method_id
BY_ALIAS: Final = _INDEXES.by_alias
BY_TOOL: Final = _INDEXES.by_tool
BY_ARGUMENTS: Final = _INDEXES.by_arguments
BY_RESULT_TYPE: Final = _INDEXES.by_result_type


def tool_for_arguments(
    arguments: AnalysisToolArguments,
    by_arguments: Mapping[type[AnalysisToolArguments], StrategyDescriptor] = BY_ARGUMENTS,
) -> ToolName:
    """Return the tool whose arguments model is exactly the type of ``arguments``.

    Args:
        arguments: A validated analysis-tool arguments model.
        by_arguments: Lookup by arguments model; the declared strategies unless a caller supplies another.

    Raises:
        UndeclaredStrategyError: If the arguments belong to no declared strategy.
    """
    return require(by_arguments, type(arguments), what="tool-arguments model").tool


def bind_handlers(
    descriptors: tuple[StrategyDescriptor, ...],
    dependencies: Mapping[ToolName, object],
    runtime: ToolRuntime,
) -> Mapping[ToolName, AnalysisToolHandler[NativeEvidence]]:
    """Bind each descriptor's handler to the dependencies supplied for its tool.

    Args:
        descriptors: The declared strategies; a descriptor tool with no dependencies entry is an error.
        dependencies: Each strategy's own dependency instance, keyed by its tool.
        runtime: The shared clock and profile resolver.

    Returns:
        A read-only mapping from tool to bound handler, in declaration order.

    Raises:
        UndeclaredStrategyError: If a descriptor tool has no dependencies entry, or an entry belongs to no
            descriptor, or a dependency instance is not exactly its strategy's dependency class.
    """
    declared = {descriptor.tool for descriptor in descriptors}
    for tool in dependencies:
        if tool not in declared:
            raise undeclared("tool", tool, {descriptor.tool: descriptor for descriptor in descriptors})
    return MappingProxyType(
        {
            descriptor.tool: descriptor.behavior.bind_handler(
                require(dependencies, descriptor.tool, what="tool dependencies"), runtime
            )
            for descriptor in descriptors
        }
    )


def evidence_codecs(descriptors: tuple[StrategyDescriptor, ...]) -> tuple[EvidenceCodec, ...]:
    """Build each descriptor's evidence codec from its versions, label and behavior, in declaration order."""
    return tuple(
        EvidenceCodec(
            label=descriptor.label,
            config_schema_version=descriptor.config_schema_version,
            older_config_schema_versions=descriptor.behavior.selection_type.older_config_schema_versions,
            method_version=descriptor.method_version,
            result_schema_version=descriptor.result_schema_version,
            evidence_codec_version=descriptor.evidence_codec_version,
            encode=descriptor.behavior.encode_object,
            decode=descriptor.behavior.decode_for,
            older_method_versions=descriptor.older_method_versions,
        )
        for descriptor in descriptors
    )


def evidence_by_key(descriptors: tuple[StrategyDescriptor, ...]) -> Mapping[tuple[str, str], EvidenceCodec]:
    """Return each descriptor's evidence codec keyed by ``(analysis_id, method_id)``, read-only."""
    return MappingProxyType(
        {
            (descriptor.analysis_id, descriptor.method_id): codec
            for descriptor, codec in zip(descriptors, evidence_codecs(descriptors), strict=True)
        }
    )


def run_specs_by_key(descriptors: tuple[StrategyDescriptor, ...]) -> Mapping[tuple[str, str], RunSpec]:
    """Return each descriptor's run spec keyed by ``(analysis_id, method_id)``, read-only."""
    return MappingProxyType(
        {
            (descriptor.analysis_id, descriptor.method_id): RunSpec(
                method_version=descriptor.method_version,
                result_schema_version=descriptor.result_schema_version,
                evidence_codec_version=descriptor.evidence_codec_version,
                encode=partial(encode_with, codec),
            )
            for descriptor, codec in zip(descriptors, evidence_codecs(descriptors), strict=True)
        }
    )


def replays_by_key(descriptors: tuple[StrategyDescriptor, ...]) -> Mapping[tuple[str, str], ReplayProjector]:
    """Return each descriptor's replay projector keyed by ``(analysis_id, method_id)``, read-only."""
    return MappingProxyType(
        {(descriptor.analysis_id, descriptor.method_id): descriptor.behavior.project_for for descriptor in descriptors}
    )


def documents_by_key(
    descriptors: tuple[StrategyDescriptor, ...],
) -> Mapping[tuple[str, str], ReplayDocumentProjector]:
    """Return each descriptor's replay document projector keyed by ``(analysis_id, method_id)``, read-only."""
    return MappingProxyType(
        {(descriptor.analysis_id, descriptor.method_id): descriptor.behavior.document_for for descriptor in descriptors}
    )


def headlines_by_key(
    descriptors: tuple[StrategyDescriptor, ...],
) -> Mapping[tuple[str, str], Callable[[object], Headline]]:
    """Return each descriptor's headline function keyed by ``(analysis_id, method_id)``, read-only."""
    return MappingProxyType(
        {(descriptor.analysis_id, descriptor.method_id): descriptor.behavior.headline_for for descriptor in descriptors}
    )


EVIDENCE_BY_KEY: Final = evidence_by_key(STRATEGIES)
RUN_SPECS_BY_KEY: Final = run_specs_by_key(STRATEGIES)
REPLAYS_BY_KEY: Final = replays_by_key(STRATEGIES)
DOCUMENTS_BY_KEY: Final = documents_by_key(STRATEGIES)
HEADLINES_BY_KEY: Final = headlines_by_key(STRATEGIES)


def run_spec_for(
    selection: SelectionMember, run_specs: Mapping[tuple[str, str], RunSpec] = RUN_SPECS_BY_KEY
) -> RunSpec:
    """Return the run spec of the strategy that owns ``selection``.

    Raises:
        UndeclaredStrategyError: If no declared strategy has the selection's identifiers.
    """
    return require(run_specs, (selection.analysis_id, selection.method_id), what="run spec")


DESCRIPTORS_BY_KEY: Final = MappingProxyType(
    {(descriptor.analysis_id, descriptor.method_id): descriptor for descriptor in STRATEGIES}
)


def sec_edgar_strategy_label(selection: SelectionMember) -> str | None:
    """Return the label of the strategy that owns ``selection`` when the selection reads SEC EDGAR, else ``None``.

    Raises:
        UndeclaredStrategyError: If no declared strategy has the selection's identifiers.
    """
    descriptor = require(DESCRIPTORS_BY_KEY, (selection.analysis_id, selection.method_id), what="strategy")
    return descriptor.label if descriptor.behavior.reads_sec_edgar_for(selection) else None
