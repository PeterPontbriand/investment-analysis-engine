"""The company-details operations: the stored read and the lookup, with a fake Yahoo client and a fake clock."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from investment_analysis_engine.application.company_about import (
    CompanyAboutNotFoundError,
    get_company_about,
    lookup_company_about,
)
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.core.failure_codes import FailureReasonCode
from investment_analysis_engine.core.operator_errors import InvalidParameterError
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.base_client import DataFetchError
from investment_analysis_engine.data.company_about import ChiefExecutive, CompanyAbout, CompanyAboutReading
from investment_analysis_engine.data.repositories.company_about import CompanyAboutRecord

START = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)
FIRST = CompanyAbout("First text.", "https://a.example", "United States", 10, ChiefExecutive("A", "CEO"), "Banks")
SECOND = CompanyAbout("Second text.", None, "Canada", None, None, "Fertilizers")


class Clock:
    """A clock a test moves."""

    def __init__(self) -> None:
        """Start at the first moment."""
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class FakeYahoo:
    """Stands in for the Yahoo client: answers one details value, or raises one failure, and counts its reads."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        """Answer ``FIRST`` stamped by ``clock``."""
        self.clock = clock
        self.about: CompanyAbout | None = FIRST
        self.failure: DataFetchError | None = None
        self.tickers: list[str] = []

    def read_company_about(self, ticker: str) -> CompanyAboutReading:
        self.tickers.append(ticker)
        if self.failure is not None:
            raise self.failure
        assert self.about is not None
        return CompanyAboutReading(self.about, self.clock())


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def yahoo(clock: Clock, monkeypatch: pytest.MonkeyPatch) -> FakeYahoo:
    fake = FakeYahoo(clock)
    monkeypatch.setattr(
        "investment_analysis_engine.application.company_about.build_yfinance_client", lambda *_args, **_kwargs: fake
    )
    return fake


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    return ApplicationContext(settings=isolated_cli_settings)


def _with_ttl(context: ApplicationContext, seconds: float | None) -> ApplicationContext:
    settings = ProjectSettings(**(context.settings.model_dump() | {"instrument_profile_ttl_seconds": seconds}))
    return ApplicationContext(settings=settings)


def test_the_read_of_a_ticker_with_no_details_is_not_found(context: ApplicationContext, yahoo: FakeYahoo) -> None:
    with pytest.raises(CompanyAboutNotFoundError) as error:
        get_company_about(context, " ko ")

    assert error.value.reason_code is FailureReasonCode.COMPANY_ABOUT_NOT_FOUND
    assert str(error.value) == "No company details are stored for KO."
    assert yahoo.tickers == []


def test_a_blank_ticker_is_an_invalid_parameter(context: ApplicationContext, yahoo: FakeYahoo) -> None:
    for operation in (get_company_about, lookup_company_about):
        with pytest.raises(InvalidParameterError):
            operation(context, "  ")
    assert yahoo.tickers == []


def test_the_first_lookup_reads_yahoo_and_stores_the_details(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    looked_up = lookup_company_about(context, " ko ", clock=clock)

    assert looked_up == CompanyAboutRecord("KO", START, "yfinance", FIRST)
    assert yahoo.tickers == ["KO"]
    assert get_company_about(context, "KO") == looked_up


def test_a_lookup_returns_stored_details_younger_than_the_window_without_yahoo(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    window = context.settings.instrument_profile_ttl_seconds
    assert window is not None
    stored = lookup_company_about(context, "KO", clock=clock)
    clock.now = START + timedelta(seconds=window) - timedelta(seconds=1)
    yahoo.about = SECOND

    assert lookup_company_about(context, "KO", clock=clock) == stored
    assert yahoo.tickers == ["KO"]


def test_a_lookup_at_or_past_the_window_reads_yahoo_and_replaces_the_row(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    window = context.settings.instrument_profile_ttl_seconds
    assert window is not None
    lookup_company_about(context, "KO", clock=clock)
    clock.now = START + timedelta(seconds=window)
    yahoo.about = SECOND

    replaced = lookup_company_about(context, "KO", clock=clock)

    assert replaced == CompanyAboutRecord("KO", clock.now, "yfinance", SECOND)
    assert yahoo.tickers == ["KO", "KO"]
    assert get_company_about(context, "KO") == replaced


def test_with_no_window_the_stored_details_are_always_returned(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock
) -> None:
    unlimited = _with_ttl(context, None)
    stored = lookup_company_about(unlimited, "KO", clock=clock)
    clock.now = START + timedelta(days=10_000)
    yahoo.about = SECOND

    assert lookup_company_about(unlimited, "KO", clock=clock) == stored
    assert yahoo.tickers == ["KO"]


def test_the_read_serves_stale_details_however_old(context: ApplicationContext, yahoo: FakeYahoo, clock: Clock) -> None:
    stored = lookup_company_about(context, "KO", clock=clock)
    clock.now = START + timedelta(days=10_000)

    assert get_company_about(context, "KO") == stored
    assert yahoo.tickers == ["KO"]


def test_a_lookup_with_no_data_stores_nothing(context: ApplicationContext, yahoo: FakeYahoo, clock: Clock) -> None:
    yahoo.failure = DataFetchError("none", kind=ProviderFailureKind.NO_DATA, provider_id="yfinance")

    with pytest.raises(DataFetchError) as error:
        lookup_company_about(context, "SPY", clock=clock)

    assert error.value.kind is ProviderFailureKind.NO_DATA
    with pytest.raises(CompanyAboutNotFoundError):
        get_company_about(context, "SPY")


@pytest.mark.parametrize(
    "kind", [ProviderFailureKind.UNREACHABLE, ProviderFailureKind.RATE_LIMITED, ProviderFailureKind.UNEXPECTED_RESPONSE]
)
def test_a_provider_failure_is_raised_and_leaves_a_stale_record_untouched(
    context: ApplicationContext, yahoo: FakeYahoo, clock: Clock, kind: ProviderFailureKind
) -> None:
    stored = lookup_company_about(context, "KO", clock=clock)
    clock.now = START + timedelta(days=10_000)
    yahoo.failure = DataFetchError("down", kind=kind, provider_id="yfinance")

    with pytest.raises(DataFetchError) as error:
        lookup_company_about(context, "KO", clock=clock)

    assert error.value.kind is kind
    assert get_company_about(context, "KO") == stored


@pytest.mark.usefixtures("yahoo")
def test_the_lookup_needs_no_sec_identity(context: ApplicationContext, clock: Clock) -> None:
    no_identity = ApplicationContext(
        settings=ProjectSettings(**(context.settings.model_dump() | {"sec_user_agent": None}))
    )

    assert lookup_company_about(no_identity, "NTR.TO", clock=clock).about == FIRST
