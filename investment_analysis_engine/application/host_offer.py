"""What this computer offers to the other computers of an Engine host: a list of backups, their files and their state.

The Engine host offers its own backups of the user's database. A host that the user stopped for a planned move offers
them up to its last one. A connected computer offers the copies it fetched from the host, and never a backup of its own
data, so that another computer can take over the role when the host is gone.
"""

import json
from dataclasses import replace
from pathlib import Path

from investment_analysis_engine.application.database_care import engine_version
from investment_analysis_engine.application.engine_host import (
    HostConnectionNotFoundError,
    HostState,
    computer_name,
    read_host,
    state_computers,
)
from investment_analysis_engine.application.host_connection import read_connection
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.repositories import fetched_backups as fetched
from investment_analysis_engine.data.repositories.backups import BackupNotFoundError, identity_of_file
from investment_analysis_engine.data.repositories.database_identity import read_database_facts
from investment_analysis_engine.data.repositories.failover import read_failover_counter
from investment_analysis_engine.workspace_documents.engine_host import (
    HostBackupDocument,
    HostBackupListDocument,
    HostRoleDocument,
    HostStateDocument,
)

_NOTHING_TO_OFFER = "This computer is not the Engine host and holds no copy of one."


def host_role(settings: ProjectSettings) -> HostRoleDocument:
    """Return whether this computer is the Engine host, and its failover counter when it is."""
    offering = read_host(settings.config_dir).offering
    return HostRoleDocument(host=offering, counter=read_failover_counter(settings) if offering else 0)


def _serves_own(settings: ProjectSettings, state: HostState) -> bool:
    """Return whether the backups to offer are this computer's own rather than copies it fetched."""
    if state.offering:
        return True
    connected = read_connection(settings.config_dir) is not None
    if not connected and state.handover is not None:
        return True
    if not connected:
        raise HostConnectionNotFoundError(_NOTHING_TO_OFFER)
    return False


def _own_backups(settings: ProjectSettings, state: HostState) -> list[fetched.HeldBackup]:
    """Return this computer's backups of the database it serves, up to the last one of a planned move."""
    current = read_database_facts(settings).database_id
    held: list[fetched.HeldBackup] = []
    for item in fetched.offered_backups(settings):
        if item.source is not None:
            continue
        identity = item.record.database_id or identity_of_file(fetched.offered_file(settings, item.record.id, None))
        if current is not None and identity == str(current):
            held.append(replace(item, record=replace(item.record, database_id=identity)))
    if not state.offering and state.handover is not None:
        last = next((item for item in held if item.record.id == state.handover.backup_id), None)
        held = [item for item in held if last is not None and item.record.created_at <= last.record.created_at]
    return held


def build_backup_list(settings: ProjectSettings) -> HostBackupListDocument:
    """Return the backups this computer offers, newest first.

    Raises:
        HostConnectionNotFoundError: If this computer is no Engine host and holds no copy of one.
    """
    state = read_host(settings.config_dir)
    held = (
        _own_backups(settings, state)
        if _serves_own(settings, state)
        else list(fetched.fetched_backups(settings, fetched.HOST_SOURCE))
    )
    backups = [
        HostBackupDocument(
            id=item.record.id,
            created_at=item.record.created_at,
            kind=item.record.kind.value,
            engine_version=item.record.engine_version,
            revision=item.record.revision,
            size_bytes=item.record.size_bytes,
            sha256=item.sha256,
            database_id=item.record.database_id,
            failover_counter=item.record.failover_counter,
            final=item.record.final,
        )
        for item in held
    ]
    return HostBackupListDocument(engine_name=computer_name(), engine_version=engine_version(), backups=backups)


def offered_backup_file(settings: ProjectSettings, backup_id: str) -> Path:
    """Return the database file of one backup this computer offers.

    Raises:
        HostConnectionNotFoundError: If this computer is no Engine host and holds no copy of one.
        BackupNotFoundError: If it offers no backup with that identifier.
    """
    offered = build_backup_list(settings)
    own = _serves_own(settings, read_host(settings.config_dir))
    if backup_id not in {item.id for item in offered.backups}:
        raise BackupNotFoundError("There is no backup with that identifier.")
    return fetched.offered_file(settings, backup_id, None if own else fetched.HOST_SOURCE)


def build_state_document(settings: ProjectSettings) -> HostStateDocument:
    """Return what travels with the backups this computer offers.

    Raises:
        HostConnectionNotFoundError: If this computer is no Engine host and holds no copy of one.
    """
    state = read_host(settings.config_dir)
    if not _serves_own(settings, state):
        text = fetched.read_state(settings, fetched.HOST_SOURCE)
        if text is None:
            raise HostConnectionNotFoundError(_NOTHING_TO_OFFER)
        return HostStateDocument.model_validate(json.loads(text))
    assert state.backup_key is not None  # offering makes it
    return HostStateDocument(
        engine_name=computer_name(),
        backup_key=state.backup_key,
        computers=state_computers(state),
        service_store=load_store(settings.config_dir).model_dump(mode="json"),
        counter=read_failover_counter(settings),
        planned_since=state.planned_since,
    )


__all__ = ["build_backup_list", "build_state_document", "host_role", "offered_backup_file"]
