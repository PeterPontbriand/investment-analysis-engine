"""Unit tests for the YFinanceClient market-data and quote boundaries.

All yfinance access is mocked so no network calls are ever made.
"""

import logging
from datetime import UTC, date, datetime
from typing import cast
from unittest.mock import PropertyMock, patch

import curl_cffi.requests.exceptions as curl_exceptions
import pandas as pd
import pytest
import requests.exceptions as requests_exceptions
from yfinance.exceptions import (
    YFDataException,
    YFException,
    YFInvalidPeriodError,
    YFNotImplementedError,
    YFPricesMissingError,
    YFRateLimitError,
    YFTickerMissingError,
    YFTzMissingError,
)

from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.request_limiter import RequestLimiter
from investment_analysis_engine.data.yfinance.client import YFINANCE_HISTORY_COLUMNS, YFinanceClient

_COLUMNS = list(YFINANCE_HISTORY_COLUMNS)


def _history(dates: list[str], close: list[float]) -> pd.DataFrame:
    """Return a daily frame carrying every column the adapter requires."""
    return pd.DataFrame(
        {column: close if column == "Close" else [1.0] * len(close) for column in _COLUMNS},
        index=pd.to_datetime(dates),
    )


class TestFetchData:
    """Historical market-data validation and error mapping."""

    def test_empty_result_raises_friendly_error_without_error_level_internal_log(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=pd.DataFrame()),
            caplog.at_level(logging.DEBUG, logger="investment_analysis_engine.data.yfinance.client"),
            pytest.raises(DataFetchError, match="No market data was returned for ticker 'BAD'"),
        ):
            YFinanceClient().fetch_data("BAD", "2026-01-01")

        assert not any(record.levelno >= logging.ERROR for record in caplog.records)

    def test_daily_download_passes_ignore_tz_explicitly(self) -> None:
        """ESC-26: daily frames must not depend on the library's default for dropping the timezone."""
        frame = _history(["2026-08-19"], [100.0])
        with patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame) as mock_download:
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        assert mock_download.call_args.kwargs["ignore_tz"] is True

    def test_context_retains_daily_interval_date_currency_and_observation_count(self) -> None:
        frame = _history(["2026-08-19", "2026-08-20", "2026-08-21"], [100.0, 101.0, 102.0])
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame) as mock_download,
            patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker,
        ):
            mock_ticker.return_value.fast_info = {"currency": " GBp "}
            result = YFinanceClient().fetch_data_with_context("TEST", "2026-01-01")

        assert result.frame is frame
        assert result.context.provider_id == "yfinance"
        assert result.context.observation_interval == "1d"
        assert result.context.data_as_of == date(2026, 8, 21)
        assert result.context.currency == "GBp"
        assert result.context.observation_count == 3
        assert result.context.price_adjustment == "adjusted"
        assert mock_download.call_args.kwargs["interval"] == "1d"
        assert mock_download.call_args.kwargs["auto_adjust"] is True

    def test_context_degrades_only_optional_currency_metadata(self) -> None:
        frame = _history(["2026-08-21"], [100.0])
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
            patch(
                "investment_analysis_engine.data.yfinance.client.yf.Ticker",
                side_effect=RuntimeError("metadata unavailable"),
            ),
        ):
            result = YFinanceClient().fetch_data_with_context("TEST", "2026-01-01")

        assert result.context.currency is None
        assert result.context.data_as_of == date(2026, 8, 21)
        assert result.context.observation_count == 1


