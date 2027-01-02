"""Verify a Canadian-dollar quote is converted through the real SEC, service, presentation and CLI composition."""

import json
from contextlib import nullcontext
from datetime import UTC, date, datetime
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from investment_analysis_engine.cli import app
from investment_analysis_engine.data.exchange_rate import USD_CAD_SERIES, ExchangeRate, ExchangeRates, InMemoryRateStore
from investment_analysis_engine.data.financial.cache import InMemoryResolvedInputCache
from investment_analysis_engine.data.financial.facts import FinancialFactRequest, FinancialUnit, ProviderFact
from investment_analysis_engine.data.financial.production import ProductionFinancialFactsProvider
from investment_analysis_engine.data.market_data import SplitEvent
from investment_analysis_engine.data.sec_edgar.financial_facts import SecEdgarFinancialFactsAdapter
from investment_analysis_engine.strategies.graham_growth.calculation import GrahamGrowthInputResolver
from investment_analysis_engine.strategies.graham_number.calculation import GrahamNumberInputResolver
from tests._us_gaap_instance import serve_us_gaap
from tests.analysis.shared.test_quote_split_adjustment import Splits
from tests.data.test_exchange_rate import Source
from tests.data.test_sec_security_unit import NOW, FilingFixture

# The synthetic filing is in US dollars. The quote is 71.00 Canadian dollars, observed at noon Eastern on
# 2026-09-08, so it uses the rate dated 2026-09-04 (2026-09-07 was a holiday): 1.42.
OBSERVED = datetime(2026, 9, 8, 16, 0, tzinfo=UTC)
RATES = {date(2026, 9, 3): 1.4, date(2026, 9, 4): 1.42}


class CanadianQuote:
    def __init__(self, currency: str = "CAD") -> None:
        """Quote 71.00 in ``currency``."""
        self.currency = currency

    def fetch_facts(
        self,
        request: FinancialFactRequest,
        *,
        effective_as_of: datetime,  # noqa: ARG002
    ) -> tuple[ProviderFact, ...]:
        return (
            ProviderFact(
                subject_kind=request.subject_kind,
                subject_id=request.subject_id,
                field_name=request.field_name,
                value=71.0,
                units=FinancialUnit.CURRENCY_PER_SHARE,
                currency=self.currency,
                provider_id="yfinance",
                provider_field="fast_info.last_price",
                retrieved_at=NOW,
                available_at=NOW,
                observed_at=OBSERVED,
            ),
        )


def _run(
    command: str,
    *flags: str,
    currency: str = "CAD",
    rates: Source | None = None,
    store: InMemoryRateStore | None = None,
    splits: Splits | None = None,
) -> dict[str, object]:
    fixture = FilingFixture()
    sec = SecEdgarFinancialFactsAdapter(
        json_fetcher=fixture.json,
        filing_fetcher=fixture.document,
        instance_fetcher=serve_us_gaap(),
        clock=lambda: NOW,
        user_agent="Synthetic test",
    )
    provider = ProductionFinancialFactsProvider(sec_edgar=sec, yfinance=CanadianQuote(currency))
    resolver_type = GrahamGrowthInputResolver if command == "graham-growth" else GrahamNumberInputResolver
    exchange_rates = ExchangeRates(rates or Source(RATES), store, clock=lambda: NOW)
    resolver = resolver_type(
        provider,
        cache=InMemoryResolvedInputCache(clock=lambda: NOW),
        clock=lambda: NOW,
        exchange_rates=exchange_rates,
        split_history=splits,
    )
    arguments = [command, "KO", "--no-cache", *flags]
    if command == "graham-growth":
        arguments.extend(["--expected-growth", "5", "--aaa-yield", "4.5"])
    resolver_target = (
        "investment_analysis_engine.strategies.graham_number.application.build_graham_resolver"
        if command == "graham-number"
        else "investment_analysis_engine.strategies.graham_growth.application.build_graham_resolver"
    )
    cache_target = (
        "investment_analysis_engine.strategies.graham_number.application.production_financial_cache"
        if command == "graham-number"
        else "investment_analysis_engine.strategies.graham_growth.application.production_financial_cache"
    )
    with (
        patch(resolver_target, return_value=resolver),
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.resolve_security_identity",
            return_value=None,
        ),
        patch(
            "investment_analysis_engine.data.yfinance.client.YFinanceClient.resolve_instrument_kind", return_value=None
        ),
        patch(
            cache_target,
            return_value=nullcontext(InMemoryResolvedInputCache(clock=lambda: NOW)),
        ),
        patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")),
    ):
        result = CliRunner().invoke(app, arguments)
    if result.exception is not None:
        raise result.exception
    assert result.exit_code == 0, result.output
    return {"stdout": result.stdout} if "--json" not in flags else json.loads(result.stdout)


@pytest.mark.parametrize("command", ["graham-number", "graham-growth"])
def test_a_canadian_quote_gives_the_comparison_of_its_us_dollar_value(command: str) -> None:
    payload = _run(command, "--json")
    comparison = payload["price_comparison"]
    assert isinstance(comparison, dict)
    assert comparison["status"] == "available", comparison
    result = payload["result"]
    assert isinstance(result, dict)
    reference = result["maximum_indicated_price" if command == "graham-number" else "growth_value"]
    assert comparison["percent"] == pytest.approx((reference - 71.0 / 1.42) / reference * 100)


