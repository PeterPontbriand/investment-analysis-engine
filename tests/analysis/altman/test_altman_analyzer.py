"""The Altman analyzer over captured statements: Duke's and SAP's Z'' checked independently, and every outcome.

Expected values are written here from the raw integers of the captured Company Facts, as exact fractions; the
calculation and the analyzer never produce them. Market data is synthetic.
"""

import json
from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, date, datetime, time
from fractions import Fraction

import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext, BaseAnalyzer
from investment_analysis_engine.analysis.shared.applicability import IndustryClass
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricResult, MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.exchange_rate import ExchangeRates, RateFailure
from investment_analysis_engine.data.financial.facts import FinancialField as F
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.data.sec_edgar.annual_series import US_GAAP_ANNUAL_CONCEPTS
from investment_analysis_engine.evaluation.fixtures.instrument_profiles import (
    GOLDEN_ETF_TICKER,
    fixture_known_etf_profile,
)
from investment_analysis_engine.evaluation.fixtures.sec_edgar_statements import HeaderFetcher, StatementsFetcher
from investment_analysis_engine.reporting.explanations import explain
from investment_analysis_engine.reporting.presentation import PresentationMode
from investment_analysis_engine.strategies.altman.analyzer import ALTMAN_SECTOR_GATE, AltmanAnalyzer, AltmanResult
from investment_analysis_engine.strategies.altman.codec import decode_altman, encode_altman
from investment_analysis_engine.strategies.altman.explanations import EXPLANATIONS, explanation_case
from investment_analysis_engine.strategies.altman.presenter import render_altman
from investment_analysis_engine.strategies.altman.vocabulary import AltmanModel, AltmanZone
from tests.analysis.altman._rig import (
    CLOCK,
    PRICE,
    SHARES,
    IssuerMarketData,
    adapter_of,
    analyzer_of,
    header_with_sic,
    run,
    without_facts,
)
from tests.data.test_exchange_rate import Source

AS_OF = datetime(2026, 4, 1, tzinfo=UTC)
MANUFACTURER_AS_OF = datetime.combine(date(2026, 3, 31), time.max, tzinfo=UTC)  # a date-only boundary

# The raw integers of Duke's captured Company Facts at 2025-12-31. Total liabilities are not tagged: they are total
# assets less total equity including the noncontrolling interest.
DUKE = {
    "assets": 195_736_000_000,
    "current_assets": 11_613_000_000,
    "current_liabilities": 21_047_000_000,
    "retained_earnings": 5_056_000_000,
    "equity": 53_019_000_000,
    "ebit": 8_626_000_000,
}
# The raw integers of SAP's captured Company Facts at 2025-12-31 (IFRS, euros).
SAP = {
    "assets": 70_362_000_000,
    "liabilities": 25_288_000_000,
    "current_assets": 20_256_000_000,
    "current_liabilities": 17_416_000_000,
    "retained_earnings": 47_345_000_000,
    "equity": 45_073_000_000,
    "ebit": 9_617_000_000,
}


def _double_prime(  # noqa: PLR0913, PLR0917
    assets: int, liabilities: int, current_assets: int, current_liabilities: int, retained: int, equity: int, ebit: int
) -> tuple[list[Fraction], Fraction]:
    x = [
        Fraction(current_assets - current_liabilities, assets),
        Fraction(retained, assets),
        Fraction(ebit, assets),
        Fraction(equity, liabilities),
    ]
    score = Fraction("6.56") * x[0] + Fraction("3.26") * x[1] + Fraction("6.72") * x[2] + Fraction("1.05") * x[3]
    return x, score


def _ratios(result: AltmanResult) -> list[float]:
    assert result.altman is not None
    return [item.ratio.value for item in result.altman.variables if item.ratio.value is not None]


def test_duke_a_utility_is_scored_by_double_prime_in_the_distress_zone() -> None:
    result = run("duk", as_of=AS_OF)
    liabilities = DUKE["assets"] - DUKE["equity"]
    x, score = _double_prime(
        DUKE["assets"],
        liabilities,
        DUKE["current_assets"],
        DUKE["current_liabilities"],
        DUKE["retained_earnings"],
        DUKE["equity"],
        DUKE["ebit"],
    )
    assert result.execution_status is CalculationStatus.OK
    assert result.industry_class is IndustryClass.UTILITY
    assert result.model is AltmanModel.Z_DOUBLE_PRIME
    assert result.anchor is not None
    assert result.anchor.accession == "0001326160-26-000014"
    assert result.altman is not None
    assert result.altman.zone is AltmanZone.DISTRESS
    assert result.altman.score.value == pytest.approx(float(score))
    assert _ratios(result) == pytest.approx([float(item) for item in x])
    assert result.market_capitalization is None