class TestFetchCurrentPrice:
    """Quote boundary validation and error mapping."""

    def test_valid_quote_returned(self) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = {"last_price": 151.25}
            assert YFinanceClient().fetch_current_price("TEST") == pytest.approx(151.25)

    @pytest.mark.parametrize(
        "bad_price",
        [0.0, -1.0, float("nan"), float("inf"), float("-inf")],
        ids=["zero", "negative", "nan", "inf", "-inf"],
    )
    def test_non_finite_or_non_positive_quote_rejected(self, bad_price: float) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = {"last_price": bad_price}
            with pytest.raises(DataFetchError, match="finite and positive"):
                YFinanceClient().fetch_current_price("TEST")

    def test_missing_quote_field_wrapped_as_data_fetch_error(self) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = {}
            with pytest.raises(DataFetchError, match="Unable to resolve"):
                YFinanceClient().fetch_current_price("TEST")

    def test_provider_lookup_failure_wrapped_without_error_level_internal_log(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        with (
            patch(
                "investment_analysis_engine.data.yfinance.client.yf.Ticker",
                side_effect=ConnectionError("simulated network failure"),
            ),
            caplog.at_level(logging.DEBUG, logger="investment_analysis_engine.data.yfinance.client"),
            pytest.raises(DataFetchError, match="Unable to resolve"),
        ):
            YFinanceClient().fetch_current_price("TEST")

        assert not any(record.levelno >= logging.ERROR for record in caplog.records)


def test_current_quote_keeps_the_currency_as_yahoo_writes_it() -> None:
    """``GBp`` is pence: upper-casing it to ``GBP`` would make the price read 100 times too high."""
    with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
        mock_ticker.return_value.fast_info = {"last_price": 151.25, "currency": " GBp "}
        quote = YFinanceClient().fetch_current_quote("TEST")
    assert quote.price == pytest.approx(151.25)
    assert quote.currency == "GBp"


class _Slots:
    """A stand-in for the shared request limiter that records each wait."""

    def __init__(self, events: list[str]) -> None:
        self.events = events

    def wait_for_slot(self) -> None:
        self.events.append("slot")


def _counted_client(events: list[str]) -> YFinanceClient:
    return YFinanceClient(
        request_limiter=cast("RequestLimiter", _Slots(events)), on_request=lambda: events.append("request")
    )


def test_every_yahoo_request_is_counted_and_waits_for_the_limiter() -> None:
    events: list[str] = []
    client = _counted_client(events)
    frame = _history(["2026-08-21"], [100.0])
    with (
        patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
        patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker,
    ):
        mock_ticker.return_value.fast_info = {"last_price": 151.25, "currency": "USD"}
        mock_ticker.return_value.info = {"country": "Testland"}
        client.fetch_current_quote("TEST")
        client.fetch_data_with_context("TEST", "2026-01-01")
        client.read_company_about("TEST")
    # One quote, one history download with its currency request, and one metadata request.
    assert events == ["request", "slot"] * 4


def test_a_split_history_with_a_known_currency_sends_no_currency_request() -> None:
    events: list[str] = []
    client = _counted_client(events)
    frame = pd.DataFrame({"Close": [100.0], "Stock Splits": [0.0]}, index=pd.to_datetime(["2026-08-21"]))
    with (
        patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
        patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker,
    ):
        history = client.fetch_split_adjusted_history("VOD.L", "2026-08-01", quote_currency="GBp")
    assert history.context.currency == "GBp"
    assert events == ["request", "slot"]
    mock_ticker.assert_not_called()


def test_a_split_history_without_a_known_currency_asks_for_it_and_keeps_its_case() -> None:
    events: list[str] = []
    client = _counted_client(events)
    frame = pd.DataFrame({"Close": [100.0], "Stock Splits": [0.0]}, index=pd.to_datetime(["2026-08-21"]))
    with (
        patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
        patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker,
    ):
        mock_ticker.return_value.fast_info = {"currency": "GBp"}
        history = client.fetch_split_adjusted_history("VOD.L", "2026-08-01")
    assert history.context.currency == "GBp"
    assert events == ["request", "slot"] * 2


_UNREACHABLE_FAULTS = [
    ConnectionError("connection refused"),
    TimeoutError("timed out"),
    curl_exceptions.ConnectionError("curl connection failure"),
    requests_exceptions.SSLError("tls failure"),
]
_RATE_LIMITED_FAULTS = [YFRateLimitError()]
_UNEXPECTED_FAULTS = [
    YFDataException("unreadable payload"),
    curl_exceptions.JSONDecodeError("not json", 0, "{"),
    requests_exceptions.ContentDecodingError("bad encoding"),
    RuntimeError("an exception no rule names"),
]
_NO_DATA_FAULTS = [
    YFTickerMissingError("TEST", "unknown ticker"),
    YFPricesMissingError("TEST", "no prices"),
    YFTzMissingError("TEST"),
]
_DEFECTS = [
    YFInvalidPeriodError("TEST", "9y", "1d, 5d"),
    YFNotImplementedError("history"),
    YFException("a bare library exception"),
    requests_exceptions.InvalidURL("bad url"),
    curl_exceptions.InvalidURL("bad url"),
]
_KIND_FAULTS = [
    *[(fault, ProviderFailureKind.UNREACHABLE) for fault in _UNREACHABLE_FAULTS],
    *[(fault, ProviderFailureKind.RATE_LIMITED) for fault in _RATE_LIMITED_FAULTS],
    *[(fault, ProviderFailureKind.UNEXPECTED_RESPONSE) for fault in _UNEXPECTED_FAULTS],
    *[(fault, ProviderFailureKind.NO_DATA) for fault in _NO_DATA_FAULTS],
]
_FAULT_IDS = [f"{type(fault).__module__.split('.')[0]}.{type(fault).__name__}" for fault, _ in _KIND_FAULTS]
_DEFECT_IDS = [f"{type(defect).__module__.split('.')[0]}.{type(defect).__name__}" for defect in _DEFECTS]


def _assert_failure(failure: DataFetchError, kind: ProviderFailureKind) -> None:
    assert failure.kind is kind
    assert failure.provider_id == "yfinance"


class TestHistoryFailureKinds:
    """``fetch_data`` reports what it observed as one of the four kinds, with provider identity."""

    @pytest.mark.parametrize(("fault", "kind"), _KIND_FAULTS, ids=_FAULT_IDS)
    def test_exception_escaping_the_download_is_classified(self, fault: Exception, kind: ProviderFailureKind) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", side_effect=fault),
            pytest.raises(DataFetchError) as raised,
        ):
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        _assert_failure(raised.value, kind)
        assert raised.value.__cause__ is fault

    @pytest.mark.parametrize("empty", [pd.DataFrame(), None], ids=["empty frame", "none"])
    def test_empty_result_is_no_data(self, empty: pd.DataFrame | None) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=empty),
            pytest.raises(DataFetchError) as raised,
        ):
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        _assert_failure(raised.value, ProviderFailureKind.NO_DATA)

    def test_non_frame_result_is_an_unexpected_response(self) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value={"Close": [1.0]}),
            pytest.raises(DataFetchError, match="instead of a data frame") as raised,
        ):
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        _assert_failure(raised.value, ProviderFailureKind.UNEXPECTED_RESPONSE)

    @pytest.mark.parametrize("missing", _COLUMNS)
    def test_missing_ohlcv_column_is_an_unexpected_response_naming_it(self, missing: str) -> None:
        frame = _history(["2026-08-19"], [100.0]).drop(columns=[missing])
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
            pytest.raises(DataFetchError, match=f"missing columns: {missing}") as raised,
        ):
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        _assert_failure(raised.value, ProviderFailureKind.UNEXPECTED_RESPONSE)

    @pytest.mark.parametrize("defect", _DEFECTS, ids=_DEFECT_IDS)
    def test_a_non_provider_exception_propagates_unchanged(self, defect: Exception) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", side_effect=defect),
            pytest.raises(type(defect)) as raised,
        ):
            YFinanceClient().fetch_data("TEST", "2026-01-01")

        assert raised.value is defect


