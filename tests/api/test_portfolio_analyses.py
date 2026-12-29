"""The portfolio analysis endpoints: start, follow, stop, save and read back, with a fake run and no provider."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any

import httpx2
import pytest
from starlette.testclient import TestClient

from investment_analysis_engine.analysis.base_portfolio_analyzer import PortfolioAnalysisStopped
from investment_analysis_engine.analysis.portfolio_input import PortfolioInput
from investment_analysis_engine.analysis.shared.holding_runner import HoldingProgress
from investment_analysis_engine.application import portfolio_analyses
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import PORTFOLIO_BETA
from tests._portfolio_beta import outcome, run_portfolio
from tests.api._support import AUTH, client_for
from tests.application._unready_database import unready_database_url

_ENDED = {"completed", "stopped", "failed"}
_JOB_KEYS = [
    "schema_version",
    "portfolio_analysis_id",
    "method_id",
    "origin",
    "state",
    "save",
    "saved",
    "totals",
    "events",
    "next_after",
    "has_more",
    "analysis",
    "failure",
]
_PORTFOLIO: dict[str, Any] = {
    "return_currency": "USD",
    "lines": [
        {"reference": "a", "ticker": "AAA", "currency": "USD", "value": "6000"},
        {"reference": "b", "ticker": "BBB", "currency": "USD", "value": "3000.50"},
        {"reference": "c", "ticker": None, "currency": "USD", "value": "1000", "label": "A bond"},
    ],
    "cash": [{"currency": "USD", "amount": "500"}],
}
_OUTCOMES = {"AAA": outcome("AAA", 1.2), "BBB": outcome("BBB", 0.6)}


class FakeRun:
    """Stands in for the strategy's run function: it reports each holding and returns a calculated result."""

    def __init__(self, release: threading.Event | None = None) -> None:
        """Keep the event that holds the run back, when there is one."""
        self.release = release
        self.started = threading.Event()
        self.calls = 0

    def __call__(  # noqa: PLR0913 - the signature of the strategy's run function
        self,
        context: ApplicationContext,
        portfolio: PortfolioInput,
        selection: object,
        /,
        *,
        executed_at: datetime,
        cancellation: threading.Event,
        on_progress: Callable[[HoldingProgress], None],
    ) -> object:
        del context, selection, executed_at
        self.calls += 1
        self.started.set()
        holdings = [item for item in portfolio.lines if item.ticker is not None and not item.left_out]
        for position, holding in enumerate(holdings):
            if self.release is not None:
                while not self.release.wait(0.01):
                    if cancellation.is_set():
                        break
            if cancellation.is_set():
                raise PortfolioAnalysisStopped("Stopped by the test.")
            assert holding.ticker is not None
            on_progress(HoldingProgress(position, holding.ticker, position + 1, len(holdings)))
        return run_portfolio(portfolio, _OUTCOMES)


@contextmanager
def _served(settings: ProjectSettings, run: FakeRun, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setattr(portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: run})
    with client_for(settings) as client:
        yield client


def _body(**changes: object) -> dict[str, object]:
    body: dict[str, object] = {
        "method_id": PORTFOLIO_BETA.method_id,
        "selection": {"periods": 24, "minimum_periods": 12},
        "portfolio": _PORTFOLIO,
        "save": False,
    }
    return body | changes


def _start(client: TestClient, **changes: object) -> httpx2.Response:
    return client.post("/v1/portfolio-analyses", json=_body(**changes), headers=AUTH)


def _job(client: TestClient, analysis_id: object, after: object = None) -> httpx2.Response:
    suffix = "" if after is None else f"?after={after}"
    return client.get(f"/v1/portfolio-analyses/{analysis_id}/job{suffix}", headers=AUTH)


def _ended(client: TestClient, analysis_id: object) -> dict[str, Any]:
    """Poll the job until it ends and return its document."""
    for _ in range(1500):
        response = _job(client, analysis_id)
        assert response.status_code == 200, response.text
        document: dict[str, Any] = response.json()
        if document["state"] in _ENDED:
            return document
        time.sleep(0.01)
    raise AssertionError("the job did not end")


