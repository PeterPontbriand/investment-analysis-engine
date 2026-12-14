"""The license class of each data provider: what the provider's terms allow the engine to do with its data.

One table maps each provider's ``provider_id`` to its class, so a class is derived from the provider that supplied a
value and is never stored with the value. The table is code: a change of terms changes it here and nowhere else. The
engine uses it to mark a user database that has stored data whose terms allow personal use only, and to hold one user
while such a provider is configured.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from investment_analysis_engine.data.exchange_rate import BANK_OF_CANADA_PROVIDER_ID
from investment_analysis_engine.data.openfigi.client import OPENFIGI_PROVIDER_ID
from investment_analysis_engine.data.sec_edgar.annual_series import SEC_PROVIDER_ID
from investment_analysis_engine.data.yfinance.client import YFINANCE_PROVIDER_ID

USER_SUPPLIED_PROVIDER_ID: Final = "user_override"
"""The provider ID of a value the user supplies in a strategy's settings, such as an AAA bond yield."""


class LicenseClass(StrEnum):
    """What a provider's terms allow."""

    OPEN = "open"
    """Free to copy and pass on."""

    ATTRIBUTION_REQUIRED = "attribution_required"
    """Free to copy and pass on when the source is named."""

    PERSONAL_USE_ONLY = "personal_use_only"
    """Only for the person who fetched it, on that person's own devices."""

    USER_SUPPLIED = "user_supplied"
    """A value the user entered."""


LICENSE_CLASS_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        LicenseClass.OPEN.value: "license-open",
        LicenseClass.ATTRIBUTION_REQUIRED.value: "license-attribution-required",
        LicenseClass.PERSONAL_USE_ONLY.value: "license-personal-use-only",
        LicenseClass.USER_SUPPLIED.value: "license-user-supplied",
    }
)
"""The glossary term that explains each license class."""

LICENSE_CLASSES: Final[Mapping[str, LicenseClass]] = MappingProxyType(
    {
        SEC_PROVIDER_ID: LicenseClass.OPEN,
        OPENFIGI_PROVIDER_ID: LicenseClass.OPEN,
        BANK_OF_CANADA_PROVIDER_ID: LicenseClass.ATTRIBUTION_REQUIRED,
        YFINANCE_PROVIDER_ID: LicenseClass.PERSONAL_USE_ONLY,
        USER_SUPPLIED_PROVIDER_ID: LicenseClass.USER_SUPPLIED,
    }
)
"""The license class of each provider the engine takes data from, keyed by ``provider_id``."""

CONFIGURED_PROVIDER_IDS: Final[tuple[str, ...]] = (
    SEC_PROVIDER_ID,
    OPENFIGI_PROVIDER_ID,
    BANK_OF_CANADA_PROVIDER_ID,
    YFINANCE_PROVIDER_ID,
)
"""The providers the engine is configured to fetch from. Every one is always configured; none can be turned off."""


def license_class_of(provider_id: str) -> LicenseClass | None:
    """Return the license class of ``provider_id``, or ``None`` for an ID that names no data provider."""
    return LICENSE_CLASSES.get(provider_id)


def is_personal_use_only(provider_id: str) -> bool:
    """Return whether the terms of ``provider_id`` allow personal use only."""
    return license_class_of(provider_id) is LicenseClass.PERSONAL_USE_ONLY


def personal_use_provider_configured() -> bool:
    """Return whether a configured provider's terms allow personal use only."""
    return any(is_personal_use_only(provider_id) for provider_id in CONFIGURED_PROVIDER_IDS)


__all__ = [
    "CONFIGURED_PROVIDER_IDS",
    "LICENSE_CLASSES",
    "LICENSE_CLASS_TERMS",
    "USER_SUPPLIED_PROVIDER_ID",
    "LicenseClass",
    "is_personal_use_only",
    "license_class_of",
    "personal_use_provider_configured",
]
