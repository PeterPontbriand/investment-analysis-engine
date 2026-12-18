"""SQLite-backed watchlist repository: create, rename, delete, entry edits, reopen.

No provider, network, or analysis work occurs here; only reads/writes against
a caller-owned, already-migrated :class:`SQLiteDatabase`. Conflicts and
missing lookups raise typed errors rather than leaking SQLAlchemy/SQLite
exceptions. Each public method is one short transaction; nothing is left
partially written on failure.

A watchlist holds one ordered list of entries (Amendment A1, §12), not a
separate membership list and selection list. Every mutation that removes one
or more entries renumbers the survivors to stay contiguous from zero, so the
stored ``position`` column always matches what a caller derives a 1-based,
human-facing index from (``index = position + 1``) — there is never a gap
left behind by a deletion. Each entry also has an ``entry_id``, a random UUID
that it keeps through every renumbering, so a client can name one entry
whatever another client removed before it.

A write answers the watchlist's summary, which decodes no entry, so a write
never fails, and never reports, because of an entry this version cannot read.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, ClassVar, cast
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.engine import Connection, RowMapping
from sqlalchemy.exc import IntegrityError

from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.tickers import normalize_ticker
from investment_analysis_engine.data.repositories.schema import watchlist_entries, watchlists
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.workspace.runs import (
    Watchlist,
    WatchlistEntry,
    WatchlistEntryPage,
    WatchlistSummary,
    WatchlistSummaryPage,
)
from investment_analysis_engine.workspace.strategy_types import AnalysisSelection
from investment_analysis_engine.workspace.watchlists import (
    StoredSelectionError,
    WatchlistId,
    WatchlistName,
    WatchlistNotFoundError,
    WatchlistRef,
    WatchlistSpec,
    decode_selection,
    encode_selection,
    not_found_message,
)


class WatchlistConflictError(ValueError):
    """A watchlist with the same normalized name already exists."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WATCHLIST_NAME_CONFLICT


class WatchlistEntryNotFoundError(ValueError):
    """The watchlist has no entry at the requested position, or none with the requested ID."""

    reason_code: ClassVar[FailureReasonCode] = FailureReasonCode.WATCHLIST_ENTRY_NOT_FOUND


class DuplicateEntryError(ValueError):
    """An add would repeat an entry the watchlist already holds: the same ticker with an equal selection.

    Attributes:
        duplicates: The normalized ticker and the method identifier of each new entry that repeats a stored one, in
            the order they were given.
    """

    def __init__(self, duplicates: Sequence[tuple[str, str]]) -> None:
        """Keep the repeated entries and name the first in the message."""
        ticker, method_id = duplicates[0]
        super().__init__(f"{ticker} is already listed for {method_id} with an equal selection.")
        self.duplicates: tuple[tuple[str, str], ...] = tuple(duplicates)


@dataclass(frozen=True)
class RemovedEntries:
    """What a removal committed: the number of entries removed (0 for a no-op) and the watchlist's summary after it."""

    removed: int
    summary: WatchlistSummary


def _normalize_name(name: str) -> str:
    """Apply the watchlist name comparison convention: trim, then casefold."""
    return name.strip().casefold()


def _utc(value: datetime) -> str:
    """Encode a timezone-aware instant without guessing a missing timezone."""
    if value.utcoffset() is None:
        raise ValueError("Storage timestamps must be timezone-aware.")
    return value.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")


type AliasResolver = Callable[[str], str | None]
"""Maps a stored method identifier to its CLI alias, or ``None`` when this version declares none."""


