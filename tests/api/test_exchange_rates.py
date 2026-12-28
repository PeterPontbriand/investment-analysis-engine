"""The exchange-rate endpoint, in process, with the Bank of Canada client replaced by a fake of synthetic rates."""

from datetime import UTC, date, datetime, timedelta

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.reporting.documents.exchange_rates import ExchangeRatesDocument
from tests.api._support import AUTH, client_for
from tests.application.test_exchange_rates import Source


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> Source:
    today = datetime.now(UTC).date()
    fake = Source(last_published=today)
    monkeypatch.setattr("investment_analysis_engine.application.exchange_rates.BankOfCanadaClient", lambda: fake)
    return fake


@pytest.mark.usefixtures("source")
def test_a_request_without_parameters_answers_the_newest_rate(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/exchange-rates", headers=AUTH)

    assert response.status_code == 200
    document = ExchangeRatesDocument.model_validate(response.json())
    assert (document.series, document.base_currency, document.quote_currency) == ("FXUSDCAD", "USD", "CAD")
    assert document.source == "bank_of_canada"
    assert document.range_start is None
    assert len(document.items) == 1
    assert document.items[0].usable_from == document.items[0].rate_date + timedelta(days=1)
    assert document.license_classes.document == ("attribution_required",)
    assert document.license_classes.parts == {"items": ("attribution_required",)}


@pytest.mark.usefixtures("source")
def test_a_range_answers_every_published_rate_oldest_first(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/exchange-rates", params={"start": "2026-12-07", "end": "2026-12-13"}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert [item["rate_date"] for item in body["items"]] == [
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
        "2026-12-10",
        "2026-12-11",
    ]
    assert (body["range_start"], body["range_end"], body["reason_code"]) == ("2026-12-07", "2026-12-13", None)


def test_an_unreadable_source_answers_the_stored_rates_with_a_reason_code(
    isolated_cli_settings: ProjectSettings, source: Source
) -> None:
    source.fail = True
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/exchange-rates", params={"start": "2026-12-07", "end": "2026-12-08"}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["items"] == []
    assert body["reason_code"] == "exchange_rate_unavailable"
    assert body["license_classes"]["parts"] == {}


@pytest.mark.parametrize(
    ("params", "parameter"),
    [
        ({"start": "07/12/2026", "end": "2026-12-08"}, "start"),
        ({"start": "2026-12-07", "end": "soon"}, "end"),
        ({"start": "2026-12-07"}, "start"),
        ({"start": "2026-12-09", "end": "2026-12-08"}, "start"),
        ({"start": "2016-01-01", "end": "2026-12-01"}, "start"),
        ({"start": "2026-12-07", "end": "2999-01-01"}, "end"),
    ],
)
def test_a_parameter_that_breaks_a_rule_is_invalid_parameter(
    isolated_cli_settings: ProjectSettings, source: Source, params: dict[str, str], parameter: str
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/exchange-rates", params=params, headers=AUTH)

    assert response.status_code == 400
    assert response.json()["reason_code"] == "invalid_parameter"
    assert parameter in str(response.json())
    assert source.requests == []


def test_the_feature_is_named_in_the_information_document(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        info = client.get("/v1/info", headers=AUTH).json()

    assert "exchange_rates" in info["features"]


@pytest.mark.usefixtures("source")
def test_an_end_of_today_is_allowed(isolated_cli_settings: ProjectSettings) -> None:
    today = datetime.now(UTC).date()
    with client_for(isolated_cli_settings) as client:
        response = client.get(
            "/v1/exchange-rates",
            params={"start": (today - timedelta(days=3)).isoformat(), "end": today.isoformat()},
            headers=AUTH,
        )

    assert response.status_code == 200
    assert isinstance(date.fromisoformat(response.json()["range_end"]), date)
