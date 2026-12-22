"""The ``prices`` command: text, the document and rejected parameters, in process, with a fake Yahoo client.

Every price here is synthetic: a made-up number, not a value any data source served.
"""

import json

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from tests.application.test_prices import Clock, FakeYahoo

runner = CliRunner()


@pytest.fixture(autouse=True)
def yahoo(isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch) -> FakeYahoo:
    monkeypatch.setattr("investment_analysis_engine.cli_support.settings", isolated_cli_settings)
    fake = FakeYahoo(Clock())
    fake.unknown.add("NOPE")
    monkeypatch.setattr(
        "investment_analysis_engine.application.prices.build_yfinance_client", lambda *_args, **_kwargs: fake
    )
    return fake


def test_prices_prints_one_line_for_each_ticker_with_the_reason_of_a_missing_one() -> None:
    result = runner.invoke(app, ["prices", "KO", "NOPE"])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("Current prices (the market time of each is not known) (data source: Yahoo Finance")
    assert lines[1].startswith("KO: 123.4500 USD, retrieved ")
    assert " on " not in lines[1]
    assert lines[2].startswith("NOPE: unavailable (provider_no_data).")


def test_prices_json_writes_the_price_document() -> None:
    result = runner.invoke(app, ["prices", "KO", "--json"])

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["schema_version"] == 2  # noqa: PLR2004 - the price document's version
    assert document["items"][0]["ticker"] == "KO"
    assert document["items"][0]["price_date"] is None


def test_prices_as_of_prints_the_close_of_that_session() -> None:
    result = runner.invoke(app, ["prices", "KO", "--as-of", "2026-12-11"])

    assert result.exit_code == 0, result.output
    assert "Prices as of 2026-12-11" in result.output
    assert "on 2026-12-11" in result.output


def test_a_malformed_date_is_an_invalid_parameter() -> None:
    result = runner.invoke(app, ["prices", "KO", "--as-of", "yesterday", "--json"])

    assert result.exit_code == 1
    failure = json.loads(result.stdout)
    assert failure["reason_code"] == "invalid_parameter"
