"""The history read gives the prices ``yf.download`` gave and raises the errors it hid.

yfinance runs for real; only its HTTP layer is replaced, with a synthetic chart answer.
"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import curl_cffi.requests.exceptions as curl_exceptions
import pandas as pd
import pytest
import yfinance as yf
from yfinance.config import YfConfig

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind, ProviderFailureRecord
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.yfinance import client as client_module
from investment_analysis_engine.data.yfinance.client import YFinanceClient
from investment_analysis_engine.reporting.provider_messages import changed_answer_message

_DAYS = [int(datetime(2026, 8, day, 13, 30, tzinfo=UTC).timestamp()) for day in (19, 20, 21)]


def _chart(**quote_names: str) -> dict[str, Any]:
    """Return a synthetic daily chart answer; ``quote_names`` renames a price field."""
    quote = {
        "open": [10.0, 11.0, 12.0],
        "high": [10.5, 11.5, 12.5],
        "low": [9.5, 10.5, 11.5],
        "close": [10.25, 11.25, 12.25],
        "volume": [100, 200, 300],
    }
    return {
        "chart": {
            "error": None,
            "result": [
                {
                    "meta": {
                        "currency": "USD",
                        "symbol": "TEST",
                        "instrumentType": "EQUITY",
                        "exchangeTimezoneName": "America/New_York",
                        "priceHint": 2,
                        "validRanges": ["1d", "max"],
                    },
                    "timestamp": _DAYS,
                    "indicators": {
                        "quote": [{quote_names.get(name, name): values for name, values in quote.items()}],
                        "adjclose": [{"adjclose": [5.125, 5.625, 6.125]}],
                    },
                    "events": {"splits": {str(_DAYS[1]): {"date": _DAYS[1], "numerator": 2, "denominator": 1}}},
                }
            ],
        }
    }


def _text(answer: object) -> str:
    return json.dumps(answer, ensure_ascii=False)


class _Answer:
    status_code = 200

    def __init__(self, text: str) -> None:
        self.text = text

    def raise_for_status(self) -> None:
        return None

    def json(self) -> object:
        return json.loads(self.text)


@contextmanager
def _yahoo(answer: str | Exception) -> Iterator[None]:
    """Make every request of the real library give ``answer``."""

    def respond(*_args: object, **_kwargs: object) -> _Answer:
        if isinstance(answer, Exception):
            raise answer
        return _Answer(answer)

    class _NoCache:
        def lookup(self, _ticker: str) -> None:
            return None

        def store(self, _ticker: str, _value: object) -> None:
            return None

    with (
        patch.object(client_module, "yf", yf),
        patch("yfinance.data.YfData.get", respond),
        patch("yfinance.data.YfData.cache_get", respond),
        patch("yfinance.cache.get_tz_cache", return_value=_NoCache()),
    ):
        yield


@pytest.mark.parametrize(("auto_adjust", "actions"), [(True, False), (False, True)])
def test_the_history_read_gives_the_same_prices_as_download(auto_adjust: bool, actions: bool) -> None:
    with _yahoo(_text(_chart())):
        downloaded = yf.download(
            "TEST",
            start="2026-08-01",
            end="2026-08-31",
            ignore_tz=True,
            auto_adjust=auto_adjust,
            actions=actions,
            progress=False,
            threads=False,
        )
        read = client_module.read_history(
            "TEST", start="2026-08-01", end="2026-08-31", auto_adjust=auto_adjust, actions=actions
        )

    assert isinstance(downloaded, pd.DataFrame)
    assert isinstance(read, pd.DataFrame)
    downloaded.columns = downloaded.columns.get_level_values(0)
    pd.testing.assert_frame_equal(read, downloaded, check_like=True, check_names=False, check_freq=False)


@pytest.mark.parametrize(
    ("answer", "kind"),
    [
        (curl_exceptions.ConnectionError("refused"), ProviderFailureKind.UNREACHABLE),
        (yf.exceptions.YFRateLimitError(), ProviderFailureKind.RATE_LIMITED),
        ("<html>a web page</html>", ProviderFailureKind.UNEXPECTED_RESPONSE),
        (_text(_chart(close="shut")), ProviderFailureKind.UNEXPECTED_RESPONSE),
        (
            _text({"chart": {"result": None, "error": {"code": "Not Found", "description": "No data found"}}}),
            ProviderFailureKind.NO_DATA,
        ),
    ],
)
def test_a_fault_is_classified_by_its_cause(answer: str | Exception, kind: ProviderFailureKind) -> None:
    with _yahoo(answer), pytest.raises(DataFetchError) as failure:
        YFinanceClient().fetch_data("TEST", "2026-08-01")

    assert failure.value.kind is kind


def test_errors_stay_hidden_for_every_other_read() -> None:
    with _yahoo(_text(_chart())):
        client_module.read_history("TEST", start="2026-08-01")

    assert YfConfig.debug.hide_exceptions is True


def test_a_changed_answer_says_so_and_that_the_ticker_is_not_the_cause() -> None:
    record = ProviderFailureRecord(ProviderFailureKind.UNEXPECTED_RESPONSE, "yfinance")

    assert changed_answer_message(record) == (
        "Yahoo Finance has changed how it answers, so this version of the Engine cannot read its prices. "
        "Your ticker and settings are not the cause. Check for an Engine update."
    )
    assert changed_answer_message(ProviderFailureRecord(ProviderFailureKind.UNREACHABLE, "yfinance")) is None
    assert changed_answer_message(ProviderFailureRecord(ProviderFailureKind.UNEXPECTED_RESPONSE, "sec_edgar")) is None
