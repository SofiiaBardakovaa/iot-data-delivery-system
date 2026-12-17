"""Add LLM analysis persistence and scope message UID uniqueness per device.

Revision ID: 0003_llm_analysis_device_uid
Revises: 0002_admin_rbac_settings_audit
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_llm_analysis_device_uid"
down_revision: Union[str, None] = "0002_admin_rbac_settings_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # The product identifies messages within a device namespace, not globally.
    op.drop_index("ix_telemetry_messages_message_uid", table_name="telemetry_messages")
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "telemetry_messages",
            naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
        ) as batch_op:
            batch_op.drop_constraint("uq_telemetry_messages_message_uid", type_="unique")
            batch_op.create_unique_constraint(
                "uq_telemetry_device_message_uid", ["device_id", "message_uid"]
            )
    else:
        op.drop_constraint(
            "telemetry_messages_message_uid_key",
            "telemetry_messages",
            type_="unique",
        )
        op.create_unique_constraint(
            "uq_telemetry_device_message_uid",
            "telemetry_messages",
            ["device_id", "message_uid"],
        )

    op.create_index(
        "ix_telemetry_messages_message_uid",
        "telemetry_messages",
        ["message_uid"],
        unique=False,
    )
    op.create_table(
        "llm_analyses",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("input_summary", sa.JSON(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("model_name", sa.String(length=120), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="ck_llm_analyses_status",
        ),
        sa.CheckConstraint("period_start < period_end", name="ck_llm_analyses_period"),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_llm_analyses_device_created", "llm_analyses", ["device_id", "created_at"]
    )
    op.create_index("ix_llm_analyses_status", "llm_analyses", ["status"])


def downgrade() -> None:
    op.drop_index("ix_llm_analyses_status", table_name="llm_analyses")
    op.drop_index("ix_llm_analyses_device_created", table_name="llm_analyses")
    op.drop_table("llm_analyses")

    op.drop_index("ix_telemetry_messages_message_uid", table_name="telemetry_messages")
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        with op.batch_alter_table(
            "telemetry_messages",
            naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
        ) as batch_op:
            batch_op.drop_constraint("uq_telemetry_device_message_uid", type_="unique")
            batch_op.create_unique_constraint(
                "uq_telemetry_messages_message_uid", ["message_uid"]
            )
    else:
        op.drop_constraint(
            "uq_telemetry_device_message_uid",
            "telemetry_messages",
            type_="unique",
        )
        op.create_unique_constraint(
            "telemetry_messages_message_uid_key",
            "telemetry_messages",
            ["message_uid"],
        )
    op.create_index(
        "ix_telemetry_messages_message_uid",
        "telemetry_messages",
        ["message_uid"],
        unique=True,
    )
