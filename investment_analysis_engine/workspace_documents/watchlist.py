"""The watchlist documents: the ``watchlist`` commands that write ``--json``, and the API's watchlist endpoints.

Every document carries a ``schema_version``, except the entry and summary documents nested inside them. A change to a
key, a type or a timestamp spelling is a listed output change in the change that makes it, and the generated schema
shows it. A watchlist document holds the watchlist's summary and no entries: the entries come one page at a time, so
no document grows without bound. Every write answers the watchlist document, which decodes no entry.
"""

from collections.abc import Sequence
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    GetJsonSchemaHandler,
    JsonValue,
    SerializerFunctionWrapHandler,
    field_serializer,
    model_validator,
)
from pydantic.json_schema import JsonSchemaValue
from pydantic_core import CoreSchema

from investment_analysis_engine.core.entry_warnings import EntryWarning, EntryWarningCode, fill_template
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.reporting.documents.outside_text import outside_text
from investment_analysis_engine.reporting.documents.shared_fields import (
    ENTRY_COUNT_TEXT,
    SCHEMA_VERSION_TEXT,
    TICKER_TEXT,
    WATCHLIST_ID_TEXT,
)
from investment_analysis_engine.reporting.documents.shared_parts import UnreadableEntryDocument
from investment_analysis_engine.reporting.documents.timestamp import DocumentTimestamp, document_json_value
from investment_analysis_engine.workspace.repositories.watchlists import RemovedEntries
from investment_analysis_engine.workspace.runs import WatchlistEntryPage, WatchlistSummary
from investment_analysis_engine.workspace.strategy_types import AnalysisSelection, SelectionMember
from investment_analysis_engine.workspace.watchlists import StoredSelectionError
from investment_analysis_engine.workspace_documents.refreshes import (
    RefreshSummaryItemDocument,
    build_refresh_item_document,
)


class WatchlistEntryDocument(BaseModel):
    """One entry of a watchlist: its stable ID, its 1-based position, its ticker and the selection stored for it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    entry_id: UUID = Field(
        description=(
            "The entry's stable ID, which it keeps whatever happens to the entries before it. "
            "DELETE /v1/watchlists/{watchlist_id}/entries/{entry_id} removes the entry."
        )
    )
    index: int = Field(
        description=(
            "The entry's 1-based position in the watchlist, as a person sees it and passes to 'ian watchlist "
            "remove-entry'. It changes when an entry before it is removed."
        )
    )
    ticker: str = Field(description=TICKER_TEXT)
    selection: AnalysisSelection = Field(
        description=(
            "The stored selection; its method_id says which strategy. Its as_of is a date when a date was given, "
            "else an instant with its UTC offset."
        )
    )

    @classmethod
    def __get_pydantic_json_schema__(cls, core_schema: CoreSchema, handler: GetJsonSchemaHandler) -> JsonSchemaValue:
        """Describe each selection's ``as_of`` as the date or the instant the document serves.

        The selection models are stored shapes and keep their own schema; the document spells ``as_of`` with
        :func:`~investment_analysis_engine.reporting.documents.timestamp.as_of_text`, so its schema says so.
        """
        schema = handler(core_schema)
        selection = handler.resolve_ref_schema(schema)["properties"]["selection"]
        for option in selection["oneOf"]:
            as_of = handler.resolve_ref_schema(option)["properties"]["as_of"]
            as_of["anyOf"] = [
                {"anyOf": [{"type": "string", "format": "date"}, {"type": "string", "format": "date-time"}]}
                if item.get("format") == "date-time"
                else item
                for item in as_of["anyOf"]
            ]
        return schema

    @field_serializer("selection", mode="wrap", when_used="json")
    def _serialize_selection(self, value: SelectionMember, handler: SerializerFunctionWrapHandler):  # type: ignore[no-untyped-def]  # noqa: ANN202
        """Write the selection's instants as every other document does, leaving the selection model unchanged.

        The return type is left unannotated so the generated schema keeps the selection union; the value is the
        selection's JSON data, a dictionary.
        """
        del handler
        return document_json_value(value)


class EntryWarningDocument(BaseModel):
    """One warning about a ticker that was added: it could not be confirmed, or SEC EDGAR's list does not include it.

    It has the shape of a rule error: filling every placeholder of ``template`` with its ``arguments`` gives
    ``message``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    ticker: str = Field(description=TICKER_TEXT)
    code: EntryWarningCode = Field(
        description="Why the ticker could not be confirmed, or that SEC EDGAR's list does not include it."
    )
    reason_code: FailureReasonCode | None = Field(
        description=(
            "The failure reason code that kept the ticker from being checked: a provider failure code or a database "
            "failure code. Null when the ticker was not recognized or is not in SEC EDGAR's ticker list."
        )
    )
    arguments: dict[str, JsonValue] = Field(description="The values the message shows, by name.")
    message: str = Field(description="The warning for a person; it carries no guarantee.")
    template: str = Field(
        description=(
            "The message with each value written as a placeholder named as in arguments, such as {ticker}; replacing "
            "every placeholder with its text gives message. A template never contains a literal brace."
        )
    )

    @model_validator(mode="after")
    def _filled_template_is_the_message(self) -> Self:
        """Require that the filled template equals the message, and that only arguments are placeholders."""
        filled = fill_template(self.template, {name: str(value) for name, value in self.arguments.items()})
        if filled != self.message:
            raise ValueError("the filled template must equal the message.")
        return self


