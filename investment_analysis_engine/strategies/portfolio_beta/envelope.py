"""The Portfolio beta strategy's ``--json`` document.

It holds the document version and the typed model. The document is the complete result: the setup, the amounts in the
return currency, the conversion, the statistics of the invested part and of the whole portfolio, each holding with its
weight and contribution, the holdings left out with the reason, the holdings that shorten the window and the month
pairs.

A portfolio document is marked with license classes as a whole, because it holds the user's own holdings beside values
computed from provider data: a client that may not pass on the provider data may not pass on any of it.
"""

from datetime import date
from decimal import Decimal
from typing import Final

from pydantic import Field, computed_field

from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.reporting.documents.license_marks import (
    LicenseClassesPart,
    classes_of_providers,
    provider_ids_in,
    whole_document_marks,
)
from investment_analysis_engine.reporting.documents.shared_fields import (
    ANALYSIS_ID_TEXT,
    METHOD_ID_TEXT,
    METHOD_VERSION_TEXT,
    RESULT_SCHEMA_VERSION_TEXT,
    SCHEMA_VERSION_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import DocumentPart, MetricResultPart
from investment_analysis_engine.reporting.documents.timestamp import DocumentAsOf, DocumentTimestamp
from investment_analysis_engine.strategies.portfolio_beta.vocabulary import AnalysisId, MethodId, PortfolioBetaReason

DOCUMENT_SCHEMA_VERSION: Final = 1

_MONTH_TEXT: Final = "A calendar month, written `YYYY-MM`."
_AMOUNT_TEXT: Final = "An amount as decimal text, in the return currency, to the cent."


class PortfolioBetaStatisticsPart(DocumentPart):
    """The statistics of the regression of the invested part's monthly returns on the benchmark's."""

    beta: MetricResultPart
    adjusted_beta: MetricResultPart
    correlation: MetricResultPart
    r_squared: MetricResultPart
    standard_error: MetricResultPart
    pair_count: int = Field(description="The number of common months the statistics use.")


class PortfolioBetaWholePart(DocumentPart):
    """The beta of the whole portfolio: the invested part's statistics scaled by the invested share; cash has beta 0."""

    cash_share: float = Field(description="The share of the invested value plus cash that is cash, 0 to 1.")
    beta: MetricResultPart
    adjusted_beta: MetricResultPart
    standard_error: MetricResultPart


class PortfolioBetaConversionPart(DocumentPart):
    """The Bank of Canada rate that converted the amounts in the other currency."""

    source: str = Field(description="The provider of the rate: `bank_of_canada`.")
    series: str = Field(description="The rate's series: Canadian dollars per one US dollar.")
    rate: float = Field(description="The rate used.")
    rate_date: date = Field(description="The date the rate describes.")
    usable_from: date = Field(description="The first day an amount may use the rate: the day after its date.")
    fetched_at: DocumentTimestamp = Field(description="When the engine read the rate.")


class PortfolioBetaPairPart(DocumentPart):
    """The returns of the portfolio and of the benchmark in one common month."""

    month: str = Field(description=_MONTH_TEXT)
    portfolio: float = Field(description="The portfolio's simple return for the month (0.05 is 5 percent).")
    benchmark: float = Field(description="The benchmark's simple return for the month.")


class PortfolioBetaHoldingPair(DocumentPart):
    """The returns of one holding and of the benchmark in one month the holding has."""

    month: str = Field(description=_MONTH_TEXT)
    holding: float = Field(description="The holding's simple return for the month, in the return currency.")
    benchmark: float = Field(description="The benchmark's simple return for the month.")


class PortfolioBetaHoldingPart(DocumentPart):
    """One holding the beta includes."""

    reference: str = Field(description="The client's key for the line.")
    label: str | None = Field(description="The line's label; text from outside the engine, null when none was given.")
    ticker: str = Field(description="The holding's ticker.")
    currency: str = Field(description="The currency of `value`.")
    value: Decimal = Field(description="The line's value in its own currency, as decimal text.")
    converted_value: Decimal = Field(description=_AMOUNT_TEXT)
    weight: float = Field(description="The share of the invested value, 0 to 1.")
    weight_with_cash: float = Field(description="The share of the invested value plus cash, 0 to 1.")
    own_pair_count: int = Field(description="The holding's own month pairs in the window.")
    beta: float | None = Field(description="The holding's raw beta on the common months; null when it has none.")
    contribution: float | None = Field(description="The weight times the beta; null when the holding has no beta.")
    provider_id: str | None = Field(description="The provider of the holding's prices.")
    price_currency: str | None = Field(description="The currency the provider quotes the holding in.")
    price_adjustment: str | None = Field(description="How the provider adjusted the closes, such as `adjusted`.")
    converted: bool = Field(description="Whether the holding's closes were converted into the return currency.")
    pairs: tuple[PortfolioBetaHoldingPair, ...] = Field(
        description="The holding's month pairs in the window, in month order."
    )


class PortfolioBetaLeftOutPart(DocumentPart):
    """One holding the beta leaves out, and why."""

    reference: str = Field(description="The client's key for the line.")
    label: str | None = Field(description="The line's label; text from outside the engine, null when none was given.")
    ticker: str | None = Field(description="The holding's ticker; null for a holding with none.")
    currency: str = Field(description="The currency of `value`.")
    value: Decimal = Field(description="The line's value in its own currency, as decimal text.")
    converted_value: Decimal | None = Field(description="The value in the return currency; null when it has none.")
    share_of_invested: float | None = Field(
        description="The converted value as a share of the invested value; null when either is unknown."
    )
    reason_code: PortfolioBetaReason
    reason: str = Field(description="Why the holding is left out, in words for an investor.")


class PortfolioBetaCashPart(DocumentPart):
    """Cash in one currency."""

    currency: str = Field(description="The currency of the cash, USD or CAD.")
    amount: Decimal = Field(description="The cash in its own currency, as decimal text.")
    converted_amount: Decimal = Field(description=_AMOUNT_TEXT)


class PortfolioBetaLimitingPart(DocumentPart):
    """An included holding that lacks a month all the other included holdings share."""

    reference: str = Field(description="The client's key for the line.")
    ticker: str = Field(description="The holding's ticker.")
    own_pair_count: int = Field(description="The holding's own month pairs in the window.")
    first_month: str = Field(description="The holding's first month with a pair, written `YYYY-MM`.")
    last_month: str = Field(description="The holding's last month with a pair, written `YYYY-MM`.")
    blocking_months: int = Field(description="How many of the other holdings' common months the holding lacks.")
    common_pair_count_without: int = Field(description="The common months if only this holding were left out.")


class PortfolioBetaDocument(DocumentPart):
    """The Portfolio beta document.

    ``portfolio-beta --json``, the job document and a saved portfolio analysis write it.
    """

    schema_version: int = Field(description=SCHEMA_VERSION_TEXT)
    analysis: AnalysisId = Field(description=ANALYSIS_ID_TEXT)
    method: MethodId = Field(description=METHOD_ID_TEXT)
    result_schema_version: int = Field(description=RESULT_SCHEMA_VERSION_TEXT)
    method_version: int = Field(description=METHOD_VERSION_TEXT)
    portfolio_analysis_id: str | None = Field(
        description="The identifier of the analysis, the job's and the saved run's; null for a run no job made."
    )
    status: CalculationStatus
    reason_code: PortfolioBetaReason | None
    reason: str | None = Field(description="Why the run has no beta, in words for an investor; null when it has one.")
    requested_as_of: DocumentAsOf | None = Field(
        description="The point-in-time boundary the caller asked for; null when the run used the current time."
    )
    effective_as_of: DocumentAsOf
    return_currency: str = Field(description="The currency the amounts and returns are measured in.")
    benchmark: str = Field(description="The benchmark ticker.")
    benchmark_is_default: bool = Field(description="Whether the benchmark is the default for the return currency.")
    periods: int = Field(description="The calendar months of the window.")
    minimum_periods: int = Field(description="The fewest common months the run required for a beta.")
    first_month: str = Field(description="The first month of the window, written `YYYY-MM`.")
    last_month: str = Field(
        description="The last month of the window, the last complete month before the boundary, written `YYYY-MM`."
    )
    common_pair_count: int = Field(description="The months in which every included holding has a return.")
    invested_value: Decimal = Field(description=_AMOUNT_TEXT)
    left_out_value: Decimal = Field(description=_AMOUNT_TEXT)
    cash_value: Decimal = Field(description=_AMOUNT_TEXT)
    coverage: float | None = Field(
        description="The invested value as a share of the invested plus left-out value, 0 to 1; null without holdings."
    )
    conversion: PortfolioBetaConversionPart | None
    invested: PortfolioBetaStatisticsPart | None
    whole: PortfolioBetaWholePart | None
    holdings: tuple[PortfolioBetaHoldingPart, ...] = Field(
        description="The included holdings, the largest absolute contribution first."
    )
    left_out: tuple[PortfolioBetaLeftOutPart, ...] = Field(
        description="The holdings left out of the beta, in the order of the request."
    )
    cash: tuple[PortfolioBetaCashPart, ...] = Field(
        description="The cash of the portfolio, one entry for each currency, with its converted amount."
    )
    limiting_holdings: tuple[PortfolioBetaLimitingPart, ...] = Field(
        description="The holdings that shorten the window, the most blocking first."
    )
    pairs: tuple[PortfolioBetaPairPart, ...] = Field(
        description="The portfolio's and the benchmark's returns in the common months, in month order."
    )
    warnings: tuple[str, ...] = Field(description="Warnings about the run, in words for an investor.")
    limitations: tuple[str, ...] = Field(
        description="Limits of the method that apply to this result, in words for an investor."
    )

    @computed_field(  # type: ignore[prop-decorator]
        description=(
            "The license classes of the provider data in the document. The document is marked as a whole: its parts "
            "are not marked one by one."
        )
    )
    @property
    def license_classes(self) -> LicenseClassesPart:
        """Return the license marks of this document, as a whole."""
        return whole_document_marks(classes_of_providers(provider_ids_in(self)))


__all__ = [
    "DOCUMENT_SCHEMA_VERSION",
    "PortfolioBetaCashPart",
    "PortfolioBetaConversionPart",
    "PortfolioBetaDocument",
    "PortfolioBetaHoldingPair",
    "PortfolioBetaHoldingPart",
    "PortfolioBetaLeftOutPart",
    "PortfolioBetaLimitingPart",
    "PortfolioBetaPairPart",
    "PortfolioBetaStatisticsPart",
    "PortfolioBetaWholePart",
]
