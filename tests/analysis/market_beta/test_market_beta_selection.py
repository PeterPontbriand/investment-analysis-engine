"""Market beta's selection rules, settings file and the filling of omitted values."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.application.parameters import ActionParameterError
from investment_analysis_engine.application.selections import build_selection
from investment_analysis_engine.config import ProjectSettings
from investment_analysis_engine.config.component_settings import clear_component_settings_cache, load_component_settings
from investment_analysis_engine.strategies.market_beta.analyzer import MarketBetaConfig
from investment_analysis_engine.strategies.market_beta.selection import MarketBetaSelection, reads_sec_edgar
from investment_analysis_engine.strategies.market_beta.settings import MarketBetaSettings
from investment_analysis_engine.strategy_wiring import MARKET_BETA

CONTEXT = ApplicationContext(settings=ProjectSettings())


def _rejection(fields: dict[str, object]) -> ActionParameterError:
    with pytest.raises(ActionParameterError) as caught:
        build_selection(CONTEXT, MARKET_BETA.method_id, fields)
    return caught.value


@pytest.mark.parametrize(
    ("fields", "message", "rule"),
    [
        (
            {"periods": 23},
            "Invalid number of months: periods must be from 24 to 120 (received 23).",
            "beta.periods_range",
        ),
        (
            {"minimum_periods": 121},
            "Invalid number of months: minimum_periods must be from 12 to 120 (received 121).",
            "beta.minimum_periods_range",
        ),
        (
            {"periods": 30, "minimum_periods": 31},
            "Invalid number of months: minimum_periods (31) must not be larger than periods (30).",
            "beta.minimum_within_periods",
        ),
        ({"benchmark": "  "}, "benchmark must be a ticker or left empty.", "beta.benchmark_empty"),
        ({"return_currency": "EUR"}, "return_currency must be USD or CAD, or left empty.", "beta.return_currency"),
    ],
)
def test_each_rule_keeps_its_identifier_and_values(fields: dict[str, object], message: str, rule: str) -> None:
    error = _rejection(fields)
    assert (str(error), error.rule) == (message, rule)


def test_omitted_months_are_filled_from_the_settings_and_the_benchmark_stays_open(tmp_path: Path) -> None:
    folder = tmp_path / "config"
    (folder / "strategies").mkdir(parents=True)
    (folder / "strategies" / "beta.toml").write_text("periods = 48\n", encoding="utf-8")
    clear_component_settings_cache()
    try:
        context = ApplicationContext(settings=ProjectSettings(config_dir=folder))
        filled = build_selection(context, MARKET_BETA.method_id, {})
    finally:
        clear_component_settings_cache()
    assert isinstance(filled, MarketBetaSelection)
    assert (filled.periods, filled.minimum_periods, filled.benchmark, filled.return_currency) == (48, 36, None, None)


def test_the_benchmark_and_currency_are_normalized_and_reach_the_configuration() -> None:
    selection = MarketBetaSelection(periods=60, minimum_periods=36, benchmark=" xic.to ", return_currency="cad")
    assert selection.to_market_beta_config() == MarketBetaConfig(
        periods=60, minimum_periods=36, benchmark="XIC.TO", return_currency="CAD"
    )
    assert not reads_sec_edgar(selection)


def test_the_shipped_settings_give_every_key(tmp_path: Path) -> None:
    settings = load_component_settings(MARKET_BETA.alias, MarketBetaSettings, tmp_path)
    assert (settings.periods, settings.minimum_periods) == (60, 36)
    assert (settings.default_benchmark("USD"), settings.default_benchmark("CAD")) == ("SPY", "XIC.TO")
    assert settings.default_benchmark("EUR") is None


def test_settings_refuse_a_minimum_larger_than_the_window() -> None:
    with pytest.raises(ValidationError, match="minimum_periods must not be larger than periods"):
        MarketBetaSettings(periods=24, minimum_periods=30, usd_benchmark="SPY", cad_benchmark="XIC.TO")


@pytest.mark.parametrize(
    "changes",
    [{"periods": 121}, {"minimum_periods": 11}, {"periods": 24, "minimum_periods": 25}],
)
def test_the_configuration_refuses_months_out_of_range(changes: dict[str, int]) -> None:
    with pytest.raises(ValidationError):
        MarketBetaConfig.model_validate({"periods": 60, "minimum_periods": 36} | changes)