class TestQuoteFailureKinds:
    """``fetch_current_quote`` classifies a failed read and a received value that cannot be used."""

    @pytest.mark.parametrize(("fault", "kind"), _KIND_FAULTS, ids=_FAULT_IDS)
    def test_exception_from_the_quote_read_is_classified(self, fault: Exception, kind: ProviderFailureKind) -> None:
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.Ticker", side_effect=fault),
            pytest.raises(DataFetchError) as raised,
        ):
            YFinanceClient().fetch_current_quote("TEST")

        _assert_failure(raised.value, kind)

    @pytest.mark.parametrize(
        "fast_info",
        [{}, {"last_price": None}, {"last_price": "n/a"}, {"last_price": float("nan")}, {"last_price": -1.0}],
        ids=["absent field", "none", "non-numeric", "nan", "non-positive"],
    )
    def test_unusable_quote_value_is_an_unexpected_response(self, fast_info: dict[str, object]) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = fast_info
            with pytest.raises(DataFetchError) as raised:
                YFinanceClient().fetch_current_quote("TEST")

        _assert_failure(raised.value, ProviderFailureKind.UNEXPECTED_RESPONSE)

    def test_a_non_provider_exception_propagates_unchanged(self) -> None:
        defect = YFNotImplementedError("fast_info")
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.Ticker", side_effect=defect),
            pytest.raises(YFNotImplementedError) as raised,
        ):
            YFinanceClient().fetch_current_quote("TEST")

        assert raised.value is defect

    def test_a_missing_currency_stays_best_effort_when_the_read_raises_key_error(self) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = {"last_price": 10.0}
            quote = YFinanceClient().fetch_current_quote("TEST")

        assert quote.price == pytest.approx(10.0)
        assert quote.currency is None


