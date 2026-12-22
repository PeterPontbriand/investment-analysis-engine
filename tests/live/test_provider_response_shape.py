"""Live checks that Yahoo and SEC EDGAR still answer in the shape the adapters read.

These tests call the real services, so they are marked ``live_network``: the default run and the managed quality
gate never collect them, and ``--live`` selects only them. Each calls the shared check body the ``health``
command uses, makes at most the request budget of that check, and asserts shape, never a value. A failure prints
the check's own detail as the assertion message.
"""

import math
import os
import re
from datetime import UTC, datetime, timedelta

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.providers import build_provider_clients
from investment_analysis_engine.config import settings
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.listing_venue import unmapped_ticker_file_message
from investment_analysis_engine.data.market_data import split_adjusted_close_on_or_before
from investment_analysis_engine.data.provider_checks import (
    PROVIDER_CHECKS,
    SEC_EDGAR_SPEC,
    YAHOO_SPEC,
    ProviderCheckEntry,
    SecTransport,
)
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CoverReaderPolicy,
    cover_url,
    fetch_cover,
    read_cover_listing,
)
from investment_analysis_engine.data.sec_edgar.filing_document import (
    FilingHeaderPolicy,
    fetch_filing_header,
    filing_header_url,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID, YFinanceClient

pytestmark = pytest.mark.live_network


def _entry(provider_id: str) -> ProviderCheckEntry:
    return next(entry for entry in PROVIDER_CHECKS if entry.provider_id == provider_id)


def _assert_passes(provider_id: str) -> None:
    result = _entry(provider_id).run(build_provider_clients(ApplicationContext(settings=settings)))
    assert result.passed, (
        f"{provider_id} check failed ({result.probe}, {result.elapsed_seconds:.2f} s): {result.detail}"
    )


def test_yahoo_response_shape() -> None:
    _assert_passes(YFINANCE_PROVIDER_ID)


def test_yahoo_price_lookup_shapes() -> None:
    """Make two requests, one current quote and one split history, and check the shape a price lookup reads.

    The history takes the quote's currency, so it sends no currency request of its own. Nothing asserts a value.
    """
    requests: list[str] = []
    client = YFinanceClient(on_request=lambda: requests.append("request"))
    ticker = YAHOO_SPEC.probe_ticker
    quote = client.fetch_current_quote(ticker)
    assert math.isfinite(quote.price)
    assert quote.price > 0
    assert isinstance(quote.currency, str)
    assert quote.currency == quote.currency.strip()
    assert quote.currency
    start = datetime.now(UTC).date() - timedelta(days=14)
    history = client.fetch_split_adjusted_history(ticker, start.isoformat(), quote_currency=quote.currency)
    assert history.context.currency == quote.currency
    session, close = split_adjusted_close_on_or_before(history, history.adjustment_date - timedelta(days=1))
    assert session < history.adjustment_date
    assert math.isfinite(close)
    assert close > 0
    assert len(requests) == 2  # noqa: PLR2004 - the request budget of this check


def test_sec_edgar_response_shape() -> None:
    _assert_passes(SEC_PROVIDER_ID)


def test_sec_ticker_file_lists_only_exchanges_the_venue_table_knows() -> None:
    """Request SEC's ticker file once and fail, naming each exchange, when one is missing from the SEC table."""
    clients = build_provider_clients(ApplicationContext(settings=settings))
    assert isinstance(clients.sec, SecTransport), "SEC access is not configured: set SEC_USER_AGENT."
    ticker_map = clients.sec.json_fetcher(
        SEC_EDGAR_SPEC.ticker_map_url,
        headers={"User-Agent": clients.sec.user_agent, "Accept": "application/json"},
        not_found=ProviderFailureKind.UNEXPECTED_RESPONSE,
        provider_id=SEC_PROVIDER_ID,
    )
    message = unmapped_ticker_file_message(ticker_map)
    assert message is None, message


def test_sec_edgar_filing_header_response_shape() -> None:
    """Request one filing header, the anchor-filing request of a run, and check its shape, never a value."""
    identity = (settings.sec_user_agent or "").strip()
    assert identity, "SEC access is not configured: set SEC_USER_AGENT."
    accession = "0001628280-26-008131"
    text = fetch_filing_header(
        filing_header_url("19617", accession),
        headers={"User-Agent": identity},
        policy=FilingHeaderPolicy(),
        not_found=ProviderFailureKind.NO_DATA,
        provider_id=SEC_PROVIDER_ID,
    )
    assert re.search(rf"^<ACCESSION-NUMBER>{accession}$", text, re.MULTILINE)
    assert re.search(r"^<ACCEPTANCE-DATETIME>[0-9]{14}$", text, re.MULTILINE)
    assert re.search(r"^<FILING-DATE>[0-9]{8}$", text, re.MULTILINE)
    filer = re.search(r"<FILER>(.*?)</FILER>", text, re.DOTALL)
    assert filer is not None, "the header has no <FILER> block"
    assert re.search(r"^<CIK>[0-9]{10}$", filer.group(1), re.MULTILINE)
    assert re.search(r"^<ASSIGNED-SIC>[0-9]{4}$", filer.group(1), re.MULTILINE)


def test_sec_edgar_cover_response_shape() -> None:
    """Request one rendered cover, the listing check's one request, and check its shape, never a value."""
    identity = (settings.sec_user_agent or "").strip()
    assert identity, "SEC access is not configured: set SEC_USER_AGENT."
    accession = "0001628280-26-008131"
    url = cover_url("19617", accession)
    text = fetch_cover(
        url,
        headers={"User-Agent": identity},
        policy=CoverReaderPolicy(),
        not_found=ProviderFailureKind.NO_DATA,
        provider_id=SEC_PROVIDER_ID,
    )
    for concept in (
        "DocumentType",
        "EntityCentralIndexKey",
        "Security12bTitle",
        "TradingSymbol",
        "SecurityExchangeName",
    ):
        assert f"defref_dei_{concept}'" in text, f"the cover has no {concept} row"
    resolution = read_cover_listing(
        text,
        ticker="JPM",
        cik="19617",
        accession=accession,
        form="10-K",
        accepted_at=datetime(2026, 2, 13, tzinfo=UTC),
        boundary=datetime.now(UTC),
        source_url=url,
        retrieved_at=datetime.now(UTC),
    )
    assert resolution.reason is None, f"the live cover could not be read: {resolution.reason}"
    assert resolution.evidence is not None
    assert resolution.evidence.title, "the requested ticker's row has no title"


def test_yahoo_split_adjusted_history_response_shape() -> None:
    """Request the split-adjusted history of an issuer that has split, and check its shape, never a value."""
    history = YFinanceClient().fetch_split_adjusted_history("AAPL", "2020-08-01")
    assert list(history.close.columns) == ["Close"]
    assert len(history.close) > 100
    assert (history.close["Close"] > 0).all()
    assert history.events, "an issuer that has split returned no split event"
    assert all(math.isfinite(event.ratio) and event.ratio > 0 for event in history.events)
    assert history.context.data_as_of is not None
    assert history.adjustment_date >= history.context.data_as_of
    assert history.context.price_adjustment == "split_adjusted"


def test_yahoo_company_about_response_shape() -> None:
    """Request one ticker's metadata for its company details and check the shape of each, never a value.

    The ticker is ``KO`` unless ``COMPANY_ABOUT_LIVE_TICKER`` names another. A ticker that is not a company may
    answer ``no_data``; any other failure, or a detail of the wrong type, fails.
    """
    ticker = os.environ.get("COMPANY_ABOUT_LIVE_TICKER", "KO")
    about = None
    failure_kind = None
    try:
        about = YFinanceClient().read_company_about(ticker).about
    except DataFetchError as failure:
        failure_kind = failure.kind
    if about is None:
        assert failure_kind is ProviderFailureKind.NO_DATA, f"{ticker} failed with {failure_kind}"
        return
    assert not about.is_empty
    for text in (about.description, about.website, about.country, about.industry):
        assert text is None or text.strip() == text and text
    assert about.website is None or about.website.startswith(("http://", "https://"))
    assert about.employees is None or about.employees > 0
    chief = about.chief_executive
    assert chief is None or (chief.name and (chief.title is None or chief.title))
