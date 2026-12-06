"""The SEC adapter's settings: the shipped table, the per-user file, validation and how composition passes them on."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from investment_analysis_engine.application import providers
from investment_analysis_engine.application.context import ApplicationContext
from investment_analysis_engine.config import ProjectSettings, component_settings
from investment_analysis_engine.config.component_settings import (
    clear_component_settings_cache,
    load_component_settings,
    shipped_settings_path,
    user_settings_path,
)
from investment_analysis_engine.core.settings_error import ComponentSettingsError
from investment_analysis_engine.data.sec_edgar.settings import (
    PROVIDER_SETTINGS_FOLDER,
    SEC_EDGAR_ALIAS,
    SecEdgarSettings,
)


@pytest.fixture(autouse=True)
def _isolated_cache() -> Iterator[None]:
    clear_component_settings_cache()
    yield
    clear_component_settings_cache()


def _load(folder: Path) -> SecEdgarSettings:
    return load_component_settings(SEC_EDGAR_ALIAS, SecEdgarSettings, folder, PROVIDER_SETTINGS_FOLDER)


def _write_user(folder: Path, text: str) -> Path:
    path = user_settings_path(SEC_EDGAR_ALIAS, folder, PROVIDER_SETTINGS_FOLDER)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _context(folder: Path) -> ApplicationContext:
    """Return a context whose settings folder is ``folder`` and whose SEC identity is declared."""
    return ApplicationContext(
        settings=ProjectSettings.model_validate(
            {"config_dir": folder, "SEC_USER_AGENT": "Fixture Tester fixture@example.com"}
        )
    )


def test_the_shipped_file_sits_beside_the_model_and_its_override_table_is_empty(tmp_path: Path) -> None:
    path = shipped_settings_path(SecEdgarSettings)

    assert path.name == "settings.toml"
    assert path.parent.name == "sec_edgar"
    assert _load(tmp_path).ticker_overrides == {}


def test_the_user_file_is_in_the_providers_folder_of_the_settings_folder(tmp_path: Path) -> None:
    assert user_settings_path("sec_edgar", tmp_path, "providers") == tmp_path / "providers" / "sec_edgar.toml"


def test_a_user_file_gives_overrides_in_any_case_with_a_number_or_digits(tmp_path: Path) -> None:
    _write_user(tmp_path, '[ticker_overrides]\nxom = 34088\nBRK-B = "0001067983"\n')

    assert _load(tmp_path).ticker_overrides == {"XOM": "0000034088", "BRK-B": "0001067983"}


def test_a_user_file_overrides_the_shipped_file_per_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shipped = tmp_path / "shipped" / "settings.toml"
    shipped.parent.mkdir()
    shipped.write_text("[ticker_overrides]\nXOM = 1\n", encoding="utf-8")
    monkeypatch.setattr(component_settings, "shipped_settings_path", lambda _model: shipped)
    assert _load(tmp_path).ticker_overrides == {"XOM": "0000000001"}

    clear_component_settings_cache()
    _write_user(tmp_path, "[ticker_overrides]\nXOM = 34088\n")
    assert _load(tmp_path).ticker_overrides == {"XOM": "0000034088"}


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("[ticker_overrides]\nXOM = 0\n", "0"),
        ('[ticker_overrides]\nXOM = "abc"\n', "abc"),
        ("[ticker_overrides]\nXOM = 12345678901\n", "12345678901"),
    ],
)
def test_an_invalid_cik_is_refused_naming_the_file_and_the_key_but_not_the_value(
    tmp_path: Path, text: str, value: str
) -> None:
    path = _write_user(tmp_path, text)

    with pytest.raises(ComponentSettingsError) as error:
        _load(tmp_path)

    prefix = f"Settings file {path} is invalid: "
    assert str(error.value).startswith(f"{prefix}ticker_overrides")
    detail = str(error.value).removeprefix(prefix)
    assert "XOM" in detail
    assert value not in detail


def test_a_repeated_ticker_and_an_unknown_key_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="more than once"):
        SecEdgarSettings.model_validate({"ticker_overrides": {"xom": 1, "XOM": 2}})
    _write_user(tmp_path, "unknown = 1\n")
    with pytest.raises(ComponentSettingsError, match="unknown"):
        _load(tmp_path)


def test_composition_loads_the_settings_and_hands_the_overrides_to_the_adapter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_user(tmp_path, "[ticker_overrides]\nXOM = 34088\n")
    given: dict[str, Any] = {}

    class _Recorder:
        def __init__(self, **keywords: Any) -> None:
            given.update(keywords)

    monkeypatch.setattr(providers, "SecEdgarFinancialFactsAdapter", _Recorder)
    monkeypatch.setattr(providers, "ProductionFinancialFactsProvider", lambda **_keywords: object())

    providers.build_sec_production_provider(_context(tmp_path))

    assert given["ticker_overrides"] == {"XOM": "0000034088"}
    assert given["user_agent"] == "Fixture Tester fixture@example.com"


def test_loading_every_settings_file_at_startup_includes_the_sec_file(tmp_path: Path) -> None:
    _write_user(tmp_path, "[ticker_overrides]\nXOM = 0\n")
    with pytest.raises(ComponentSettingsError, match="sec_edgar.toml"):
        providers.load_all_component_settings(_context(tmp_path))


def test_composition_passes_an_empty_override_table_when_the_user_has_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: dict[str, Any] = {}

    class _Recorder:
        def __init__(self, **keywords: Any) -> None:
            given.update(keywords)

    monkeypatch.setattr(providers, "SecEdgarFinancialFactsAdapter", _Recorder)
    monkeypatch.setattr(providers, "ProductionFinancialFactsProvider", lambda **_keywords: object())

    providers.build_sec_production_provider(_context(tmp_path))

    assert given["user_agent"] == "Fixture Tester fixture@example.com"
    assert given["ticker_overrides"] == {}
    assert given["listing_links"] is None