def _failure(response: httpx2.Response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body: dict[str, Any] = response.json()
    assert body["reason_code"] == code
    return body


def test_a_portfolio_analysis_runs_as_a_job_and_its_events_and_totals_add_up(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _served(isolated_cli_settings, FakeRun(), monkeypatch) as client:
        started = _start(client)
        document = started.json()
        ended = _ended(client, document["portfolio_analysis_id"])
        later = _job(client, document["portfolio_analysis_id"], after=1).json()

    assert started.status_code == 202
    assert started.headers["location"] == f"/v1/portfolio-analyses/{document['portfolio_analysis_id']}/job"
    assert list(document) == _JOB_KEYS
    assert document["totals"]["total"] == 2  # a line with no ticker is not read
    assert ended["state"] == "completed"
    assert ended["totals"] == {"total": 2, "finished": 2, "remaining": 0}
    assert [(item["sequence"], item["ticker"], item["finished"]) for item in ended["events"]] == [
        (1, "AAA", 1),
        (2, "BBB", 2),
    ]
    assert [item["sequence"] for item in later["events"]] == [2]
    assert (ended["save"], ended["saved"], ended["failure"]) == (False, False, None)
    analysis = ended["analysis"]
    assert analysis["portfolio_analysis_id"] == document["portfolio_analysis_id"]
    assert analysis["document"]["analysis"] == PORTFOLIO_BETA.analysis_id
    assert {"concise", "details", "diagnostics"} <= set(analysis["text"])


def test_an_analysis_that_is_not_saved_is_not_listed_and_has_no_record(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _served(isolated_cli_settings, FakeRun(), monkeypatch) as client:
        analysis_id = _start(client).json()["portfolio_analysis_id"]
        _ended(client, analysis_id)
        listed = client.get("/v1/portfolio-analyses", headers=AUTH).json()
        missing = client.get(f"/v1/portfolio-analyses/{analysis_id}", headers=AUTH)
        record = client.get(f"/v1/portfolio-analyses/{analysis_id}/record", headers=AUTH)

    assert listed == {"schema_version": 1, "has_more": False, "items": []}
    _failure(missing, 404, "portfolio_analysis_not_found")
    _failure(record, 404, "portfolio_analysis_not_found")


def test_a_saved_analysis_is_listed_and_read_back_equal_with_its_record(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _served(isolated_cli_settings, FakeRun(), monkeypatch) as client:
        analysis_id = _start(client, save=True).json()["portfolio_analysis_id"]
        ended = _ended(client, analysis_id)
        listed = client.get("/v1/portfolio-analyses", headers=AUTH).json()
        read = client.get(f"/v1/portfolio-analyses/{analysis_id}", headers=AUTH)
        record = client.get(f"/v1/portfolio-analyses/{analysis_id}/record", headers=AUTH)

    assert (ended["save"], ended["saved"]) == (True, True)
    assert [
        (item["portfolio_analysis_id"], item["method_id"], item["outcome"], item["return_currency"])
        for item in listed["items"]
    ] == [(analysis_id, PORTFOLIO_BETA.method_id, "completed", "USD")]
    assert read.status_code == 200
    assert read.json() == ended["analysis"]  # the saved analysis is the finished one, read from its evidence
    stored = record.json()
    assert stored["portfolio_analysis_id"] == analysis_id
    assert stored["readable"] is True
    assert stored["envelope"]["portfolio"]["lines"][1]["value"] == "3000.50"  # the request as sent, amounts as text
    assert stored["envelope"]["requested_selection"]["periods"] == 24
    assert stored["versions"]["run_schema_version"] == 1


def test_a_request_that_is_not_valid_starts_no_job_and_names_the_field(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    run = FakeRun()
    broken_line = {**_PORTFOLIO["lines"][1], "value": "-5"}
    with _served(isolated_cli_settings, run, monkeypatch) as client:
        answers = {
            "method": _start(client, method_id="nope"),
            "selection": _start(client, selection={"periods": 1000}),
            "unknown selection field": _start(client, selection={"colour": "red"}),
            "line": _start(client, portfolio={**_PORTFOLIO, "lines": [_PORTFOLIO["lines"][0], broken_line]}),
            "float amount": _start(
                client, portfolio={**_PORTFOLIO, "lines": [{**_PORTFOLIO["lines"][0], "value": 6000.5}]}
            ),
            "no portfolio": client.post(
                "/v1/portfolio-analyses",
                json={"method_id": PORTFOLIO_BETA.method_id},
                headers=AUTH,
            ),
        }

    assert {name: response.status_code for name, response in answers.items()} == dict.fromkeys(answers, 400)
    assert answers["method"].json()["parameters"] == ["method_id"]
    assert answers["selection"].json()["parameters"] == ["selection.periods"]
    assert answers["unknown selection field"].json()["parameters"] == ["selection.colour"]
    assert answers["line"].json()["parameters"] == ["portfolio.lines[1].value"]
    assert answers["float amount"].json()["parameters"] == ["portfolio.lines[0].value"]
    assert answers["no portfolio"].json()["parameters"] == ["portfolio"]
    assert run.calls == 0


def test_a_database_that_is_not_ready_refuses_the_start_before_any_job_exists(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    settings = isolated_cli_settings.model_copy(update={"database_url": unready_database_url(tmp_path)})
    run = FakeRun()
    with _served(settings, run, monkeypatch) as client:
        refused = _start(client, save=True)

    assert refused.status_code == 503
    assert run.calls == 0


def test_a_job_that_waits_can_be_stopped_and_a_running_job_stops_with_no_result(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    run = FakeRun(release)
    with _served(isolated_cli_settings, run, monkeypatch) as client:
        first = _start(client, save=True).json()["portfolio_analysis_id"]
        assert run.started.wait(5)
        second = _start(client).json()
        queued = _job(client, second["portfolio_analysis_id"]).json()
        refused_while_running = client.post("/v1/database/upgrade", headers=AUTH)
        stopped_in_queue = client.post(
            f"/v1/portfolio-analyses/{second['portfolio_analysis_id']}/job/stop", headers=AUTH
        )
        stopped_running = client.post(f"/v1/portfolio-analyses/{first}/job/stop", headers=AUTH)
        ended = _ended(client, first)
        again = client.post(f"/v1/portfolio-analyses/{first}/job/stop", headers=AUTH)
        listed = client.get("/v1/portfolio-analyses", headers=AUTH).json()

    assert (second["state"], queued["state"]) == ("queued", "queued")
    assert _failure(refused_while_running, 409, "operation_in_progress")
    assert stopped_in_queue.json()["state"] == "stopped"
    assert stopped_running.status_code == 200
    assert (ended["state"], ended["analysis"], ended["saved"]) == ("stopped", None, False)
    assert again.json()["state"] == "stopped"  # a stop is idempotent
    assert listed["items"] == []  # a stopped analysis saves nothing


def test_a_job_that_raises_fails_with_the_failure_envelope_and_saves_nothing(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("The test run broke.")

    monkeypatch.setattr(portfolio_analyses, "_RUNNERS", {PORTFOLIO_BETA.method_id: broken})
    with client_for(isolated_cli_settings) as client:
        analysis_id = _start(client, save=True).json()["portfolio_analysis_id"]
        ended = _ended(client, analysis_id)
        listed = client.get("/v1/portfolio-analyses", headers=AUTH).json()

    assert ended["state"] == "failed"
    assert ended["analysis"] is None
    assert ended["failure"]["reason_code"] == "execution_error"
    assert listed["items"] == []


def test_a_full_queue_refuses_the_start_and_an_unknown_job_is_not_found(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    run = FakeRun(release)
    with _served(isolated_cli_settings, run, monkeypatch) as client:
        try:
            ids = [_start(client).json()["portfolio_analysis_id"]]
            assert run.started.wait(5)
            answers = [_start(client) for _ in range(10)]
            ids += [answer.json()["portfolio_analysis_id"] for answer in answers]
            accepted = [answer.status_code for answer in answers]
            refused = _start(client)
        finally:
            release.set()
        # The lane keeps the ten latest ended jobs, so the first of the eleven may be gone by the time it is read.
        assert [_ended(client, item)["state"] for item in ids[1:]] == ["completed"] * 10  # no job outlives the fake
        first = _job(client, ids[0])
        assert first.status_code in {200, 404}
        unknown = _job(client, "00000000-0000-4000-8000-000000000999")
        unknown_stop = client.post("/v1/portfolio-analyses/00000000-0000-4000-8000-000000000999/job/stop", headers=AUTH)
        bad_id = _job(client, "not-a-uuid")
        bad_after = _job(client, "00000000-0000-4000-8000-000000000999", after=-1)

    assert accepted == [202] * 10
    _failure(refused, 409, "portfolio_job_running")
    _failure(unknown, 404, "portfolio_job_not_found")
    _failure(unknown_stop, 404, "portfolio_job_not_found")
    assert bad_id.status_code == 400
    assert bad_after.status_code in {400, 404}


def test_the_strategy_list_and_the_selection_form_describe_the_portfolio_family(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with client_for(isolated_cli_settings) as client:
        strategies = client.get("/v1/portfolio-strategies", headers=AUTH).json()
        form = client.get(f"/v1/portfolio-strategies/{PORTFOLIO_BETA.method_id}/selection", headers=AUTH).json()
        instrument = client.get("/v1/strategies", headers=AUTH).json()
        unknown = client.get("/v1/portfolio-strategies/momentum/selection", headers=AUTH)

    assert [item["method"] for item in strategies["items"]] == [PORTFOLIO_BETA.method_id]
    assert PORTFOLIO_BETA.method_id not in [item["method"] for item in instrument["items"]]
    assert set(form["defaults"]) == {"periods", "minimum_periods"}
    assert "periods" in form["schema"]["properties"]
    assert unknown.status_code == 400


def test_the_info_document_names_the_feature(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        features = client.get("/v1/info", headers=AUTH).json()["features"]

    assert "portfolio_analyses" in features


def test_start_and_stop_need_the_analyze_scope_and_the_reads_need_the_read_scope() -> None:
    from investment_analysis_engine.api.routes import ROUTES  # noqa: PLC0415
    from investment_analysis_engine.core.scopes import Scope  # noqa: PLC0415

    scopes = {route.operation_id: route.scope for route in ROUTES if "portfolio" in route.operation_id}

    assert scopes == {
        "list_portfolio_strategies": Scope.READ,
        "get_portfolio_selection_form": Scope.READ,
        "start_portfolio_analysis": Scope.ANALYZE,
        "get_portfolio_analysis_job": Scope.READ,
        "stop_portfolio_analysis_job": Scope.ANALYZE,
        "list_portfolio_analyses": Scope.READ,
        "get_portfolio_analysis": Scope.READ,
        "get_portfolio_analysis_record": Scope.READ,
    }
