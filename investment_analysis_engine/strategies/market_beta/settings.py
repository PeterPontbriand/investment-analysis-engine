"""Market beta's settings file: the values a user may tune without changing what the method is."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.strategies.market_beta.vocabulary import MAX_PERIODS, MIN_MINIMUM_PERIODS, MIN_PERIODS


class MarketBetaSettings(BaseModel):
    """The validated settings of the strategy.

    The model has no defaults: the ``settings.toml`` beside this module gives every key its shipped value, and the
    user's settings file may override any of them.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    periods: int = Field(ge=MIN_PERIODS, le=MAX_PERIODS, strict=True)
    """``periods``: the calendar months the window spans, ending with the last complete month."""

    minimum_periods: int = Field(ge=MIN_MINIMUM_PERIODS, le=MAX_PERIODS, strict=True)
    """``minimum_periods``: the fewest month pairs a beta is calculated from; at most ``periods``."""

    usd_benchmark: str = Field(min_length=1, strict=True)
    """``usd_benchmark``: the benchmark ticker when returns are measured in US dollars."""

    cad_benchmark: str = Field(min_length=1, strict=True)
    """``cad_benchmark``: the benchmark ticker when returns are measured in Canadian dollars."""

    @field_validator("usd_benchmark", "cad_benchmark")
    @classmethod
    def _normalize_benchmark(cls, value: str) -> str:
        """Return the ticker in its normalized form."""
        return normalize_ticker(value)

    @model_validator(mode="after")
    def _require_minimum_within_window(self) -> Self:
        """Require the minimum number of pairs not to exceed the window."""
        if self.minimum_periods > self.periods:
            raise ValueError("minimum_periods must not be larger than periods.")
        return self

    def default_benchmark(self, return_currency: str) -> str | None:
        """Return the benchmark for ``return_currency``, or ``None`` when no default is set for that currency."""
        return {"USD": self.usd_benchmark, "CAD": self.cad_benchmark}.get(return_currency)
