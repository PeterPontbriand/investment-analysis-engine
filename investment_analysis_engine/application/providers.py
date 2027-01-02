"""Production provider, cache and settings composition shared by every application operation.

These functions build the SEC EDGAR financial-fact provider and own the durable caches an analysis uses. Each takes the
:class:`ApplicationContext` and reads the declared application identity, the cache lifetimes and the settings folder
from the settings it holds; none reads a module-level settings object. A strategy's own providers, resolvers and
settings are built in that strategy's ``application`` module from the functions here.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.sec_identity import effective_sec_identity
from investment_analysis_engine.config.component_settings import load_component_settings
from investment_analysis_engine.core.operator_errors import AnalysisConfigurationError
from investment_analysis_engine.data.cached_client import CachedHistoricalDataClient
from investment_analysis_engine.data.financial.cache import ResolvedInputSeriesCacheProtocol
from investment_analysis_engine.data.financial.production import ProductionFinancialFactsProvider
from investment_analysis_engine.data.http_json import fetch_json, post_json
from investment_analysis_engine.data.instrument_profile_cache import CachedInstrumentProfileResolver
from investment_analysis_engine.data.market_data import SPLIT_ADJUSTED_PRICE
from investment_analysis_engine.data.openfigi.client import (
    OPENFIGI_PROVIDER_ID,
    OPENFIGI_REQUESTS_PER_SECOND,
    OpenFigiClient,
)
from investment_analysis_engine.data.provider_checks import (
    ConnectionStep,
    ProviderClients,
    SecTransport,
    SecUnavailable,
)
from investment_analysis_engine.data.provider_probe import ProviderProbe
from investment_analysis_engine.data.quality import HistoricalQualityPolicy
from investment_analysis_engine.data.repositories.instrument_profiles import SQLiteInstrumentProfileRepository
from investment_analysis_engine.data.repositories.market_data import SQLiteMarketDataRepository
from investment_analysis_engine.data.repositories.readiness import ensure_database_ready
from investment_analysis_engine.data.repositories.resolved_input_cache import SQLiteResolvedInputCache
from investment_analysis_engine.data.repositories.sqlite import SQLiteDatabase
from investment_analysis_engine.data.repositories.workspaces import workspace_settings
from investment_analysis_engine.data.request_limiter import RequestLimiter, limited, limiter_state_path
from investment_analysis_engine.data.sec_edgar.financial_facts import SecEdgarFinancialFactsAdapter
from investment_analysis_engine.data.sec_edgar.request_rate import SEC_EDGAR_REQUESTS_PER_SECOND
from investment_analysis_engine.data.sec_edgar.settings import (
    PROVIDER_SETTINGS_FOLDER,
    SEC_EDGAR_ALIAS,
    SecEdgarSettings,
)
from investment_analysis_engine.data.yfinance.client import (
    YFINANCE_CURRENCY_CASE,
    YFINANCE_HISTORICAL_INTERVAL,
    YFINANCE_PRICE_ADJUSTMENT,
    YFINANCE_PROVIDER_ID,
    YFinanceClient,
)
from investment_analysis_engine.data.yfinance.financial_facts import YFinanceFinancialFactsAdapter
from investment_analysis_engine.strategy_wiring import STRATEGIES


def sec_request_limiter(context: ApplicationContext) -> RequestLimiter:
    """Return the SEC request limiter that every engine process of this computer shares through the data folder."""
    return RequestLimiter(
        limiter_state_path(context.settings.data_dir, SEC_EDGAR_ALIAS),
        requests_per_second=SEC_EDGAR_REQUESTS_PER_SECOND,
    )


def yahoo_request_limiter(context: ApplicationContext) -> RequestLimiter:
    """Return the Yahoo Finance request limiter that every engine process of this computer shares.

    Its rate is ``yahoo_finance_requests_per_second``. Price lookups, analyses, refreshes and the provider check all
    send their Yahoo Finance requests through it.
    """
    return RequestLimiter(
        limiter_state_path(context.settings.data_dir, YFINANCE_PROVIDER_ID),
        requests_per_second=context.settings.yahoo_finance_requests_per_second,
    )


def openfigi_request_limiter(context: ApplicationContext) -> RequestLimiter:
    """Return the OpenFIGI request limiter that every engine process of this computer shares."""
    return RequestLimiter(
        limiter_state_path(context.settings.data_dir, OPENFIGI_PROVIDER_ID),
        requests_per_second=OPENFIGI_REQUESTS_PER_SECOND,
    )


def build_yfinance_client(
    context: ApplicationContext,
    *,
    clock: Callable[[], datetime] | None = None,
    on_request: Callable[[], None] | None = None,
) -> YFinanceClient:
    """Build a Yahoo Finance client whose every request waits for the shared Yahoo Finance request limiter.

    Args:
        context: What the client needs from its caller: the data folder and the request rate.
        clock: The client's aware clock; the current time when not given.
        on_request: Called once for each request the client sends, for a count of requests.
    """
    return YFinanceClient(
        clock=clock,
        request_limiter=yahoo_request_limiter(context),
        on_request=on_request,
        request_breaker=context.yahoo_breaker,
    )


def build_yfinance_quotes(context: ApplicationContext) -> YFinanceFinancialFactsAdapter:
    """Build the adapter that gives current quotes as financial facts, over a client that the shared limiter paces."""
    return YFinanceFinancialFactsAdapter(client=build_yfinance_client(context))


def build_sec_edgar_adapter(context: ApplicationContext) -> SecEdgarFinancialFactsAdapter:
    """Build the SEC EDGAR adapter from the declared application identity in the context's settings.

    Raises:
        AnalysisConfigurationError: If no SEC user agent is configured.
    """
    user_agent = effective_sec_identity(context)
    if user_agent is None:
        raise AnalysisConfigurationError(
            "SEC EDGAR access is not configured. "
            "Set your name and email in the application, or run `ian user set` with them, such as "
            '--name "Your Name" --email your-email@example.com (on the command line, the SEC_USER_AGENT environment '
            "variable also works), then retry."
        )
    overrides = {ticker: str(cik) for ticker, cik in sec_edgar_settings(context).ticker_overrides.items()}
    return SecEdgarFinancialFactsAdapter(
        request_limiter=sec_request_limiter(context),
        user_agent=user_agent,
        ticker_overrides=overrides,
        listing_source=OpenFigiClient(poster=limited(post_json, openfigi_request_limiter(context))),
        listing_links=context.listing_links,
        filing_facts=context.filing_facts,
    )


def build_sec_production_provider(context: ApplicationContext) -> ProductionFinancialFactsProvider:
    """Build the SEC-backed production provider from the declared application identity."""
    return ProductionFinancialFactsProvider(
        sec_edgar=build_sec_edgar_adapter(context), yfinance=build_yfinance_quotes(context)
    )


def sec_edgar_settings(context: ApplicationContext) -> SecEdgarSettings:
    """Return the SEC adapter's validated settings from the context's settings folder, loaded once per folder."""
    return load_component_settings(
        SEC_EDGAR_ALIAS, SecEdgarSettings, context.settings.config_dir, PROVIDER_SETTINGS_FOLDER
    )


def build_provider_clients(context: ApplicationContext) -> ProviderClients:
    """Compose the production adapters; a missing SEC identity becomes an unavailable SEC check, not a skipped one."""
    sec: SecTransport | SecUnavailable
    try:
        build_sec_production_provider(context)
    except AnalysisConfigurationError as exc:
        sec = SecUnavailable(str(exc))
    else:
        sec = SecTransport(limited(fetch_json, sec_request_limiter(context)), effective_sec_identity(context) or "")
    return ProviderClients(yahoo=build_yfinance_client(context), sec=sec, connection=ConnectionStep())


def build_provider_probe(context: ApplicationContext) -> ProviderProbe:
    """Build the automatic provider check of one operation from the context's settings.

    Each operation that reports a provider failure builds its own probe, which remembers its findings for that
    operation only, so a provider is tested at most once within it and no finding carries over to the next. The probe
    contacts no provider until a failure is reported.
    """
    return ProviderProbe(
        enabled=context.settings.provider_check,
        timeout_seconds=context.settings.provider_check_timeout_seconds,
        clients=lambda: build_provider_clients(context),
    )


def load_all_component_settings(context: ApplicationContext) -> None:
    """Load and validate the settings of every strategy that declares a settings model, and of the SEC adapter.

    Called once at startup, so an invalid file stops every command with one message.

    Raises:
        ComponentSettingsError: If a shipped file is missing, a file is not valid TOML or the values break a rule.
    """
    sec_edgar_settings(context)
    for descriptor in STRATEGIES:
        if descriptor.settings_type is not None:
            load_component_settings(descriptor.alias, descriptor.settings_type, context.settings.config_dir)


@contextmanager
def production_historical_client(
    context: ApplicationContext, provider: YFinanceClient, *, use_cache: bool, clock: Callable[[], datetime]
) -> Iterator[CachedHistoricalDataClient]:
    """Borrow the Yahoo client and own historical storage for one analysis.

    Daily adjusted request identity matches the provider's download configuration.
    Reuse age comes from settings. Readiness is checked and storage initialized before
    fetching only when ``use_cache`` is True; the per-call ``use_cache`` gate on the
    yielded client's own methods is what actually skips reads/writes.
    """
    database = SQLiteDatabase(workspace_settings(context.settings, context.sample_workspace))
    try:
        if use_cache:
            ensure_database_ready(database)
        seconds = context.settings.historical_cache_ttl_seconds
        yield CachedHistoricalDataClient(
            provider,
            SQLiteMarketDataRepository(database),
            request_variant=f"{YFINANCE_HISTORICAL_INTERVAL}:{YFINANCE_PRICE_ADJUSTMENT}:{YFINANCE_CURRENCY_CASE}",
            split_request_variant=f"{YFINANCE_HISTORICAL_INTERVAL}:{SPLIT_ADJUSTED_PRICE}:{YFINANCE_CURRENCY_CASE}",
            ttl=None if seconds is None else timedelta(seconds=seconds),
            clock=clock,
            quality_policy=HistoricalQualityPolicy(expected_adjustment=YFINANCE_PRICE_ADJUSTMENT),
        )
    finally:
        database.close()


@contextmanager
def production_financial_cache(
    context: ApplicationContext, *, use_cache: bool, clock: Callable[[], datetime]
) -> Iterator[ResolvedInputSeriesCacheProtocol]:
    """Own one invocation's durable cache; schema upgrades remain explicit unless caching is disabled.

    Financial facts use configured residence age (unlimited by default) and
    temporal quality checks. Readiness is checked only when ``use_cache`` is True; the
    resolver's own per-call ``use_cache`` gate is what actually skips reads/writes, so
    disabling caching still never touches storage.
    """
    database = SQLiteDatabase(workspace_settings(context.settings, context.sample_workspace))
    try:
        if use_cache:
            ensure_database_ready(database)
        seconds = context.settings.financial_cache_ttl_seconds
        yield SQLiteResolvedInputCache(
            database, ttl=None if seconds is None else timedelta(seconds=seconds), clock=clock
        )
    finally:
        database.close()


def production_instrument_profile_cache(
    context: ApplicationContext, database: SQLiteDatabase, *, clock: Callable[[], datetime]
) -> CachedInstrumentProfileResolver:
    """Build the durable instrument-profile cache over an already-open database.

    Unlike the historical and financial cache helpers above, this does not own or close ``database``: every caller
    already manages that lifecycle for its own reason (Analysis Run persistence, watchlist storage), and durable
    profiles are database-free lookups when the instrument-profile contract calls for staying live-only (no database is
    opened here or by any caller solely to obtain one of these).
    """
    seconds = context.settings.instrument_profile_ttl_seconds
    return CachedInstrumentProfileResolver(
        SQLiteInstrumentProfileRepository(database),
        ttl=None if seconds is None else timedelta(seconds=seconds),
        clock=clock,
    )


__all__ = [
    "build_provider_clients",
    "build_provider_probe",
    "build_sec_edgar_adapter",
    "build_sec_production_provider",
    "load_all_component_settings",
    "production_financial_cache",
    "production_historical_client",
    "production_instrument_profile_cache",
    "sec_edgar_settings",
]
