"""The Market beta strategy's immutable workspace selection snapshot."""

from collections.abc import Mapping
from datetime import datetime

from pydantic import AwareDatetime, Field, field_validator, model_validator

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.analysis.selection_base import FrozenSelection, SelectionRuleError
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.reporting.documents.shared_fields import ANALYSIS_ID_TEXT, METHOD_ID_TEXT
from investment_analysis_engine.strategies.market_beta.analyzer import MarketBetaConfig
from investment_analysis_engine.strategies.market_beta.vocabulary import (
    ANALYSIS_ID,
    CONFIG_SCHEMA_VERSION,
    MAX_PERIODS,
    METHOD_ID,
    MIN_MINIMUM_PERIODS,
    MIN_PERIODS,
    RETURN_CURRENCIES,
    AnalysisId,
    ConfigSchemaVersion,
    MethodId,
)


class MarketBetaSelection(FrozenSelection):
    """The Market beta selection: the window, the benchmark, the return currency and the shared fields.

    ``periods`` and ``minimum_periods`` are copied from the strategy's settings when the selection is created, so a
    later edit of the settings never changes a saved entry. ``benchmark`` and ``return_currency`` stay empty unless
    chosen: the return currency then follows the instrument's quote currency, and the benchmark the return currency.
    """

    analysis_id: AnalysisId = Field(default=ANALYSIS_ID, description=ANALYSIS_ID_TEXT)
    method_id: MethodId = Field(default=METHOD_ID, description=METHOD_ID_TEXT)
    config_schema_version: ConfigSchemaVersion = Field(
        default=CONFIG_SCHEMA_VERSION, description="The version of the settings shape this selection uses."
    )
    periods: int = Field(
        title="Months",
        strict=True,
        description=(
            f"Number of calendar months of returns the beta looks back over, from {MIN_PERIODS} to {MAX_PERIODS}, "
            "ending with the last complete month."
        ),
        json_schema_extra={"x-term": "beta-periods"},
    )
    minimum_periods: int = Field(
        title="Minimum months",
        strict=True,
        description=(
            f"Fewest months with a return for both the instrument and the benchmark that a beta needs, from "
            f"{MIN_MINIMUM_PERIODS} up to the number of months."
        ),
        json_schema_extra={"x-term": "beta-periods"},
    )
    benchmark: str | None = Field(
        title="Benchmark",
        default=None,
        description=(
            "Ticker of the market the instrument is compared with; leave empty for the default of the return currency."
        ),
        json_schema_extra={"x-term": "beta-benchmark"},
    )
    return_currency: str | None = Field(
        title="Return currency",
        default=None,
        description=(
            f"Currency the returns are measured in, {' or '.join(RETURN_CURRENCIES)}; leave empty for the "
            "instrument's quote currency."
        ),
        json_schema_extra={"x-term": "return-currency"},
    )
    as_of: AwareDatetime | None = Field(
        title="As of",
        default=None,
        description=(
            "Run the analysis as of this date (the end of that day, UTC) or this moment, "
            "which needs a timezone offset; leave empty for the latest data."
        ),
        json_schema_extra={"x-term": "as-of-date"},
    )
    use_cache: bool = Field(
        title="Use cached data",
        default=True,
        strict=True,
        description="Whether the analysis may read and write the local cache of fetched data.",
        json_schema_extra={"x-term": "cache"},
    )

    @model_validator(mode="before")
    @classmethod
    def _require_periods_in_range(cls, data: object) -> object:
        """Reject a number of months outside its range, with a message that names the field and its value."""
        if not isinstance(data, Mapping):
            return data
        rules = (
            ("periods", MIN_PERIODS, "beta.periods_range"),
            ("minimum_periods", MIN_MINIMUM_PERIODS, "beta.minimum_periods_range"),
        )
        for name, low, rule in rules:
            value = data.get(name)
            if type(value) is int and not low <= value <= MAX_PERIODS:
                raise SelectionRuleError(
                    f"Invalid number of months: {{{name}}} must be from {low} to {MAX_PERIODS} "
                    f"(received {{{name}_value}}).",
                    fields=(name,),
                    rule=rule,
                    arguments={f"{name}_value": value},
                )
        return data

    @field_validator("benchmark")
    @classmethod
    def _normalize_benchmark(cls, value: str | None) -> str | None:
        """Return the benchmark ticker trimmed and in upper case; reject an empty one."""
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise SelectionRuleError(
                "{benchmark} must be a ticker or left empty.", fields=("benchmark",), rule="beta.benchmark_empty"
            )
        return normalized

    @field_validator("return_currency")
    @classmethod
    def _normalize_return_currency(cls, value: str | None) -> str | None:
        """Return the currency code in upper case; reject a currency the Bank of Canada rate does not convert."""
        if value is None:
            return None
        normalized = value.strip().upper()
        if normalized not in RETURN_CURRENCIES:
            raise SelectionRuleError(
                f"{{return_currency}} must be {' or '.join(RETURN_CURRENCIES)}, or left empty.",
                fields=("return_currency",),
                rule="beta.return_currency",
            )
        return normalized

    @model_validator(mode="after")
    def _require_minimum_within_window(self) -> "MarketBetaSelection":
        """Require the minimum number of months not to exceed the window, as the analyzer does."""
        if self.minimum_periods > self.periods:
            raise SelectionRuleError(
                "Invalid number of months: {minimum_periods} ({minimum_periods_value}) must not be larger than "
                "{periods} ({periods_value}).",
                fields=("minimum_periods", "periods"),
                rule="beta.minimum_within_periods",
                arguments={"minimum_periods_value": self.minimum_periods, "periods_value": self.periods},
            )
        return self

    def to_market_beta_config(self) -> MarketBetaConfig:
        """Return the analyzer configuration carrying this snapshot's values."""
        return MarketBetaConfig(
            periods=self.periods,
            minimum_periods=self.minimum_periods,
            benchmark=self.benchmark,
            return_currency=self.return_currency,
        )

    def to_analysis_context(
        self, executed_at: datetime, instrument_profile: InstrumentProfile | None = None
    ) -> AnalysisContext:
        """Return the run context for this snapshot's persisted ``as_of``/``use_cache``."""
        return AnalysisContext(
            as_of=self.as_of,
            executed_at=executed_at,
            use_cache=self.use_cache,
            instrument_profile=instrument_profile,
        )


def reads_sec_edgar(selection: MarketBetaSelection) -> bool:
    """Return whether the selection reads SEC EDGAR: never, because Market beta reads prices only (BT9)."""
    del selection
    return False
