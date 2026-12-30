"""The listing match endpoint and command, in process, with OpenFIGI replaced by a fake of made-up identifiers."""

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.openfigi.client import OpenFigiClient
from investment_analysis_engine.data.request_limiter import RequestLimiter
from investment_analysis_engine.reporting.documents.listing_match import ListingMatchDocument
from tests.api._support import AUTH, client_for
from tests.data.test_listing_match import FUND, Service


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> Service:
    fake = Service({"DLR": [("F1", FUND)], "DLR/U": [("F1", FUND)]})
    monkeypatch.setattr(
        "investment_analysis_engine.application.listing_match.OpenFigiClient", lambda: OpenFigiClient(poster=fake)
    )

    def free_slot(_limiter: RequestLimiter, _max_seconds: float) -> bool:
        return True

    monkeypatch.setattr(RequestLimiter, "try_wait_for_slot", free_slot)
    return fake


@pytest.mark.usefixtures("service")
def test_the_endpoint_answers_the_document(isolated_cli_settings: ProjectSettings) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/listing-match", params={"first": "dlr.to", "second": "DLR-U.TO"}, headers=AUTH)

    assert response.status_code == 200
    document = ListingMatchDocument.model_validate(response.json())
    assert (document.first, document.second, document.answer) == ("DLR.TO", "DLR-U.TO", "same")
    assert document.source == "openfigi"
    assert document.license_classes.document == ("open",)


@pytest.mark.parametrize("params", [{"first": "DLR.TO"}, {"first": "DLR.TO", "second": "dlr.to"}])
def test_a_missing_or_repeated_ticker_is_invalid_parameter(
    isolated_cli_settings: ProjectSettings, service: Service, params: dict[str, str]
) -> None:
    with client_for(isolated_cli_settings) as client:
        response = client.get("/v1/listing-match", params=params, headers=AUTH)

    assert response.status_code == 400
    assert response.json()["reason_code"] == "invalid_parameter"
    assert service.sent == []


@pytest.mark.usefixtures("service", "isolated_cli_settings")
def test_the_command_writes_text_and_the_document() -> None:
    runner = CliRunner()

    text = runner.invoke(app, ["listing-match", "DLR.TO", "DLR-U.TO"])
    json_result = runner.invoke(app, ["listing-match", "DLR.TO", "DLR-U.TO", "--json"])

    assert text.exit_code == 0, text.output
    assert "are listings of the same instrument (data source: OpenFIGI)." in text.output
    assert ListingMatchDocument.model_validate_json(json_result.stdout).answer == "same"
