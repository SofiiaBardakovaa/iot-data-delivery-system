"""Initial database schema for IoT Data Delivery Control System.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15 19:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_uid", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("device_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("is_deleted", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'inactive', 'offline', 'maintenance', 'deactivated')",
            name="ck_devices_status",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_uid"),
    )
    op.create_index("ix_devices_device_uid", "devices", ["device_uid"], unique=True)
    op.create_index("ix_devices_status", "devices", ["status"], unique=False)

    op.create_table(
        "synchronization_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("client_identifier", sa.String(length=120), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("messages_received", sa.Integer(), nullable=False),
        sa.Column("messages_synchronized", sa.Integer(), nullable=False),
        sa.Column("messages_duplicated", sa.Integer(), nullable=False),
        sa.Column("error_description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('in_progress', 'completed', 'failed', 'partial')",
            name="ck_sync_sessions_status",
        ),
        sa.CheckConstraint(
            "messages_received >= 0 AND messages_synchronized >= 0 AND messages_duplicated >= 0",
            name="ck_sync_sessions_counts_non_negative",
        ),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_synchronization_sessions_device_id",
        "synchronization_sessions",
        ["device_id"],
        unique=False,
    )
    op.create_index(
        "ix_synchronization_sessions_status",
        "synchronization_sessions",
        ["status"],
        unique=False,
    )

    op.create_table(
        "telemetry_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("message_uid", sa.String(length=128), nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sync_session_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=False),
        sa.Column("light_level", sa.Float(), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=False),
        sa.Column("delivery_status", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "temperature >= -50.0 AND temperature <= 125.0",
            name="ck_telemetry_temperature_range",
        ),
        sa.CheckConstraint(
            "light_level >= 0.0 AND light_level <= 100000.0",
            name="ck_telemetry_light_level_range",
        ),
        sa.CheckConstraint(
            "priority IN ('low', 'normal', 'high', 'critical')",
            name="ck_telemetry_priority",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('pending', 'received', 'acknowledged', 'failed')",
            name="ck_telemetry_delivery_status",
        ),
        sa.CheckConstraint(
            "source IN ('esp32_direct', 'android_sync')",
            name="ck_telemetry_source",
        ),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["sync_session_id"], ["synchronization_sessions.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_uid"),
    )
    op.create_index("ix_telemetry_messages_message_uid", "telemetry_messages", ["message_uid"], unique=True)
    op.create_index("ix_telemetry_messages_device_id", "telemetry_messages", ["device_id"], unique=False)
    op.create_index("ix_telemetry_messages_sync_session_id", "telemetry_messages", ["sync_session_id"], unique=False)
    op.create_index("ix_telemetry_messages_priority", "telemetry_messages", ["priority"], unique=False)
    op.create_index("ix_telemetry_messages_delivery_status", "telemetry_messages", ["delivery_status"], unique=False)
    op.create_index("ix_telemetry_messages_collected_at", "telemetry_messages", ["collected_at"], unique=False)
    op.create_index("ix_telemetry_messages_received_at", "telemetry_messages", ["received_at"], unique=False)
    op.create_index("ix_telemetry_device_collected", "telemetry_messages", ["device_id", "collected_at"], unique=False)
    op.create_index("ix_telemetry_status_priority", "telemetry_messages", ["delivery_status", "priority"], unique=False)

    op.create_table(
        "delivery_attempts",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("message_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", sa.String(length=20), nullable=False),
        sa.Column("error_description", sa.Text(), nullable=True),
        sa.Column("retry_delay_seconds", sa.Float(), nullable=True),
        sa.CheckConstraint("attempt_number >= 1", name="ck_delivery_attempt_number_positive"),
        sa.CheckConstraint(
            "result IN ('accepted', 'duplicate', 'acknowledged', 'failed', 'rejected')",
            name="ck_delivery_attempt_result",
        ),
        sa.CheckConstraint(
            "retry_delay_seconds IS NULL OR retry_delay_seconds >= 0.0",
            name="ck_delivery_attempt_retry_delay_non_negative",
        ),
        sa.ForeignKeyConstraint(["message_id"], ["telemetry_messages.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("message_id", "attempt_number", name="uq_delivery_attempt_message_number"),
    )
    op.create_index("ix_delivery_attempts_message_id", "delivery_attempts", ["message_id"], unique=False)

    op.create_table(
        "connection_events",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "metadata",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "event_type IN ("
            "'connected', 'disconnected', 'retry_started', "
            "'synchronization_started', 'synchronization_completed', 'synchronization_failed'"
            ")",
            name="ck_connection_event_type",
        ),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_connection_events_device_id", "connection_events", ["device_id"], unique=False)
    op.create_index("ix_connection_events_event_type", "connection_events", ["event_type"], unique=False)
    op.create_index("ix_connection_events_occurred_at", "connection_events", ["occurred_at"], unique=False)
    op.create_index("ix_connection_events_device_occurred", "connection_events", ["device_id", "occurred_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_connection_events_device_occurred", table_name="connection_events")
    op.drop_index("ix_connection_events_occurred_at", table_name="connection_events")
    op.drop_index("ix_connection_events_event_type", table_name="connection_events")
    op.drop_index("ix_connection_events_device_id", table_name="connection_events")
    op.drop_table("connection_events")

    op.drop_index("ix_delivery_attempts_message_id", table_name="delivery_attempts")
    op.drop_table("delivery_attempts")

    op.drop_index("ix_telemetry_status_priority", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_device_collected", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_received_at", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_collected_at", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_delivery_status", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_priority", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_sync_session_id", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_device_id", table_name="telemetry_messages")
    op.drop_index("ix_telemetry_messages_message_uid", table_name="telemetry_messages")
    op.drop_table("telemetry_messages")

    op.drop_index("ix_synchronization_sessions_status", table_name="synchronization_sessions")
    op.drop_index("ix_synchronization_sessions_device_id", table_name="synchronization_sessions")
    op.drop_table("synchronization_sessions")

    op.drop_index("ix_devices_status", table_name="devices")
    op.drop_index("ix_devices_device_uid", table_name="devices")
    op.drop_table("devices")
