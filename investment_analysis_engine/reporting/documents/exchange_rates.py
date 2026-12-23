"""The exchange-rate document: the newest published rate, or the published rates of a range of days, of one series.

``GET /v1/exchange-rates`` answers it and the command line writes it with ``ian exchange-rates --json``. The document
lists published rates and chooses none: :data:`RATE_RULE_TEXT` states which rate the engine uses for a value dated on a
day, so a client that applies the rule applies the same one. A rate that cannot be found is a reason code on the
document, never a zero.
"""

from datetime import date
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.data.exchange_rate import (
    BANK_OF_CANADA_PROVIDER_ID,
    MAX_RATE_AGE,
    ExchangeRate,
    RateFailure,
)
from investment_analysis_engine.data.exchange_rate_lookup import ExchangeRateLookup
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.reporting.documents.license_marks import LicenseClassesPart, classes_of_providers
from investment_analysis_engine.reporting.documents.shared_fields import PROVIDER_ID_TEXT, SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp

RATE_RULE_TEXT: Final = (
    "The rate the engine uses for a value dated on a day is the rate dated that day, or the newest earlier one that is "
    f"at most {MAX_RATE_AGE.days} days older than the day, and only one the engine had read by then; no such rate "
    "means the value cannot be converted."
)
"""The rule that chooses a rate for a date. A client that converts values applies it and cites it."""

SERIES_LABEL: Final = "indicative daily average"
"""What the Bank of Canada calls the rate."""


class ExchangeRateItem(BaseModel):
    """One day's published rate."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rate_date: date = Field(description="The day the rate describes, as YYYY-MM-DD.")
    rate: float = Field(description="Canadian dollars for one US dollar, as the Bank of Canada publishes it.")
    usable_from: date = Field(
        description="The first day a value may use this rate, as YYYY-MM-DD: the day after `rate_date`."
    )
    fetched_at: DocumentTimestamp = Field(description="When the engine read the rate from the Bank of Canada.")


class ExchangeRatesDocument(BaseModel):
    """The published rates of one series: the newest one, or those of a range of days.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    series: str = Field(description="The identifier of the rate series, `FXUSDCAD`.")
    base_currency: str = Field(description="The currency that one unit of is priced: `USD`.")
    quote_currency: str = Field(description="The currency the rate is written in: `CAD`.")
    source: str = Field(description=PROVIDER_ID_TEXT)
    rate_label: str = Field(description="What kind of rate it is, as the Bank of Canada calls it.")
    range_start: date | None = Field(
        description="The first day of the requested range, as YYYY-MM-DD; null when the newest rate was asked for."
    )
    range_end: date | None = Field(
        description="The last day of the requested range, as YYYY-MM-DD; null when the newest rate was asked for."
    )
    evaluated_at: DocumentTimestamp = Field(description="When the request was answered.")
    items: tuple[ExchangeRateItem, ...] = Field(
        description=(
            "The published rates, oldest first: for the newest rate, at most one; for a range, every rate dated in "
            "the range. A day with no published rate, such as a weekend or a holiday, has no item, and a range "
            "before 2017-01-03, when the series begins, starts at the first published rate. " + RATE_RULE_TEXT
        )
    )
    reason_code: RateFailure | None = Field(
        description=(
            "`exchange_rate_unavailable` when the Bank of Canada could not be read for some days of the request, or "
            "when no newest rate was found, so `items` can be incomplete; `exchange_rate_stale` when the newest rate "
            f"is dated more than {MAX_RATE_AGE.days} days before today. Null otherwise."
        )
    )
    reason: str | None = Field(description="The same as `reason_code`, in words for people; null when it is null.")
    license_classes: LicenseClassesPart = Field(
        description="The license classes of the Bank of Canada data in the document, for the document as a whole."
    )


_REASONS: Final = {
    RateFailure.UNAVAILABLE: (
        "The Bank of Canada could not be read for some of these days, or holds no rate for them, so the list can be "
        "incomplete."
    ),
    RateFailure.STALE: f"The newest rate is dated more than {MAX_RATE_AGE.days} days before today.",
}


def _item(rate: ExchangeRate) -> ExchangeRateItem:
    """Return the document item of one stored rate."""
    return ExchangeRateItem(
        rate_date=rate.rate_date, rate=rate.value, usable_from=rate.usable_from, fetched_at=rate.fetched_at
    )


def build_exchange_rates_document(result: ExchangeRateLookup) -> ExchangeRatesDocument:
    """Build the document of an exchange-rate lookup."""
    classes = classes_of_providers((BANK_OF_CANADA_PROVIDER_ID,))
    return ExchangeRatesDocument(
        series=result.series,
        base_currency="USD",
        quote_currency="CAD",
        source=BANK_OF_CANADA_PROVIDER_ID,
        rate_label=SERIES_LABEL,
        range_start=result.range_start,
        range_end=result.range_end,
        evaluated_at=result.evaluated_at,
        items=tuple(_item(rate) for rate in result.rates),
        reason_code=result.failure,
        reason=None if result.failure is None else _REASONS[result.failure],
        license_classes=LicenseClassesPart(
            document=classes, parts={"items": classes} if result.rates and classes else {}
        ),
    )


def render_exchange_rates_text(document: ExchangeRatesDocument) -> str:
    """Return the exchange-rate document as text, one line for each rate."""
    scope = (
        "Newest published rate"
        if document.range_start is None
        else f"Published rates from {document.range_start} to {document.range_end}"
    )
    lines = [
        f"{scope} ({document.series}, {document.quote_currency} for one {document.base_currency}, "
        f"{document.rate_label}; data source: {provider_display_name(document.source)}):",
        *(f"{item.rate_date}: {item.rate:.4f}" for item in document.items),
    ]
    if not document.items:
        lines.append("No rate was found.")
    if document.reason is not None:
        lines.append(document.reason)
    lines.append(RATE_RULE_TEXT)
    return "\n".join(lines)


__all__ = [
    "RATE_RULE_TEXT",
    "SERIES_LABEL",
    "ExchangeRateItem",
    "ExchangeRatesDocument",
    "build_exchange_rates_document",
    "render_exchange_rates_text",
]
