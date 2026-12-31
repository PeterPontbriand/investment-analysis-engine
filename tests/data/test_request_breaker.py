"""The breaker that stops a refresh from asking a data source that keeps failing."""

from unittest.mock import patch

import pytest

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.request_breaker import RequestBreaker
from investment_analysis_engine.data.yfinance.client import YFinanceClient


class _Test:
    def __init__(self, fails: bool) -> None:
        self.fails = fails
        self.calls = 0

    def __call__(self) -> bool:
        self.calls += 1
        return self.fails


def _fail(breaker: RequestBreaker, *kinds: ProviderFailureKind) -> None:
    for kind in kinds:
        breaker.failed(kind)


_DOWN = ProviderFailureKind.UNREACHABLE


def test_three_failures_and_a_failed_test_request_refuse_the_next_request_with_the_same_kind() -> None:
    test = _Test(fails=True)
    breaker = RequestBreaker("yfinance", test_fails=test)
    _fail(breaker, _DOWN, _DOWN)
    breaker.admit()
    assert test.calls == 0

    _fail(breaker, ProviderFailureKind.RATE_LIMITED)

    with pytest.raises(DataFetchError) as refused:
        breaker.admit()
    assert (refused.value.kind, refused.value.provider_id) == (ProviderFailureKind.RATE_LIMITED, "yfinance")


def test_a_test_request_that_passes_keeps_the_source_open() -> None:
    breaker = RequestBreaker("yfinance", test_fails=_Test(fails=False))
    _fail(breaker, _DOWN, _DOWN, _DOWN)

    breaker.admit()


@pytest.mark.parametrize("interruption", ["success", ProviderFailureKind.NO_DATA])
def test_an_answer_ends_a_row_of_failures(interruption: ProviderFailureKind | str) -> None:
    test = _Test(fails=True)
    breaker = RequestBreaker("yfinance", test_fails=test)
    _fail(breaker, _DOWN, _DOWN)
    if isinstance(interruption, ProviderFailureKind):
        breaker.failed(interruption)
    else:
        breaker.succeeded()
    _fail(breaker, _DOWN, _DOWN)

    breaker.admit()
    assert test.calls == 0


def test_a_client_sends_nothing_once_its_breaker_is_open() -> None:
    requests: list[str] = []
    breaker = RequestBreaker("yfinance", test_fails=lambda: True)
    _fail(breaker, _DOWN, _DOWN, _DOWN)
    client = YFinanceClient(request_breaker=breaker, on_request=lambda: requests.append("request"))

    with (
        patch("investment_analysis_engine.data.yfinance.client.read_history") as read,
        pytest.raises(DataFetchError),
    ):
        client.fetch_data("TEST", "2026-01-01")

    assert requests == []
    read.assert_not_called()