class SQLiteWatchlistRepository:
    """Persist watchlist aggregates in a borrowed migrated database."""

    def __init__(
        self,
        database: SQLiteDatabase,
        *,
        alias_for: AliasResolver,
        clock: Callable[[], datetime] | None = None,
        id_factory: Callable[[], UUID] | None = None,
        entry_id_factory: Callable[[], UUID] | None = None,
    ) -> None:
        """Retain a caller-owned database, the alias resolver and the injected clock and ID generators.

        ``id_factory`` makes watchlist IDs and ``entry_id_factory`` makes entry IDs; each defaults to ``uuid4``.
        """
        self._database = database
        self._alias_for = alias_for
        self._clock = clock if clock is not None else utc_now
        self._id_factory = id_factory if id_factory is not None else uuid4
        self._entry_id_factory = entry_id_factory if entry_id_factory is not None else uuid4

    def create(self, spec: WatchlistSpec) -> Watchlist:
        """Create a watchlist with no entries.

        Raises:
            ValueError: If ``spec.display_name`` is blank after trimming.
            WatchlistConflictError: If a watchlist with the same normalized
                name already exists.
        """
        watchlist = Watchlist(
            watchlist_id=self._id_factory(),
            display_name=spec.display_name.strip(),
            normalized_name=_normalize_name(spec.display_name),
            created_at=self._clock(),
        )
        try:
            with self._database.transaction() as connection:
                connection.execute(
                    watchlists.insert().values(
                        watchlist_id=str(watchlist.watchlist_id),
                        normalized_name=watchlist.normalized_name,
                        display_name=watchlist.display_name,
                        created_at=_utc(watchlist.created_at),
                        updated_at=None,
                    )
                )
        except IntegrityError as exc:
            raise WatchlistConflictError(f"A watchlist named {spec.display_name!r} already exists.") from exc
        return watchlist

    def get(self, name: str) -> Watchlist | None:
        """Return the watchlist matching ``name`` case-insensitively, or None."""
        normalized = _normalize_name(name)
        with self._database.read() as connection:
            watchlist_id = connection.execute(
                select(watchlists.c.watchlist_id).where(watchlists.c.normalized_name == normalized)
            ).scalar_one_or_none()
            if watchlist_id is None:
                return None
            return self._load(connection, watchlist_id)

    def get_by_id(self, watchlist_id: UUID) -> Watchlist | None:
        """Return the watchlist with ID ``watchlist_id`` in one read transaction, or None."""
        stored_id = str(watchlist_id)
        with self._database.read() as connection:
            found = connection.execute(
                select(watchlists.c.watchlist_id).where(watchlists.c.watchlist_id == stored_id)
            ).scalar_one_or_none()
            if found is None:
                return None
            return self._load(connection, found)

    def list(self) -> tuple[WatchlistSummary, ...]:
        """Return every watchlist as a summary, ordered by creation then ID."""
        with self._database.read() as connection:
            rows = (
                connection.execute(select(watchlists).order_by(watchlists.c.created_at, watchlists.c.watchlist_id))
                .mappings()
                .all()
            )
            summaries = [self._summarize(connection, row) for row in rows]
        return tuple(summaries)

    def list_page(self, *, limit: int, offset: int) -> WatchlistSummaryPage:
        """Return one page of watchlist summaries, ordered by creation then ID, and whether more follow it.

        Raises:
            ValueError: If ``limit`` is less than 1 or ``offset`` is negative.
        """
        if limit < 1 or offset < 0:
            raise ValueError("limit must be 1 or more and offset 0 or more.")
        with self._database.read() as connection:
            rows = (
                connection.execute(
                    select(watchlists)
                    .order_by(watchlists.c.created_at, watchlists.c.watchlist_id)
                    .limit(limit + 1)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
            summaries = tuple(self._summarize(connection, row) for row in rows[:limit])
        return WatchlistSummaryPage(summaries=summaries, has_more=len(rows) > limit)

    def entries_page(self, ref: WatchlistRef, *, limit: int, offset: int) -> WatchlistEntryPage:
        """Return one page of a watchlist's entries in position order, decoding only the entries of the page.

        Raises:
            ValueError: If ``limit`` is less than 1 or ``offset`` is negative.
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            StoredSelectionError: If an entry of the page cannot be read; it names the entry.
        """
        if limit < 1 or offset < 0:
            raise ValueError("limit must be 1 or more and offset 0 or more.")
        with self._database.read() as connection:
            watchlist_id = self._find_id(connection, ref)
            row = (
                connection.execute(select(watchlists).where(watchlists.c.watchlist_id == watchlist_id)).mappings().one()
            )
            entry_rows = (
                connection.execute(
                    select(watchlist_entries)
                    .where(watchlist_entries.c.watchlist_id == watchlist_id)
                    .order_by(watchlist_entries.c.position)
                    .limit(limit + 1)
                    .offset(offset)
                )
                .mappings()
                .all()
            )
            entries = tuple(
                self._decode_entry(row["display_name"], index, entry_row)
                for index, entry_row in enumerate(entry_rows[:limit], start=offset + 1)
            )
            return WatchlistEntryPage(
                summary=self._summarize(connection, row),
                first_index=offset + 1,
                entries=entries,
                has_more=len(entry_rows) > limit,
            )

    @staticmethod
    def _summarize(connection: Connection, row: RowMapping) -> WatchlistSummary:
        """Build one summary from a watchlist row and a count of its stored entries, decoding none."""
        return WatchlistSummary(
            watchlist_id=UUID(row["watchlist_id"]),
            display_name=row["display_name"],
            entry_count=connection.execute(
                select(func.count())
                .select_from(watchlist_entries)
                .where(watchlist_entries.c.watchlist_id == row["watchlist_id"])
            ).scalar_one(),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=None if row["updated_at"] is None else datetime.fromisoformat(row["updated_at"]),
        )

    def summary(self, ref: WatchlistRef) -> WatchlistSummary:
        """Return one watchlist's identity and stored entry count without decoding any entry.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
        """
        with self._database.read() as connection:
            watchlist_id = self._find_id(connection, ref)
            row = (
                connection.execute(select(watchlists).where(watchlists.c.watchlist_id == watchlist_id)).mappings().one()
            )
            return self._summarize(connection, row)

    def delete(self, ref: WatchlistRef) -> WatchlistSummary:
        """Delete a watchlist and all its entries in one transaction, without decoding any entry.

        Saved Analysis Runs are not touched: they carry their own snapshot of the watchlist's identity. The entries are
        deleted explicitly and then the watchlist row; the schema's cascade would also remove them. The result is the
        watchlist's summary as it was immediately before deletion.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            summary = self._summary_of(connection, watchlist_id)
            connection.execute(delete(watchlist_entries).where(watchlist_entries.c.watchlist_id == watchlist_id))
            connection.execute(delete(watchlists).where(watchlists.c.watchlist_id == watchlist_id))
            return summary

    def rename(self, ref: WatchlistRef, new_display_name: str) -> WatchlistSummary:
        """Change a watchlist's display name, keeping its ID and entries; no entry is decoded.

        The new name is trimmed. Renaming to a different casing of the watchlist's own name is
        allowed and changes only ``display_name``. Renaming to the identical display name is a
        no-op that leaves ``updated_at`` alone; any real change bumps it. The result is the
        watchlist's summary, read back in the same transaction.

        Raises:
            ValueError: If ``new_display_name`` is blank after trimming.
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            WatchlistConflictError: If the new normalized name belongs to a different watchlist.
        """
        display_name = new_display_name.strip()
        if not display_name:
            raise ValueError("display_name must not be blank.")
        normalized = _normalize_name(display_name)
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            current = connection.execute(
                select(watchlists.c.display_name).where(watchlists.c.watchlist_id == watchlist_id)
            ).scalar_one()
            if current != display_name:
                try:
                    connection.execute(
                        update(watchlists)
                        .where(watchlists.c.watchlist_id == watchlist_id)
                        .values(display_name=display_name, normalized_name=normalized, updated_at=_utc(self._clock()))
                    )
                except IntegrityError as exc:
                    raise WatchlistConflictError(f"A watchlist named {new_display_name!r} already exists.") from exc
            return self._summary_of(connection, watchlist_id)

    def add_entries(self, ref: WatchlistRef, entries: Sequence[tuple[str, AnalysisSelection]]) -> WatchlistSummary:
        """Append one entry per (ticker, selection) pair, after the current highest position, each with a new ID.

        Tickers are normalized; the whole batch is validated before any row
        is written, and applied in one transaction. An empty ``entries`` is a
        no-op that still returns the watchlist's summary. A watchlist holding an
        entry this version cannot read is refused: nothing is written. So is an
        entry that repeats a stored one, the same ticker with an equal selection;
        repeats within ``entries`` are the caller's to check.

        Raises:
            ValueError: If any ticker normalizes to empty.
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            StoredSelectionError: If an entry of the watchlist cannot be read; the add is rolled back.
            DuplicateEntryError: If an entry repeats one the watchlist already holds; nothing is written.
        """
        normalized_entries = [(normalize_ticker(ticker), selection) for ticker, selection in entries]
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            if normalized_entries:
                stored = {
                    (entry.ticker, encode_selection(entry.selection))
                    for entry in self._load(connection, watchlist_id).entries
                }
                repeated = [
                    (ticker, selection.method_id)
                    for ticker, selection in normalized_entries
                    if (ticker, encode_selection(selection)) in stored
                ]
                if repeated:
                    raise DuplicateEntryError(repeated)
                next_position = self._next_position(connection, watchlist_id)
                rows: list[dict[str, Any]] = [
                    {
                        "watchlist_id": watchlist_id,
                        "position": next_position + offset,
                        "ticker": ticker,
                        "method_id": selection.method_id,
                        "config_schema_version": selection.config_schema_version,
                        "selection_json": encode_selection(selection),
                        "entry_id": str(self._entry_id_factory()),
                    }
                    for offset, (ticker, selection) in enumerate(normalized_entries)
                ]
                connection.execute(watchlist_entries.insert(), rows)
                self._touch(connection, watchlist_id)
            return self._summary_of(connection, watchlist_id)

    def remove_entry(self, ref: WatchlistRef, position: int) -> RemovedEntries:
        """Remove exactly one entry by its stored 0-based position, renumbering survivors.

        The result's ``removed`` is always 1. No entry is decoded, so the removal commits even when other entries can
        no longer be read.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            WatchlistEntryNotFoundError: If no entry exists at ``position``.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            rows = self._entry_rows(connection, watchlist_id)
            survivors = [row for row in rows if row["position"] != position]
            if len(survivors) == len(rows):
                display_name = connection.execute(
                    select(watchlists.c.display_name).where(watchlists.c.watchlist_id == watchlist_id)
                ).scalar_one()
                raise WatchlistEntryNotFoundError(f"Watchlist {display_name!r} has no entry {position + 1}.")
            self._replace_entries(connection, watchlist_id, survivors)
            self._touch(connection, watchlist_id)
            return self._removed(connection, watchlist_id, len(rows) - len(survivors))

    def remove_entry_by_id(self, ref: WatchlistRef, entry_id: UUID) -> RemovedEntries:
        """Remove exactly one entry by its stable ID, renumbering survivors.

        The result's ``removed`` is always 1. No entry is decoded, so the removal commits even when other entries can
        no longer be read.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
            WatchlistEntryNotFoundError: If the watchlist has no entry with ``entry_id``.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            rows = self._entry_rows(connection, watchlist_id)
            survivors = [row for row in rows if row["entry_id"] != str(entry_id)]
            if len(survivors) == len(rows):
                display_name = connection.execute(
                    select(watchlists.c.display_name).where(watchlists.c.watchlist_id == watchlist_id)
                ).scalar_one()
                raise WatchlistEntryNotFoundError(f"Watchlist {display_name!r} has no entry with ID {entry_id}.")
            self._replace_entries(connection, watchlist_id, survivors)
            self._touch(connection, watchlist_id)
            return self._removed(connection, watchlist_id, len(rows) - len(survivors))

    def remove_entries_for_ticker(self, ref: WatchlistRef, tickers: Sequence[str]) -> RemovedEntries:
        """Remove every entry for the given ticker(s); absent tickers are a no-op.

        The result's ``removed`` is the number of entries removed (0 for a no-op). No entry is decoded, so the
        removal commits even when other entries can no longer be read.

        Raises:
            ValueError: If any ticker normalizes to empty.
            WatchlistNotFoundError: If no watchlist matches ``ref``.
        """
        normalized_tickers = {normalize_ticker(ticker) for ticker in tickers}
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            removed = 0
            if normalized_tickers:
                rows = self._entry_rows(connection, watchlist_id)
                survivors = [row for row in rows if row["ticker"] not in normalized_tickers]
                removed = len(rows) - len(survivors)
                if removed:
                    self._replace_entries(connection, watchlist_id, survivors)
                    self._touch(connection, watchlist_id)
            return self._removed(connection, watchlist_id, removed)

    def remove_entries_for_method(self, ref: WatchlistRef, method_id: str) -> RemovedEntries:
        """Remove every entry for ``method_id``; absent is a no-op.

        The result's ``removed`` is the number of entries removed (0 for a no-op). No entry is decoded, so the
        removal commits even when other entries can no longer be read.

        Raises:
            WatchlistNotFoundError: If no watchlist matches ``ref``.
        """
        with self._database.transaction() as connection:
            watchlist_id = self._find_id(connection, ref)
            rows = self._entry_rows(connection, watchlist_id)
            survivors = [row for row in rows if row["method_id"] != method_id]
            removed = len(rows) - len(survivors)
            if removed:
                self._replace_entries(connection, watchlist_id, survivors)
                self._touch(connection, watchlist_id)
            return self._removed(connection, watchlist_id, removed)

    def _removed(self, connection: Connection, watchlist_id: str, removed: int) -> RemovedEntries:
        """Read the watchlist's summary back in the open transaction and pair it with the count removed."""
        return RemovedEntries(removed=removed, summary=self._summary_of(connection, watchlist_id))

    def _summary_of(self, connection: Connection, watchlist_id: str) -> WatchlistSummary:
        """Return the summary of a stored watchlist, read in the open transaction."""
        row = connection.execute(select(watchlists).where(watchlists.c.watchlist_id == watchlist_id)).mappings().one()
        return self._summarize(connection, row)

    def _touch(self, connection: Connection, watchlist_id: str) -> None:
        """Bump ``updated_at`` to the injected clock's current instant."""
        connection.execute(
            update(watchlists).where(watchlists.c.watchlist_id == watchlist_id).values(updated_at=_utc(self._clock()))
        )

    def _find_id(self, connection: Connection, ref: WatchlistRef) -> str:
        """Resolve a name or ID to its stored watchlist ID, or raise if none matches."""
        match ref:
            case WatchlistName(name=name):
                condition = watchlists.c.normalized_name == _normalize_name(name)
            case WatchlistId(watchlist_id=stored_id):
                condition = watchlists.c.watchlist_id == str(stored_id)
        found = connection.execute(select(watchlists.c.watchlist_id).where(condition)).scalar_one_or_none()
        if found is None:
            raise WatchlistNotFoundError(not_found_message(ref))
        return cast(str, found)

    @staticmethod
    def _next_position(connection: Connection, watchlist_id: str) -> int:
        """Return one past the current highest entry position, or zero if empty."""
        highest = connection.execute(
            select(func.max(watchlist_entries.c.position)).where(watchlist_entries.c.watchlist_id == watchlist_id)
        ).scalar_one()
        return 0 if highest is None else cast(int, highest) + 1

    @staticmethod
    def _entry_rows(connection: Connection, watchlist_id: str) -> Sequence[RowMapping]:
        """Return every entry row for this watchlist, in position order."""
        return (
            connection.execute(
                select(watchlist_entries)
                .where(watchlist_entries.c.watchlist_id == watchlist_id)
                .order_by(watchlist_entries.c.position)
            )
            .mappings()
            .all()
        )

    @staticmethod
    def _replace_entries(connection: Connection, watchlist_id: str, survivors: Sequence[RowMapping]) -> None:
        """Rewrite a watchlist's entries from ``survivors``, renumbered contiguously from zero.

        Deleting everything and reinserting the survivors (rather than
        shifting positions in place) keeps this correct regardless of which
        positions were removed, with no risk of a transient primary-key
        collision mid-update.
        """
        connection.execute(delete(watchlist_entries).where(watchlist_entries.c.watchlist_id == watchlist_id))
        if survivors:
            connection.execute(
                watchlist_entries.insert(),
                [
                    {
                        "watchlist_id": watchlist_id,
                        "position": position,
                        "ticker": row["ticker"],
                        "method_id": row["method_id"],
                        "config_schema_version": row["config_schema_version"],
                        "selection_json": row["selection_json"],
                        "entry_id": row["entry_id"],
                    }
                    for position, row in enumerate(survivors)
                ],
            )

    def _decode_entry(self, display_name: str, index: int, entry_row: RowMapping) -> WatchlistEntry:
        """Decode one stored entry, naming it if it cannot be read.

        The entry is named by its method alias when it has one. An entry stored by an earlier
        version may carry a method identifier this version no longer maps, so the stored identifier
        is shown as written rather than failing while reporting the failure.
        """
        try:
            selection = decode_selection(
                entry_row["method_id"], entry_row["config_schema_version"], entry_row["selection_json"]
            )
        except StoredSelectionError as exc:
            method = self._alias_for(entry_row["method_id"]) or entry_row["method_id"]
            raise StoredSelectionError(
                str(exc),
                watchlist_name=display_name,
                entry_number=index,
                ticker=entry_row["ticker"],
                method=method,
                method_id=entry_row["method_id"],
                entry_id=UUID(entry_row["entry_id"]),
            ) from exc
        return WatchlistEntry(ticker=entry_row["ticker"], selection=selection, entry_id=UUID(entry_row["entry_id"]))

    def _load(self, connection: Connection, watchlist_id: str) -> Watchlist:
        """Reconstruct one full watchlist from its two tables in position order."""
        row = connection.execute(select(watchlists).where(watchlists.c.watchlist_id == watchlist_id)).mappings().one()
        entry_rows = self._entry_rows(connection, watchlist_id)
        entries = tuple(
            self._decode_entry(row["display_name"], index, entry_row)
            for index, entry_row in enumerate(entry_rows, start=1)
        )
        return Watchlist(
            watchlist_id=UUID(row["watchlist_id"]),
            display_name=row["display_name"],
            normalized_name=row["normalized_name"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=None if row["updated_at"] is None else datetime.fromisoformat(row["updated_at"]),
            entries=entries,
        )


__all__ = [
    "DuplicateEntryError",
    "RemovedEntries",
    "SQLiteWatchlistRepository",
    "WatchlistConflictError",
    "WatchlistEntryNotFoundError",
]