def test_sap_an_ifrs_filer_is_scored_in_euros_in_the_safe_zone() -> None:
    result = run("sap", as_of=AS_OF)
    _x, score = _double_prime(
        SAP["assets"],
        SAP["liabilities"],
        SAP["current_assets"],
        SAP["current_liabilities"],
        SAP["retained_earnings"],
        SAP["equity"],
        SAP["ebit"],
    )
    assert result.execution_status is CalculationStatus.OK
    assert result.model is AltmanModel.Z_DOUBLE_PRIME
    assert result.altman is not None
    assert result.altman.zone is AltmanZone.SAFE
    assert result.altman.score.value == pytest.approx(float(score))
    currencies = {operand.input.currency for item in result.altman.variables for operand in item.operands}
    assert currencies == {"EUR"}


def test_a_financial_issuer_is_not_applicable() -> None:
    result = run("pld", as_of=AS_OF)
    assert result.execution_status is CalculationStatus.NOT_APPLICABLE
    assert result.industry_class is IndustryClass.FINANCIAL
    assert result.altman is None
    assert result.model is None
    assert result.reason is not None


def _manufacturer_duke(market: IssuerMarketData | None = None) -> AltmanResult:
    """Run Duke's captured statements with the SIC code of a manufacturer, so the classic Z is selected."""
    adapter = adapter_of("duk", header=header_with_sic("duk", "2000"))
    return run("duk", as_of=MANUFACTURER_AS_OF, adapter=adapter, market=market)


def test_a_manufacturer_is_scored_by_the_classic_z_from_a_synthetic_market_capitalization() -> None:
    result = _manufacturer_duke(IssuerMarketData())
    liabilities = DUKE["assets"] - DUKE["equity"]
    capitalization = SHARES * PRICE
    x = [
        Fraction(DUKE["current_assets"] - DUKE["current_liabilities"], DUKE["assets"]),
        Fraction(DUKE["retained_earnings"], DUKE["assets"]),
        Fraction(DUKE["ebit"], DUKE["assets"]),
        Fraction(int(capitalization), liabilities),
    ]
    assert result.execution_status is CalculationStatus.OK
    assert result.industry_class is IndustryClass.MANUFACTURER
    assert result.model is AltmanModel.Z
    assert result.altman is not None
    assert [item.name for item in result.altman.variables] == ["x1", "x2", "x3", "x4", "x5"]
    assert [item.ratio.value for item in result.altman.variables[:4]] == pytest.approx([float(i) for i in x])
    assert result.market_capitalization is not None
    assert result.market_capitalization.result.value == pytest.approx(capitalization)
    sales = result.altman.variables[4].ratio.value
    assert sales is not None
    score = (
        Fraction("1.2") * x[0]
        + Fraction("1.4") * x[1]
        + Fraction("3.3") * x[2]
        + Fraction("0.6") * x[3]
        + Fraction("0.999") * Fraction(sales).limit_denominator(10**12)
    )
    assert result.altman.score.value == pytest.approx(float(score))
    assert result.altman.zone is not None


def test_a_manufacturer_quoted_in_canadian_dollars_is_scored_with_the_converted_market_capitalization() -> None:
    # A synthetic rate of 1.25 Canadian dollars per US dollar, dated the business day before the price date.
    rates = ExchangeRates(Source({date(2026, 3, 27): 1.20, date(2026, 3, 30): 1.25}), clock=lambda: CLOCK)
    adapter = adapter_of("duk", header=header_with_sic("duk", "2000"))
    result = run("duk", as_of=MANUFACTURER_AS_OF, adapter=adapter, market=IssuerMarketData("CAD"), rates=rates)

    market = result.market_capitalization
    assert market is not None
    assert (market.price, market.quote_currency, market.filing_currency) == (PRICE, "CAD", "USD")
    assert market.conversion is not None
    assert (market.conversion.rate, market.conversion.rate_date) == (1.25, date(2026, 3, 30))
    assert market.result.value == pytest.approx(SHARES * PRICE / 1.25)
    assert result.model is AltmanModel.Z
    assert result.altman is not None
    x4 = result.altman.variables[3].ratio.value
    assert x4 == pytest.approx(SHARES * PRICE / 1.25 / (DUKE["assets"] - DUKE["equity"]))
    assert result.altman.score.status is MetricStatus.OK

    document = json.loads(render_altman(result, PresentationMode.JSON))
    assert document["schema_version"] == 3
    assert document["result_schema_version"] == 2
    part = document["market_capitalization"]["conversion"]
    assert (part["rate"], part["rate_date"], part["target_currency"]) == (1.25, "2026-03-30", "USD")
    assert part["converted_price"] == pytest.approx(PRICE / 1.25)
    assert part["failure"] is None
    details = render_altman(result, PresentationMode.DETAILS)
    assert "Price converted from 100.00 CAD to 80.00 USD at the Bank of Canada's indicative daily average" in details
    assert "Source: Bank of Canada." in details
    assert decode_altman(encode_altman(result)) == result