class _FailingCurrencyInfo:
    """``fast_info`` whose price reads but whose currency read raises the given exception."""

    def __init__(self, failure: Exception) -> None:
        self.failure = failure

    def __getitem__(self, key: str) -> object:
        if key == "currency":
            raise self.failure
        return 10.0


class TestMetadataFailureKinds:
    """``_fetch_metadata_snapshot`` classifies the failure and remembers it, with its kind."""

    @pytest.mark.parametrize(("fault", "kind"), _KIND_FAULTS, ids=_FAULT_IDS)
    def test_exception_from_the_metadata_read_is_classified_and_memoized_with_its_kind(
        self, fault: Exception, kind: ProviderFailureKind
    ) -> None:
        client = YFinanceClient()
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            type(mock_ticker.return_value).info = PropertyMock(side_effect=fault)
            with pytest.raises(DataFetchError) as first:
                client._fetch_metadata_snapshot("TEST")
            with pytest.raises(DataFetchError) as second:
                client._fetch_metadata_snapshot("TEST")

        _assert_failure(first.value, kind)
        assert second.value is first.value
        assert mock_ticker.call_count == 1

    def test_a_non_provider_exception_propagates_and_is_not_memoized(self) -> None:
        defect = YFNotImplementedError("info")
        client = YFinanceClient()
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            type(mock_ticker.return_value).info = PropertyMock(side_effect=defect)
            with pytest.raises(YFNotImplementedError):
                client._fetch_metadata_snapshot("TEST")

        assert client._metadata_by_ticker == {}


class TestCurrencyStaysBestEffort:
    """The optional currency never invalidates price history, but a defect is not hidden."""

    @pytest.mark.parametrize("fault", [fault for fault, _ in _KIND_FAULTS], ids=_FAULT_IDS)
    def test_a_typed_provider_failure_returns_no_currency(self, fault: Exception) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = _FailingCurrencyInfo(fault)
            assert YFinanceClient()._fetch_currency("TEST") is None

    def test_key_error_from_a_connection_fault_returns_no_currency(self) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = _FailingCurrencyInfo(KeyError("currency"))
            assert YFinanceClient()._fetch_currency("TEST") is None

    @pytest.mark.parametrize("defect", _DEFECTS, ids=_DEFECT_IDS)
    def test_a_non_provider_exception_propagates(self, defect: Exception) -> None:
        with patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker:
            mock_ticker.return_value.fast_info = _FailingCurrencyInfo(defect)
            with pytest.raises(type(defect)):
                YFinanceClient()._fetch_currency("TEST")

    def test_price_history_stays_usable_when_the_currency_read_fails_with_a_typed_failure(self) -> None:
        frame = _history(["2026-08-21"], [100.0])
        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
            patch("investment_analysis_engine.data.yfinance.client.yf.Ticker", side_effect=ConnectionError("down")),
        ):
            result = YFinanceClient().fetch_data_with_context("TEST", "2026-01-01")

        assert result.context.currency is None
        assert result.frame is frame


