"""The price document: the current prices, or the prices as of a date, of a list of tickers, with no analysis.

``GET /v1/prices`` answers it and the command line writes it with ``ian prices --json``. One document holds one kind of
price. Each item keeps the provenance of its price: the provider, when the provider gave it, whether it came from the
cache, and its license classes. A price that cannot be found is an item with a reason code, never zero.

Version 2 changed the meaning of ``price_date``: a current price has none, because the data source does not say when
the market observed it, and the day of retrieval is not the day the price belongs to.
"""

from collections.abc import Mapping
from datetime import date, datetime
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.financial.quote_freshness import QuoteFreshnessStatus
from investment_analysis_engine.data.license_classes import LicenseClass
from investment_analysis_engine.data.price_lookup import PricedTicker, PriceKind, PriceLookupResult, PriceReasonCode
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.reporting.documents.license_marks import LicenseClassesPart, classes_of_providers
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import (
    PROVIDER_ID_TEXT,
    SCHEMA_VERSION_TEXT,
    TICKER_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import ListingVenuePart, identity_listing_venue_part
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp
from investment_analysis_engine.reporting.listing_venue_text import part_venue_text


class PriceOutcome(StrEnum):
    """Whether a price item holds a price."""

    OK = "ok"
    UNAVAILABLE = "unavailable"


PRICE_OUTCOME_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        PriceOutcome.OK.value: "price-available",
        PriceOutcome.UNAVAILABLE.value: "price-unavailable",
    }
)
"""The glossary term that explains each price outcome."""

PRICE_KIND_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        PriceKind.CURRENT.value: "current-quote",
        PriceKind.AS_OF.value: "price-as-of",
    }
)
"""The glossary term that explains each price kind."""

MARKED_FIELDS: Final = ("price", "quote_currency", "price_date", "observed_at", "listing_venue")
"""The fields of an item that hold provider data, and so carry license marks when they hold a value."""


class PriceItemDocument(BaseModel):
    """One ticker's price, or why it has none."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticker: str = Field(description=TICKER_TEXT)
    outcome: PriceOutcome = Field(description="Whether the item holds a price: `ok`, or `unavailable` with a reason.")
    price: float | None = Field(
        description=(
            "The price, in `quote_currency` per share or unit, as the data source gives it and never converted. For an "
            "as-of price it is the close adjusted for the splits the data source knew when it was read, not for "
            "dividends. A current price can be the last close when the market is shut. Null when unavailable; never "
            "zero."
        )
    )
    quote_currency: str | None = Field(
        description=(
            "The currency of the price exactly as the data source writes it, such as `USD` or `CAD`. The case of the "
            "code matters: a code can name a smaller unit, such as `GBp` for pence, which is a hundredth of `GBP`. "
            "Null when unknown."
        )
    )
    price_date: date | None = Field(
        description=(
            "For an as-of price, the session the close is from, as YYYY-MM-DD: the requested date or the last "
            "finished session before it. Null for a current price, because the data source does not say when the "
            "market observed it; `retrieved_at` says when the data source gave it. Null when unavailable."
        )
    )
    observed_at: DocumentTimestamp | None = Field(
        description="When the market observed the price, if the data source says; null when it does not."
    )
    retrieved_at: DocumentTimestamp | None = Field(
        description=(
            "When the data source gave the response the price comes from, however long ago; null when no response "
            "was used."
        )
    )
    retrieval_age_seconds: float | None = Field(
        description="How old that response was when the request was answered, in seconds; null when unknown."
    )
    source: SourceKind | None = Field(
        description=(
            "`cache` when the price was reused from the engine's cache, `provider` when the data source was asked "
            "for it; null when no response was used."
        )
    )
    quote_freshness: QuoteFreshnessStatus | None = Field(
        description=(
            "How the age of a current price compares with the freshness limit, in the same words the analyses use; "
            "`historical` for an as-of price. Null when the item has no price and its timing was never checked."
        )
    )
    provider_id: str = Field(description=PROVIDER_ID_TEXT)
    listing_venue: ListingVenuePart | None = Field(
        description=(
            "The exchange or venue the ticker is listed on, from its stored instrument profile; null when no profile "
            "is stored or it names no venue. The lookup asks no data source for it."
        )
    )
    reason_code: PriceReasonCode | None = Field(
        description=(
            "Why the item has no price; or, for an as-of price, `earlier_session` when the close is from a session "
            "before the requested date. Null otherwise."
        )
    )
    reason: str | None = outside_text("The same as `reason_code`, in words for people; null when it is null.")
    license_classes: LicenseClassesPart = Field(
        description=(
            "The license classes of the data source's data in the item, for the item as a whole and for each field "
            "that holds a value from it."
        )
    )


class PricesDocument(BaseModel):
    """The prices of a list of tickers: all current, or all as of one date.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    price_kind: PriceKind = Field(
        description="`current` when the items hold current prices, `as_of` when they hold prices as of `as_of`."
    )
    as_of: date | None = Field(
        description=(
            "The requested date, as YYYY-MM-DD; null for current prices. The data source serves its history as it is "
            "now, not as it was shown on that date."
        )
    )
    evaluated_at: DocumentTimestamp = Field(description="When the request was answered.")
    max_retrieval_age_seconds: float = Field(
        description=(
            "How old a current price may be and still be reused from the cache, in seconds: the freshness limit, or "
            "the shorter `max_age_seconds` the request gave. It does not apply to an as-of price."
        )
    )
    items: tuple[PriceItemDocument, ...] = Field(
        description="One item for each requested ticker, in the order of the request."
    )


