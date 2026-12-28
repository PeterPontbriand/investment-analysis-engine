"""The Market beta strategy's vocabulary.

It holds the identifiers, the versions and the currencies a return can be measured in.

Like every strategy's vocabulary, this is a leaf: it imports nothing from its package.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final, Literal

AnalysisId = Literal["market_beta"]
MethodId = Literal["monthly_ols_beta"]

ANALYSIS_ID: Final[AnalysisId] = "market_beta"
METHOD_ID: Final[MethodId] = "monthly_ols_beta"

SETTINGS_ALIAS: Final = "beta"
"""The alias that names the strategy's settings file, ``strategies/beta.toml``; the descriptor's alias."""

ConfigSchemaVersion = Literal[1]
CONFIG_SCHEMA_VERSION: Final[ConfigSchemaVersion] = 1

METHOD_VERSION: Final = 1
"""The version of the method's semantics: monthly simple returns, calendar-month pairing, the least-squares slope and
the Blume adjustment."""

RESULT_SCHEMA_VERSION: Final = 1
"""The version of the stored result's shape."""

MIN_PERIODS: Final = 24
"""The fewest calendar months a window may span (BT6)."""

MAX_PERIODS: Final = 120
"""The most calendar months a window may span (BT6)."""

MIN_MINIMUM_PERIODS: Final = 12
"""The fewest month pairs a beta may be calculated from (BT6)."""

RETURN_CURRENCIES: Final = ("USD", "CAD")
"""The currencies a return can be measured in: those the Bank of Canada rate converts between."""

HEADLINE_TERMS: Final[Mapping[str, str]] = MappingProxyType(
    {
        "beta": "market-beta",
        "adjusted_beta": "adjusted-beta",
        "benchmark": "beta-benchmark",
    }
)
"""The glossary term that explains the label of each headline cell, by the cell's key."""

CODE_TERMS: Final[Mapping[str, Mapping[str, str]]] = MappingProxyType({})
"""The glossary term of each value of each code set this strategy defines, by the OpenAPI component name.

The strategy defines no code set: the return currency is a currency code, which the selection checks."""
