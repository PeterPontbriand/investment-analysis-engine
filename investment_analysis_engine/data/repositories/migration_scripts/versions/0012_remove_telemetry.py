"""Drop the trajectory_events table: the engine no longer records run telemetry.

Revision ID: 0012_remove_telemetry
Revises: 0011_exchange_rates

The engine's run telemetry, and with it every reader and writer of this table, was removed. Nothing references the
table, so the upgrade drops it with its index and the events it holds; ``ian db upgrade`` makes a backup of the
database first, which keeps them. The downgrade creates the table again, empty, in the shape ``0001_persistence``
gave it; the dropped events are not restored.

This revision is a frozen schema snapshot; never import mutable application metadata.
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0012_remove_telemetry"
down_revision: str = "0011_exchange_rates"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Drop trajectory_events and its index."""
    op.drop_index("ix_trajectory_events_1", table_name="trajectory_events")
    op.drop_table("trajectory_events")


def downgrade() -> None:
    """Create trajectory_events again, empty, with its index."""
    op.create_table(
        "trajectory_events",
        sa.Column("event_id", sa.TEXT(), nullable=False),
        sa.Column("run_id", sa.TEXT(), nullable=False),
        sa.Column("session_id", sa.TEXT(), nullable=False),
        sa.Column("sequence", sa.INTEGER(), nullable=False),
        sa.Column("timestamp", sa.TEXT(), nullable=False),
        sa.Column("event_type", sa.TEXT(), nullable=False),
        sa.Column("component", sa.TEXT(), nullable=False),
        sa.Column("schema_version", sa.INTEGER(), nullable=False),
        sa.Column("mode", sa.TEXT(), nullable=False),
        sa.Column("span_id", sa.TEXT(), nullable=False),
        sa.Column("parent_span_id", sa.TEXT(), nullable=True),
        sa.Column("model_tag", sa.TEXT(), nullable=True),
        sa.Column("provider", sa.TEXT(), nullable=True),
        sa.Column("step_index", sa.INTEGER(), nullable=True),
        sa.Column("tool_name", sa.TEXT(), nullable=True),
        sa.Column("tool_args_json", sa.TEXT(), nullable=True),
        sa.Column("tool_result_summary_json", sa.TEXT(), nullable=True),
        sa.Column("prompt_tokens", sa.INTEGER(), nullable=True),
        sa.Column("completion_tokens", sa.INTEGER(), nullable=True),
        sa.Column("latency_ms", sa.REAL(), nullable=True),
        sa.Column("payload_json", sa.TEXT(), nullable=True),
        sa.Column("payload_hash", sa.TEXT(), nullable=True),
        sa.Column("error_json", sa.TEXT(), nullable=True),
        sa.PrimaryKeyConstraint("event_id", name="pk_trajectory_events"),
        sa.UniqueConstraint("run_id", "sequence", name="uq_trajectory_events_1"),
        sa.CheckConstraint("length(trim(event_id)) > 0", name="ck_trajectory_events_event_id_nonempty"),
        sa.CheckConstraint("length(trim(run_id)) > 0", name="ck_trajectory_events_run_id_nonempty"),
        sa.CheckConstraint("length(trim(session_id)) > 0", name="ck_trajectory_events_session_id_nonempty"),
        sa.CheckConstraint(
            "typeof(sequence) = 'integer' AND sequence >= 1", name="ck_trajectory_events_sequence_range"
        ),
        sa.CheckConstraint(
            (
                "length(timestamp) = 27 AND timestamp GLOB "
                "'[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]T[0-9][0-9]:[0-9][0-9]:[0-9][0-9].[0-"
                "9][0-9][0-9][0-9][0-9][0-9]Z' AND datetime(timestamp) IS NOT NULL"
            ),
            name="ck_trajectory_events_timestamp_utc",
        ),
        sa.CheckConstraint(
            "typeof(schema_version) = 'integer' AND schema_version >= 1",
            name="ck_trajectory_events_schema_version_range",
        ),
        sa.CheckConstraint("length(trim(span_id)) > 0", name="ck_trajectory_events_span_id_nonempty"),
        sa.CheckConstraint(
            "step_index IS NULL OR (typeof(step_index) = 'integer' AND step_index >= 1)",
            name="ck_trajectory_events_step_index_range",
        ),
        sa.CheckConstraint(
            "prompt_tokens IS NULL OR (typeof(prompt_tokens) = 'integer' AND prompt_tokens >= 0)",
            name="ck_trajectory_events_prompt_tokens_range",
        ),
        sa.CheckConstraint(
            ("completion_tokens IS NULL OR (typeof(completion_tokens) = 'integer' AND completion_tokens >= 0)"),
            name="ck_trajectory_events_completion_tokens_range",
        ),
        sa.CheckConstraint(
            (
                "event_type IN ('run_start', 'step_start', 'prompt_sent', 'llm_response', "
                "'tool_call', 'tool_result', 'error', 'recovery_attempted', 'step_end', "
                "'run_end')"
            ),
            name="ck_trajectory_events_event_type_enum",
        ),
        sa.CheckConstraint("mode IN ('light', 'full')", name="ck_trajectory_events_mode_enum"),
        sa.CheckConstraint("latency_ms >= 0", name="ck_trajectory_events_latency_nonnegative"),
    )
    op.create_index("ix_trajectory_events_1", "trajectory_events", ["session_id", "timestamp"])
