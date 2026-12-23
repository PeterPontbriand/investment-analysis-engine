"""The Altman analyzer over the captured statements: the real SEC adapter, resolver and provider, no network.

Only the transports and the market data are fixtures. The market data is synthetic: the price is 100.0 and the share
count is a round number, so no real quote is committed.
"""

import copy
import re
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import pandas as pd

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.exchange_rate import ExchangeRates
from investment_analysis_engine.data.financial.facts import (
    FinancialFactRequest,
    FinancialField,
    FinancialUnit,
    ProviderFact,
)
from investment_analysis_engine.data.financial.production import ProductionFinancialFactsProvider
from investment_analysis_engine.data.financial.provenance import FinancialSubjectKind, SourceKind
from investment_analysis_engine.data.financial.resolver import InputResolver
from investment_analysis_engine.data.instrument_profile import InstrumentProfile
from investment_analysis_engine.data.market_data import (
    SPLIT_ADJUSTED_PRICE,
    HistoricalDataResolution,
    MarketDataContext,
    SplitAdjustedHistory,
)
from investment_analysis_engine.data.sec_edgar.cover_listing import (
    CoverListingRequest,
    CoverUnavailableReason,
    ListingEvidence,
    ListingResolution,
    SecurityKind,
)
from investment_analysis_engine.data.sec_edgar.financial_facts import SEC_PROVIDER_ID, SecEdgarFinancialFactsAdapter
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID
from investment_analysis_engine.evaluation.fixtures.sec_edgar_statements import (
    HeaderFetcher,
    StatementsFetcher,
    captured_header,
    statements_adapter,
)
from investment_analysis_engine.strategies.altman.analyzer import AltmanAnalyzer, AltmanResult, MarketCapDependencies

CLOCK = datetime(2026, 10, 25, 12, tzinfo=UTC)
HEADERS = {
    "de": "de_fy2025.hdr.sgml",
    "mnst": "mnst_fy2025.hdr.sgml",
    "duk": "duk_fy2025.hdr.sgml",
    "sap": "sap_fy2025.hdr.sgml",
    "pld": "pld_fy2025.hdr.sgml",
}
"""The captured filing header of each issuer's anchor filing."""

PRICE = 100.0
"""The synthetic split-adjusted close of every market-data stub."""

SHARES = 10_000_000_000.0
"""The synthetic common share count of the Duke market-data stub."""

DUKE_YEAR_END = date(2025, 12, 31)
DUKE_ACCESSION = "0001326160-26-000014"
DUKE_FILED = date(2026, 2, 26)


class NoMarketData:
    """A market-data source that has nothing: no split history and no cover."""

    def fetch_split_adjusted_history(
        self,
        ticker: str,  # noqa: ARG002
        start_date: str,  # noqa: ARG002
        *,
        use_cache: bool,  # noqa: ARG002
        adjusted_on: date | None = None,  # noqa: ARG002
        as_of: date | None = None,  # noqa: ARG002
    ) -> SplitAdjustedHistory:
        """Fail as a source without data does."""
        raise DataFetchError("no prices", kind=ProviderFailureKind.NO_DATA, provider_id="synthetic_market")

    def resolve_cover_listing(self, request: CoverListingRequest) -> ListingResolution:  # noqa: ARG002
        """Return the reason no cover was read."""
        return ListingResolution(reason=CoverUnavailableReason.COVER_MISSING)