class EntriesAddedDocument(BaseModel):
    """The outcome of ``watchlist add-selection --json`` and of adding entries through the API.

    Every entry is added whatever the warnings; a warning only says that a ticker could not be confirmed or is not in
    SEC EDGAR's ticker list.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[2] = Field(default=2, description=SCHEMA_VERSION_TEXT)
    watchlist: "WatchlistDocument" = Field(description="The watchlist after the add.")
    warnings: tuple[EntryWarningDocument, ...] = Field(
        description=(
            "One warning for each ticker that could not be confirmed or is not in SEC EDGAR's ticker list; "
            "empty when there is none."
        )
    )


class WatchlistRenameDocument(BaseModel):
    """The outcome of ``watchlist rename --json`` and of a rename through the API: the renamed watchlist."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    watchlist: "WatchlistDocument" = Field(description="The renamed watchlist.")


class WatchlistRemovalDocument(BaseModel):
    """The outcome of ``remove-entry``, ``remove-ticker`` and ``remove-method`` with ``--json``, and of the API."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    removed: int = Field(description="The number of entries removed; 0 when nothing matched.")
    watchlist: "WatchlistDocument" = Field(description="The watchlist after the removal.")


class WatchlistDeleteDocument(BaseModel):
    """The outcome of ``watchlist delete --json`` and of a delete through the API.

    ``deleted`` is false, and ``watchlist`` null, only for ``--missing-ok`` on a name that does not exist.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    deleted: bool = Field(description="Whether a watchlist was deleted.")
    watchlist: "WatchlistDocument | None" = Field(
        description="The deleted watchlist as it was just before the delete; null when nothing was deleted."
    )

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Require the watchlist exactly when something was deleted."""
        if self.deleted == (self.watchlist is None):
            raise ValueError("watchlist is set exactly when a watchlist was deleted.")
        return self


class WatchlistSummaryDocument(BaseModel):
    """One watchlist, summarized: its identity, name, entry count and timestamps."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    watchlist_id: UUID = Field(description=WATCHLIST_ID_TEXT)
    display_name: str = outside_text("The watchlist's name, which the user or a client chose.")
    entry_count: int = Field(description=ENTRY_COUNT_TEXT)
    created_at: DocumentTimestamp
    updated_at: DocumentTimestamp | None = Field(description="Null until the watchlist is first changed.")
    latest_refresh: RefreshSummaryItemDocument | None = Field(
        description=(
            "The watchlist's refresh with the latest activity, as the refreshes list shows it; null when the watchlist "
            "has had no refresh."
        )
    )


class WatchlistDocument(BaseModel):
    """One watchlist: its identity, name, entry count, timestamps and latest refresh, and none of its entries.

    ``watchlist create --json`` prints it, and the API serves it for a watchlist and for a created watchlist. Every
    write document nests it. ``GET /v1/watchlists/{watchlist_id}/entries`` serves the entries one page at a time.
    Version 3 replaces ``entries`` with ``entry_count`` and ``latest_refresh``. The fields after ``schema_version``
    are the fields of the watchlist summary, in the same order.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    watchlist_id: UUID = Field(description=WATCHLIST_ID_TEXT)
    display_name: str = outside_text("The watchlist's name, which the user or a client chose.")
    entry_count: int = Field(description=ENTRY_COUNT_TEXT)
    created_at: DocumentTimestamp
    updated_at: DocumentTimestamp | None = Field(description="Null until the watchlist is first changed.")
    latest_refresh: RefreshSummaryItemDocument | None = Field(
        description=(
            "The watchlist's refresh with the latest activity, as the refreshes list shows it; null when the watchlist "
            "has had no refresh."
        )
    )


class WatchlistListDocument(BaseModel):
    """The whole ``watchlist list --json`` output: one page of watchlist summaries, oldest first.

    Version 3 makes it a page with ``has_more``.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[3] = Field(default=3, description=SCHEMA_VERSION_TEXT)
    items: tuple[WatchlistSummaryDocument, ...] = Field(description="The page's watchlists, oldest first.")
    has_more: bool = Field(description="True when at least one more watchlist follows this page.")


