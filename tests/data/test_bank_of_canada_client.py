"""Verify the Bank of Canada reader against the shape of its captured answers."""

from collections.abc import Mapping
from datetime import date

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.financial.facts import FinancialProviderError

# The answer for 2026-11-27 to 2026-12-07, as captured on 2026-12-06 (the weekend has no observation).
CAPTURED = {
    "terms": {"url": "https://www.bankofcanada.ca/terms/"},
    "observations": [
        {"d": "2026-11-27", "FXUSDCAD": {"v": "1.4247"}},
        {"d": "2026-11-30", "FXUSDCAD": {"v": "1.4275"}},
        {"d": "2026-12-04", "FXUSDCAD": {"v": "1.4213"}},
    ],
}


class Fetcher:
    def __init__(self, answer: object) -> None:
        """Answer every request with ``answer``."""
        self.answer = answer
        self.urls: list[str] = []
        self.headers: Mapping[str, str] = {}

    def __call__(
        self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str
    ) -> object:
        assert not_found is ProviderFailureKind.UNEXPECTED_RESPONSE
        assert provider_id == "bank_of_canada"
        self.urls.append(url)
        self.headers = headers
        return self.answer


def _fetch(answer: object) -> list[tuple[date, float]]:
    return list(BankOfCanadaClient(fetcher=Fetcher(answer)).fetch("FXUSDCAD", date(2026, 11, 27), date(2026, 12, 7)))


def test_the_captured_answer_is_read_oldest_first() -> None:
    assert _fetch(CAPTURED) == [(date(2026, 11, 27), 1.4247), (date(2026, 11, 30), 1.4275), (date(2026, 12, 4), 1.4213)]


def test_a_day_with_no_observation_is_an_empty_answer() -> None:
    assert _fetch({"terms": {}, "observations": []}) == []


def test_only_the_series_and_the_dates_are_sent() -> None:
    fetcher = Fetcher(CAPTURED)
    BankOfCanadaClient(fetcher=fetcher).fetch("FXUSDCAD", date(2026, 11, 27), date(2026, 12, 7))
    assert fetcher.urls == [
        "https://www.bankofcanada.ca/valet/observations/FXUSDCAD/json?start_date=2026-11-27&end_date=2026-12-07"
    ]
    assert fetcher.headers == {"User-Agent": "investment-analysis-engine", "Accept": "application/json"}


@pytest.mark.parametrize(
    "answer",
    [
        [],
        {"terms": {}},
        {"observations": "none"},
        {"observations": ["x"]},
        {"observations": [{"d": "2026-12-04"}]},
        {"observations": [{"d": "2026-12-04", "FXUSDCAD": {"v": 1.4}}]},
        {"observations": [{"d": "yesterday", "FXUSDCAD": {"v": "1.4"}}]},
        {"observations": [{"d": "2026-12-04", "FXUSDCAD": {"v": "abc"}}]},
        {"observations": [{"d": "2026-12-04", "FXUSDCAD": {"v": "0"}}]},
        {"observations": [{"d": "2026-12-04", "FXUSDCAD": {"v": "nan"}}]},
        {"observations": [{"d": "2027-01-04", "FXUSDCAD": {"v": "1.4"}}]},
    ],
)
def test_an_answer_in_another_shape_is_an_unexpected_response(answer: object) -> None:
    with pytest.raises(FinancialProviderError) as caught:
        _fetch(answer)
    assert caught.value.kind is ProviderFailureKind.UNEXPECTED_RESPONSE
    assert caught.value.provider_id == "bank_of_canada"