def test_a_manufacturer_quoted_in_canadian_dollars_without_a_usable_rate_has_no_classic_z() -> None:
    rates = ExchangeRates(Source({}), clock=lambda: CLOCK)
    adapter = adapter_of("duk", header=header_with_sic("duk", "2000"))
    result = run("duk", as_of=MANUFACTURER_AS_OF, adapter=adapter, market=IssuerMarketData("CAD"), rates=rates)

    market = result.market_capitalization
    assert market is not None
    assert market.result.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert market.conversion is not None
    assert market.conversion.failure is RateFailure.UNAVAILABLE
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.altman is not None
    assert result.altman.score.reason_code is ReasonCode.INCOMPATIBLE_CURRENCY
    assert decode_altman(encode_altman(result)) == result


def test_a_manufacturer_without_market_data_has_no_score_and_no_fallback_model() -> None:
    result = _manufacturer_duke()
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.altman is None
    assert result.input_failure is not None
    assert result.reason_code is ReasonCode.PROVIDER_NO_DATA


def test_an_issuer_that_is_neither_financial_nor_a_manufacturer_is_scored_by_double_prime() -> None:
    adapter = adapter_of("duk", header=header_with_sic("duk", "7372"))
    result = run("duk", as_of=AS_OF, adapter=adapter)
    assert result.industry_class is IndustryClass.OTHER
    assert result.model is AltmanModel.Z_DOUBLE_PRIME


def test_a_missing_current_asset_value_is_an_unavailable_ratio_never_a_zero() -> None:
    """A balance sheet with no current assets (an unclassified one) gives no working capital and no score."""
    fetcher = without_facts("duk", concepts={"AssetsCurrent"})
    result = run("duk", as_of=AS_OF, adapter=adapter_of("duk", fetcher=fetcher))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.model is AltmanModel.Z_DOUBLE_PRIME
    assert result.altman is not None
    assert result.altman.zone is None
    assert result.altman.variables[0].ratio.status is MetricStatus.UNAVAILABLE
    assert result.altman.variables[0].ratio.reason_code is ReasonCode.MISSING_FACT
    assert [item.ratio.status for item in result.altman.variables[1:]] == [MetricStatus.OK] * 3


def _without_operating_income(**parts: int) -> AltmanResult:
    """Run Duke with no operating income tagged, and with the made-up concepts ``parts`` for the year instead."""
    removed = {*US_GAAP_ANNUAL_CONCEPTS[F.PRETAX_INCOME], *US_GAAP_ANNUAL_CONCEPTS[F.INTEREST_EXPENSE]}
    fetcher = without_facts("duk", concepts={"OperatingIncomeLoss"} | removed)
    document = fetcher.documents["/companyfacts/"]
    assert isinstance(document, dict)
    row = {"start": "2025-01-01", "end": "2025-12-31", "accn": "0001326160-26-000014", "filed": "2026-02-26"}
    for concept, value in parts.items():
        document["facts"]["us-gaap"][concept] = {
            "units": {"USD": [{**row, "val": value, "fy": 2025, "fp": "FY", "form": "10-K"}]}
        }
    return run("duk", as_of=AS_OF, adapter=adapter_of("duk", fetcher=fetcher))


def test_ebit_is_worked_out_from_pretax_income_and_interest_when_no_operating_income_is_reported() -> None:
    pretax = US_GAAP_ANNUAL_CONCEPTS[F.PRETAX_INCOME][0]
    result = _without_operating_income(**{pretax: 6_000_000_000, "InterestAndDebtExpense": 3_000_000_000})
    assert result.altman is not None
    assert result.altman.variables[2].ratio.value == pytest.approx(9_000_000_000 / DUKE["assets"])
    assert decode_altman(encode_altman(result)) == result