class WatchlistEntriesDocument(BaseModel):
    """The whole ``watchlist show --json`` output: one page of a watchlist's entries, in watchlist order.

    The API serves it for ``GET /v1/watchlists/{watchlist_id}/entries``. The page fails with
    ``stored_selection_unreadable`` when one of its entries cannot be read by this version; the failure names the
    entry, which ``DELETE /v1/watchlists/{watchlist_id}/entries/{entry_id}`` removes.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = Field(default=1, description=SCHEMA_VERSION_TEXT)
    watchlist: WatchlistDocument = Field(description="The watchlist the entries belong to.")
    items: tuple[WatchlistEntryDocument, ...] = Field(description="The page's entries, in watchlist order.")
    has_more: bool = Field(description="True when at least one more entry follows this page.")


EntriesAddedDocument.model_rebuild()
WatchlistRenameDocument.model_rebuild()
WatchlistRemovalDocument.model_rebuild()
WatchlistDeleteDocument.model_rebuild()


def build_watchlist_summary_document(summary: WatchlistSummary) -> WatchlistSummaryDocument:
    """Build the summary of one watchlist, as the watchlist list shows it."""
    return WatchlistSummaryDocument(
        watchlist_id=summary.watchlist_id,
        display_name=summary.display_name,
        entry_count=summary.entry_count,
        created_at=summary.created_at,
        updated_at=summary.updated_at,
        latest_refresh=None if summary.latest_refresh is None else build_refresh_item_document(summary.latest_refresh),
    )


def build_watchlist_document(summary: WatchlistSummary) -> WatchlistDocument:
    """Build the watchlist document from a watchlist's summary: the summary's fields and its own version."""
    return WatchlistDocument.model_validate(dict(build_watchlist_summary_document(summary)))


def build_entries_added_document(watchlist: WatchlistSummary, warnings: Sequence[EntryWarning]) -> EntriesAddedDocument:
    """Build the document of an add: the watchlist and one warning for each unconfirmed ticker."""
    return EntriesAddedDocument(
        watchlist=build_watchlist_document(watchlist),
        warnings=tuple(
            EntryWarningDocument(
                ticker=item.ticker,
                code=item.code,
                reason_code=item.reason_code,
                arguments=dict(item.arguments),
                message=item.message,
                template=item.template,
            )
            for item in warnings
        ),
    )


def build_watchlist_entries_document(page: WatchlistEntryPage) -> WatchlistEntriesDocument:
    """Build one page of a watchlist's entries, each carrying its stable ID and the 1-based index a user sees."""
    items: list[WatchlistEntryDocument] = []
    for index, entry in enumerate(page.entries, start=page.first_index):
        if entry.entry_id is None:
            raise ValueError("A stored entry always has an entry ID.")
        items.append(
            WatchlistEntryDocument(entry_id=entry.entry_id, index=index, ticker=entry.ticker, selection=entry.selection)
        )
    return WatchlistEntriesDocument(
        watchlist=build_watchlist_document(page.summary), items=tuple(items), has_more=page.has_more
    )


def build_unreadable_entry_document(error: StoredSelectionError) -> UnreadableEntryDocument:
    """Build the document of an unreadable entry from the repository's error, which names the entry."""
    if error.entry_number is None or error.ticker is None or error.method_id is None or error.entry_id is None:
        raise ValueError("An unreadable entry document needs an error that names its entry.")
    return UnreadableEntryDocument(
        entry_id=error.entry_id,
        entry_number=error.entry_number,
        ticker=error.ticker,
        method_id=error.method_id,
        reason=str(error),
    )


def build_rename_document(renamed: WatchlistSummary) -> WatchlistRenameDocument:
    """Build the rename result document."""
    return WatchlistRenameDocument(watchlist=build_watchlist_document(renamed))


def build_removal_document(removed: RemovedEntries) -> WatchlistRemovalDocument:
    """Build the removal result document."""
    return WatchlistRemovalDocument(removed=removed.removed, watchlist=build_watchlist_document(removed.summary))


def build_delete_document(deleted: WatchlistSummary | None) -> WatchlistDeleteDocument:
    """Build the delete result document; ``None`` is the missing watchlist of ``--missing-ok``."""
    if deleted is None:
        return WatchlistDeleteDocument(deleted=False, watchlist=None)
    return WatchlistDeleteDocument(deleted=True, watchlist=build_watchlist_document(deleted))


def build_watchlist_list_document(summaries: Sequence[WatchlistSummary], *, has_more: bool) -> WatchlistListDocument:
    """Build one page of the watchlist list from watchlist summaries, keeping their order."""
    return WatchlistListDocument(
        items=tuple(build_watchlist_summary_document(item) for item in summaries), has_more=has_more
    )


__all__ = [
    "EntriesAddedDocument",
    "EntryWarningDocument",
    "WatchlistDeleteDocument",
    "WatchlistDocument",
    "WatchlistEntriesDocument",
    "WatchlistEntryDocument",
    "WatchlistListDocument",
    "WatchlistRemovalDocument",
    "WatchlistRenameDocument",
    "WatchlistSummaryDocument",
    "build_delete_document",
    "build_removal_document",
    "build_rename_document",
    "build_unreadable_entry_document",
    "build_entries_added_document",
    "build_watchlist_document",
    "build_watchlist_entries_document",
    "build_watchlist_list_document",
    "build_watchlist_summary_document",
]
