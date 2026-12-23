"""The ``exchange-rates`` command: text, the document and rejected parameters, with a fake source of synthetic rates."""

import json
from datetime import UTC, datetime

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from tests.application.test_exchange_rates import Source

runner = CliRunner()


@pytest.fixture(autouse=True)
def source(isolated_cli_settings: ProjectSettings, monkeypatch: pytest.MonkeyPatch) -> Source:
    monkeypatch.setattr("investment_analysis_engine.cli_support.settings", isolated_cli_settings)
    fake = Source(last_published=datetime.now(UTC).date())
    monkeypatch.setattr("investment_analysis_engine.application.exchange_rates.BankOfCanadaClient", lambda: fake)
    return fake


def test_a_range_prints_one_line_for_each_published_day_and_the_rule() -> None:
    result = runner.invoke(app, ["exchange-rates", "--start", "2026-12-07", "--end", "2026-12-09"])

    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0].startswith("Published rates from 2026-12-07 to 2026-12-09 (FXUSDCAD, CAD for one USD")
    assert "Bank of Canada" in lines[0]
    assert lines[1:4] == ["2026-12-07: 1.3700", "2026-12-08: 1.3800", "2026-12-09: 1.3900"]
    assert lines[-1].startswith("The rate the engine uses for a value dated on a day")


def test_no_option_prints_the_newest_rate() -> None:
    result = runner.invoke(app, ["exchange-rates"])

    assert result.exit_code == 0, result.output
    assert result.output.startswith("Newest published rate (FXUSDCAD")


def test_json_writes_the_exchange_rate_document() -> None:
    result = runner.invoke(app, ["exchange-rates", "--start", "2026-12-07", "--end", "2026-12-07", "--json"])

    assert result.exit_code == 0, result.output
    document = json.loads(result.stdout)
    assert document["schema_version"] == 1
    assert document["items"][0]["rate_date"] == "2026-12-07"
    assert document["reason_code"] is None


@pytest.mark.parametrize(
    "arguments",
    [
        ["--start", "2026-12-07"],
        ["--start", "soon", "--end", "2026-12-08"],
        ["--start", "2026-12-09", "--end", "2026-12-08"],
    ],
)
def test_an_option_that_breaks_a_rule_exits_with_the_reason(arguments: list[str], source: Source) -> None:
    result = runner.invoke(app, ["exchange-rates", *arguments])

    assert result.exit_code != 0
    assert result.output.strip().startswith(("--start must", "start must", "Give both", "end must", "A range"))
    assert source.requests == []
