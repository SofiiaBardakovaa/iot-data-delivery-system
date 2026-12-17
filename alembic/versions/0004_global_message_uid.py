
"""Make telemetry message_uid globally unique."""

from alembic import op
import sqlalchemy as sa

revision = "0004_global_message_uid"
down_revision = "0003_llm_analysis_device_uid"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()

    # Check for existing duplicate identifiers before changing the constraint.
    duplicates = bind.execute(
        sa.text(
            """
            SELECT message_uid
            FROM telemetry_messages
            GROUP BY message_uid
            HAVING COUNT(*) > 1
            LIMIT 10
            """
        )
    ).fetchall()

    if duplicates:
        sample = ", ".join(str(row[0]) for row in duplicates)
        raise RuntimeError(
            "Cannot enable global message_uid uniqueness. "
            f"Duplicate identifiers exist: {sample}"
        )

    # Batch mode supports SQLite table recreation and PostgreSQL alterations.
    with op.batch_alter_table(
        "telemetry_messages",
        recreate="auto",
    ) as batch_op:
        batch_op.drop_constraint(
            "uq_telemetry_device_message_uid",
            type_="unique",
        )

        batch_op.create_unique_constraint(
            "uq_telemetry_message_uid",
            ["message_uid"],
        )


def downgrade() -> None:
    with op.batch_alter_table(
        "telemetry_messages",
        recreate="auto",
    ) as batch_op:
        batch_op.drop_constraint(
            "uq_telemetry_message_uid",
            type_="unique",
        )

        batch_op.create_unique_constraint(
            "uq_telemetry_device_message_uid",
            ["device_id", "message_uid"],
        )
