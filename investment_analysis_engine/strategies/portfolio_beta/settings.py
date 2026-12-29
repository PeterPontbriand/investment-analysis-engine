"""Portfolio beta's settings file: the values a user may tune without changing what the method is.

The default benchmark of each return currency is a Market beta setting, because the benchmark is the same for both.
"""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from investment_analysis_engine.strategies.portfolio_beta.vocabulary import (
    MAX_PERIODS,
    MIN_MINIMUM_PERIODS,
    MIN_PERIODS,
)


class PortfolioBetaSettings(BaseModel):
    """The validated settings of the strategy.

    The model has no defaults: the ``settings.toml`` beside this module gives every key its shipped value, and the
    user's settings file may override any of them.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    periods: int = Field(ge=MIN_PERIODS, le=MAX_PERIODS, strict=True)
    """``periods``: the calendar months the window spans, ending with the last complete month."""

    minimum_periods: int = Field(ge=MIN_MINIMUM_PERIODS, le=MAX_PERIODS, strict=True)
    """``minimum_periods``: the fewest common months a beta is calculated from; at most ``periods``."""

    @model_validator(mode="after")
    def _require_minimum_within_window(self) -> Self:
        """Require the minimum number of months not to exceed the window."""
        if self.minimum_periods > self.periods:
            raise ValueError("minimum_periods must not be larger than periods.")
        return self
