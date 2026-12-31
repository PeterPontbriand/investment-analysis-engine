"""An app's requests on a computer that uses an Engine host, through two live engines and a stand-in Suite link."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
import pytest
from typer.testing import CliRunner

from investment_analysis_engine.api.routes import ROUTES
from investment_analysis_engine.application.clients import Caller, register_client
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.engine_host import read_host
from investment_analysis_engine.application.host_connection import connect, use_this_computer
from investment_analysis_engine.application.operation_targets import (
    FORWARDED_OPERATIONS,
    HOST_ONLY_OPERATIONS,
    LOCAL_OPERATIONS,
    MERGED_OPERATIONS,
)
from investment_analysis_engine.application.scheduler import Scheduler
from investment_analysis_engine.application.service_store import load_store
from investment_analysis_engine.application.watchlists import list_watchlists
from investment_analysis_engine.cli import app as cli_app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.scopes import Scope
from tests._engine_pair import allow, served, settings_of, write_link_program


def test_every_operation_has_one_computer_that_answers_it() -> None:
    sets = (FORWARDED_OPERATIONS, HOST_ONLY_OPERATIONS, LOCAL_OPERATIONS, MERGED_OPERATIONS)
    named = [operation for chosen in sets for operation in chosen]

    assert sorted(named) == sorted(route.operation_id for route in ROUTES)


class Pair:
    """A host and a computer that uses it, each with its engine service, and an app registered on the computer."""

    def __init__(self, host: ProjectSettings, other: ProjectSettings, address: str, token: str) -> None:
        """Keep both computers, the address of the using one and its app's token."""
        self.host = host
        self.other = other
        self._address = address
        self._token = token

    def request(self, method: str, path: str, *, workspace: str | None = None, **kwargs: Any) -> httpx.Response:
        headers = {"Authorization": f"Bearer {self._token}"}
        if workspace is not None:
            headers["IAN-Workspace"] = workspace
        return httpx.request(method, self._address + path, headers=headers, timeout=60, **kwargs)


def _app_token(settings: ProjectSettings, *scopes: Scope) -> str:
    administrator = load_store(settings.config_dir).administrator()
    owner = Caller(user_id=administrator.user_id, scopes=frozenset(Scope), name="setup")
    return register_client(settings.config_dir, owner, name="Desktop", scopes=scopes, origin=None).token


@pytest.fixture
def link_program(tmp_path: Path) -> str:
    return write_link_program(tmp_path)


@pytest.fixture
def host(tmp_path: Path, link_program: str) -> Iterator[tuple[ProjectSettings, int]]:
    settings = settings_of(tmp_path / "host", link_program)
    with served(settings, offering=True) as port:
        yield settings, port


@pytest.fixture
def pair(host: tuple[ProjectSettings, int], tmp_path: Path, link_program: str) -> Iterator[Pair]:
    other = settings_of(tmp_path / "other", link_program)
    with served(other) as port:
        connect(other, "desk", show_number=lambda _number: None, sleep=lambda _seconds: allow(host[0]))
        token = _app_token(other, Scope.READ, Scope.ANALYZE, Scope.EDIT, Scope.ADMIN)
        yield Pair(host[0], other, f"http://127.0.0.1:{port}", token)


def _watchlist_names(settings: ProjectSettings) -> list[str]:
    page = list_watchlists(ApplicationContext(settings=settings), limit=50, offset=0)
    return [item.display_name for item in page.summaries]


def test_an_apps_change_is_made_on_the_host(pair: Pair) -> None:
    created = pair.request("POST", "/v1/watchlists", json={"name": "Shared"})

    assert created.status_code == 201, created.text
    assert created.headers["IAN-Workspace"] == "default"
    assert _watchlist_names(pair.host) == ["Shared"]
    assert _watchlist_names(pair.other) == []
    assert "Shared" in pair.request("GET", "/v1/watchlists").text


def test_the_apps_own_scopes_still_limit_it(pair: Pair) -> None:
    reader = Pair(pair.host, pair.other, pair._address, _app_token(pair.other, Scope.READ))

    refused = reader.request("POST", "/v1/watchlists", json={"name": "Shared"})

    assert refused.status_code == 403
    assert _watchlist_names(pair.host) == []


def test_care_that_destroys_data_stays_on_the_host(pair: Pair) -> None:
    refused = pair.request("POST", "/v1/database/erase", json={})

    assert refused.status_code == 403
    assert refused.json()["reason_code"] == "scope_not_granted"


def test_a_sample_workspace_stays_on_this_computer(pair: Pair) -> None:
    created = pair.request("POST", "/v1/workspaces", json={"name": "try", "kind": "sample"})
    assert created.status_code == 201, created.text

    response = pair.request("GET", "/v1/workspaces")
    assert response.status_code == 200, response.text
    listed = response.json()["items"]
    added = pair.request("POST", "/v1/watchlists", workspace="try", json={"name": "Mine"})

    assert [item["name"] for item in listed] == ["default", "try"]
    assert added.status_code == 201, added.text
    assert _watchlist_names(pair.host) == []


def test_the_description_says_which_data_the_apps_use(pair: Pair) -> None:
    hosted = pair.request("GET", "/v1/info").json()

    assert hosted["connection"]["state"] == "configured_host"
    assert hosted["connection"]["host_engine_older"] is False

    use_this_computer(pair.other.config_dir)
    pair.request("POST", "/v1/watchlists", json={"name": "Local"})

    assert pair.request("GET", "/v1/info").json()["connection"]["state"] == "local"
    assert _watchlist_names(pair.other) == ["Local"]
    assert _watchlist_names(pair.host) == []


def test_a_host_that_stops_is_never_replaced_by_this_computers_data(pair: Pair) -> None:
    state = read_host(pair.host.config_dir).model_copy(update={"offering": False})
    (pair.host.config_dir / "host.json").write_text(
        json.dumps(state.model_dump(mode="json"), ensure_ascii=False), encoding="utf-8"
    )

    refused = pair.request("POST", "/v1/watchlists", json={"name": "Shared"})

    assert refused.status_code == 502
    assert refused.json()["reason_code"] == "host_unreachable"
    assert _watchlist_names(pair.other) == []
    assert pair.request("GET", "/v1/info").json()["connection"]["state"] == "host_unreachable"


def test_terminal_commands_wait_while_the_apps_use_a_host(pair: Pair, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("investment_analysis_engine.cli_support.settings", pair.other)
    monkeypatch.setattr("sys.argv", ["ian"])
    runner = CliRunner()

    refused = runner.invoke(cli_app, ["watchlist", "list"])
    allowed = runner.invoke(cli_app, ["host", "status"])

    assert refused.exit_code == 1
    assert "uses the Engine host" in refused.output
    assert allowed.exit_code == 0, allowed.output
    monkeypatch.setattr("sys.argv", ["ian", "watchlist", "list", "--help"])
    assert runner.invoke(cli_app, ["watchlist", "list", "--help"]).exit_code == 0

    monkeypatch.setattr("sys.argv", ["ian"])
    back = runner.invoke(cli_app, ["host", "use", "--this-computer"])

    assert back.exit_code == 0, back.output
    assert runner.invoke(cli_app, ["watchlist", "list"]).exit_code == 0


def test_local_schedules_wait_while_the_apps_use_a_host(pair: Pair) -> None:
    def never(_context: ApplicationContext, _watchlist: UUID) -> UUID:
        raise AssertionError("A paused schedule started a refresh.")

    context = ApplicationContext(settings=pair.other)
    scheduler = Scheduler(context, never, paused=lambda: True)

    scheduler.tick()

    assert scheduler.next_run() is None
