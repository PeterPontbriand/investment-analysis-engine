"""The ``instrument about`` command: the stored details, the lookup and the document, in process."""

import json
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings

runner = CliRunner()
_TICKER = "investment_analysis_engine.data.yfinance.client.yf.Ticker"
_INFO = {
    "longBusinessSummary": "Makes drinks.\nSells them.",
    "website": "https://www.coca-colacompany.com",
    "country": "United States",
    "fullTimeEmployees": 79100,
    "companyOfficers": [{"name": "J. Quincey", "title": "Chairman & CEO"}],
    "industry": "Beverages - Non-Alcoholic",
}


@pytest.fixture(autouse=True)
def _point_the_command_at_the_isolated_database(
    isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("investment_analysis_engine.cli_support.settings", isolated_cli_settings)


def test_about_without_stored_details_fails_in_text_and_in_json() -> None:
    text = runner.invoke(app, ["instrument", "about", "KO"])
    document = runner.invoke(app, ["instrument", "about", "KO", "--json"])

    assert text.exit_code == document.exit_code == 1
    assert "No company details are stored for KO." in text.output
    failure = json.loads(document.stdout)
    assert (failure["reason_code"], failure["reason"]) == (
        "company_about_not_found",
        "No company details are stored for KO.",
    )


def test_about_with_lookup_prints_the_text_and_the_stored_read_matches() -> None:
    with patch(_TICKER) as mock_ticker:
        mock_ticker.return_value.info = _INFO
        looked_up = runner.invoke(app, ["instrument", "about", "ko", "--lookup"])
    stored = runner.invoke(app, ["instrument", "about", "KO"])

    assert looked_up.exit_code == stored.exit_code == 0, looked_up.output
    assert looked_up.stdout == stored.stdout
    lines = looked_up.stdout.splitlines()
    assert lines[:7] == [
        "KO",
        "Makes drinks.",
        "Sells them.",
        "Website: https://www.coca-colacompany.com",
        "Country: United States",
        "Employees: 79,100",
        "Chief executive: J. Quincey, Chairman & CEO",
    ]
    assert lines[7] == "Industry: Beverages - Non-Alcoholic"
    assert lines[8].startswith("Checked 20")
    assert lines[8].endswith(" from Yahoo Finance.")
    assert lines[9] == "Current details, not part of any analysis."


def test_about_text_leaves_out_the_lines_of_details_the_source_did_not_give() -> None:
    with patch(_TICKER) as mock_ticker:
        mock_ticker.return_value.info = {"industry": "Banks"}
        result = runner.invoke(app, ["instrument", "about", "X", "--lookup"])

    labels = [line.split(":")[0] for line in result.stdout.splitlines()]
    assert labels[:2] == ["X", "Industry"]
    assert {"Website", "Employees", "Chief executive"}.isdisjoint(labels)


def test_about_json_prints_the_one_document_and_asks_no_data_source_without_lookup() -> None:
    with patch(_TICKER) as mock_ticker:
        mock_ticker.return_value.info = _INFO
        runner.invoke(app, ["instrument", "about", "KO", "--lookup"])
        calls = mock_ticker.call_count
        result = runner.invoke(app, ["instrument", "about", "KO", "--json"])

    assert result.exit_code == 0, result.output
    assert mock_ticker.call_count == calls
    document = json.loads(result.stdout)
    assert list(document)[:4] == ["schema_version", "ticker", "refreshed_at", "provider_id"]
    assert (document["ticker"], document["provider_id"], document["employees"]) == ("KO", "yfinance", 79100)
    assert document["refreshed_at"]
    assert result.stdout.count("\n") == 1


def test_a_lookup_with_no_data_exits_one_with_its_code() -> None:
    with patch(_TICKER) as mock_ticker:
        mock_ticker.return_value.info = {"quoteType": "ETF"}
        text = runner.invoke(app, ["instrument", "about", "SPY", "--lookup"])
        document = runner.invoke(app, ["instrument", "about", "SPY", "--lookup", "--json"])

    assert text.exit_code == document.exit_code == 1
    assert "Unable to look up company details for SPY: Yahoo Finance returned no data for it." in text.output
    assert json.loads(document.stdout)["reason_code"] == "provider_no_data"


def test_a_blank_ticker_is_an_invalid_parameter() -> None:
    result = runner.invoke(app, ["instrument", "about", "  ", "--json"])

    assert result.exit_code == 1
    assert json.loads(result.stdout)["reason_code"] == "invalid_parameter"
