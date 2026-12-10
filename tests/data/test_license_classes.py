"""Each data provider's license class is code, written out here so a change of terms fails a test."""

from investment_analysis_engine.data.license_classes import (
    CONFIGURED_PROVIDER_IDS,
    LICENSE_CLASSES,
    LicenseClass,
    is_personal_use_only,
    license_class_of,
    personal_use_provider_configured,
)
from investment_analysis_engine.data.provider_checks import PROVIDER_CHECKS


def test_each_provider_has_the_class_its_terms_give() -> None:
    assert dict(LICENSE_CLASSES) == {
        "sec_edgar": LicenseClass.OPEN,
        "openfigi": LicenseClass.OPEN,
        "bank_of_canada": LicenseClass.ATTRIBUTION_REQUIRED,
        "yfinance": LicenseClass.PERSONAL_USE_ONLY,
        "user_override": LicenseClass.USER_SUPPLIED,
    }


def test_every_checked_provider_is_configured_and_has_a_class() -> None:
    checked = {entry.provider_id for entry in PROVIDER_CHECKS}
    assert checked <= set(CONFIGURED_PROVIDER_IDS)
    assert all(license_class_of(provider_id) is not None for provider_id in CONFIGURED_PROVIDER_IDS)


def test_only_a_personal_use_provider_is_personal_use_only() -> None:
    assert [provider_id for provider_id in LICENSE_CLASSES if is_personal_use_only(provider_id)] == ["yfinance"]
    assert license_class_of("fixture") is None
    assert is_personal_use_only("fixture") is False
    assert personal_use_provider_configured() is True
