"""The price endpoint, in process, with the Yahoo client replaced by the fake of the operation's tests.

Every price here is synthetic: a made-up number, not a value any data source served.
"""

import pytest

from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.reporting.documents.prices import PricesDocument
from tests.api._support import AUTH, client_for
from tests.application.test_prices import SYNTHETIC_PRICE, Clock, FakeYahoo


@pytest.fixture
def yahoo(monkeypatch: pytest.MonkeyPatch) -> FakeYahoo:
    fake = FakeYahoo(Clock())
    monkeypatch.setattr(
        "investment_analysis_engine.application.prices.build_yfinance_client", lambda *_args, **_kwargs: fake
    )
    return fake


@pytest.mark.usefixtures("yahoo")
def test_the_current_prices_of_tickers_answer_the_price_document(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/prices", params={"tickers": "ko,MSFT"}, headers=AUTH)
        status = client.get("/v1/service", headers=AUTH)

    assert response.status_code == 200
    document = PricesDocument.model_validate(response.json())
    assert document.price_kind == "current"
    assert [item.ticker for item in document.items] == ["KO", "MSFT"]
    assert [item.price for item in document.items] == [SYNTHETIC_PRICE, SYNTHETIC_PRICE]
    assert all(item.source == "provider" for item in document.items)
    assert status.json()["price_lookups"]["provider_calls"] >= 2  # noqa: PLR2004 - the two tickers


@pytest.mark.usefixtures("yahoo")
def test_an_as_of_request_answers_closes_in_the_listing_currency(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/prices", params={"tickers": "NTR.TO", "as_of": "2026-12-11"}, headers=AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["price_kind"] == "as_of"
    assert body["as_of"] == "2026-12-11"
    assert body["items"][0]["quote_currency"] == "CAD"
    assert body["items"][0]["price_date"] == "2026-12-11"


@pytest.mark.parametrize(
    ("params", "parameter"),
    [
        ({"tickers": "KO", "as_of": "11/12/2026"}, "as_of"),
        ({"tickers": "KO,KO"}, "tickers"),
        ({"tickers": "KO", "max_age_seconds": "ten"}, "max_age_seconds"),
        ({"tickers": "KO", "as_of": "2026-12-01", "max_age_seconds": "10"}, "max_age_seconds"),
    ],
)
def test_a_parameter_that_breaks_a_rule_is_invalid_parameter(
    isolated_cli_settings: ProjectSettings, yahoo: FakeYahoo, params: dict[str, str], parameter: str
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/prices", params=params, headers=AUTH)

    assert response.status_code == 400
    body = response.json()
    assert body["reason_code"] == "invalid_parameter"
    assert yahoo.quote_calls == []
    assert parameter in str(body)


@pytest.mark.usefixtures("yahoo")
def test_tickers_are_required(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/prices", headers=AUTH)

    assert response.status_code == 400
    assert response.json()["reason_code"] == "invalid_parameter"
