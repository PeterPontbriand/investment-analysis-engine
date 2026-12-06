"""The display name of each data source, for investor text."""

from __future__ import annotations

from typing import Final

# Explicit human-readable display labels for known provider identifiers.
# Unknown provider identifiers fall through to their raw form so that
# test fixtures and future providers remain visible in diagnostics without
# requiring a prior mapping entry.  A future localisation layer can replace
# or parameterise these values without altering the machine identifiers
# themselves.
PROVIDER_DISPLAY_NAMES: Final[dict[str, str]] = {
    "bank_of_canada": "Bank of Canada",
    "openfigi": "OpenFIGI",
    "sec_edgar": "SEC EDGAR",
    "yfinance": "Yahoo Finance",
}


def provider_display_name(provider_id: str | None) -> str:
    """Return an explicit human-readable display label for a provider identifier.

    Args:
        provider_id: Machine-readable provider identifier (e.g. ``"sec_edgar"``).

    Returns:
        The corresponding display label from :data:`PROVIDER_DISPLAY_NAMES`,
        or the raw identifier when no explicit mapping exists.  Returns
        ``"unavailable"`` when *provider_id* is ``None``.
    """
    if provider_id is None:
        return "unavailable"
    return PROVIDER_DISPLAY_NAMES.get(provider_id, provider_id)