def _age_seconds(retrieved_at: datetime | None, evaluated_at: datetime) -> float | None:
    """Return the age of a response in seconds, never below zero; ``None`` when the retrieval time is unknown."""
    if retrieved_at is None:
        return None
    return max((evaluated_at - retrieved_at).total_seconds(), 0.0)


def _marks(item: PriceItemDocument, venue_provider_id: str | None) -> LicenseClassesPart:
    """Return the marks of an item: each field that holds a value carries the classes of the source that gave it."""
    price_classes = classes_of_providers((item.provider_id,))
    venue_classes = classes_of_providers(() if venue_provider_id is None else (venue_provider_id,))
    parts: dict[str, tuple[LicenseClass, ...]] = {}
    for name in MARKED_FIELDS:
        classes = venue_classes if name == "listing_venue" else price_classes
        if getattr(item, name) is not None and classes:
            parts[name] = classes
    document = tuple(dict.fromkeys(cls for classes in parts.values() for cls in classes))
    return LicenseClassesPart(document=tuple(cls for cls in LicenseClass if cls in document), parts=parts)


def _item_document(priced: PricedTicker, evaluated_at: datetime, kind: PriceKind) -> PriceItemDocument:
    """Return the document of one item."""
    item = priced.item
    venue = priced.listing_venue
    freshness: QuoteFreshnessStatus | None
    if item.freshness is not None:
        freshness = item.freshness.status
    else:
        freshness = "historical" if kind is PriceKind.AS_OF and item.price is not None else None
    age = (
        item.freshness.retrieval_age_seconds
        if item.freshness is not None and item.freshness.retrieval_age_seconds is not None
        else _age_seconds(item.retrieved_at, evaluated_at)
    )
    unmarked = PriceItemDocument(
        ticker=item.ticker,
        outcome=PriceOutcome.UNAVAILABLE if item.price is None else PriceOutcome.OK,
        price=item.price,
        quote_currency=item.quote_currency,
        price_date=item.price_date,
        observed_at=item.observed_at,
        retrieved_at=item.retrieved_at,
        retrieval_age_seconds=age,
        source=item.source,
        quote_freshness=freshness,
        provider_id=item.provider_id,
        listing_venue=None if venue is None else identity_listing_venue_part(venue.provider_id, venue.provider_value),
        reason_code=item.reason_code,
        reason=item.reason,
        license_classes=LicenseClassesPart(document=(), parts={}),
    )
    return unmarked.model_copy(
        update={"license_classes": _marks(unmarked, None if venue is None else venue.provider_id)}
    )


def build_prices_document(result: PriceLookupResult) -> PricesDocument:
    """Build the document of a price lookup."""
    return PricesDocument(
        price_kind=result.kind,
        as_of=result.as_of,
        evaluated_at=result.evaluated_at,
        max_retrieval_age_seconds=result.max_retrieval_age.total_seconds(),
        items=tuple(_item_document(item, result.evaluated_at, result.kind) for item in result.items),
    )


def _item_line(item: PriceItemDocument) -> str:
    """Return the text line of one item."""
    if item.price is None:
        return f"{item.ticker}: unavailable ({item.reason_code}). {item.reason}"
    currency = item.quote_currency or "currency unknown"
    origin = "from the cache" if item.source is SourceKind.CACHE else "from the data source"
    venue = "" if item.listing_venue is None else f", {part_venue_text(item.listing_venue)}"
    when = (
        f" on {item.price_date}"
        if item.price_date is not None
        else ("" if item.retrieved_at is None else f", retrieved {item.retrieved_at.isoformat()}")
    )
    line = f"{item.ticker}: {item.price:,.4f} {currency}{when}{venue}, {origin}"
    if item.reason_code is PriceReasonCode.EARLIER_SESSION:
        line += f". {item.reason}"
    return line


def render_prices_text(document: PricesDocument) -> str:
    """Return the price document as text, one line for each ticker."""
    sources = sorted({provider_display_name(item.provider_id) for item in document.items})
    heading = (
        "Current prices (the market time of each is not known)"
        if document.price_kind is PriceKind.CURRENT
        else f"Prices as of {document.as_of}, the close of the last finished session on or before that date"
    )
    lines = [
        f"{heading} (data source: {', '.join(sources)}; prices are not converted):",
        *(_item_line(item) for item in document.items),
    ]
    return "\n".join(lines)


__all__ = [
    "MARKED_FIELDS",
    "PRICE_KIND_TERMS",
    "PRICE_OUTCOME_TERMS",
    "PriceItemDocument",
    "PriceOutcome",
    "PricesDocument",
    "build_prices_document",
    "render_prices_text",
]