class IssuerMarketData:
    """Synthetic market data for Duke: a share count, a quote, a close on the fiscal year-end and a share listing."""

    def __init__(self, currency: str = "USD") -> None:
        self.price_requests = 0
        self.currency = currency

    def fetch_facts(
        self,
        request: FinancialFactRequest,
        *,
        effective_as_of: datetime,  # noqa: ARG002
    ) -> tuple[ProviderFact, ...]:
        """Serve the year-end share count and the quote of Duke."""
        if request.subject_id != "DUK":
            return ()
        if request.field_name is FinancialField.COMMON_SHARES_OUTSTANDING and request.provider_id == SEC_PROVIDER_ID:
            return (
                ProviderFact(
                    subject_kind=FinancialSubjectKind.SECURITY,
                    subject_id="DUK",
                    field_name=FinancialField.COMMON_SHARES_OUTSTANDING,
                    value=SHARES,
                    units=FinancialUnit.SHARES,
                    provider_id=SEC_PROVIDER_ID,
                    provider_field="synthetic.common_shares_outstanding",
                    retrieved_at=CLOCK,
                    basis="fiscal_year_end",
                    observation_period_end=datetime.combine(DUKE_YEAR_END, time.min, tzinfo=UTC),
                    available_at=datetime.combine(DUKE_FILED, time.min, tzinfo=UTC),
                    notes=(f"accession={DUKE_ACCESSION}",),
                ),
            )
        if request.field_name is FinancialField.CURRENT_PRICE and request.provider_id == YFINANCE_PROVIDER_ID:
            return (
                ProviderFact(
                    subject_kind=FinancialSubjectKind.SECURITY,
                    subject_id="DUK",
                    field_name=FinancialField.CURRENT_PRICE,
                    value=PRICE,
                    units=FinancialUnit.CURRENCY_PER_SHARE,
                    provider_id=YFINANCE_PROVIDER_ID,
                    provider_field="synthetic.last_price",
                    retrieved_at=CLOCK,
                    basis="latest_provider_quote",
                    currency=self.currency,
                ),
            )
        return ()

    def fetch_split_adjusted_history(
        self,
        ticker: str,  # noqa: ARG002
        start_date: str,  # noqa: ARG002
        *,
        use_cache: bool,  # noqa: ARG002
        adjusted_on: date | None = None,
        as_of: date | None = None,
    ) -> SplitAdjustedHistory:
        """Return one synthetic close on the fiscal year-end and no split.

        For a requested day, the history stands for one read at the start of the next UTC day, after that day's
        session ended.
        """
        self.price_requests += 1
        day = as_of or adjusted_on or CLOCK.date()
        read_at = CLOCK if as_of is None else datetime.combine(day + timedelta(days=1), time.min, UTC)
        frame = pd.DataFrame({"Close": [PRICE, PRICE]}, index=pd.DatetimeIndex([DUKE_YEAR_END, day]))
        return SplitAdjustedHistory(
            close=frame,
            events=(),
            context=MarketDataContext(
                provider_id="synthetic_market",
                observation_interval="1d",
                data_as_of=day,
                currency=self.currency,
                observation_count=2,
                price_adjustment=SPLIT_ADJUSTED_PRICE,
            ),
            adjustment_date=adjusted_on or day,
            resolution=HistoricalDataResolution(SourceKind.PROVIDER, read_at, None, read_at),
        )

    def resolve_cover_listing(self, request: CoverListingRequest) -> ListingResolution:
        """Return a cover that registers the ticker as common stock."""
        return ListingResolution(
            evidence=ListingEvidence(
                ticker=request.ticker,
                kind=SecurityKind.SHARE,
                title="Common Stock, $0.001 par value",
                cik="0001326160",
                accession=DUKE_ACCESSION,
                form="10-K",
                accepted_at=datetime.combine(DUKE_FILED, time.min, tzinfo=UTC),
                source_url="https://www.sec.gov/Archives/edgar/data/1326160/000132616026000014/R1.htm",
                retrieved_at=CLOCK,
            )
        )


def header_with_sic(stem: str, sic: str) -> HeaderFetcher:
    """Return the issuer's captured header with every assigned SIC code replaced by ``sic``."""
    text = captured_header(HEADERS[stem]).read_text(encoding="utf-8")
    return HeaderFetcher(re.sub(r"<ASSIGNED-SIC>\d+", f"<ASSIGNED-SIC>{sic}", text))


def adapter_of(
    stem: str, *, fetcher: StatementsFetcher | None = None, header: HeaderFetcher | None = None
) -> SecEdgarFinancialFactsAdapter:
    """Return the real SEC adapter over the issuer's captured documents."""
    return statements_adapter(
        fetcher or StatementsFetcher(stem), header or HeaderFetcher(captured_header(HEADERS[stem])), clock_at=CLOCK
    )


def analyzer_of(
    adapter: SecEdgarFinancialFactsAdapter,
    market: IssuerMarketData | NoMarketData | None = None,
    rates: ExchangeRates | None = None,
) -> AltmanAnalyzer:
    """Return the analyzer composed as production composes it, with ``market`` for the classic Z's market data.

    ``rates`` is the source of exchange rates the market capitalization converts a price with.
    """
    source = market or NoMarketData()
    resolver = InputResolver(ProductionFinancialFactsProvider(sec_edgar=adapter), clock=lambda: CLOCK)
    market_resolver = (
        InputResolver(source, clock=lambda: CLOCK, exchange_rates=rates)
        if isinstance(source, IssuerMarketData)
        else resolver
    )
    return AltmanAnalyzer(resolver, adapter, MarketCapDependencies(market_resolver, source, source))


def run(  # noqa: PLR0913
    stem: str,
    *,
    as_of: datetime | None = None,
    profile: InstrumentProfile | None = None,
    adapter: SecEdgarFinancialFactsAdapter | None = None,
    market: IssuerMarketData | NoMarketData | None = None,
    rates: ExchangeRates | None = None,
) -> AltmanResult:
    """Run the analyzer for the issuer ``stem`` and return its result."""
    context = AnalysisContext(as_of=as_of, executed_at=CLOCK, use_cache=True, instrument_profile=profile)
    return analyzer_of(adapter or adapter_of(stem), market, rates).run_analysis(stem.upper(), context)


def without_facts(stem: str, *, concepts: set[str], taxonomy: str = "us-gaap") -> StatementsFetcher:
    """Return the issuer's fetcher with every fact of the named concepts removed from its Company Facts."""
    fetcher = StatementsFetcher(stem)
    document = fetcher.documents["/companyfacts/"]
    assert isinstance(document, dict)
    facts: dict[str, Any] = copy.deepcopy(document)
    for concept in concepts:
        facts["facts"][taxonomy].pop(concept, None)
    fetcher.documents["/companyfacts/"] = facts
    return fetcher
