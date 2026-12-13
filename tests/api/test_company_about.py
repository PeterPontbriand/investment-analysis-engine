"""The company details endpoints, in process, with Yahoo's metadata replaced by a mapping."""

import threading
from unittest.mock import patch

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.strategy_wiring import STRATEGIES
from tests.api._support import AUTH, client_for
from tests.api.test_refresh_jobs import _ended, _entry, _job, _start
from tests.application._refresh_fakes import FakeRuns, Probe, fakes

_TICKER = "investment_analysis_engine.data.yfinance.client.yf.Ticker"
_INFO = {
    "longName": "The Coca-Cola Company",
    "longBusinessSummary": "Makes   drinks.",
    "website": "https://www.coca-colacompany.com",
    "country": "United States",
    "fullTimeEmployees": 79100,
    "companyOfficers": [{"name": "J. Quincey", "title": "Chairman & CEO"}],
    "industry": "Beverages - Non-Alcoholic",
}
_KEYS = [
    "schema_version",
    "ticker",
    "refreshed_at",
    "provider_id",
    "description",
    "website",
    "country",
    "employees",
    "chief_executive",
    "industry",
    "license_classes",
]


def test_the_read_of_a_ticker_with_no_details_is_a_404_with_its_own_code(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with patch(_TICKER) as mock_ticker, client_for(isolated_cli_settings) as client:
        response = client.get("/v1/company-about/ko", headers=AUTH)

    assert response.status_code == 404
    body = response.json()
    assert (body["reason_code"], body["reason"]) == ("company_about_not_found", "No company details are stored for KO.")
    assert mock_ticker.call_count == 0


def test_a_lookup_answers_the_document_and_the_read_then_serves_the_same_one(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with patch(_TICKER) as mock_ticker, client_for(isolated_cli_settings) as client:
        mock_ticker.return_value.info = _INFO
        looked_up = client.post("/v1/company-about/ko/lookup", headers=AUTH)
        read = client.get("/v1/company-about/KO", headers=AUTH)

    assert looked_up.status_code == 200
    document = looked_up.json()
    assert list(document) == _KEYS
    assert document == read.json()
    assert {key: value for key, value in document.items() if key != "refreshed_at"} == {
        "schema_version": 2,
        "ticker": "KO",
        "provider_id": "yfinance",
        "description": "Makes drinks.",
        "website": "https://www.coca-colacompany.com",
        "country": "United States",
        "employees": 79100,
        "chief_executive": {"name": "J. Quincey", "title": "Chairman & CEO"},
        "industry": "Beverages - Non-Alcoholic",
        "license_classes": {"document": ["personal_use_only"], "parts": {}},
    }
    assert mock_ticker.call_count == 1


def test_a_second_lookup_inside_the_window_asks_no_data_source(isolated_cli_settings: ProjectSettings) -> None:
    with patch(_TICKER) as mock_ticker, client_for(isolated_cli_settings) as client:
        mock_ticker.return_value.info = _INFO
        first = client.post("/v1/company-about/KO/lookup", headers=AUTH)
        second = client.post("/v1/company-about/KO/lookup", headers=AUTH)

    assert first.json() == second.json()
    assert mock_ticker.call_count == 1


def test_a_lookup_in_which_the_source_has_none_of_the_details_is_provider_no_data_and_stores_nothing(
    isolated_cli_settings: ProjectSettings,
) -> None:
    with patch(_TICKER) as mock_ticker, client_for(isolated_cli_settings) as client:
        mock_ticker.return_value.info = {"longName": "SPDR S&P 500 ETF Trust", "quoteType": "ETF"}
        response = client.post("/v1/company-about/SPY/lookup", headers=AUTH)
        read = client.get("/v1/company-about/SPY", headers=AUTH)

    body = response.json()
    assert response.status_code == 404
    assert (body["reason_code"], body["reason"]) == (
        "provider_no_data",
        "Unable to look up company details for SPY: Yahoo Finance returned no data for it.",
    )
    assert read.json()["reason_code"] == "company_about_not_found"


@pytest.mark.parametrize("method", ["get", "post"])
def test_a_blank_ticker_is_an_invalid_parameter(isolated_cli_settings: ProjectSettings, method: str) -> None:
    path = "/v1/company-about/%20" + ("/lookup" if method == "post" else "")

    with client_for(isolated_cli_settings) as client:
        response = getattr(client, method)(path, headers=AUTH)

    assert response.status_code == 400
    assert (response.json()["reason_code"], response.json()["parameters"]) == ("invalid_parameter", ["ticker"])


def test_the_endpoints_accept_only_their_methods(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        assert client.post("/v1/company-about/KO", headers=AUTH).status_code == 405
        assert client.get("/v1/company-about/KO/lookup", headers=AUTH).status_code == 405


def test_a_lookup_succeeds_while_a_refresh_job_runs(isolated_cli_settings: ProjectSettings) -> None:
    gate, entered = threading.Event(), threading.Event()
    body = {"entries": [_entry(STRATEGIES[0], "KO")], "save": False}

    with (
        patch(_TICKER) as mock_ticker,
        client_for(isolated_cli_settings) as client,
        fakes(Probe(), FakeRuns(gate=gate, entered=entered)),
    ):
        mock_ticker.return_value.info = _INFO
        refresh_id = _start(client, body).json()["refresh_id"]
        assert entered.wait(30)
        running = _job(client, refresh_id).json()["state"]
        looked_up = client.post("/v1/company-about/KO/lookup", headers=AUTH)
        gate.set()
        _ended(client, refresh_id)

    assert running == "running"
    assert looked_up.status_code == 200
    assert looked_up.json()["industry"] == "Beverages - Non-Alcoholic"
