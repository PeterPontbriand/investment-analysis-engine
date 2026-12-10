"""The engine's users: name and email checks, the one-user rule and moving an older stored SEC identity."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from investment_analysis_engine.application.service_store import load_store, read_store
from investment_analysis_engine.application.users import (
    MAX_EMAIL_LENGTH,
    MAX_NAME_LENGTH,
    UserLimitReachedError,
    add_user,
    adopt_stored_identity,
    build_user_document,
    owner_identity,
    set_name_and_email,
    split_identity,
    validate_email,
    validate_name,
)
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


def _clock() -> datetime:
    return NOW


def test_a_new_store_has_one_administrator_with_no_name_or_email(tmp_path: Path) -> None:
    store = load_store(tmp_path, clock=_clock)

    administrator = store.administrator()
    assert (administrator.name, administrator.email, administrator.created_at) == (None, None, NOW)
    assert store.owner_of(store.default_database()) == administrator
    assert owner_identity(store) is None
    assert build_user_document(administrator).sec_identity_configured is False


def test_setting_the_name_and_email_trims_them_and_makes_the_identity(tmp_path: Path) -> None:
    user_id = load_store(tmp_path).administrator().user_id

    user = set_name_and_email(tmp_path, user_id, "  Jane Doe ", " jane@example.com\t")

    assert (user.name, user.email) == ("Jane Doe", "jane@example.com")
    stored = read_store(tmp_path)
    assert stored is not None
    assert owner_identity(stored) == "Jane Doe jane@example.com"
    assert build_user_document(user).model_dump(mode="json") == {
        "schema_version": 1,
        "user_id": str(user_id),
        "name": "Jane Doe",
        "email": "jane@example.com",
        "administrator": True,
        "sec_identity_configured": True,
    }


@pytest.mark.parametrize("name", ["", "   ", "a" * (MAX_NAME_LENGTH + 1), "Jane\nDoe", "Jane\x00"])
def test_a_name_that_cannot_be_sent_is_refused_without_showing_it(name: str) -> None:
    with pytest.raises(InvalidParameterError) as caught:
        validate_name(name)

    assert caught.value.parameters == ("name",)
    assert name.strip() == "" or name.strip() not in str(caught.value)


@pytest.mark.parametrize(
    "email",
    [
        "",
        "jane",
        "@example.com",
        "jane@",
        "jane@example",
        "jane@.com",
        "jane@example.",
        "jane@@example.com",
        "jane@exa mple.com",
        "jane@exa\nmple.com",
        "jane\x00@example.com",
        "j" * MAX_EMAIL_LENGTH + "@example.com",
    ],
)
def test_an_email_without_the_shape_of_an_address_is_refused(email: str) -> None:
    with pytest.raises(InvalidParameterError) as caught:
        validate_email(email)

    assert caught.value.parameters == ("email",)


def test_a_refused_value_changes_nothing(tmp_path: Path) -> None:
    store = load_store(tmp_path)

    with pytest.raises(InvalidParameterError):
        set_name_and_email(tmp_path, store.administrator().user_id, "Jane", "not an email")

    assert read_store(tmp_path) == store


def test_an_unknown_user_is_refused(tmp_path: Path) -> None:
    load_store(tmp_path)

    with pytest.raises(LookupError):
        set_name_and_email(tmp_path, load_store(tmp_path).databases[0].database_id, "Jane", "jane@example.com")


def test_a_second_user_is_refused_while_a_personal_use_provider_is_configured(tmp_path: Path) -> None:
    store = load_store(tmp_path)

    with pytest.raises(UserLimitReachedError) as caught:
        add_user(tmp_path, "Second Person", "second@example.com")

    assert caught.value.reason_code is FailureReasonCode.USER_LIMIT_REACHED
    assert read_store(tmp_path) == store


def test_a_second_user_is_added_when_no_personal_use_provider_is_configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.application.users.personal_use_provider_configured", lambda: False)

    user = add_user(tmp_path, "Second Person", "second@example.com", clock=_clock)

    stored = read_store(tmp_path)
    assert stored is not None
    assert [item.user_id for item in stored.users][1] == user.user_id
    assert user.administrator is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Jane Doe jane@example.com", ("Jane Doe", "jane@example.com")),
        ("  Jane   Doe   jane@example.com  ", ("Jane Doe", "jane@example.com")),
        ("Acme a@x.com Jane jane@example.com", ("Acme a@x.com Jane", "jane@example.com")),
        ("Jane jane@example.com trailing", ("Jane", "jane@example.com")),
        ("jane@example.com", None),
        ("Jane Doe", None),
        ("Jane Doe jane@example", None),
        ("", None),
    ],
)
def test_an_older_identity_splits_at_its_last_word_with_an_at_sign(text: str, expected: tuple[str, str] | None) -> None:
    assert split_identity(text) == expected


def test_adopting_an_older_identity_sets_the_owner_once(tmp_path: Path) -> None:
    assert adopt_stored_identity(tmp_path, "Jane Doe jane@example.com") is True
    assert adopt_stored_identity(tmp_path, "Other other@example.com") is False

    store = read_store(tmp_path)
    assert store is not None
    assert owner_identity(store) == "Jane Doe jane@example.com"


def test_an_older_identity_that_does_not_split_is_left_out(tmp_path: Path) -> None:
    assert adopt_stored_identity(tmp_path, "just a name") is False

    store = read_store(tmp_path)
    assert store is not None
    assert owner_identity(store) is None
