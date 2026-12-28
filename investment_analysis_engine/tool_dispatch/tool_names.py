"""Approved production analysis-tool identifiers.

One tool per analysis strategy. The tool enumeration is a type-level list that no descriptor can generate, so adding a
strategy adds a member here.
"""

from enum import StrEnum


class ToolName(StrEnum):
    """Approved production analysis-tool identifiers."""

    ANALYZE_MOMENTUM = "analyze_momentum"
    ANALYZE_GRAHAM_NUMBER = "analyze_graham_number"
    ANALYZE_GRAHAM_GROWTH_VALUE = "analyze_graham_growth_value"
    ANALYZE_FCF_EARNINGS_GROWTH = "analyze_fcf_earnings_growth"
    ANALYZE_PIOTROSKI = "analyze_piotroski"
    ANALYZE_ALTMAN = "analyze_altman"
    ANALYZE_MARKET_BETA = "analyze_market_beta"
