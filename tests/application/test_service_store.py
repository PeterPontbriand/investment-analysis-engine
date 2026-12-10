"""The service store: its creation, its checks when read, its lock and the cache a service reads it through."""

import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest

from investment_analysis_engine.application.service import file_lock
from investment_analysis_engine.application.service_store import (
    DEFAULT_DATABASE_NAME,
    STORE_FILE_NAME,
    STORE_LOCK_FILE_NAME,
    ServiceStore,
    ServiceStoreUnreadableError,
    StoreCache,
    change_store,
    load_store,
    read_store,
    token_hash,
)

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def test_reading_a_folder_without_a_store_finds_none_and_creates_nothing(tmp_path: Path) -> None:
    assert read_store(tmp_path) is None
    assert list(tmp_path.iterdir()) == []


def test_loading_creates_the_store_once_with_its_default_entry(tmp_path: Path) -> None:
    first = load_store(tmp_path, clock=lambda: NOW)
    second = load_store(tmp_path)

    assert first == second
    assert [entry.name for entry in first.databases] == [DEFAULT_DATABASE_NAME]
    assert first.clients == ()
    document = json.loads((tmp_path / STORE_FILE_NAME).read_text(encoding="utf-8"))
    assert document["schema_version"] == 2
    assert [(entry.name, entry.kind.value, entry.database_name) for entry in first.workspaces] == [
        ("default", "user", DEFAULT_DATABASE_NAME)
    ]
    assert first.workspaces[0].workspace_id == first.default_database().database_id


@pytest.mark.skipif(os.name == "nt", reason="Windows keeps the profile's own access; there is no mode to check.")
def test_the_store_is_readable_only_by_the_user(tmp_path: Path) -> None:
    load_store(tmp_path)

    assert (tmp_path / STORE_FILE_NAME).stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '{"schema_version": 2, "users": [], "databases": []}',
        '{"schema_version": 1, "users": [], "databases": []}',
    ],
)
def test_a_store_that_cannot_be_read_is_refused(tmp_path: Path, text: str) -> None:
    (tmp_path / STORE_FILE_NAME).write_text(text, encoding="utf-8")

    with pytest.raises(ServiceStoreUnreadableError):
        read_store(tmp_path)


def test_a_version_1_store_reads_with_the_default_workspace_of_the_owner_of_the_default_entry(
    tmp_path: Path,
) -> None:
    store = load_store(tmp_path)
    old = json.loads(store.model_dump_json())
    old["schema_version"] = 1
    del old["workspaces"]
    (tmp_path / STORE_FILE_NAME).write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")

    read = read_store(tmp_path)

    assert read is not None
    assert read == store  # the workspace ID is the default entry's database ID, so each read gives the same one
    assert json.loads((tmp_path / STORE_FILE_NAME).read_text(encoding="utf-8"))["schema_version"] == 1  # not written


def test_a_store_with_a_workspace_that_cannot_be_kept_is_refused(tmp_path: Path) -> None:
    store = load_store(tmp_path)
    default = store.workspaces[0]
    broken = {
        "unknown owner": default.model_copy(update={"workspace_id": uuid4(), "owner_user_id": uuid4(), "name": "x"}),
        "unknown database": default.model_copy(
            update={"workspace_id": uuid4(), "database_name": "nowhere", "name": "x"}
        ),
        "name used twice": default.model_copy(update={"workspace_id": uuid4()}),
    }
    for entry in broken.values():
        (tmp_path / STORE_FILE_NAME).write_text(
            store.model_copy(update={"workspaces": (*store.workspaces, entry)}).model_dump_json(), encoding="utf-8"
        )
        with pytest.raises(ServiceStoreUnreadableError):
            read_store(tmp_path)


def test_a_store_that_names_an_unknown_owner_is_refused(tmp_path: Path) -> None:
    store = load_store(tmp_path)
    entry = store.default_database().model_copy(update={"owner_user_id": store.databases[0].database_id})
    (tmp_path / STORE_FILE_NAME).write_text(
        store.model_copy(update={"databases": (entry,)}).model_dump_json(), encoding="utf-8"
    )

    with pytest.raises(ServiceStoreUnreadableError):
        read_store(tmp_path)


def test_a_change_that_raises_writes_nothing(tmp_path: Path) -> None:
    store = load_store(tmp_path)
    before = (tmp_path / STORE_FILE_NAME).read_bytes()

    def failing(_store: ServiceStore) -> tuple[ServiceStore, None]:
        raise RuntimeError("refused")

    with pytest.raises(RuntimeError):
        change_store(tmp_path, failing)

    assert (tmp_path / STORE_FILE_NAME).read_bytes() == before
    assert read_store(tmp_path) == store


def test_a_change_waits_for_another_holder_of_the_lock(tmp_path: Path) -> None:
    load_store(tmp_path)
    released = threading.Event()
    order: list[str] = []

    def hold() -> None:
        with file_lock(tmp_path / STORE_LOCK_FILE_NAME):
            order.append("holder")
            released.wait(timeout=5)

    holder = threading.Thread(target=hold)
    holder.start()
    while not order:
        threading.Event().wait(0.01)
    threading.Timer(0.2, released.set).start()

    def change(store: ServiceStore) -> tuple[ServiceStore, None]:
        order.append("change")
        return store, None

    change_store(tmp_path, change)
    holder.join()

    assert order == ["holder", "change"]


def test_a_lock_held_too_long_fails_the_change(tmp_path: Path) -> None:
    with (
        file_lock(tmp_path / "other.lock"),
        pytest.raises(TimeoutError),
        file_lock(tmp_path / "other.lock", attempts=2),
    ):
        pass


def test_the_cache_reads_again_only_when_the_file_changes(tmp_path: Path) -> None:
    cache = StoreCache(tmp_path)
    first = cache.current()

    assert cache.current() is first
    user_id = first.administrator().user_id
    change_store(
        tmp_path,
        lambda store: (
            store.model_copy(update={"users": (store.administrator().model_copy(update={"name": "Jane"}),)}),
            None,
        ),
    )
    os.utime(tmp_path / STORE_FILE_NAME, ns=(1, 1))  # a new stamp even on a file system with coarse times

    changed = cache.current()
    assert changed is not first
    user = changed.user(user_id)
    assert user is not None
    assert user.name == "Jane"


def test_the_token_hash_is_sha256_in_hexadecimal() -> None:
    assert token_hash("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
