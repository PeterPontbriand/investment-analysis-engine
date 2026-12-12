"""The Altman analyzer over captured statements: Duke's and SAP's Z'' checked independently, and every outcome.

Expected values are written here from the raw integers of the captured Company Facts, as exact fractions; the
calculation and the analyzer never produce them. Market data is synthetic.
"""

from collections.abc import Mapping
from datetime import UTC, datetime
from fractions import Fraction

import pytest

from investment_analysis_engine.analysis.base_analyzer import AnalysisContext, BaseAnalyzer
from investment_analysis_engine.analysis.shared.applicability import IndustryClass
from investment_analysis_engine.core.analysis_status import CalculationStatus
from investment_analysis_engine.core.metric_result import MetricStatus, ReasonCode
from investment_analysis_engine.core.provider_failure_kind import ProviderFailureKind
from investment_analysis_engine.data.financial.facts import FinancialProviderError
from investment_analysis_engine.evaluation.fixtures.instrument_profiles import (
    GOLDEN_ETF_TICKER,
    fixture_known_etf_profile,
)
from investment_analysis_engine.evaluation.fixtures.sec_edgar_statements import HeaderFetcher, StatementsFetcher
from investment_analysis_engine.strategies.altman.analyzer import ALTMAN_SECTOR_GATE, AltmanAnalyzer, AltmanResult
from investment_analysis_engine.strategies.altman.codec import decode_altman, encode_altman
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

AS_OF = datetime(2026, 4, 1, tzinfo=UTC)
MANUFACTURER_AS_OF = datetime(2026, 3, 31, tzinfo=UTC)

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