def test_no_score_rests_on_pretax_income_without_the_interest_expense() -> None:
    result = _without_operating_income(**{US_GAAP_ANNUAL_CONCEPTS[F.PRETAX_INCOME][0]: 6_000_000_000})
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert "interest expense" in (result.reason or "")


def _explained(result: AltmanResult) -> tuple[str | None, str]:
    case = explanation_case(result)
    assert case is not None
    text = explain(case, EXPLANATIONS)
    return case.input, f"{text.found} {text.you_can}"


@pytest.mark.parametrize(
    ("stem", "taxonomy", "concept", "figure", "label"),
    [
        ("sap", "ifrs-full", "Equity", "total_equity", "total equity including noncontrolling interest"),
        ("duk", "us-gaap", "RetainedEarningsAccumulatedDeficit", "retained_earnings", "retained earnings"),
    ],
)
def test_the_explanation_names_the_one_missing_figure(
    stem: str, taxonomy: str, concept: str, figure: str, label: str
) -> None:
    fetcher = without_facts(stem, concepts={concept}, taxonomy=taxonomy)
    result = run(stem, as_of=AS_OF, adapter=adapter_of(stem, fetcher=fetcher))

    name, text = _explained(result)

    assert name == figure
    assert label in text
    assert "ticker" not in text


def test_the_explanation_says_why_a_foreign_form_filer_has_no_market_capitalization() -> None:
    result = _manufacturer_duke(IssuerMarketData())
    assert result.anchor is not None
    assert result.altman is not None
    market = result.market_capitalization
    assert market is not None
    refused = MetricResult.failure(MetricStatus.UNAVAILABLE, ReasonCode.INCOMPATIBLE_SCOPE, "Refused by form.")
    variables = tuple(replace(item, ratio=refused) if item.name == "x4" else item for item in result.altman.variables)
    foreign = replace(
        result,
        anchor=replace(result.anchor, form="40-F"),
        altman=replace(result.altman, variables=variables, score=refused, zone=None),
        market_capitalization=replace(market, result=refused),
        execution_status=CalculationStatus.INPUT_UNAVAILABLE,
        reason_code=ReasonCode.INCOMPATIBLE_SCOPE,
        reason="Refused by form.",
    )

    name, text = _explained(foreign)

    assert name == "market_capitalization"
    assert "form 20-F or 40-F" in text
    assert "reporting standards" not in text


def test_an_unknown_industry_class_has_no_model_and_says_why() -> None:
    result = run("duk", as_of=AS_OF, adapter=adapter_of("duk", header=HeaderFetcher("not a filing header")))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.reason_code is ReasonCode.INDUSTRY_CLASS_UNKNOWN
    assert result.industry_class is None
    assert result.industry_class_unknown is not None
    assert result.altman is None
    assert result.model is None


def test_an_etf_is_not_applicable_and_reads_no_statement() -> None:
    class Refusing(StatementsFetcher):
        calls = 0

        def __call__(
            self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str
        ) -> object:
            del url, headers, not_found, provider_id
            Refusing.calls += 1
            raise AssertionError("an ETF reads no statement")

    context = AnalysisContext(
        as_of=None, executed_at=CLOCK, use_cache=True, instrument_profile=fixture_known_etf_profile()
    )
    result = analyzer_of(adapter_of("duk", fetcher=Refusing("duk"))).run_analysis(GOLDEN_ETF_TICKER, context)
    assert Refusing.calls == 0
    assert result.execution_status is CalculationStatus.NOT_APPLICABLE
    assert result.reason_code is ReasonCode.INSTRUMENT_KIND_NOT_APPLICABLE
    assert result.altman is None


def test_an_instrument_profile_of_another_ticker_is_refused() -> None:
    context = AnalysisContext(
        as_of=None, executed_at=CLOCK, use_cache=True, instrument_profile=fixture_known_etf_profile()
    )
    with pytest.raises(ValueError, match="does not match"):
        analyzer_of(adapter_of("duk")).run_analysis("DUK", context)


def test_a_boundary_before_the_first_filing_has_no_anchor_and_no_score() -> None:
    result = run("duk", as_of=datetime(2000, 1, 1, tzinfo=UTC))
    assert result.execution_status is CalculationStatus.INPUT_UNAVAILABLE
    assert result.anchor is None
    assert result.altman is None


