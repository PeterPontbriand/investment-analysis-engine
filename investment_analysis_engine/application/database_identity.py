"""The database identity as the engine's registry holds it: the entry follows the identity the file holds.

The database file is the one source of its identity (revision ``0015_database_identity`` writes it, a backup and a
restore carry it), so the registry entry of the user's database takes the file's value when the two differ. A request
that reads the database's state calls :func:`follow_database_identity`, so the registry stays right after an upgrade, a
restore, or an erase followed by a new database. The function creates no service store.
"""

import logging
from pathlib import Path
from uuid import UUID

from investment_analysis_engine.application.service_store import (
    ServiceStore,
    ServiceStoreUnreadableError,
    change_store,
    read_store,
)

logger = logging.getLogger(__name__)


def follow_database_identity(folder: Path, database_id: UUID | None) -> None:
    """Give the registry entry of the user's database the identity ``database_id`` that the file holds.

    Nothing changes when the file holds no identity yet, when no service store exists, or when the store cannot be
    read; the last case is logged, because a status request must still answer.
    """
    if database_id is None:
        return
    try:
        current = read_store(folder)
        if current is None or current.default_database().database_id == database_id:
            return

        def change(store: ServiceStore) -> tuple[ServiceStore, None]:
            entry = store.default_database()
            entries = tuple(
                item.model_copy(update={"database_id": database_id}) if item.name == entry.name else item
                for item in store.databases
            )
            return store.model_copy(update={"databases": entries}), None

        change_store(folder, change)
    except (ServiceStoreUnreadableError, TimeoutError, OSError) as exc:
        logger.warning("The registry did not take the database's identity: %s", type(exc).__name__)


__all__ = ["follow_database_identity"]
