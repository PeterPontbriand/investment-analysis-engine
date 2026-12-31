"""Decoupled financial market client implementing data-fetching via Yahoo Finance."""

import contextlib
import io
import logging
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import curl_cffi.requests.exceptions as curl_exceptions
import pandas as pd
import requests.exceptions as requests_exceptions
import yfinance as yf
from yfinance.exceptions import (
    YFDataException,
    YFException,
    YFInvalidPeriodError,
    YFNotImplementedError,
    YFRateLimitError,
    YFTickerMissingError,
)

from investment_analysis_engine.core.clock import utc_now
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import BaseDataClient, DataFetchError
from investment_analysis_engine.data.company_about import CompanyAboutReading, clean_company_about
from investment_analysis_engine.data.financial.provenance import SourceKind
from investment_analysis_engine.data.instrument_profile import (
    InstrumentKindEvidence,
    InstrumentKindRequest,
    QuoteCurrencyRequest,
    reviewed_instrument_kind,
)
from investment_analysis_engine.data.market_data import (
    SPLIT_ADJUSTED_PRICE,
    HistoricalDataResolution,
    HistoricalMarketData,
    MarketDataContext,
    SplitAdjustedHistory,
    SplitEvent,
    latest_observation_date,
)
from investment_analysis_engine.data.provider_failure import DEFECT, FailureRule, call_library
from investment_analysis_engine.data.provider_names import provider_display_name
from investment_analysis_engine.data.request_breaker import RequestBreaker
from investment_analysis_engine.data.request_limiter import RequestLimiter
from investment_analysis_engine.data.security_identity import SecurityIdentity, SecurityIdentityRequest
from investment_analysis_engine.data.yfinance.history import errors_raised

logger = logging.getLogger(__name__)

YFINANCE_PROVIDER_ID = "yfinance"
YFINANCE_DATA_HOST = "query2.finance.yahoo.com"
"""The host yfinance requests the quote and history data from (its ``_BASE_URL_``); a test pins the two together."""
YFINANCE_HISTORICAL_INTERVAL = "1d"
YFINANCE_PRICE_ADJUSTMENT = "adjusted"
YFINANCE_HISTORY_COLUMNS = ("Open", "High", "Low", "Close", "Volume")
"""The columns of a daily history frame that the adapter requires from a price history."""
YFINANCE_PRICE_COLUMNS = ("Open", "High", "Low", "Close")
"""The price columns that must all be missing for a newest day to count as blank."""
YFINANCE_BLANK_DAY_MAX_AGE_DAYS = 5
"""The most calendar days before the download that a blank newest day may be dated and still be left out.

Yahoo Finance can list the newest session before it has its prices. Such a day holds no information, so the history
ends at the day before. Five days cover a long weekend. An older blank day points to a real fault, and the data-quality
check rejects the history.
"""
YFINANCE_SPLIT_HISTORY_COLUMNS = ("Close", "Stock Splits")
"""The columns the split-adjusted history reads from an unadjusted price history; ``Adj Close`` is never read."""
YFINANCE_CURRENCY_CASE = "currency-as-written"
"""The part of a historical cache request variant that says the currency code was kept as Yahoo Finance writes it.

Yahoo Finance writes a currency quoted in a smaller unit with a lower-case last letter, such as ``GBp`` for pence. The
engine once upper-cased it, so a stored response from that time names the wrong unit; a request variant without this
part never matches such an entry, and the response is asked for again.
"""

