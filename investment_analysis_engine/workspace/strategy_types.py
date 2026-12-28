"""The closed unions of the supported strategies' native evidence and persisted selections."""

from typing import Annotated

from pydantic import Field

from investment_analysis_engine.strategies.altman.analyzer import AltmanResult
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.fcf_growth.models import FCFEarningsGrowthResult
from investment_analysis_engine.strategies.fcf_growth.selection import FCFGrowthSelection
from investment_analysis_engine.strategies.graham_growth.selection import GrahamGrowthSelection
from investment_analysis_engine.strategies.graham_growth.service import GrahamGrowthAnalysis
from investment_analysis_engine.strategies.graham_number.selection import GrahamNumberSelection
from investment_analysis_engine.strategies.graham_number.service import GrahamNumberAnalysis
from investment_analysis_engine.strategies.market_beta.analyzer import MarketBetaResult
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection
from investment_analysis_engine.strategies.momentum.analyzer import MomentumRun
from investment_analysis_engine.strategies.momentum.selection import MomentumSelection
from investment_analysis_engine.strategies.piotroski.analyzer import PiotroskiResult
from investment_analysis_engine.strategies.piotroski.selection import PiotroskiSelection

NativeEvidence = (
    MomentumRun
    | GrahamNumberAnalysis
    | GrahamGrowthAnalysis
    | FCFEarningsGrowthResult
    | PiotroskiResult
    | AltmanResult
    | MarketBetaResult
)
SelectionMember = (
    MomentumSelection
    | GrahamNumberSelection
    | GrahamGrowthSelection
    | FCFGrowthSelection
    | PiotroskiSelection
    | AltmanSelection
    | MarketBetaSelection
)
AnalysisSelection = Annotated[SelectionMember, Field(discriminator="method_id")]