@pytest.mark.parametrize("command", ["graham-number", "graham-growth"])
def test_the_rate_and_the_original_quote_are_in_the_quote_provenance(command: str) -> None:
    payload = _run(command, "--json")
    inputs = payload["inputs"]
    assert isinstance(inputs, dict)
    quote = inputs["current_price"]
    assert isinstance(quote, dict)
    assert quote["currency"] == "USD"
    assert quote["value"] == pytest.approx(71.0 / 1.42)
    assert "fx_original_quote=71.0" in quote["notes"]
    assert "fx_original_currency=CAD" in quote["notes"]
    assert "fx_rate_date=2026-09-04" in quote["notes"]
    assert "fx_rate=1.42" in quote["notes"]
    assert "fx_usable_from=2026-09-05" in quote["notes"]
    assert "fx_label=indicative daily average" in quote["notes"]


def test_the_text_says_what_was_converted_and_credits_the_bank() -> None:
    stdout = str(_run("graham-number")["stdout"])
    assert (
        "Quote converted from 71.00 CAD to 50.00 USD at the Bank of Canada's indicative daily average rate of 1.4200"
        in stdout
    )
    assert "dated 2026-09-04." in stdout
    assert (
        "Source: Bank of Canada. The rate is indicative and the converted quote is changed from the original." in stdout
    )
    assert "Price relationship:" in stdout


@pytest.mark.parametrize(
    ("rates", "reason", "words"),
    [
        (Source({}), "exchange_rate_unavailable", "no Bank of Canada exchange rate could be read"),
        (Source(fail=True), "exchange_rate_stale", "is more than 7 days old"),
    ],
)
def test_a_missing_rate_leaves_the_comparison_unavailable_with_its_reason(
    rates: Source, reason: str, words: str
) -> None:
    def store() -> InMemoryRateStore:
        held = InMemoryRateStore()
        if reason == "exchange_rate_stale":
            held.put_many([ExchangeRate(USD_CAD_SERIES, date(2026, 8, 20), 1.4, NOW)])
        return held

    payload = _run("graham-number", "--json", rates=rates, store=store())
    comparison = payload["price_comparison"]
    assert isinstance(comparison, dict)
    assert (comparison["status"], comparison["reason"]) == ("unavailable", reason)
    assert words in str(_run("graham-number", rates=rates, store=store())["stdout"])


def test_another_currency_stays_unavailable_as_before() -> None:
    payload = _run("graham-number", "--json", currency="EUR")
    comparison = payload["price_comparison"]
    assert isinstance(comparison, dict)
    assert (comparison["status"], comparison["reason"]) == ("unavailable", "currency_mismatch")
    assert "valuation and quote currencies differ" in str(_run("graham-number", currency="EUR")["stdout"])


@pytest.mark.parametrize("command", ["graham-number", "graham-growth"])
def test_a_split_after_the_report_puts_the_quote_on_the_basis_of_the_report(command: str) -> None:
    splits = Splits(SplitEvent(date(2026, 6, 1), 10.0), adjusted=NOW.date())
    payload = _run(command, "--json", splits=splits)
    comparison, result, inputs = payload["price_comparison"], payload["result"], payload["inputs"]
    assert isinstance(comparison, dict)
    assert isinstance(result, dict)
    assert isinstance(inputs, dict)
    reference = result["maximum_indicated_price" if command == "graham-number" else "growth_value"]
    assert comparison["status"] == "available"
    assert comparison["percent"] == pytest.approx((reference - 710.0 / 1.42) / reference * 100)
    notes = inputs["current_price"]["notes"]
    assert "split_original_quote=71.0" in notes
    assert "split_applied=2026-06-01 10.0" in notes
    assert "fx_original_quote=710.0" in notes


def test_the_text_says_that_the_quote_was_multiplied_for_a_split() -> None:
    splits = Splits(SplitEvent(date(2026, 6, 1), 10.0), adjusted=NOW.date())
    stdout = " ".join(str(_run("graham-number", currency="USD", splits=splits)["stdout"]).split())
    assert (
        "Quote multiplied by 10, from 71.00 to 710.00, because the stock split after the annual report was filed: "
        "2026-06-01 (10-for-1)." in stdout
    )


@pytest.mark.parametrize("command", ["graham-number", "graham-growth"])
def test_a_spin_off_after_the_report_leaves_the_value_without_a_comparison(command: str) -> None:
    splits = Splits(SplitEvent(date(2026, 6, 1), 6.665), adjusted=NOW.date())
    payload = _run(command, "--json", currency="USD", splits=splits)
    comparison, result = payload["price_comparison"], payload["result"]
    assert isinstance(comparison, dict)
    assert isinstance(result, dict)
    assert (comparison["status"], comparison["reason"], comparison["percent"]) == (
        "unavailable",
        "share_basis_changed",
        None,
    )
    assert result["maximum_indicated_price" if command == "graham-number" else "growth_value"] is not None
    stdout = " ".join(str(_run(command, currency="USD", splits=splits)["stdout"]).split())
    assert "it may be a spin-off" in stdout
