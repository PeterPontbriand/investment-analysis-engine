"""Verify the Altman and FCF Growth run functions give the market capitalization the Bank of Canada rates and store."""

from datetime import UTC, datetime
from typing import Any
from unittest.mock import patch

import pytest

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.data.bank_of_canada.client import BankOfCanadaClient
from investment_analysis_engine.data.exchange_rate import ExchangeRates, InMemoryRateStore
from investment_analysis_engine.strategies.altman import application as altman_application
from investment_analysis_engine.strategies.altman.selection import AltmanSelection
from investment_analysis_engine.strategies.fcf_growth import application as fcf_application
from investment_analysis_engine.strategies.fcf_growth.selection import FCFGrowthSelection

EXECUTED_AT = datetime(2026, 3, 5, 12, 0, tzinfo=UTC)


class _ComposedError(Exception):
    """Stops a run once its analyzer is composed, so nothing is requested."""


@pytest.fixture
def context(isolated_cli_settings: ProjectSettings) -> ApplicationContext:
    settings = isolated_cli_settings.model_copy(update={"sec_user_agent": "Synthetic Test synthetic@example.com"})
    return ApplicationContext(settings=settings, exchange_rates=InMemoryRateStore(), environment_sec_identity=True)


def _rates_of(market_data: Any, store: InMemoryRateStore) -> None:
    rates = market_data.resolver.exchange_rates
    assert isinstance(rates, ExchangeRates)
    assert isinstance(rates._source, BankOfCanadaClient)  # noqa: SLF001
    assert rates._store is store  # noqa: SLF001
    assert rates._clock() == EXECUTED_AT  # noqa: SLF001


def test_the_altman_market_capitalization_converts_with_the_bank_of_canada_and_the_runs_store(
    context: ApplicationContext,
) -> None:
    composed: list[Any] = []

    def analyzer(*arguments: Any) -> None:
        composed.append(arguments[2])
        raise _ComposedError

    with patch.object(altman_application, "AltmanAnalyzer", analyzer), pytest.raises(_ComposedError):
        altman_application.run(
            context, "XMPL.TO", AltmanSelection(use_cache=False), executed_at=EXECUTED_AT, profile_cache=None
        )
    assert isinstance(context.exchange_rates, InMemoryRateStore)
    _rates_of(composed[0], context.exchange_rates)


def test_the_fcf_growth_market_capitalization_converts_with_the_bank_of_canada_and_the_runs_store(
    context: ApplicationContext,
) -> None:
    composed: list[Any] = []

    def execute(*_arguments: Any, market_data: Any, **_keywords: Any) -> None:
        composed.append(market_data)
        raise _ComposedError

    with patch.object(fcf_application, "execute_fcf_growth", execute), pytest.raises(_ComposedError):
        fcf_application.run(
            context, "XMPL.TO", FCFGrowthSelection(use_cache=False), executed_at=EXECUTED_AT, profile_cache=None
        )
    assert isinstance(context.exchange_rates, InMemoryRateStore)
    _rates_of(composed[0], context.exchange_rates)