# How an exception raised inside a yfinance call is classified, checked in this order. The more specific types
# come first because both HTTP backends derive their request errors from ``OSError`` (including the JSON-decoding,
# content-decoding and invalid-URL errors), and a bare ``YFException`` is a library defect, not a service fault.
_YFINANCE_FAILURE_RULES = (
    FailureRule(
        (
            curl_exceptions.JSONDecodeError,
            curl_exceptions.ContentDecodingError,
            requests_exceptions.JSONDecodeError,
            requests_exceptions.ContentDecodingError,
            YFDataException,
        ),
        ProviderFailureKind.UNEXPECTED_RESPONSE,
    ),
    FailureRule((YFTickerMissingError,), ProviderFailureKind.NO_DATA),
    FailureRule(
        (YFInvalidPeriodError, YFNotImplementedError, curl_exceptions.InvalidURL, requests_exceptions.InvalidURL),
        DEFECT,
    ),
    FailureRule((YFException,), DEFECT, when=lambda error: type(error) is YFException),
    FailureRule((YFRateLimitError,), ProviderFailureKind.RATE_LIMITED),
    FailureRule((OSError,), ProviderFailureKind.UNREACHABLE),
)


def read_history(ticker: str, **arguments: object) -> object:
    """Return ``Ticker(ticker).history(**arguments)`` with errors raised and dates without a timezone.

    ``yf.download`` is not used: it catches every error and returns an empty frame. The dates are the exchange's
    local trading dates, as ``yf.download(ignore_tz=True)`` gave them.
    """
    with errors_raised():
        result: object = yf.Ticker(ticker).history(**arguments)
    if isinstance(result, pd.DataFrame) and isinstance(result.index, pd.DatetimeIndex) and result.index.tz is not None:
        result.index = result.index.tz_localize(None)
    return result


@dataclass(frozen=True)
class YFinanceQuote:
    """Current Yahoo quote value plus the currency exposed by ``fast_info``, exactly as written, such as ``GBp``."""

    price: float
    currency: str | None


@dataclass(frozen=True)
class _YFinanceMetadataSnapshot:
    """One lazily retrieved Yahoo metadata mapping and its retrieval time."""

    metadata: Mapping[object, object] | None
    resolved_at: datetime


