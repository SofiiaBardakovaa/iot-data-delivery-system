"""ORM model for message delivery attempt audit records."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.telemetry_message import TelemetryMessage


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class DeliveryAttempt(Base):
    """Records each transmission/retry attempt for a telemetry message."""

    __tablename__ = "delivery_attempts"
    __table_args__ = (
        UniqueConstraint("message_id", "attempt_number", name="uq_delivery_attempt_message_number"),
        CheckConstraint("attempt_number >= 1", name="ck_delivery_attempt_number_positive"),
        CheckConstraint(
            "result IN ('accepted', 'duplicate', 'acknowledged', 'failed', 'rejected')",
            name="ck_delivery_attempt_result",
        ),
        CheckConstraint(
            "retry_delay_seconds IS NULL OR retry_delay_seconds >= 0.0",
            name="ck_delivery_attempt_retry_delay_non_negative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("telemetry_messages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now
    )
    result: Mapped[str] = mapped_column(String(20), nullable=False)
    error_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_delay_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)

    message: Mapped[TelemetryMessage] = relationship(back_populates="delivery_attempts")
