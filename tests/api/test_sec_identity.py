"""The SEC identity endpoints: reading, storing and clearing it, the source `/v1/info` names, and the refusals."""

import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sec_identity import effective_sec_identity
from investment_analysis_engine.config import ProjectSettings
from tests.api._support import AUTH, client_for

IDENTITY = "Someone someone@example.com"
OTHER = "Another another@example.com"
PATH = "/v1/sec-identity"


@pytest.fixture(autouse=True)
def _no_environment_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SEC_USER_AGENT", "sec_user_agent"):
        monkeypatch.delenv(name, raising=False)


def _settings(base: ProjectSettings, from_settings: str | None = None) -> ProjectSettings:
    return base.model_copy(update={"sec_user_agent": from_settings})


def _put(client: TestClient, identity: object) -> object:
    return client.put(PATH, json={"identity": identity}, headers=AUTH)


def test_a_server_with_no_identity_says_none_and_serves_a_null_value(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(_settings(isolated_cli_settings)) as client:
        response = client.get(PATH, headers=AUTH)
        info = client.get("/v1/info", headers=AUTH).json()

    assert response.status_code == 200
    assert response.json() == {"schema_version": 1, "configured": False, "source": "none", "identity": None}
    assert (info["sec_identity_configured"], info["sec_identity_source"]) == (False, "none")


def test_storing_an_identity_answers_it_and_is_used_at_once_by_a_running_server(
    isolated_cli_settings: ProjectSettings,
) -> None:
    settings = _settings(isolated_cli_settings, OTHER)
    with client_for(settings) as client:
        before = client.get("/v1/info", headers=AUTH).json()
        stored = _put(client, f"  {IDENTITY} ")
        after = client.get("/v1/info", headers=AUTH).json()
        read = client.get(PATH, headers=AUTH)

    assert (before["sec_identity_configured"], before["sec_identity_source"]) == (True, "settings_file")
    assert stored.status_code == 200  # type: ignore[attr-defined]
    expected = {"schema_version": 1, "configured": True, "source": "stored", "identity": IDENTITY}
    assert stored.json() == expected  # type: ignore[attr-defined]
    assert read.json() == expected
    assert (after["sec_identity_configured"], after["sec_identity_source"]) == (True, "stored")
    assert IDENTITY not in str(after)
    assert effective_sec_identity(ApplicationContext(settings=settings)) == IDENTITY


def test_the_identity_survives_a_restart_of_the_server(isolated_cli_settings: ProjectSettings) -> None:
    settings = _settings(isolated_cli_settings)
    with client_for(settings) as client:
        _put(client, IDENTITY)
    with client_for(settings) as restarted:
        document = restarted.get(PATH, headers=AUTH).json()

    assert document["identity"] == IDENTITY


def test_clearing_makes_the_environment_and_the_settings_apply_again(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _settings(isolated_cli_settings, OTHER)
    with client_for(settings) as client:
        _put(client, IDENTITY)
        monkeypatch.setenv("SEC_USER_AGENT", OTHER)
        cleared = client.delete(PATH, headers=AUTH)
        again = client.delete(PATH, headers=AUTH)

    assert cleared.status_code == 200
    assert cleared.json() == {"schema_version": 1, "configured": True, "source": "environment", "identity": None}
    assert again.status_code == 200
    assert again.json() == cleared.json()


@pytest.mark.parametrize("identity", ["", "  ", "x" * 201, "Name\nname@example.com"])
def test_an_identity_that_cannot_be_sent_is_refused_and_never_echoed(
    isolated_cli_settings: ProjectSettings, identity: str
) -> None:
    with client_for(_settings(isolated_cli_settings)) as client:
        response = _put(client, identity)
        stored = client.get(PATH, headers=AUTH).json()

    assert response.status_code == 400  # type: ignore[attr-defined]
    assert response.json()["reason_code"] == "invalid_parameter"  # type: ignore[attr-defined]
    assert response.json()["parameters"] == ["identity"]  # type: ignore[attr-defined]
    assert identity.strip() == "" or identity.strip() not in response.text  # type: ignore[attr-defined]
    assert stored["identity"] is None


@pytest.mark.parametrize("body", [{}, {"identity": 3}, {"identity": IDENTITY, "extra": 1}])
def test_a_body_that_is_not_exactly_an_identity_is_refused(
    isolated_cli_settings: ProjectSettings, body: dict[str, object]
) -> None:
    with client_for(_settings(isolated_cli_settings)) as client:
        response = client.put(PATH, json=body, headers=AUTH)

    assert response.status_code == 400
    assert response.json()["reason_code"] == "invalid_parameter"


def test_the_endpoints_need_the_token_and_answer_405_to_other_methods(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(_settings(isolated_cli_settings)) as client:
        assert client.get(PATH).status_code == 401
        assert client.put(PATH, json={"identity": IDENTITY}).status_code == 401
        assert client.post(PATH, json={}, headers=AUTH).status_code == 405
        assert client.patch(PATH, json={}, headers=AUTH).status_code == 405


def test_the_header_names_the_workspace_on_every_answer(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(_settings(isolated_cli_settings)) as client:
        answers = [client.get(PATH, headers=AUTH), _put(client, IDENTITY), client.delete(PATH, headers=AUTH)]

    assert [answer.headers["IAN-Workspace"] for answer in answers] == ["user"] * 3  # type: ignore[attr-defined]
