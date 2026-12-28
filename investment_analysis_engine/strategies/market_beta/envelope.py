"""The Market beta strategy's ``--json`` document.

It holds the document version and the typed model. The document is the complete result plus the shared header and
tail: the window, the benchmark and the return currency, the statistics, the two price series with their month-end
closes and conversions, the month pairs and the failure that stopped a run.
"""

from datetime import date
from typing import ClassVar, Final

from pydantic import Field

from investment_analysis_engine.analysis.shared.monthly_returns import MissingReturnReason
from investment_analysis_engine.core.metric_result import ReasonCode
from investment_analysis_engine.data.exchange_rate import RateFailure
from investment_analysis_engine.reporting.documents.license_marks import LicenseDeclarations
from investment_analysis_engine.reporting.documents.shared_fields import (
    INPUT_FAILURE_NAME_TEXT,
    METHOD_VERSION_TEXT,
    PROVIDER_ID_TEXT,
    QUOTE_CURRENCY_TEXT,
    RESULT_SCHEMA_VERSION_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import (
    DocumentPart,
    ExplainedMetricResultPart,
    ExplanationPart,
    MetricResultPart,
)
from investment_analysis_engine.reporting.documents.strategy_document import (
    StrategyDocumentHeader,
    StrategyDocumentTail,
)
from investment_analysis_engine.strategies.market_beta.vocabulary import AnalysisId, MethodId

DOCUMENT_SCHEMA_VERSION: Final = 1

_MONTH_TEXT: Final = "A calendar month, written `YYYY-MM`."


class MarketBetaStatisticsPart(DocumentPart):
    """The statistics of the regression of the instrument's monthly returns on the benchmark's."""

    beta: MetricResultPart
    adjusted_beta: MetricResultPart
    correlation: ExplainedMetricResultPart
    r_squared: ExplainedMetricResultPart
    standard_error: ExplainedMetricResultPart
    pair_count: int = Field(description="The number of month pairs the statistics use.")


class MarketBetaConversionPart(DocumentPart):
    """Where the rates that converted a series' month-end closes come from."""

    source: str = Field(description="The provider of the rates: `bank_of_canada`.")
    series: str = Field(description="The rate's series: Canadian dollars per one US dollar.")
    label: str = Field(description="How the rate is described: an indicative daily average.")
    target_currency: str = Field(description="The return currency the closes are converted into.")


class MarketBetaMonthEndPart(DocumentPart):
    """The close of one complete month's last trading day, and its value in the return currency."""

    month: str = Field(description=_MONTH_TEXT)
    day: date = Field(description="The last trading day of the month in the series.")
    close: float = Field(description="The adjusted close of that day, in the series' own currency.")
    converted_close: float | None = Field(
        description="The close in the return currency; null when the conversion could not be made."
    )
    rate: float | None = Field(description="The rate used, or null when no conversion was made.")
    rate_date: date | None = Field(description="The date the rate describes, or null when no conversion was made.")
    failure: RateFailure | None = Field(
        description="Why a needed conversion could not be made, or null when it was made or not needed."
    )


class MarketBetaMissingMonthPart(DocumentPart):
    """A month of the window for which a series has no monthly return."""

    month: str = Field(description=_MONTH_TEXT)
    reason: MissingReturnReason


class MarketBetaSeriesPart(DocumentPart):
    """The price series of one side of the regression: the instrument or the benchmark."""

    ticker: str = Field(description="The ticker of the series.")
    currency: str | None = Field(description=QUOTE_CURRENCY_TEXT)
    provider_id: str | None = Field(description=PROVIDER_ID_TEXT)
    price_adjustment: str | None = Field(
        description="How the data source adjusted the closes, such as `adjusted` for splits and dividends."
    )
    observation_count: int | None = Field(description="The number of daily closes the data source returned.")
    closes_through: date = Field(
        description=(
            "The last day whose close the series may use: the day before the boundary's date, or the last day whose "
            "session had certainly ended when the data was read, whichever is earlier."
        )
    )
    conversion: MarketBetaConversionPart | None = Field(
        description="Where the conversion rates come from; null when the series is already in the return currency."
    )
    month_ends: tuple[MarketBetaMonthEndPart, ...] = Field(
        description="The month-end closes of the window and of the month before it, in month order."
    )
    missing: tuple[MarketBetaMissingMonthPart, ...] = Field(
        description="The months of the window with no return for this series, each with the reason, in month order."
    )


class MarketBetaPairPart(DocumentPart):
    """The returns of the instrument and of the benchmark in one calendar month."""

    month: str = Field(description=_MONTH_TEXT)
    instrument: float = Field(description="The instrument's simple return for the month (0.05 is 5 percent).")
    benchmark: float = Field(description="The benchmark's simple return for the month.")


class MarketBetaInputFailurePart(DocumentPart):
    """The input whose provider failure stopped the run, and the explanation."""

    input_name: str = Field(description=INPUT_FAILURE_NAME_TEXT)
    reason: str = Field(description="What the data source reported, in words for an investor.")


class MarketBetaBody(DocumentPart):
    """The keys only the Market beta document writes.

    ``explanation`` is null exactly when the run's status is ``ok`` or ``invalid_input``.
    """

    result_schema_version: int = Field(description=RESULT_SCHEMA_VERSION_TEXT)
    method_version: int = Field(description=METHOD_VERSION_TEXT)
    reason_code: ReasonCode | None
    reason: str | None = Field(description="Why the run has no beta, in words for an investor; null when it has one.")
    explanation: ExplanationPart | None
    periods: int = Field(description="The calendar months of the window.")
    minimum_periods: int = Field(description="The fewest month pairs the run required for a beta.")
    first_month: str = Field(description="The first month of the window, written `YYYY-MM`.")
    last_month: str = Field(
        description="The last month of the window, the last complete month before the boundary, written `YYYY-MM`."
    )
    return_currency: str | None = Field(
        description="The currency the returns are measured in; null when it could not be decided."
    )
    benchmark: str | None = Field(description="The benchmark ticker; null when none could be chosen.")
    benchmark_is_default: bool = Field(description="Whether the benchmark is the default for the return currency.")
    statistics: MarketBetaStatisticsPart | None
    instrument: MarketBetaSeriesPart | None
    benchmark_series: MarketBetaSeriesPart | None
    pairs: tuple[MarketBetaPairPart, ...] = Field(
        description="The months of the window in which both series have a return, in month order."
    )
    input_failure: MarketBetaInputFailurePart | None


class MarketBetaDocument(StrategyDocumentTail, MarketBetaBody, StrategyDocumentHeader[AnalysisId, MethodId]):
    """The Market beta document.

    ``beta --json`` and a replay write it.
    """

    LICENSE_DECLARATIONS: ClassVar[LicenseDeclarations] = LicenseDeclarations(
        derived={
            "reason": ("instrument", "benchmark_series"),
            "explanation": ("instrument", "benchmark_series"),
            "statistics": ("pairs",),
            "instrument": (),
            "benchmark_series": (),
            "pairs": ("instrument", "benchmark_series"),
        },
        no_provider_data=frozenset(
            {
                "result_schema_version",
                "method_version",
                "reason_code",
                "periods",
                "minimum_periods",
                "first_month",
                "last_month",
                "return_currency",
                "benchmark",
                "benchmark_is_default",
                "input_failure",
            }
        ),
        headline={"beta": ("statistics",), "adjusted_beta": ("statistics",), "benchmark": ("benchmark",)},
    )
    """The pairs are computed from both series' closes and the conversion rates, which each series part names."""