class _Down(StatementsFetcher):
    """A fetcher whose Company Facts request fails with a classified provider failure."""

    def __call__(
        self, url: str, *, headers: Mapping[str, str], not_found: ProviderFailureKind, provider_id: str
    ) -> object:
        if "/companyfacts/" in url:
            raise FinancialProviderError("down", kind=ProviderFailureKind.UNREACHABLE, provider_id="sec_edgar")
        return super().__call__(url, headers=headers, not_found=not_found, provider_id=provider_id)


def test_a_provider_failure_gives_a_provider_error_with_no_score() -> None:
    result = run("duk", adapter=adapter_of("duk", fetcher=_Down("duk")))
    assert result.execution_status is CalculationStatus.PROVIDER_ERROR
    assert result.reason_code is ReasonCode.PROVIDER_ERROR
    assert result.altman is None
    assert result.input_failure is not None


def test_the_result_refuses_fields_that_disagree_with_its_status() -> None:
    result = run("duk", as_of=AS_OF)
    with pytest.raises((ValueError, TypeError)):
        AltmanResult(
            **{**result.__dict__, "execution_status": CalculationStatus.NOT_APPLICABLE, "altman": result.altman}
        )


def test_the_analyzer_is_the_config_free_form_and_the_gate_refuses_only_financials() -> None:
    assert issubclass(AltmanAnalyzer, BaseAnalyzer)
    assert ALTMAN_SECTOR_GATE.not_applicable == {IndustryClass.FINANCIAL}


def test_an_effective_time_without_a_timezone_is_refused() -> None:
    context = AnalysisContext(as_of=datetime(2026, 4, 1), executed_at=CLOCK, use_cache=True)  # noqa: DTZ001
    with pytest.raises(ValueError, match="timezone"):
        analyzer_of(adapter_of("duk")).run_analysis("DUK", context)


@pytest.mark.parametrize("stem", ["duk", "sap", "pld"])
def test_the_result_round_trips_through_the_codec(stem: str) -> None:
    result = run(stem, as_of=AS_OF)
    assert decode_altman(encode_altman(result)) == result


def _with_preferred(concept: str, unit: str, value: int) -> StatementsFetcher:
    """Return Duke's fetcher with one made-up preferred share fact at the fiscal year-end."""
    fetcher = without_facts("duk", concepts=set())
    document = fetcher.documents["/companyfacts/"]
    assert isinstance(document, dict)
    facts = document["facts"]["us-gaap"]
    equity = facts["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]["units"]["USD"]
    at_year_end = [row for row in equity if row["end"] == "2025-12-31" and row["accn"] == "0001326160-26-000014"]
    facts[concept] = {"units": {unit: [{**at_year_end[0], "val": value}]}}
    return fetcher


def _manufacturer_with(fetcher: StatementsFetcher) -> AltmanResult:
    adapter = adapter_of("duk", fetcher=fetcher, header=header_with_sic("duk", "2000"))
    return run("duk", as_of=MANUFACTURER_AS_OF, adapter=adapter, market=IssuerMarketData())


def test_a_manufacturers_preferred_shares_count_in_x4_at_the_amount_of_the_filing() -> None:
    result = _manufacturer_with(_with_preferred("PreferredStockLiquidationPreferenceValue", "USD", 2_000_000_000))
    assert result.altman is not None
    liabilities = DUKE["assets"] - DUKE["equity"]
    assert result.altman.variables[3].ratio.value == pytest.approx((SHARES * PRICE + 2_000_000_000) / liabilities)
    assert result.warnings == ()
    assert decode_altman(encode_altman(result)) == result


def test_preferred_shares_without_a_usable_amount_are_left_out_with_a_warning() -> None:
    result = _manufacturer_with(_with_preferred("PreferredStockSharesOutstanding", "shares", 40_000_000))
    assert result.execution_status is CalculationStatus.OK
    assert result.altman is not None
    liabilities = DUKE["assets"] - DUKE["equity"]
    assert result.altman.variables[3].ratio.value == pytest.approx(SHARES * PRICE / liabilities)
    assert len(result.warnings) == 1
    assert "slightly too low" in result.warnings[0]


def test_a_stored_result_keeps_the_method_version_it_was_computed_with() -> None:
    result = run("duk", as_of=AS_OF)
    assert result.method_version == 2
    older = replace(result, method_version=1)
    restored = decode_altman(encode_altman(older))
    assert restored == older
    assert restored.method_version == 1
    with pytest.raises(ValueError, match="method version"):
        replace(result, method_version=3)