class YFinanceClient(BaseDataClient):
    """Concrete data client for acquiring market vectors from yfinance."""

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] | None = None,
        request_limiter: RequestLimiter | None = None,
        on_request: Callable[[], None] | None = None,
        request_breaker: RequestBreaker | None = None,
    ) -> None:
        """Initialize with an injectable clock, the shared request limiter and a counter of requests.

        Args:
            clock: The aware clock of metadata resolution and of the adjustment date of a split history.
            request_limiter: When given, each request to Yahoo Finance first waits for a slot of it. The composition
                root gives the limiter that every engine process of the computer shares.
            on_request: When given, it is called once for each request to Yahoo Finance, before the request is sent.
            request_breaker: When given, it refuses requests once Yahoo Finance has kept failing. A refresh gives
                every client of its jobs the same one.
        """
        self._clock = clock or utc_now
        self._limiter = request_limiter
        self._on_request = on_request
        self._breaker = request_breaker
        self._metadata_by_ticker: dict[str, _YFinanceMetadataSnapshot | DataFetchError] = {}

    def _before_request(self) -> None:
        """Count one request to Yahoo Finance and wait for the limiter's slot, when they are set."""
        if self._on_request is not None:
            self._on_request()
        if self._limiter is not None:
            self._limiter.wait_for_slot()

    def _request[ResultT](self, read: Callable[[], ResultT], *, message: str) -> ResultT:
        """Send one request to Yahoo Finance and classify its failure; the breaker learns how it ended."""
        if self._breaker is not None:
            self._breaker.admit()
        self._before_request()
        try:
            result = call_library(
                read,
                rules=_YFINANCE_FAILURE_RULES,
                provider_id=YFINANCE_PROVIDER_ID,
                message=message,
                error_type=DataFetchError,
            )
        except DataFetchError as failure:
            if self._breaker is not None:
                self._breaker.failed(failure.kind)
            raise
        if self._breaker is not None:
            self._breaker.succeeded()
        return result

    @property
    def provider_id(self) -> str:
        """Return the stable provider identity owned by this adapter."""
        return YFINANCE_PROVIDER_ID

    def fetch_data(self, ticker: str, start_date: str, end_date: str | None = None) -> pd.DataFrame:
        """Download and sanitize historical datasets from yfinance.

        A request limit, a lost connection and an answer the library cannot read are raised as their own failure
        kinds. Suppresses stderr console pollution during download execution, flattens
        multi-indexed frames, and enforces strict validation checks.
        """
        logger.info(f"Downloading market data for tool execution: {ticker} from {start_date}")

        stderr_buffer = io.StringIO()

        def download() -> object:
            with contextlib.redirect_stderr(stderr_buffer):
                return read_history(
                    ticker,
                    start=start_date,
                    end=end_date,
                    interval=YFINANCE_HISTORICAL_INTERVAL,
                    auto_adjust=True,
                    actions=False,
                )

        try:
            result = self._request(download, message=f"yfinance history download failed for '{ticker}'")
        except DataFetchError as failure:
            logger.error(f"yfinance download for '{ticker}' failed ({failure.kind}): {failure}")
            logger.debug(f"Stderr buffer contents: {stderr_buffer.getvalue()} - Ticker: {ticker}")
            raise

        if result is None or (isinstance(result, pd.DataFrame) and result.empty):
            logger.debug("No market data returned for ticker '%s'.", ticker)
            raise DataFetchError(
                f"No market data was returned for ticker '{ticker}'.",
                kind=ProviderFailureKind.NO_DATA,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        if not isinstance(result, pd.DataFrame):
            raise DataFetchError(
                f"yfinance returned {type(result).__name__} instead of a data frame for '{ticker}'.",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        df = result

        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        missing = [column for column in YFINANCE_HISTORY_COLUMNS if column not in df.columns]
        if missing:
            raise DataFetchError(
                f"yfinance history for '{ticker}' is missing columns: {', '.join(missing)}.",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )

        return self._without_blank_newest_day(ticker, df)

    def _without_blank_newest_day(self, ticker: str, frame: pd.DataFrame) -> pd.DataFrame:
        """Return ``frame`` without its last row when that is a recent day with no open, high, low or close.

        Only the last row can be left out, and only when a day remains before it. A partly blank day, a second blank
        day and an old blank day stay in the frame for the data-quality check to reject.
        """
        if len(frame) < 2 or not isinstance(frame.index, pd.DatetimeIndex):
            return frame
        if not frame[list(YFINANCE_PRICE_COLUMNS)].iloc[-1].isna().all():
            return frame
        day = frame.index[-1].date()
        if (self._clock().date() - day).days > YFINANCE_BLANK_DAY_MAX_AGE_DAYS:
            return frame
        logger.warning("Left out %s for '%s': Yahoo Finance gave no prices for that day yet.", day.isoformat(), ticker)
        return frame.iloc[:-1]

    def fetch_data_with_context(
        self,
        ticker: str,
        start_date: str,
        end_date: str | None = None,
        *,
        use_cache: bool = True,  # noqa: ARG002
    ) -> HistoricalMarketData:
        """Return explicitly adjusted daily historical prices with retained yfinance metadata.

        ``use_cache`` is accepted for interface uniformity and ignored: this raw provider has no
        cache of its own to skip.
        """
        frame = self.fetch_data(ticker, start_date, end_date)
        context = MarketDataContext(
            provider_id=self.provider_id,
            observation_interval=YFINANCE_HISTORICAL_INTERVAL,
            data_as_of=latest_observation_date(frame),
            currency=self._fetch_currency(ticker),
            observation_count=len(frame),
            price_adjustment=YFINANCE_PRICE_ADJUSTMENT,
        )
        retrieved = utc_now()
        return HistoricalMarketData(
            frame=frame,
            context=context,
            resolution=HistoricalDataResolution(SourceKind.PROVIDER, retrieved, None, retrieved),
        )

    def fetch_split_adjusted_history(
        self,
        ticker: str,
        start_date: str,
        *,
        use_cache: bool = True,  # noqa: ARG002
        quote_currency: str | None = None,
    ) -> SplitAdjustedHistory:
        """Return the split-adjusted close without dividend adjustment and the split history of one download.

        The download is unadjusted for dividends (``auto_adjust=False``) with the corporate actions kept, so ``Close``
        is adjusted for splits only and ``Stock Splits`` lists the events. ``Adj Close``, which is adjusted for
        dividends as well, is never read. A frame without ``Close`` or ``Stock Splits`` is an unexpected response,
        and a frame without a split has an empty list of events. ``use_cache`` is accepted for interface uniformity
        and ignored: this raw provider has no cache of its own. ``quote_currency``, when the caller already holds the
        listing's currency from Yahoo Finance, is used as the currency of the history, and no request is sent for it.
        """
        frame = self._download_unadjusted(ticker, start_date)
        missing = [column for column in YFINANCE_SPLIT_HISTORY_COLUMNS if column not in frame.columns]
        if missing:
            raise DataFetchError(
                f"yfinance split history for '{ticker}' is missing columns: {', '.join(missing)}.",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        close = frame[["Close"]].astype("float64").dropna()
        if close.empty:
            raise DataFetchError(
                f"No closing prices were returned for ticker '{ticker}'.",
                kind=ProviderFailureKind.NO_DATA,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        ratios = frame["Stock Splits"].astype("float64").fillna(0.0)
        try:
            splits = ratios[ratios != 0]
            events = tuple(
                SplitEvent(session.date(), float(ratio))
                for session, ratio in zip(pd.DatetimeIndex(splits.index), splits.to_numpy(), strict=True)
            )
            adjustment_date = self._clock().date()
            return SplitAdjustedHistory(
                close=close,
                events=events,
                context=MarketDataContext(
                    provider_id=self.provider_id,
                    observation_interval=YFINANCE_HISTORICAL_INTERVAL,
                    data_as_of=latest_observation_date(close),
                    currency=quote_currency if quote_currency is not None else self._fetch_currency(ticker),
                    observation_count=len(close),
                    price_adjustment=SPLIT_ADJUSTED_PRICE,
                ),
                adjustment_date=adjustment_date,
                resolution=HistoricalDataResolution(SourceKind.PROVIDER, utc_now(), None, utc_now()),
            )
        except ValueError as err:
            raise DataFetchError(
                f"yfinance split history for '{ticker}' is not usable: {err}",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            ) from err

    def _download_unadjusted(self, ticker: str, start_date: str) -> pd.DataFrame:
        """Download daily history with the corporate actions kept and no adjustment for dividends."""
        stderr_buffer = io.StringIO()

        def download() -> object:
            with contextlib.redirect_stderr(stderr_buffer):
                return read_history(
                    ticker,
                    start=start_date,
                    interval=YFINANCE_HISTORICAL_INTERVAL,
                    auto_adjust=False,
                    actions=True,
                )

        try:
            result = self._request(download, message=f"yfinance split history download failed for '{ticker}'")
        except DataFetchError as failure:
            logger.error(f"yfinance split history download for '{ticker}' failed ({failure.kind}): {failure}")
            logger.debug(f"Stderr buffer contents: {stderr_buffer.getvalue()} - Ticker: {ticker}")
            raise
        if result is None or (isinstance(result, pd.DataFrame) and result.empty):
            raise DataFetchError(
                f"No market data was returned for ticker '{ticker}'.",
                kind=ProviderFailureKind.NO_DATA,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        if not isinstance(result, pd.DataFrame):
            raise DataFetchError(
                f"yfinance returned {type(result).__name__} instead of a data frame for '{ticker}'.",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        if isinstance(result.columns, pd.MultiIndex):
            result.columns = result.columns.get_level_values(0)
        return result

    def fetch_current_quote(self, ticker: str) -> YFinanceQuote:
        """Resolve the latest tradable quote and best-effort currency via ``fast_info``."""
        logger.info(f"Resolving current quote for '{ticker}' via yfinance")

        stderr_buffer = io.StringIO()

        def read_quote() -> tuple[Any, object]:
            with contextlib.redirect_stderr(stderr_buffer):
                fast_info = yf.Ticker(ticker).fast_info
                raw_price = fast_info["last_price"]
                try:
                    return raw_price, fast_info["currency"]
                except (KeyError, TypeError):
                    return raw_price, None

        try:
            raw_price, raw_currency = self._request(
                read_quote, message=f"Unable to resolve a current quote for '{ticker}' via yfinance"
            )
        except DataFetchError as failure:
            logger.debug("Quote provider lookup failed for %r: %s", ticker, failure)
            logger.debug(f"Stderr buffer contents: {stderr_buffer.getvalue()} - Ticker: {ticker}")
            raise

        try:
            quote = float(raw_price)
        except (TypeError, ValueError) as err:
            raise DataFetchError(
                f"Current quote for '{ticker}' is not numeric (received {raw_price!r}).",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            ) from err

        if not math.isfinite(quote) or quote <= 0:
            logger.error(f"Resolved non-finite or non-positive quote {quote!r} for '{ticker}'")
            raise DataFetchError(
                f"Current quote for '{ticker}' must be finite and positive (received {quote!r}).",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )

        currency: str | None = None
        if isinstance(raw_currency, str):
            currency = raw_currency.strip() or None

        logger.info(f"Resolved a current quote for '{ticker}'.")
        return YFinanceQuote(price=quote, currency=currency)

    def fetch_current_price(self, ticker: str) -> float:
        """Resolve the latest tradable quote for a ticker via the yfinance quote interface.

        Uses the dedicated quote boundary (``Ticker.fast_info``) rather than a
        one-day historical download, per the project's historical/quote split.
        """
        return self.fetch_current_quote(ticker).price

    def resolve_security_identity(self, request: SecurityIdentityRequest) -> SecurityIdentity | None:
        """Return best-effort current Yahoo descriptive metadata for one instrument."""
        if request.provider_id != YFINANCE_PROVIDER_ID:
            return None

        snapshot = self._fetch_metadata_snapshot(request.ticker)
        if snapshot.metadata is None:
            return None
        instrument_name = _first_metadata_text(snapshot.metadata, "longName", "shortName", "displayName")
        listing_venue = _first_metadata_text(snapshot.metadata, "fullExchangeName", "exchange")
        instrument_identifier = _first_metadata_text(snapshot.metadata, "uuid")
        if instrument_name is None and listing_venue is None and instrument_identifier is None:
            return None
        return SecurityIdentity(
            ticker=request.ticker,
            instrument_name=instrument_name,
            listing_venue=listing_venue,
            instrument_identifier=instrument_identifier,
            provider_id=YFINANCE_PROVIDER_ID,
            resolved_at=snapshot.resolved_at,
        )

    def resolve_instrument_kind(self, request: InstrumentKindRequest) -> InstrumentKindEvidence | None:
        """Return reviewed Yahoo ``quoteType`` evidence without inferring kind."""
        if request.provider_id != YFINANCE_PROVIDER_ID:
            return None

        snapshot = self._fetch_metadata_snapshot(request.ticker)
        if snapshot.metadata is None:
            return None
        raw_provider_value = snapshot.metadata.get("quoteType")
        if not isinstance(raw_provider_value, str) or not raw_provider_value.strip():
            return None
        provider_value = " ".join(raw_provider_value.split())
        return InstrumentKindEvidence(
            ticker=request.ticker,
            kind=reviewed_instrument_kind(YFINANCE_PROVIDER_ID, provider_value),
            provider_value=provider_value,
            provider_id=YFINANCE_PROVIDER_ID,
            resolved_at=snapshot.resolved_at,
        )

    def resolve_quote_currency(self, request: QuoteCurrencyRequest) -> str | None:
        """Return the Yahoo ``currency`` of the listing exactly as reported, such as ``USD`` or ``GBp``.

        The currency is read only from the metadata this client has already fetched for the ticker, for its identity
        or its kind; it never makes a request of its own, and answers ``None`` when no metadata was fetched.
        """
        if request.provider_id != YFINANCE_PROVIDER_ID:
            return None
        snapshot = self._metadata_by_ticker.get(request.ticker)
        if not isinstance(snapshot, _YFinanceMetadataSnapshot) or snapshot.metadata is None:
            return None
        return _first_metadata_text(snapshot.metadata, "currency")

    def read_company_about(self, ticker: str) -> CompanyAboutReading:
        """Return the cleaned current company details Yahoo gives for ``ticker`` and when they were retrieved.

        Raises:
            DataFetchError: Of kind ``no_data`` when the metadata holds none of the six details, of kind
                ``unexpected_response`` when it is not a mapping, and as the client classifies any provider
                failure otherwise.
        """
        snapshot = self._fetch_metadata_snapshot(ticker)
        provider = provider_display_name(YFINANCE_PROVIDER_ID)
        if snapshot.metadata is None:
            raise DataFetchError(
                f"Unable to look up company details for {ticker}: {provider} answered in a form the application "
                "does not read.",
                kind=ProviderFailureKind.UNEXPECTED_RESPONSE,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        about = clean_company_about(snapshot.metadata)
        if about.is_empty:
            raise DataFetchError(
                f"Unable to look up company details for {ticker}: {provider} returned no data for it.",
                kind=ProviderFailureKind.NO_DATA,
                provider_id=YFINANCE_PROVIDER_ID,
            )
        return CompanyAboutReading(about=about, resolved_at=snapshot.resolved_at)

    def _fetch_metadata_snapshot(self, ticker: str) -> _YFinanceMetadataSnapshot:
        """Fetch and retain one metadata result per client/ticker, including failure."""
        cached = self._metadata_by_ticker.get(ticker)
        if isinstance(cached, DataFetchError):
            raise cached
        if cached is not None:
            return cached

        stderr_buffer = io.StringIO()

        def read_info() -> object:
            with contextlib.redirect_stderr(stderr_buffer):
                return yf.Ticker(ticker).info

        try:
            raw_metadata = self._request(
                read_info, message=f"Unable to resolve instrument metadata for '{ticker}' via yfinance"
            )
        except DataFetchError as failure:
            logger.debug("Optional instrument metadata unavailable for %r: %s", ticker, failure)
            logger.debug(f"Stderr buffer contents: {stderr_buffer.getvalue()} - Ticker: {ticker}")
            self._metadata_by_ticker[ticker] = failure
            raise

        metadata = dict(raw_metadata) if isinstance(raw_metadata, Mapping) else None
        snapshot = _YFinanceMetadataSnapshot(metadata=metadata, resolved_at=self._clock())
        self._metadata_by_ticker[ticker] = snapshot
        return snapshot

    def _fetch_currency(self, ticker: str) -> str | None:
        """Best-effort currency enrichment that never invalidates usable price history.

        The code is kept as Yahoo Finance writes it: ``GBp`` (pence) is not ``GBP`` (pounds).

        A typed provider failure, or the ``KeyError`` that a connection fault surfaces as here, returns no currency;
        any other exception is a defect and propagates.
        """
        stderr_buffer = io.StringIO()

        def read_currency() -> object:
            with contextlib.redirect_stderr(stderr_buffer):
                try:
                    return yf.Ticker(ticker).fast_info["currency"]
                except KeyError:
                    return None

        try:
            raw_currency = self._request(
                read_currency, message=f"Optional currency metadata unavailable for '{ticker}'"
            )
        except DataFetchError as failure:
            logger.debug("Optional currency metadata unavailable for %r (%s): %s", ticker, failure.kind, failure)
            logger.debug(f"Stderr buffer contents: {stderr_buffer.getvalue()} - Ticker: {ticker}")
            return None

        if not isinstance(raw_currency, str):
            return None
        return raw_currency.strip() or None


def _first_metadata_text(metadata: Mapping[object, object], *keys: str) -> str | None:
    """Return the first non-empty Yahoo metadata string without changing its case."""
    for key in keys:
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return None
