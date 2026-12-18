"""Client registrations: tokens shown once, scopes a caller can grant, removal and the origins a client carries."""

from pathlib import Path
from uuid import uuid4

import pytest

from investment_analysis_engine.application.clients import (
    TOKEN_PREFIX,
    Caller,
    ClientNotFoundError,
    ScopeNotGrantedError,
    administrator_caller,
    build_client_document,
    build_registered_document,
    caller_of_token,
    change_client_scopes,
    clients_of,
    register_client,
    remove_client,
)
from investment_analysis_engine.application.service import allowed_origins_of
from investment_analysis_engine.application.service_store import STORE_FILE_NAME, load_store, read_store
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.scopes import ALL_SCOPES, Scope

ORIGIN = "http://localhost:5173"


def _administrator(folder: Path) -> Caller:
    return administrator_caller(load_store(folder), "command line")


def test_a_registration_answers_the_token_once_and_stores_only_its_hash(tmp_path: Path) -> None:
    registered = register_client(tmp_path, _administrator(tmp_path), name=" Desktop ", scopes=ALL_SCOPES, origin=None)

    assert registered.token.startswith(TOKEN_PREFIX)
    assert len(registered.token) == len(TOKEN_PREFIX) + 43
    assert registered.client.name == "Desktop"
    assert registered.token not in (tmp_path / STORE_FILE_NAME).read_text(encoding="utf-8")
    document = build_registered_document(registered).model_dump(mode="json")
    assert document["token"] == registered.token
    assert "token_hash" not in document["client"]
    assert "token" not in build_client_document(registered.client).model_dump()


def test_the_token_stands_for_the_client_with_its_scopes_and_name(tmp_path: Path) -> None:
    registered = register_client(
        tmp_path, _administrator(tmp_path), name="Assistant adapter", scopes=(Scope.READ,), origin=None
    )
    store = load_store(tmp_path)

    caller = caller_of_token(store, registered.token)

    assert caller == Caller(
        user_id=store.administrator().user_id, scopes=frozenset({Scope.READ}), name="Assistant adapter"
    )
    assert caller_of_token(store, registered.token + "x") is None
    assert caller_of_token(store, "") is None


def test_scopes_are_stored_once_each_in_the_fixed_order(tmp_path: Path) -> None:
    registered = register_client(
        tmp_path,
        _administrator(tmp_path),
        name="Mixed",
        scopes=(Scope.EDIT, Scope.READ, Scope.EDIT),
        origin=None,
    )

    assert registered.client.scopes == (Scope.READ, Scope.EDIT)


def test_no_scope_and_a_bad_name_are_refused(tmp_path: Path) -> None:
    with pytest.raises(InvalidParameterError):
        register_client(tmp_path, _administrator(tmp_path), name="No scope", scopes=(), origin=None)
    with pytest.raises(InvalidParameterError):
        register_client(tmp_path, _administrator(tmp_path), name=" \n", scopes=(Scope.READ,), origin=None)

    assert load_store(tmp_path).clients == ()


def test_a_caller_cannot_grant_a_scope_it_does_not_hold(tmp_path: Path) -> None:
    administrator = _administrator(tmp_path)
    reader = Caller(user_id=administrator.user_id, scopes=frozenset({Scope.READ, Scope.ADMIN}), name="reader")

    with pytest.raises(ScopeNotGrantedError) as caught:
        register_client(tmp_path, reader, name="Wider", scopes=(Scope.READ, Scope.ANALYZE), origin=None)

    assert caught.value.reason_code is FailureReasonCode.SCOPE_NOT_GRANTED
    assert "analyze" in str(caught.value)
    assert load_store(tmp_path).clients == ()


def test_only_a_client_of_the_administrator_can_hold_engine_admin(tmp_path: Path) -> None:
    stranger = Caller(user_id=uuid4(), scopes=frozenset(ALL_SCOPES), name="stranger")
    load_store(tmp_path)

    with pytest.raises(ScopeNotGrantedError):
        register_client(tmp_path, stranger, name="Engine care", scopes=(Scope.ENGINE_ADMIN,), origin=None)


def test_changing_scopes_follows_the_same_rules(tmp_path: Path) -> None:
    administrator = _administrator(tmp_path)
    client = register_client(tmp_path, administrator, name="Adapter", scopes=(Scope.READ,), origin=None).client

    changed = change_client_scopes(tmp_path, administrator, client.client_id, (Scope.ANALYZE, Scope.READ))

    assert changed.scopes == (Scope.READ, Scope.ANALYZE)
    limited = Caller(user_id=administrator.user_id, scopes=frozenset({Scope.ADMIN}), name="limited")
    with pytest.raises(ScopeNotGrantedError):
        change_client_scopes(tmp_path, limited, client.client_id, (Scope.EDIT,))
    with pytest.raises(ClientNotFoundError):
        change_client_scopes(tmp_path, administrator, uuid4(), (Scope.READ,))


def test_removing_a_client_stops_its_token(tmp_path: Path) -> None:
    administrator = _administrator(tmp_path)
    registered = register_client(tmp_path, administrator, name="Old", scopes=(Scope.READ,), origin=None)

    removed = remove_client(tmp_path, administrator.user_id, registered.client.client_id)

    assert removed == registered.client
    store = read_store(tmp_path)
    assert store is not None
    assert caller_of_token(store, registered.token) is None
    assert clients_of(store, administrator.user_id) == ()
    with pytest.raises(ClientNotFoundError) as caught:
        remove_client(tmp_path, administrator.user_id, registered.client.client_id)
    assert caught.value.reason_code is FailureReasonCode.CLIENT_NOT_FOUND


def test_a_user_reaches_only_its_own_clients(tmp_path: Path) -> None:
    registered = register_client(tmp_path, _administrator(tmp_path), name="Mine", scopes=(Scope.READ,), origin=None)

    with pytest.raises(ClientNotFoundError):
        remove_client(tmp_path, uuid4(), registered.client.client_id)
    assert clients_of(load_store(tmp_path), uuid4()) == ()


def test_a_clients_origin_is_allowed_until_the_last_client_with_it_is_removed(tmp_path: Path) -> None:
    administrator = _administrator(tmp_path)
    first = register_client(tmp_path, administrator, name="Page one", scopes=(Scope.READ,), origin=ORIGIN)
    second = register_client(tmp_path, administrator, name="Page two", scopes=(Scope.READ,), origin=ORIGIN)

    assert allowed_origins_of(tmp_path) == (ORIGIN,)
    remove_client(tmp_path, administrator.user_id, first.client.client_id)
    assert allowed_origins_of(tmp_path) == (ORIGIN,)
    remove_client(tmp_path, administrator.user_id, second.client.client_id)
    assert allowed_origins_of(tmp_path) == ()


def test_names_need_not_be_unique(tmp_path: Path) -> None:
    administrator = _administrator(tmp_path)
    register_client(tmp_path, administrator, name="Desktop", scopes=(Scope.READ,), origin=None)
    register_client(tmp_path, administrator, name="Desktop", scopes=(Scope.READ,), origin=None)

    assert [client.name for client in load_store(tmp_path).clients] == ["Desktop", "Desktop"]


@pytest.mark.parametrize("word", ["schedule", "api", "command_line", " schedule "])
def test_a_client_cannot_take_a_word_the_engine_writes_as_a_refresh_origin(tmp_path: Path, word: str) -> None:
    with pytest.raises(InvalidParameterError, match="must not be api, command_line, schedule"):
        register_client(tmp_path, _administrator(tmp_path), name=word, scopes=(Scope.READ,), origin=None)
