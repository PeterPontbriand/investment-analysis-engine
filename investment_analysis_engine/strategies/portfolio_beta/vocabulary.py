"""The Portfolio beta strategy's vocabulary.

It holds the identifiers, the versions, the limits and the reasons a holding is left out.

Like every strategy's vocabulary, this is a leaf: it imports nothing from its package.
"""

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import Final, Literal

AnalysisId = Literal["portfolio_beta"]
MethodId = Literal["portfolio_monthly_ols_beta"]

ANALYSIS_ID: Final[AnalysisId] = "portfolio_beta"
METHOD_ID: Final[MethodId] = "portfolio_monthly_ols_beta"

SETTINGS_ALIAS: Final = "portfolio-beta"
"""The alias that names the strategy's settings file, ``strategies/portfolio-beta.toml``, and its direct command."""

ConfigSchemaVersion = Literal[1]
CONFIG_SCHEMA_VERSION: Final[ConfigSchemaVersion] = 1

METHOD_VERSION: Final = 1
"""The version of the method's semantics: weights from converted values, common months, fixed weights, least squares."""

RESULT_SCHEMA_VERSION: Final = 1
"""The version of the stored result's shape."""

MIN_PERIODS: Final = 24
"""The fewest calendar months a window may span, as for Market beta."""

MAX_PERIODS: Final = 120
"""The most calendar months a window may span, as for Market beta."""

MIN_MINIMUM_PERIODS: Final = 12
"""The fewest common months a beta may be calculated from, as for Market beta."""

MAX_LIMITING_HOLDINGS: Final = 10
"""The most holdings the result names as limiting the window."""


class PortfolioBetaReason(StrEnum):
    """Why a run has no beta, and why a holding is left out."""

    NO_TICKER = "no_ticker"
    LEFT_OUT_BY_REQUEST = "left_out_by_request"
    INCOMPATIBLE_CURRENCY = "incompatible_currency"
    EXCHANGE_RATE_UNAVAILABLE = "exchange_rate_unavailable"
    INSUFFICIENT_HISTORY = "insufficient_history"
    NONPOSITIVE_DENOMINATOR = "nonpositive_denominator"
    PROVIDER_NO_DATA = "provider_no_data"
    PROVIDER_ERROR = "provider_error"
    INSUFFICIENT_COMMON_MONTHS = "insufficient_common_months"
    NO_INCLUDED_HOLDINGS = "no_included_holdings"
    INVALID_REQUEST = "invalid_request"


REASON_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        PortfolioBetaReason.NO_TICKER.value: "portfolio-left-out-holding",
        PortfolioBetaReason.LEFT_OUT_BY_REQUEST.value: "portfolio-left-out-holding",
        PortfolioBetaReason.INCOMPATIBLE_CURRENCY.value: "reason-incompatible-inputs",
        PortfolioBetaReason.EXCHANGE_RATE_UNAVAILABLE.value: "currency-conversion",
        PortfolioBetaReason.INSUFFICIENT_HISTORY.value: "reason-insufficient-history",
        PortfolioBetaReason.NONPOSITIVE_DENOMINATOR.value: "reason-growth-not-meaningful",
        PortfolioBetaReason.PROVIDER_NO_DATA.value: "provider-no-data",
        PortfolioBetaReason.PROVIDER_ERROR.value: "status-provider-error",
        PortfolioBetaReason.INSUFFICIENT_COMMON_MONTHS.value: "portfolio-common-months",
        PortfolioBetaReason.NO_INCLUDED_HOLDINGS.value: "portfolio-left-out-holding",
        PortfolioBetaReason.INVALID_REQUEST.value: "reason-invalid-request",
    }
)
"""The glossary term that explains each reason; reasons that differ only in detail share a term."""

HEADLINE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "beta": "portfolio-beta",
        "adjusted_beta": "adjusted-beta",
        "benchmark": "beta-benchmark",
        "coverage": "portfolio-coverage",
    }
)
"""The glossary term that explains the label of each headline cell, by the cell's key."""

CODE_TERMS: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType({"PortfolioBetaReason": REASON_TERMS})
"""The glossary term of each value of each code set this strategy defines, by the OpenAPI component name."""