def test_an_exception_escaping_the_download_is_logged_with_its_kind_and_cause(
    caplog: pytest.LogCaptureFixture,
) -> None:
    with (
        patch(
            "investment_analysis_engine.data.yfinance.client.yf.download",
            side_effect=ConnectionError("connection refused"),
        ),
        caplog.at_level(logging.ERROR, logger="investment_analysis_engine.data.yfinance.client"),
        pytest.raises(DataFetchError),
    ):
        YFinanceClient().fetch_data("TEST", "2026-01-01")

    assert [record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR] == [
        "yfinance download for 'TEST' failed (unreachable): "
        "yfinance history download failed for 'TEST': connection refused"
    ]


_NAN = float("nan")


def _priced(dates: list[str], blank: dict[str, tuple[str, ...]]) -> pd.DataFrame:
    """Return a synthetic daily frame in which the named columns of the named days are missing."""
    frame = _history(dates, [100.0 + index for index in range(len(dates))])
    for day, columns in blank.items():
        frame.loc[pd.Timestamp(day), list(columns)] = _NAN
    return frame


_PRICES = ("Open", "High", "Low", "Close")
_THREE_DAYS = ["2026-08-19", "2026-08-20", "2026-08-21"]


class TestBlankNewestDay:
    """A recent newest day without any price is left out; every other gap stays for the quality check."""

    @staticmethod
    def _fetch(frame: pd.DataFrame, today: date) -> pd.DataFrame:
        client = YFinanceClient(clock=lambda: datetime(today.year, today.month, today.day, 12, tzinfo=UTC))
        with patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame):
            return client.fetch_data("TEST", "2026-01-01")

    @pytest.mark.parametrize("today", [date(2026, 8, 21), date(2026, 8, 26)])
    def test_a_recent_blank_newest_day_is_left_out_with_one_warning(
        self, today: date, caplog: pytest.LogCaptureFixture
    ) -> None:
        frame = _priced(_THREE_DAYS, {"2026-08-21": (*_PRICES, "Volume")})

        with caplog.at_level(logging.WARNING, logger="investment_analysis_engine.data.yfinance.client"):
            result = self._fetch(frame, today)

        assert list(result.index) == list(pd.to_datetime(_THREE_DAYS[:-1]))
        (warning,) = [record.getMessage() for record in caplog.records]
        assert "TEST" in warning
        assert "2026-08-21" in warning

    def test_a_blank_day_older_than_five_days_is_kept(self) -> None:
        frame = _priced(_THREE_DAYS, {"2026-08-21": _PRICES})

        assert len(self._fetch(frame, date(2026, 8, 27))) == 3

    @pytest.mark.parametrize("column", _PRICES)
    def test_a_partly_blank_newest_day_is_kept(self, column: str) -> None:
        frame = _priced(_THREE_DAYS, {"2026-08-21": (column,)})

        assert len(self._fetch(frame, date(2026, 8, 21))) == 3

    def test_only_the_last_row_is_left_out(self) -> None:
        frame = _priced(_THREE_DAYS, {"2026-08-20": _PRICES, "2026-08-21": _PRICES})

        assert list(self._fetch(frame, date(2026, 8, 21)).index) == list(pd.to_datetime(_THREE_DAYS[:-1]))

    def test_a_history_of_one_blank_day_is_kept(self) -> None:
        frame = _priced(["2026-08-21"], {"2026-08-21": _PRICES})

        assert len(self._fetch(frame, date(2026, 8, 21))) == 1

    def test_the_context_names_the_last_day_that_has_prices(self) -> None:
        frame = _priced(_THREE_DAYS, {"2026-08-21": _PRICES})
        client = YFinanceClient(clock=lambda: datetime(2026, 8, 21, 22, tzinfo=UTC))

        with (
            patch("investment_analysis_engine.data.yfinance.client.yf.download", return_value=frame),
            patch("investment_analysis_engine.data.yfinance.client.yf.Ticker") as mock_ticker,
        ):
            mock_ticker.return_value.fast_info = {"currency": "USD"}
            result = client.fetch_data_with_context("TEST", "2026-01-01")

        assert result.context.data_as_of == date(2026, 8, 20)
        assert result.context.observation_count == 2
