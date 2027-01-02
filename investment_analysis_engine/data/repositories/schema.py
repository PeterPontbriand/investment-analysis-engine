"""Core schema for the Gate D0-approved persistence tables.

UTC/date strings and canonical JSON are validated fully by later adapters.
SQL checks enforce storage shape, enums, identity presence, and simple bounds.
Schema creation and encoding-version seeding belong exclusively to migrations.
"""

import sqlalchemy as sa

metadata = sa.MetaData()

schema_metadata = sa.Table(
    "schema_metadata",
    metadata,
    sa.Column("metadata_key", sa.TEXT(), nullable=False),
    sa.Column("metadata_value", sa.INTEGER(), nullable=False),
    sa.PrimaryKeyConstraint("metadata_key", name="pk_schema_metadata"),
    sa.CheckConstraint("length(trim(metadata_key)) > 0", name="ck_schema_metadata_metadata_key_nonempty"),
    sa.CheckConstraint(
        "typeof(metadata_value) = 'integer' AND metadata_value >= 1", name="ck_schema_metadata_metadata_value_range"
    ),
)

resolved_input_cache = sa.Table(
    "resolved_input_cache",
    metadata,
    sa.Column("cache_key", sa.TEXT(), nullable=False),
    sa.Column("subject_kind", sa.TEXT(), nullable=False),
    sa.Column("subject_id", sa.TEXT(), nullable=False),
    sa.Column("field_name", sa.TEXT(), nullable=False),
    sa.Column("basis", sa.TEXT(), nullable=True),
    sa.Column("provider_id", sa.TEXT(), nullable=False),
    sa.Column("analysis_as_of", sa.TEXT(), nullable=True),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.Column("key_period_start", sa.TEXT(), nullable=True),
    sa.Column("key_period_end", sa.TEXT(), nullable=True),
    sa.Column("cached_at", sa.TEXT(), nullable=False),
    sa.Column("value", sa.REAL(), nullable=False),
    sa.Column("source_kind", sa.TEXT(), nullable=False),
    sa.Column("resolved_at", sa.TEXT(), nullable=False),
    sa.Column("units", sa.TEXT(), nullable=True),
    sa.Column("currency", sa.TEXT(), nullable=True),
    sa.Column("input_provider_id", sa.TEXT(), nullable=True),
    sa.Column("provider_field", sa.TEXT(), nullable=True),
    sa.Column("input_period_start", sa.TEXT(), nullable=True),
    sa.Column("input_period_end", sa.TEXT(), nullable=True),
    sa.Column("observed_at", sa.TEXT(), nullable=True),
    sa.Column("available_at", sa.TEXT(), nullable=True),
    sa.Column("retrieved_at", sa.TEXT(), nullable=True),
    sa.Column("lineage_json", sa.TEXT(), nullable=True),
    sa.Column("notes_json", sa.TEXT(), nullable=False),
    sa.Column("fiscal_year", sa.INTEGER(), nullable=True),
    sa.Column("period_kind", sa.TEXT(), nullable=True),
    sa.Column("accounting_scope", sa.TEXT(), nullable=True),
    sa.Column("capital_expenditure_sign", sa.TEXT(), nullable=True),
    sa.Column("provider_fact_id", sa.TEXT(), nullable=True),
    sa.PrimaryKeyConstraint("cache_key", name="pk_resolved_input_cache"),
    sa.CheckConstraint("length(trim(cache_key)) > 0", name="ck_resolved_input_cache_cache_key_nonempty"),
    sa.CheckConstraint("length(trim(subject_id)) > 0", name="ck_resolved_input_cache_subject_id_nonempty"),
    sa.CheckConstraint("length(trim(field_name)) > 0", name="ck_resolved_input_cache_field_name_nonempty"),
    sa.CheckConstraint("basis IS NULL OR (length(trim(basis)) > 0)", name="ck_resolved_input_cache_basis_nonempty"),
    sa.CheckConstraint("length(trim(provider_id)) > 0", name="ck_resolved_input_cache_provider_id_nonempty"),
    sa.CheckConstraint(
        (
            "analysis_as_of IS NULL OR (length(analysis_as_of) = 27 AND analysis_as_of GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(analysis_as_of) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_analysis_as_of_utc",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_resolved_input_cache_schema_version_range",
    ),
    sa.CheckConstraint(
        (
            "key_period_start IS NULL OR (length(key_period_start) = 27 AND key_period_start "
            "GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(key_period_start) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_key_period_start_utc",
    ),
    sa.CheckConstraint(
        (
            "key_period_end IS NULL OR (length(key_period_end) = 27 AND key_period_end GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(key_period_end) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_key_period_end_utc",
    ),
    sa.CheckConstraint(
        (
            "length(cached_at) = 27 AND cached_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(cached_at) IS NOT NULL"
        ),
        name="ck_resolved_input_cache_cached_at_utc",
    ),
    sa.CheckConstraint(
        (
            "length(resolved_at) = 27 AND resolved_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(resolved_at) IS NOT NULL"
        ),
        name="ck_resolved_input_cache_resolved_at_utc",
    ),
    sa.CheckConstraint(
        (
            "input_period_start IS NULL OR (length(input_period_start) = 27 AND "
            "input_period_start GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(input_period_start) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_input_period_start_utc",
    ),
    sa.CheckConstraint(
        (
            "input_period_end IS NULL OR (length(input_period_end) = 27 AND input_period_end "
            "GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(input_period_end) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_input_period_end_utc",
    ),
    sa.CheckConstraint(
        (
            "observed_at IS NULL OR (length(observed_at) = 27 AND observed_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(observed_at) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_observed_at_utc",
    ),
    sa.CheckConstraint(
        (
            "available_at IS NULL OR (length(available_at) = 27 AND available_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(available_at) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_available_at_utc",
    ),
    sa.CheckConstraint(
        (
            "retrieved_at IS NULL OR (length(retrieved_at) = 27 AND retrieved_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(retrieved_at) IS NOT NULL)"
        ),
        name="ck_resolved_input_cache_retrieved_at_utc",
    ),
    sa.CheckConstraint(
        "fiscal_year IS NULL OR (typeof(fiscal_year) = 'integer' AND fiscal_year >= 1)",
        name="ck_resolved_input_cache_fiscal_year_range",
    ),
    sa.CheckConstraint("subject_kind IN ('security', 'macro')", name="ck_resolved_input_cache_subject_kind_enum"),
    sa.CheckConstraint("source_kind IN ('provider', 'derived')", name="ck_resolved_input_cache_source_kind_enum"),
    sa.CheckConstraint(
        "period_kind IN ('completed_annual', 'quarterly', 'ttm')", name="ck_resolved_input_cache_period_kind_enum"
    ),
    sa.CheckConstraint(
        "accounting_scope IN ('consolidated', 'parent', 'segment')",
        name="ck_resolved_input_cache_accounting_scope_enum",
    ),
    sa.CheckConstraint(
        "capital_expenditure_sign IN ('positive_expenditure', 'negative_cash_outflow')",
        name="ck_resolved_input_cache_capital_expenditure_sign_enum",
    ),
    sa.CheckConstraint(
        (
            "(key_period_start IS NULL AND key_period_end IS NULL) OR (key_period_start IS "
            "NOT NULL AND key_period_end IS NOT NULL AND key_period_start <= key_period_end)"
        ),
        name="ck_resolved_input_cache_paired_key_period",
    ),
)

market_data_cache_entries = sa.Table(
    "market_data_cache_entries",
    metadata,
    sa.Column("entry_key", sa.TEXT(), nullable=False),
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("request_provider_id", sa.TEXT(), nullable=False),
    sa.Column("request_start", sa.TEXT(), nullable=False),
    sa.Column("request_end", sa.TEXT(), nullable=True),
    sa.Column("request_variant", sa.TEXT(), nullable=False),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.Column("cached_at", sa.TEXT(), nullable=False),
    sa.Column("fetch_completed_at", sa.TEXT(), nullable=True),
    sa.Column("row_count", sa.INTEGER(), nullable=False),
    sa.Column("frame_metadata_json", sa.TEXT(), nullable=False),
    sa.Column("context_provider_id", sa.TEXT(), nullable=True),
    sa.Column("observation_interval", sa.TEXT(), nullable=True),
    sa.Column("data_as_of", sa.TEXT(), nullable=True),
    sa.Column("currency", sa.TEXT(), nullable=True),
    sa.Column("observation_count", sa.INTEGER(), nullable=True),
    sa.Column("price_adjustment", sa.TEXT(), nullable=True),
    sa.PrimaryKeyConstraint("entry_key", name="pk_market_data_cache_entries"),
    sa.CheckConstraint("length(trim(entry_key)) > 0", name="ck_market_data_cache_entries_entry_key_nonempty"),
    sa.CheckConstraint("length(trim(ticker)) > 0", name="ck_market_data_cache_entries_ticker_nonempty"),
    sa.CheckConstraint(
        "length(trim(request_provider_id)) > 0", name="ck_market_data_cache_entries_request_provider_id_nonempty"
    ),
    sa.CheckConstraint(
        (
            "length(request_start) = 10 AND request_start GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND date(request_start) IS NOT NULL"
        ),
        name="ck_market_data_cache_entries_request_start_date",
    ),
    sa.CheckConstraint(
        (
            "request_end IS NULL OR (length(request_end) = 10 AND request_end GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND date(request_end) IS NOT NULL)"
        ),
        name="ck_market_data_cache_entries_request_end_date",
    ),
    sa.CheckConstraint(
        "length(trim(request_variant)) > 0", name="ck_market_data_cache_entries_request_variant_nonempty"
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_market_data_cache_entries_schema_version_range",
    ),
    sa.CheckConstraint(
        (
            "length(cached_at) = 27 AND cached_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(cached_at) IS NOT NULL"
        ),
        name="ck_market_data_cache_entries_cached_at_utc",
    ),
    sa.CheckConstraint(
        (
            "fetch_completed_at IS NULL OR (length(fetch_completed_at) = 27 AND "
            "fetch_completed_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(fetch_completed_at) IS NOT NULL)"
        ),
        name="ck_market_data_cache_entries_fetch_completed_at_utc",
    ),
    sa.CheckConstraint(
        "typeof(row_count) = 'integer' AND row_count >= 1", name="ck_market_data_cache_entries_row_count_range"
    ),
    sa.CheckConstraint(
        (
            "data_as_of IS NULL OR (length(data_as_of) = 10 AND data_as_of GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' AND date(data_as_of) IS NOT NULL)"
        ),
        name="ck_market_data_cache_entries_data_as_of_date",
    ),
    sa.CheckConstraint(
        ("observation_count IS NULL OR (typeof(observation_count) = 'integer' AND observation_count >= 0)"),
        name="ck_market_data_cache_entries_observation_count_range",
    ),
    sa.CheckConstraint(
        "request_end IS NULL OR request_start <= request_end", name="ck_market_data_cache_entries_request_bounds"
    ),
)

market_price_observations = sa.Table(
    "market_price_observations",
    metadata,
    sa.Column("entry_key", sa.TEXT(), nullable=False),
    sa.Column("row_position", sa.INTEGER(), nullable=False),
    sa.Column("index_value", sa.TEXT(), nullable=False),
    sa.Column("open", sa.REAL(), nullable=True),
    sa.Column("high", sa.REAL(), nullable=True),
    sa.Column("low", sa.REAL(), nullable=True),
    sa.Column("close", sa.REAL(), nullable=False),
    sa.Column("adj_close", sa.REAL(), nullable=True),
    sa.Column("volume", sa.NUMERIC(asdecimal=False), nullable=True),
    sa.PrimaryKeyConstraint("entry_key", "row_position", name="pk_market_price_observations"),
    sa.UniqueConstraint("entry_key", "index_value", name="uq_market_price_observations_1"),
    sa.ForeignKeyConstraint(
        ["entry_key"],
        ["market_data_cache_entries.entry_key"],
        ondelete="CASCADE",
        name="fk_market_price_observations_entry_key",
    ),
    sa.CheckConstraint("length(trim(entry_key)) > 0", name="ck_market_price_observations_entry_key_nonempty"),
    sa.CheckConstraint(
        "typeof(row_position) = 'integer' AND row_position >= 0", name="ck_market_price_observations_row_position_range"
    ),
    sa.CheckConstraint("length(trim(index_value)) > 0", name="ck_market_price_observations_index_value_nonempty"),
)

watchlists = sa.Table(
    "watchlists",
    metadata,
    sa.Column("watchlist_id", sa.TEXT(), nullable=False),
    sa.Column("normalized_name", sa.TEXT(), nullable=False),
    sa.Column("display_name", sa.TEXT(), nullable=False),
    sa.Column("created_at", sa.TEXT(), nullable=False),
    sa.Column("updated_at", sa.TEXT(), nullable=True),
    sa.PrimaryKeyConstraint("watchlist_id", name="pk_watchlists"),
    sa.UniqueConstraint("normalized_name", name="uq_watchlists_1"),
    sa.CheckConstraint("length(trim(watchlist_id)) > 0", name="ck_watchlists_watchlist_id_nonempty"),
    sa.CheckConstraint("length(trim(normalized_name)) > 0", name="ck_watchlists_normalized_name_nonempty"),
    sa.CheckConstraint("length(trim(display_name)) > 0", name="ck_watchlists_display_name_nonempty"),
    sa.CheckConstraint(
        "length(created_at) = 27 AND created_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(created_at) IS NOT NULL",
        name="ck_watchlists_created_at_utc",
    ),
    sa.CheckConstraint(
        "updated_at IS NULL OR (length(updated_at) = 27 AND updated_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(updated_at) IS NOT NULL)",
        name="ck_watchlists_updated_at_utc",
    ),
    sa.CheckConstraint("updated_at IS NULL OR updated_at >= created_at", name="ck_watchlists_timestamp_order"),
)

watchlist_entries = sa.Table(
    "watchlist_entries",
    metadata,
    sa.Column("watchlist_id", sa.TEXT(), nullable=False),
    sa.Column("position", sa.INTEGER(), nullable=False),
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("method_id", sa.TEXT(), nullable=False),
    sa.Column("config_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("selection_json", sa.TEXT(), nullable=False),
    sa.Column("entry_id", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("watchlist_id", "position", name="pk_watchlist_entries"),
    sa.UniqueConstraint("entry_id", name="uq_watchlist_entries_entry_id"),
    sa.ForeignKeyConstraint(
        ["watchlist_id"], ["watchlists.watchlist_id"], ondelete="CASCADE", name="fk_watchlist_entries_watchlist_id"
    ),
    sa.CheckConstraint("length(trim(watchlist_id)) > 0", name="ck_watchlist_entries_watchlist_id_nonempty"),
    sa.CheckConstraint("length(trim(ticker)) > 0", name="ck_watchlist_entries_ticker_nonempty"),
    sa.CheckConstraint("length(trim(method_id)) > 0", name="ck_watchlist_entries_method_id_nonempty"),
    sa.CheckConstraint("typeof(position) = 'integer' AND position >= 0", name="ck_watchlist_entries_position_range"),
    sa.CheckConstraint(
        "typeof(config_schema_version) = 'integer' AND config_schema_version >= 1",
        name="ck_watchlist_entries_config_schema_version_range",
    ),
    sa.CheckConstraint(
        "json_valid(selection_json) AND json_type(selection_json) = 'object'",
        name="ck_watchlist_entries_selection_json_object",
    ),
    sa.CheckConstraint("length(entry_id) = 36", name="ck_watchlist_entries_entry_id_uuid"),
)

analysis_runs = sa.Table(
    "analysis_runs",
    metadata,
    sa.Column("analysis_run_id", sa.TEXT(), nullable=False),
    sa.Column("refresh_id", sa.TEXT(), nullable=True),
    sa.Column("batch_position", sa.INTEGER(), nullable=True),
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("analysis_id", sa.TEXT(), nullable=False),
    sa.Column("method_id", sa.TEXT(), nullable=False),
    sa.Column("outcome", sa.TEXT(), nullable=False),
    sa.Column("completed_at", sa.TEXT(), nullable=False),
    sa.Column("run_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("config_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("method_version", sa.INTEGER(), nullable=False),
    sa.Column("result_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("evidence_codec_version", sa.INTEGER(), nullable=False),
    sa.Column("projection_version", sa.INTEGER(), nullable=False),
    sa.Column("envelope_json", sa.TEXT(), nullable=False),
    sa.Column("watchlist_id", sa.TEXT(), nullable=True),
    sa.Column("watchlist_name", sa.TEXT(), nullable=True),
    sa.PrimaryKeyConstraint("analysis_run_id", name="pk_analysis_runs"),
    sa.CheckConstraint("length(trim(analysis_run_id)) > 0", name="ck_analysis_runs_analysis_run_id_nonempty"),
    sa.CheckConstraint(
        "refresh_id IS NULL OR length(trim(refresh_id)) > 0", name="ck_analysis_runs_refresh_id_nonempty"
    ),
    sa.CheckConstraint("length(trim(ticker)) > 0", name="ck_analysis_runs_ticker_nonempty"),
    sa.CheckConstraint("length(trim(analysis_id)) > 0", name="ck_analysis_runs_analysis_id_nonempty"),
    sa.CheckConstraint("length(trim(method_id)) > 0", name="ck_analysis_runs_method_id_nonempty"),
    sa.CheckConstraint(
        "outcome IN ('completed', 'unavailable', 'not_applicable', 'failed')",
        name="ck_analysis_runs_outcome_enum",
    ),
    sa.CheckConstraint(
        "length(completed_at) = 27 AND completed_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(completed_at) IS NOT NULL",
        name="ck_analysis_runs_completed_at_utc",
    ),
    sa.CheckConstraint(
        "(refresh_id IS NULL AND batch_position IS NULL) OR "
        "(refresh_id IS NOT NULL AND typeof(batch_position) = 'integer' AND batch_position >= 0)",
        name="ck_analysis_runs_refresh_position_pair",
    ),
    *(
        sa.CheckConstraint(f"typeof({field}) = 'integer' AND {field} >= 1", name=f"ck_analysis_runs_{field}_range")
        for field in (
            "run_schema_version",
            "config_schema_version",
            "method_version",
            "result_schema_version",
            "evidence_codec_version",
            "projection_version",
        )
    ),
    sa.CheckConstraint(
        "json_valid(envelope_json) AND json_type(envelope_json) = 'object'",
        name="ck_analysis_runs_envelope_json_object",
    ),
    sa.CheckConstraint(
        "(watchlist_id IS NULL) = (watchlist_name IS NULL)",
        name="ck_analysis_runs_watchlist_pair",
    ),
)

instrument_profiles = sa.Table(
    "instrument_profiles",
    metadata,
    sa.Column("profile_id", sa.TEXT(), nullable=False),
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("identity_anchor", sa.TEXT(), nullable=False),
    sa.Column("cached_at", sa.TEXT(), nullable=False),
    sa.Column("refreshed_at", sa.TEXT(), nullable=False),
    sa.Column("superseded_at", sa.TEXT(), nullable=True),
    sa.Column("superseded_reason", sa.TEXT(), nullable=True),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.Column("evidence_json", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("profile_id", name="pk_instrument_profiles"),
    sa.CheckConstraint("length(trim(profile_id)) > 0", name="ck_instrument_profiles_profile_id_nonempty"),
    sa.CheckConstraint("length(trim(ticker)) > 0", name="ck_instrument_profiles_ticker_nonempty"),
    sa.CheckConstraint("length(trim(identity_anchor)) > 0", name="ck_instrument_profiles_identity_anchor_nonempty"),
    sa.CheckConstraint(
        (
            "length(cached_at) = 27 AND cached_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(cached_at) IS NOT NULL"
        ),
        name="ck_instrument_profiles_cached_at_utc",
    ),
    sa.CheckConstraint(
        (
            "length(refreshed_at) = 27 AND refreshed_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(refreshed_at) IS NOT NULL"
        ),
        name="ck_instrument_profiles_refreshed_at_utc",
    ),
    sa.CheckConstraint(
        (
            "superseded_at IS NULL OR (length(superseded_at) = 27 AND superseded_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(superseded_at) IS NOT NULL)"
        ),
        name="ck_instrument_profiles_superseded_at_utc",
    ),
    sa.CheckConstraint("refreshed_at >= cached_at", name="ck_instrument_profiles_refreshed_after_cached"),
    sa.CheckConstraint(
        "superseded_at IS NULL OR superseded_at >= refreshed_at",
        name="ck_instrument_profiles_superseded_after_refreshed",
    ),
    sa.CheckConstraint(
        (
            "(superseded_at IS NULL AND superseded_reason IS NULL) OR "
            "(superseded_at IS NOT NULL AND length(trim(superseded_reason)) > 0)"
        ),
        name="ck_instrument_profiles_supersede_pair",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_instrument_profiles_schema_version_range",
    ),
    sa.CheckConstraint(
        "json_valid(evidence_json) AND json_type(evidence_json) = 'object'",
        name="ck_instrument_profiles_evidence_json_object",
    ),
)

company_about = sa.Table(
    "company_about",
    metadata,
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("refreshed_at", sa.TEXT(), nullable=False),
    sa.Column("provider_id", sa.TEXT(), nullable=False),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.Column("details_json", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("ticker", name="pk_company_about"),
    sa.CheckConstraint(
        "length(trim(ticker)) > 0 AND ticker = upper(ticker)",
        name="ck_company_about_ticker_upper_nonempty",
    ),
    sa.CheckConstraint(
        (
            "length(refreshed_at) = 27 AND refreshed_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(refreshed_at) IS NOT NULL"
        ),
        name="ck_company_about_refreshed_at_utc",
    ),
    sa.CheckConstraint("length(trim(provider_id)) > 0", name="ck_company_about_provider_id_nonempty"),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_company_about_schema_version_range",
    ),
    sa.CheckConstraint(
        "json_valid(details_json) AND json_type(details_json) = 'object'",
        name="ck_company_about_details_json_object",
    ),
)

workspace_state = sa.Table(
    "workspace_state",
    metadata,
    sa.Column("singleton", sa.INTEGER(), nullable=False),
    sa.Column("active", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("singleton", name="pk_workspace_state"),
    sa.CheckConstraint("singleton = 1", name="ck_workspace_state_singleton_one"),
    sa.CheckConstraint("active IN ('user', 'sample')", name="ck_workspace_state_active_known"),
)

personal_use_data = sa.Table(
    "personal_use_data",
    metadata,
    sa.Column("singleton", sa.INTEGER(), nullable=False),
    sa.Column("marked_at", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("singleton", name="pk_personal_use_data"),
    sa.CheckConstraint("singleton = 1", name="ck_personal_use_data_singleton_one"),
    sa.CheckConstraint(
        (
            "length(marked_at) = 27 AND marked_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(marked_at) IS NOT NULL"
        ),
        name="ck_personal_use_data_marked_at_utc",
    ),
)

database_identity = sa.Table(
    "database_identity",
    metadata,
    sa.Column("singleton", sa.INTEGER(), nullable=False),
    sa.Column("database_id", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("singleton", name="pk_database_identity"),
    sa.CheckConstraint("singleton = 1", name="ck_database_identity_singleton_one"),
    sa.CheckConstraint(
        "length(database_id) = 36 AND database_id GLOB "
        "'[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]-[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-"
        "[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-[0-9a-f][0-9a-f][0-9a-f][0-9a-f]-"
        "[0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f][0-9a-f]'",
        name="ck_database_identity_database_id_uuid",
    ),
)

sa.Index(
    "ix_resolved_input_cache_1",
    resolved_input_cache.c.subject_kind,
    resolved_input_cache.c.subject_id,
    resolved_input_cache.c.field_name,
    resolved_input_cache.c.basis,
    resolved_input_cache.c.provider_id,
    resolved_input_cache.c.analysis_as_of,
    resolved_input_cache.c.schema_version,
    resolved_input_cache.c.key_period_end,
    resolved_input_cache.c.key_period_start,
)
listing_links = sa.Table(
    "listing_links",
    metadata,
    sa.Column("link_id", sa.INTEGER(), nullable=False),
    sa.Column("ticker", sa.TEXT(), nullable=False),
    sa.Column("outcome", sa.TEXT(), nullable=False),
    sa.Column("cik", sa.TEXT(), nullable=True),
    sa.Column("share_class_figi", sa.TEXT(), nullable=True),
    sa.Column("us_ticker", sa.TEXT(), nullable=True),
    sa.Column("resolved_at", sa.TEXT(), nullable=False),
    sa.Column("superseded_at", sa.TEXT(), nullable=True),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.PrimaryKeyConstraint("link_id", name="pk_listing_links"),
    sa.CheckConstraint(
        "length(trim(ticker)) > 0 AND ticker = upper(ticker)",
        name="ck_listing_links_ticker_upper_nonempty",
    ),
    sa.CheckConstraint(
        (
            "outcome IN ('linked', 'ticker_not_found', 'share_class_ambiguous', 'no_us_listing', "
            "'us_listing_ambiguous', 'not_in_sec_list', 'sec_filer_ambiguous')"
        ),
        name="ck_listing_links_outcome_known",
    ),
    sa.CheckConstraint(
        "(outcome = 'linked') = (cik IS NOT NULL)",
        name="ck_listing_links_cik_when_linked",
    ),
    sa.CheckConstraint(
        "outcome != 'linked' OR (share_class_figi IS NOT NULL AND us_ticker IS NOT NULL)",
        name="ck_listing_links_linked_holds_figi_and_us_ticker",
    ),
    sa.CheckConstraint(
        (
            "length(resolved_at) = 27 AND resolved_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(resolved_at) IS NOT NULL"
        ),
        name="ck_listing_links_resolved_at_utc",
    ),
    sa.CheckConstraint(
        (
            "superseded_at IS NULL OR (length(superseded_at) = 27 AND superseded_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(superseded_at) IS NOT NULL)"
        ),
        name="ck_listing_links_superseded_at_utc",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_listing_links_schema_version_range",
    ),
)
sa.Index("ix_listing_links_ticker", listing_links.c.ticker)
exchange_rates = sa.Table(
    "exchange_rates",
    metadata,
    sa.Column("rate_id", sa.INTEGER(), nullable=False),
    sa.Column("series", sa.TEXT(), nullable=False),
    sa.Column("rate_date", sa.TEXT(), nullable=False),
    sa.Column("value", sa.REAL(), nullable=False),
    sa.Column("fetched_at", sa.TEXT(), nullable=False),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.PrimaryKeyConstraint("rate_id", name="pk_exchange_rates"),
    sa.UniqueConstraint("series", "rate_date", name="uq_exchange_rates_1"),
    sa.CheckConstraint("length(trim(series)) > 0", name="ck_exchange_rates_series_nonempty"),
    sa.CheckConstraint(
        (
            "length(rate_date) = 10 AND rate_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
            "AND date(rate_date) = rate_date"
        ),
        name="ck_exchange_rates_rate_date_iso",
    ),
    sa.CheckConstraint("typeof(value) = 'real' AND value > 0", name="ck_exchange_rates_value_positive"),
    sa.CheckConstraint(
        (
            "length(fetched_at) = 27 AND fetched_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(fetched_at) IS NOT NULL"
        ),
        name="ck_exchange_rates_fetched_at_utc",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_exchange_rates_schema_version_range",
    ),
)
exchange_rate_spans = sa.Table(
    "exchange_rate_spans",
    metadata,
    sa.Column("span_id", sa.INTEGER(), nullable=False),
    sa.Column("series", sa.TEXT(), nullable=False),
    sa.Column("first_date", sa.TEXT(), nullable=False),
    sa.Column("last_date", sa.TEXT(), nullable=False),
    sa.Column("fetched_at", sa.TEXT(), nullable=False),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.PrimaryKeyConstraint("span_id", name="pk_exchange_rate_spans"),
    sa.UniqueConstraint("series", "first_date", name="uq_exchange_rate_spans_1"),
    sa.CheckConstraint("length(trim(series)) > 0", name="ck_exchange_rate_spans_series_nonempty"),
    sa.CheckConstraint(
        (
            "length(first_date) = 10 AND first_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
            "AND date(first_date) = first_date"
        ),
        name="ck_exchange_rate_spans_first_date_iso",
    ),
    sa.CheckConstraint(
        (
            "length(last_date) = 10 AND last_date GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
            "AND date(last_date) = last_date"
        ),
        name="ck_exchange_rate_spans_last_date_iso",
    ),
    sa.CheckConstraint("first_date <= last_date", name="ck_exchange_rate_spans_order"),
    sa.CheckConstraint(
        (
            "length(fetched_at) = 27 AND fetched_at GLOB "
            "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
            "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(fetched_at) IS NOT NULL"
        ),
        name="ck_exchange_rate_spans_fetched_at_utc",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1",
        name="ck_exchange_rate_spans_schema_version_range",
    ),
)
_REFRESH_RECORD_STATES = "'queued', 'running', 'completed', 'stopped', 'failed', 'interrupted'"
_REFRESH_RECORD_ENDED = "'completed', 'stopped', 'failed', 'interrupted'"


def _refresh_record_utc(column: str) -> str:
    """Return the check that a refresh record's timestamp column is empty or a fixed-width UTC instant."""
    return (
        f"{column} IS NULL OR (length({column}) = 27 AND {column} GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        f"[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime({column}) IS NOT NULL)"
    )


refresh_records = sa.Table(
    "refresh_records",
    metadata,
    sa.Column("refresh_id", sa.TEXT(), nullable=False),
    sa.Column("watchlist_id", sa.TEXT(), nullable=True),
    sa.Column("watchlist_name", sa.TEXT(), nullable=True),
    sa.Column("origin", sa.TEXT(), nullable=False),
    sa.Column("state", sa.TEXT(), nullable=False),
    sa.Column("queued_at", sa.TEXT(), nullable=False),
    sa.Column("started_at", sa.TEXT(), nullable=True),
    sa.Column("ended_at", sa.TEXT(), nullable=True),
    sa.Column("entry_count", sa.INTEGER(), nullable=False),
    sa.Column("unexpected_problem_count", sa.INTEGER(), nullable=True),
    sa.Column("not_started_count", sa.INTEGER(), nullable=True),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.PrimaryKeyConstraint("refresh_id", name="pk_refresh_records"),
    sa.CheckConstraint("length(trim(refresh_id)) > 0", name="ck_refresh_records_refresh_id_nonempty"),
    sa.CheckConstraint("length(trim(origin)) > 0", name="ck_refresh_records_origin_nonempty"),
    sa.CheckConstraint(f"state IN ({_REFRESH_RECORD_STATES})", name="ck_refresh_records_state_enum"),
    sa.CheckConstraint("(watchlist_id IS NULL) = (watchlist_name IS NULL)", name="ck_refresh_records_watchlist_pair"),
    sa.CheckConstraint(_refresh_record_utc("queued_at"), name="ck_refresh_records_queued_at_utc"),
    sa.CheckConstraint(_refresh_record_utc("started_at"), name="ck_refresh_records_started_at_utc"),
    sa.CheckConstraint(_refresh_record_utc("ended_at"), name="ck_refresh_records_ended_at_utc"),
    sa.CheckConstraint(
        "typeof(entry_count) = 'integer' AND entry_count >= 1", name="ck_refresh_records_entry_count_range"
    ),
    sa.CheckConstraint(
        f"(ended_at IS NOT NULL) = (state IN ({_REFRESH_RECORD_ENDED}))", name="ck_refresh_records_ended_at_state"
    ),
    sa.CheckConstraint(
        "(state != 'queued' OR started_at IS NULL) AND "
        "(state NOT IN ('running', 'completed') OR started_at IS NOT NULL)",
        name="ck_refresh_records_started_at_state",
    ),
    sa.CheckConstraint(
        "(ended_at IS NOT NULL OR (unexpected_problem_count IS NULL AND not_started_count IS NULL)) AND "
        "(ended_at IS NULL OR state IN ('failed', 'interrupted') OR "
        "(unexpected_problem_count IS NOT NULL AND not_started_count IS NOT NULL))",
        name="ck_refresh_records_counts_state",
    ),
    sa.CheckConstraint(
        "(unexpected_problem_count IS NULL OR (typeof(unexpected_problem_count) = 'integer' "
        "AND unexpected_problem_count BETWEEN 0 AND entry_count)) AND "
        "(not_started_count IS NULL OR (typeof(not_started_count) = 'integer' "
        "AND not_started_count BETWEEN 0 AND entry_count))",
        name="ck_refresh_records_counts_range",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1", name="ck_refresh_records_schema_version_range"
    ),
)

sa.Index("ix_analysis_runs_ticker", analysis_runs.c.ticker)
sa.Index("ix_analysis_runs_method_id", analysis_runs.c.method_id)
sa.Index("ix_analysis_runs_outcome", analysis_runs.c.outcome)
sa.Index("ix_analysis_runs_completed", analysis_runs.c.completed_at, analysis_runs.c.analysis_run_id)
sa.Index("ix_analysis_runs_refresh", analysis_runs.c.refresh_id, analysis_runs.c.batch_position)
sa.Index("ix_analysis_runs_watchlist", analysis_runs.c.watchlist_id)
sa.Index("ix_refresh_records_watchlist", refresh_records.c.watchlist_id)
sa.Index("ix_instrument_profiles_ticker", instrument_profiles.c.ticker)

schedules = sa.Table(
    "schedules",
    metadata,
    sa.Column("watchlist_id", sa.TEXT(), nullable=False),
    sa.Column("days", sa.TEXT(), nullable=False),
    sa.Column("local_time", sa.TEXT(), nullable=False),
    sa.Column("time_zone", sa.TEXT(), nullable=False),
    sa.Column("last_handled_at", sa.TEXT(), nullable=False),
    sa.Column("schema_version", sa.INTEGER(), nullable=False),
    sa.Column("last_due_at", sa.TEXT(), nullable=True),
    sa.Column("last_due_result", sa.TEXT(), nullable=True),
    sa.Column("last_refresh_id", sa.TEXT(), nullable=True),
    sa.PrimaryKeyConstraint("watchlist_id", name="pk_schedules"),
    sa.ForeignKeyConstraint(
        ["watchlist_id"], ["watchlists.watchlist_id"], ondelete="CASCADE", name="fk_schedules_watchlist_id"
    ),
    sa.CheckConstraint("length(trim(days)) > 0", name="ck_schedules_days_nonempty"),
    sa.CheckConstraint(
        "length(local_time) = 5 AND local_time GLOB '[0-2][0-9]:[0-5][0-9]' AND time(local_time) IS NOT NULL",
        name="ck_schedules_local_time_hhmm",
    ),
    sa.CheckConstraint("length(trim(time_zone)) > 0", name="ck_schedules_time_zone_nonempty"),
    sa.CheckConstraint(
        "length(last_handled_at) = 27 AND last_handled_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(last_handled_at) IS NOT NULL",
        name="ck_schedules_last_handled_at_utc",
    ),
    sa.CheckConstraint(
        "typeof(schema_version) = 'integer' AND schema_version >= 1", name="ck_schedules_schema_version_range"
    ),
    sa.CheckConstraint(
        "last_due_at IS NULL OR (length(last_due_at) = 27 AND last_due_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(last_due_at) IS NOT NULL)",
        name="ck_schedules_last_due_at_utc",
    ),
    sa.CheckConstraint(
        "last_due_result IS NULL OR last_due_result IN ('started', 'skipped_late', 'not_started')",
        name="ck_schedules_last_due_result_enum",
    ),
    sa.CheckConstraint("(last_due_at IS NULL) = (last_due_result IS NULL)", name="ck_schedules_last_due_pair"),
    sa.CheckConstraint(
        "last_refresh_id IS NULL OR last_due_result = 'started'", name="ck_schedules_last_refresh_started"
    ),
    sa.CheckConstraint(
        "last_refresh_id IS NULL OR length(last_refresh_id) = 36", name="ck_schedules_last_refresh_id_uuid"
    ),
)

portfolio_analysis_runs = sa.Table(
    "portfolio_analysis_runs",
    metadata,
    sa.Column("portfolio_analysis_id", sa.TEXT(), nullable=False),
    sa.Column("analysis_id", sa.TEXT(), nullable=False),
    sa.Column("method_id", sa.TEXT(), nullable=False),
    sa.Column("outcome", sa.TEXT(), nullable=False),
    sa.Column("completed_at", sa.TEXT(), nullable=False),
    sa.Column("return_currency", sa.TEXT(), nullable=False),
    sa.Column("run_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("config_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("method_version", sa.INTEGER(), nullable=False),
    sa.Column("result_schema_version", sa.INTEGER(), nullable=False),
    sa.Column("evidence_codec_version", sa.INTEGER(), nullable=False),
    sa.Column("envelope_json", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("portfolio_analysis_id", name="pk_portfolio_analysis_runs"),
    sa.CheckConstraint(
        "length(trim(portfolio_analysis_id)) > 0", name="ck_portfolio_analysis_runs_portfolio_analysis_id_nonempty"
    ),
    sa.CheckConstraint("length(trim(analysis_id)) > 0", name="ck_portfolio_analysis_runs_analysis_id_nonempty"),
    sa.CheckConstraint("length(trim(method_id)) > 0", name="ck_portfolio_analysis_runs_method_id_nonempty"),
    sa.CheckConstraint(
        "outcome IN ('completed', 'unavailable', 'not_applicable', 'failed')",
        name="ck_portfolio_analysis_runs_outcome_enum",
    ),
    sa.CheckConstraint(
        "length(completed_at) = 27 AND completed_at GLOB "
        "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9]."
        "[0-9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(completed_at) IS NOT NULL",
        name="ck_portfolio_analysis_runs_completed_at_utc",
    ),
    sa.CheckConstraint("return_currency IN ('USD', 'CAD')", name="ck_portfolio_analysis_runs_return_currency_enum"),
    *(
        sa.CheckConstraint(
            f"typeof({field}) = 'integer' AND {field} >= 1", name=f"ck_portfolio_analysis_runs_{field}_range"
        )
        for field in (
            "run_schema_version",
            "config_schema_version",
            "method_version",
            "result_schema_version",
            "evidence_codec_version",
        )
    ),
    sa.CheckConstraint(
        "json_valid(envelope_json) AND json_type(envelope_json) = 'object'",
        name="ck_portfolio_analysis_runs_envelope_json_object",
    ),
    sa.Index("ix_portfolio_analysis_runs_completed_at", "completed_at", "portfolio_analysis_id"),
)

filing_facts = sa.Table(
    "filing_facts",
    metadata,
    sa.Column("accession", sa.TEXT(), nullable=False),
    sa.Column("cik", sa.TEXT(), nullable=False),
    sa.Column("reading_version", sa.INTEGER(), nullable=False),
    sa.Column("facts_json", sa.TEXT(), nullable=False),
    sa.PrimaryKeyConstraint("accession", name="pk_filing_facts"),
    sa.CheckConstraint("length(trim(accession)) > 0", name="ck_filing_facts_accession_nonempty"),
    sa.CheckConstraint("length(trim(cik)) > 0", name="ck_filing_facts_cik_nonempty"),
    sa.CheckConstraint(
        "typeof(reading_version) = 'integer' AND reading_version >= 1",
        name="ck_filing_facts_reading_version_range",
    ),
    sa.CheckConstraint(
        "json_valid(facts_json) AND json_type(facts_json) = 'object'",
        name="ck_filing_facts_facts_json_object",
    ),
)
