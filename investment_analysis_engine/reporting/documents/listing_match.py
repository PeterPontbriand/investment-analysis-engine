"""The listing match document: whether two tickers are listings of one instrument.

``GET /v1/listing-match`` answers it and the command line writes it with ``ian listing-match --json``.
"""

from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field

from investment_analysis_engine.data.listing_match import ListingMatch, ListingMatchReason, ListingMatchResult
from investment_analysis_engine.data.openfigi.client import OPENFIGI_PROVIDER_ID
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.reporting.documents.license_marks import LicenseClassesPart, classes_of_providers
from investment_analysis_engine.reporting.documents.shared_fields import PROVIDER_ID_TEXT, SCHEMA_VERSION_TEXT
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp

_REASONS: Final = {
    ListingMatchReason.TICKER_FORM_NOT_SUPPORTED: (
        "A ticker is in a form that is not looked up. US tickers and tickers ending in .TO, .V, .NE or .CN are."
    ),
    ListingMatchReason.TICKER_NOT_FOUND: "The data source knows no listing under one of the tickers.",
    ListingMatchReason.SHARE_CLASS_AMBIGUOUS: "The data source gives one of the tickers more than one share class.",
    ListingMatchReason.FUND_IDENTIFIERS_DIFFER: (
        "The identifiers differ, and at least one ticker is not a company share. Two listings of one fund can have "
        "different identifiers, so this proves nothing."
    ),
    ListingMatchReason.SOURCE_UNAVAILABLE: "The data source could not be read.",
    ListingMatchReason.SOURCE_BUSY: "The data source takes a limited number of requests. Try again in a minute.",
}


class ListingMatchDocument(BaseModel):
    """Whether two tickers are listings of one instrument, as they are listed today.

    ``schema_version`` is this document's own lineage and is independent of every other document's.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    first: str = Field(description="The first ticker, trimmed and upper-cased.")
    second: str = Field(description="The second ticker, trimmed and upper-cased.")
    answer: ListingMatch = Field(
        description=(
            "`same`: both tickers have one share-class identifier. `different`: they are company shares with two "
            "differing identifiers. `unknown`: neither is certain, so ask the user. The answer is about today's "
            "listings: an old ticker can have been reused."
        )
    )
    reason_code: ListingMatchReason | None = Field(description="Why the answer is `unknown`; null otherwise.")
    reason: str | None = Field(description="The same as `reason_code`, in words for people; null when it is null.")
    source: str = Field(description=PROVIDER_ID_TEXT)
    checked_at: DocumentTimestamp = Field(description="When the answer was given.")
    license_classes: LicenseClassesPart = Field(
        description="The license classes of the data source's data in the document; empty when it gave none."
    )


def build_listing_match_document(result: ListingMatchResult) -> ListingMatchDocument:
    """Build the document of a listing match."""
    classes = classes_of_providers((OPENFIGI_PROVIDER_ID,)) if result.asked else ()
    return ListingMatchDocument(
        first=result.first,
        second=result.second,
        answer=result.answer,
        reason_code=result.reason,
        reason=None if result.reason is None else _REASONS[result.reason],
        source=OPENFIGI_PROVIDER_ID,
        checked_at=result.checked_at,
        license_classes=LicenseClassesPart(document=classes, parts={"answer": classes} if classes else {}),
    )


def render_listing_match_text(document: ListingMatchDocument) -> str:
    """Return the listing match document as text."""
    words = {
        ListingMatch.SAME: "are listings of the same instrument",
        ListingMatch.DIFFERENT: "are different instruments",
        ListingMatch.UNKNOWN: "may or may not be the same instrument",
    }
    lines = [
        f"{document.first} and {document.second} {words[document.answer]} "
        f"(data source: {provider_display_name(document.source)})."
    ]
    if document.reason is not None:
        lines.append(document.reason)
    return "\n".join(lines)


__all__ = ["ListingMatchDocument", "build_listing_match_document", "render_listing_match_text"]
