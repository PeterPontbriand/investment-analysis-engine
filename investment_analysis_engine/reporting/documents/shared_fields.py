"""The descriptions that many documents share, written once.

A field that appears in many documents (the schema version, a ticker, a run identifier) names its meaning here, so every
document says the same thing. This is a leaf module: it imports nothing from the application.
"""

from typing import Final

SCHEMA_VERSION_TEXT: Final = (
    "The version of this document's shape. It rises when a field is added, removed or changes meaning."
)
"""The description of the field."""

TICKER_TEXT: Final = "The ticker symbol, in the engine's normal form (upper case)."
"""The description of the field."""

METHOD_ID_TEXT: Final = "The identifier of the method that produced the result, such as `momentum-sma-crossover`."
"""The description of the field."""

ANALYSIS_ID_TEXT: Final = "The identifier of the analysis (the strategy) that produced the result."
"""The description of the field."""

ANALYSIS_RUN_ID_TEXT: Final = "The identifier of the saved run, a UUID."
"""The description of the field."""

REFRESH_ID_TEXT: Final = "The identifier of the refresh, a UUID."
"""The description of the field."""

WATCHLIST_ID_TEXT: Final = "The identifier of the watchlist, a UUID."
"""The description of the field."""

ENTRY_COUNT_TEXT: Final = "The number of entries in the watchlist."
"""The description of the field."""

PROVIDER_ID_TEXT: Final = "The identifier of the data source, such as `yahoo_finance`."
"""The description of the field."""

ACCESSION_TEXT: Final = "The SEC accession number of the filing, in the form `0000000000-00-000000`."
"""The description of the field."""

FIELD_NAME_TEXT: Final = "The name of the input, as the analysis calls it."
"""The description of the field."""

BASIS_TEXT: Final = "How the value was measured, such as a period total or a point in time; null when none applies."
"""The description of the field."""

UNITS_TEXT: Final = "The unit of the value, such as `shares` or `USD`; null when the value has none."
"""The description of the field."""

CURRENCY_TEXT: Final = "The ISO 4217 currency code of the value; null when the value is not an amount of money."
"""The description of the field."""

PROVIDER_FIELD_TEXT: Final = (
    "The name the data source gives the value; null when the value did not come from a source field."
)
"""The description of the field."""

PERIOD_START_TEXT: Final = (
    "The first instant the value covers, as an ISO 8601 UTC timestamp; null when it covers no period."
)
"""The description of the field."""

PERIOD_END_TEXT: Final = (
    "The last instant the value covers, as an ISO 8601 UTC timestamp; null when it covers no period."
)
"""The description of the field."""

OBSERVED_AT_TEXT: Final = "When the value was observed, as an ISO 8601 UTC timestamp; null when not known."
"""The description of the field."""

AVAILABLE_AT_TEXT: Final = "When the value became public, as an ISO 8601 UTC timestamp; null when not known."
"""The description of the field."""

INPUT_AS_OF_TEXT: Final = "The point-in-time boundary the value was read at; null when none applied."
"""The description of the field."""

RETRIEVED_AT_TEXT: Final = (
    "When the engine read the value from its source, as an ISO 8601 UTC timestamp; null when not read."
)
"""The description of the field."""

CACHE_SCHEMA_VERSION_TEXT: Final = (
    "The version of the stored form the value was read from; null when it was not read from the cache."
)
"""The description of the field."""

INPUT_NOTES_TEXT: Final = "Notes the engine kept about how the value was found, in order."
"""The description of the field."""

TRANSFORMATION_TEXT: Final = "The calculation that combined the component inputs into this input."
"""The description of the field."""

SHARE_PRICE_TEXT: Final = "The quoted price of one share, in the quote currency; null when no price was available."
"""The description of the field."""

PRICE_DATE_TEXT: Final = "The date the price describes; null when no price was available."
"""The description of the field."""

FILING_CURRENCY_TEXT: Final = "The ISO 4217 currency code the filing reports in; null when not known."
"""The description of the field."""

QUOTE_CURRENCY_TEXT: Final = "The ISO 4217 currency code the price is quoted in; null when not known."
"""The description of the field."""

DIAGNOSTIC_FIELD_NAME_TEXT: Final = "The name of the input or capability the entry is about."
"""The description of the field."""

DIAGNOSTIC_STAGE_TEXT: Final = "The step that produced the entry, such as `provider` or `cache`."
"""The description of the field."""

DIAGNOSTIC_OUTCOME_TEXT: Final = "What happened at that step, such as `found` or `unavailable`."
"""The description of the field."""

METRIC_REASON_TEXT: Final = "Why the metric has no value, in words for an investor; null when it has a value."
"""The description of the field."""

LEFT_OUT_YEARS_TEXT: Final = "The fiscal years left out of the calculation, each with the reason."
"""The description of the field."""

INPUT_FAILURE_NAME_TEXT: Final = "The name of the input whose data source failure stopped the run."
"""The description of the field."""

UNAVAILABLE_REASON_TEXT: Final = "Why the value is unavailable, in words for an investor."
"""The description of the field."""

RESULT_SCHEMA_VERSION_TEXT: Final = "The version of the stored result shape this document was made from."
"""The description of the field."""

METHOD_VERSION_TEXT: Final = "The version of the method's calculation rules."
"""The description of the field."""
